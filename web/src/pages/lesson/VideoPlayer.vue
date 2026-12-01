<script setup lang="ts">
// 原生 video + 自写控制条：单元分段进度条、倍速到 4×、字幕、跳过闲话、键盘（DESIGN.md D7、D8）。
import {
  PhArrowClockwise,
  PhArrowCounterClockwise,
  PhClosedCaptioning,
  PhCornersIn,
  PhCornersOut,
  PhFastForward,
  PhPause,
  PhPictureInPicture,
  PhPlay,
} from '@phosphor-icons/vue'
import { computed, onBeforeUnmount, onMounted, shallowRef, useTemplateRef, watch } from 'vue'

import { captionsUrl, videoUrl } from '@/api/queries'
import TimeStrip, { type StripSegment } from '@/components/TimeStrip.vue'
import { PlayTracker } from '@/lib/playTracker'
import { clock } from '@/lib/time'
import Menu, { type MenuItem } from '@/ui/Menu.vue'

const {
  lessonId,
  durationMs,
  segments,
  hasCaptions,
  active,
  startAtMs,
  docked = false,
} = defineProps<{
  lessonId: number
  durationMs: number
  /** 单元就是章节：进度条按单元分段，不属于任何单元的片段是闲话 */
  segments: StripSegment[]
  hasCaptions: boolean
  /** 视频视图是不是正显示着（切回学习视图时暂停，键盘也不再响应） */
  active: boolean
  /** 从这一刻开始（地址里的 t、来源回看、上次的播放位置） */
  startAtMs: number | null
  /**
   * 和单元并排放着：不抢焦点（人可能正在读右边的单元）；键盘只在焦点落在视频这一栏里时才管，
   * 不然 ← → 是单元的翻页。竖屏时画面矮一些，给下面的单元留地方。
   */
  docked?: boolean
}>()

const emit = defineEmits<{
  /** 播放位置（每次 timeupdate） */
  position: [ms: number]
  /** 值得记下来的播放位置（暂停时、每播 10 秒、离开时），连同这期间实际播放过的几段（看视频也算学习） */
  checkpoint: [ms: number, watched: [number, number][]]
}>()

const RATES = [0.75, 1, 1.25, 1.5, 2, 2.5, 3, 4]
const PREFS_KEY = 'westudy.player'
const STEP_MS = 10_000

const video = useTemplateRef<HTMLVideoElement>('video')
const frame = useTemplateRef<HTMLElement>('frame')

// ---------- 本机偏好：倍速、字幕开关、跳过闲话 ----------

function readPrefs() {
  try {
    const saved = JSON.parse(localStorage.getItem(PREFS_KEY) ?? '{}')
    return {
      rate: RATES.includes(saved.rate) ? (saved.rate as number) : 1,
      captions: saved.captions !== false,
      skip: saved.skip === true,
    }
  } catch {
    return { rate: 1, captions: true, skip: false }
  }
}
const prefs = readPrefs()
const rate = shallowRef(prefs.rate)
const captions = shallowRef(prefs.captions)
const skipTalk = shallowRef(prefs.skip) // 默认关
watch([rate, captions, skipTalk], () => {
  try {
    localStorage.setItem(PREFS_KEY, JSON.stringify({ rate: rate.value, captions: captions.value, skip: skipTalk.value }))
  } catch {
    // 记不住偏好不影响播放
  }
})

// ---------- 播放状态 ----------

const playing = shallowRef(false)
const positionMs = shallowRef(0)
const fullscreen = shallowRef(false)
const canPip = 'pictureInPictureEnabled' in document && document.pictureInPictureEnabled
let lastCheckpoint = 0

function toggle() {
  const element = video.value
  if (!element) return
  if (element.paused) void element.play().catch(() => undefined)
  else element.pause()
}

// ---------- 实际播放过哪几段（看视频也算学习，lib/playTracker.ts） ----------
// 攒着跟播放位置一起报：每播 10 秒、暂停、切到后台、离开时。

const tracker = new PlayTracker()

function checkpoint(ms: number) {
  lastCheckpoint = ms
  emit('checkpoint', ms, tracker.take())
}

function seek(ms: number, play = false) {
  const element = video.value
  if (!element) return
  tracker.stop() // 跳过去的这一截没看
  const clamped = Math.min(Math.max(0, ms), Math.max(0, durationMs - 500))
  element.currentTime = clamped / 1000
  positionMs.value = clamped
  emit('position', clamped)
  if (play) void element.play().catch(() => undefined)
}
const nudge = (deltaMs: number) => seek(positionMs.value + deltaMs)

function applyRate() {
  if (video.value) video.value.playbackRate = rate.value
}
function stepRate(direction: -1 | 1) {
  const next = RATES[RATES.indexOf(rate.value) + direction]
  if (next) rate.value = next
}
watch(rate, applyRate)

function applyCaptions() {
  const track = video.value?.textTracks[0]
  if (track) track.mode = captions.value ? 'showing' : 'hidden'
}
watch(captions, applyCaptions)

function onTimeUpdate() {
  const element = video.value!
  const now = element.currentTime * 1000
  // 跳过闲话：播到不属于任何单元的片段时，直接跳到下一个单元
  if (skipTalk.value && !element.paused && !segments.some((s) => now >= s.startMs && now < s.endMs)) {
    const next = segments.find((s) => s.startMs > now)
    if (next) {
      seek(next.startMs)
      return
    }
  }
  if (!element.paused && !element.seeking) tracker.update(now, element.playbackRate)
  positionMs.value = now
  emit('position', now)
  if (Math.abs(now - lastCheckpoint) >= 10_000) checkpoint(now)
}

function onPause() {
  playing.value = false
  tracker.stop()
  checkpoint(positionMs.value)
}

function onLoadedMetadata() {
  applyRate()
  applyCaptions()
  if (startAtMs !== null) seek(startAtMs)
}

// 来源回看：视频视图已经开着时，地址里的 t 变了就跳过去并播放
watch(
  () => startAtMs,
  (ms) => {
    if (ms !== null && video.value && video.value.readyState >= 1) seek(ms, active)
  },
)

// 切到视频视图时把焦点放到播放器上：不然焦点还在顶栏的“学习 / 视频”上，按 ← → 会把视图切回去。
// 等这一帧过去再放：鼠标按下时浏览器会把焦点给被点的标签，那发生在我们的代码之后。
function takeFocus() {
  requestAnimationFrame(() => {
    if (active && !docked) frame.value?.focus({ preventScroll: true })
  })
}

// 切回学习视图时视频暂停，播放位置留着
watch(
  () => active,
  (value) => {
    if (value) takeFocus()
    else video.value?.pause()
  },
)

// ---------- 画中画、全屏 ----------

async function togglePip() {
  try {
    if (document.pictureInPictureElement) await document.exitPictureInPicture()
    else await video.value?.requestPictureInPicture()
  } catch {
    // 浏览器不让进画中画就算了
  }
}

async function toggleFullscreen() {
  try {
    if (document.fullscreenElement) await document.exitFullscreen()
    else if (frame.value?.requestFullscreen) await frame.value.requestFullscreen()
    // iPhone 上只有 video 自己能全屏
    else (video.value as (HTMLVideoElement & { webkitEnterFullscreen?: () => void }) | null)?.webkitEnterFullscreen?.()
  } catch {
    // 进不了全屏就留在页面里
  }
}
function onFullscreenChange() {
  fullscreen.value = document.fullscreenElement === frame.value
}
/** 手机横过来自动全屏（浏览器不允许时保持原样） */
function onOrientation() {
  const phone = Math.min(screen.width, screen.height) < 600
  if (phone && active && screen.orientation.type.startsWith('landscape') && !document.fullscreenElement) {
    void toggleFullscreen()
  }
}

// ---------- 画面上的点按：单击播放 / 暂停；手指双击左 / 右半边后退 / 前进 10 秒 ----------

let lastTap = { time: 0, side: 0 }
function onSurfaceClick(event: MouseEvent) {
  const pointer = event as PointerEvent
  if (pointer.pointerType === 'touch') {
    const box = (event.currentTarget as HTMLElement).getBoundingClientRect()
    const side = event.clientX < box.left + box.width / 2 ? -1 : 1
    const now = performance.now()
    if (now - lastTap.time < 300 && lastTap.side === side) {
      lastTap = { time: 0, side: 0 }
      toggle() // 第一下已经切了播放状态，切回来
      nudge(side * STEP_MS)
      return
    }
    lastTap = { time: now, side }
  }
  toggle()
}

// ---------- 键盘：空格 播放/暂停；← → 10 秒；< > 减速/加速；C 字幕；F 全屏 ----------

function onKeydown(event: KeyboardEvent) {
  if (!active || event.altKey || event.ctrlKey || event.metaKey || event.defaultPrevented) return
  const target = event.target as HTMLElement
  if (target.closest('input, textarea, select, [contenteditable], [role="dialog"], [role="menu"]')) return
  if (document.querySelector('[role="dialog"]')) return
  if (docked && !target.closest('[data-keys="video"]')) return // 并排时焦点不在视频这一栏：交给单元
  const key = event.key
  if (key === ' ') {
    if (target.closest('button, a')) return // 焦点在按钮上时，空格是按那个按钮
    toggle()
  } else if (key === 'ArrowLeft') nudge(-STEP_MS)
  else if (key === 'ArrowRight') nudge(STEP_MS)
  else if (key === '<' || key === ',') stepRate(-1)
  else if (key === '>' || key === '.') stepRate(1)
  else if (key === 'c' || key === 'C') captions.value = !captions.value
  else if (key === 'f' || key === 'F') void toggleFullscreen()
  else return
  event.preventDefault()
}

/** 切到后台、离开课时页时把看过的报掉（关掉标签页前通常先切到后台） */
function flushPlayed() {
  if (tracker.pending) checkpoint(positionMs.value)
}
function onVisibility() {
  if (document.visibilityState === 'hidden') flushPlayed()
}

onMounted(() => {
  if (active) takeFocus()
  document.addEventListener('keydown', onKeydown)
  document.addEventListener('fullscreenchange', onFullscreenChange)
  document.addEventListener('visibilitychange', onVisibility)
  screen.orientation?.addEventListener('change', onOrientation)
})
onBeforeUnmount(() => {
  tracker.stop()
  flushPlayed()
  document.removeEventListener('keydown', onKeydown)
  document.removeEventListener('fullscreenchange', onFullscreenChange)
  document.removeEventListener('visibilitychange', onVisibility)
  screen.orientation?.removeEventListener('change', onOrientation)
})

const rateItems = computed<MenuItem[]>(() => RATES.map((value) => ({ key: String(value), label: `${value}×` })))
const rateLabel = computed(() => `${rate.value}×`)

defineExpose({ seek })
</script>

<template>
  <div ref="frame" class="player" :class="{ fullscreen, docked }" tabindex="-1">
    <div class="surface" @click="onSurfaceClick">
      <video
        ref="video"
        class="video"
        :src="videoUrl(lessonId)"
        preload="metadata"
        playsinline
        @loadedmetadata="onLoadedMetadata"
        @timeupdate="onTimeUpdate"
        @seeking="tracker.stop()"
        @play="playing = true"
        @pause="onPause"
      >
        <track v-if="hasCaptions" kind="subtitles" srclang="zh" label="字幕" :src="captionsUrl(lessonId)" default />
      </video>
    </div>

    <div class="controls">
      <TimeStrip
        class="progress"
        mode="seek"
        :duration-ms="durationMs"
        :segments="segments"
        :position-ms="positionMs"
        @seek="seek($event)"
      />
      <div class="buttons">
        <button type="button" class="icon-btn" :aria-label="playing ? '暂停' : '播放'" @click="toggle">
          <PhPause v-if="playing" :size="22" weight="fill" /><PhPlay v-else :size="22" weight="fill" />
        </button>
        <button type="button" class="icon-btn" aria-label="后退 10 秒" @click="nudge(-STEP_MS)">
          <PhArrowCounterClockwise :size="22" /><span class="ten">10</span>
        </button>
        <button type="button" class="icon-btn" aria-label="前进 10 秒" @click="nudge(STEP_MS)">
          <PhArrowClockwise :size="22" /><span class="ten">10</span>
        </button>
        <span class="time num">{{ clock(positionMs) }} / {{ clock(durationMs) }}</span>
        <span class="grow" />
        <Menu :items="rateItems" label="倍速" @select="rate = Number($event)">
          <button type="button" class="text-btn num" :aria-label="`倍速 ${rateLabel}`">{{ rateLabel }}</button>
        </Menu>
        <button
          v-if="hasCaptions"
          type="button"
          class="icon-btn"
          aria-label="字幕"
          :aria-pressed="captions"
          @click="captions = !captions"
        >
          <PhClosedCaptioning :size="22" :weight="captions ? 'fill' : 'regular'" />
        </button>
        <button
          type="button"
          class="text-btn skip"
          aria-label="跳过闲话"
          :aria-pressed="skipTalk"
          @click="skipTalk = !skipTalk"
        >
          <PhFastForward :size="18" :weight="skipTalk ? 'fill' : 'regular'" /><span class="skip-label">跳过闲话</span>
        </button>
        <!-- 并排时视频已经在屏幕上了，不需要画中画 -->
        <button v-if="canPip && !docked" type="button" class="icon-btn pip" aria-label="画中画" @click="togglePip">
          <PhPictureInPicture :size="22" />
        </button>
        <button type="button" class="icon-btn" :aria-label="fullscreen ? '退出全屏' : '全屏'" @click="toggleFullscreen">
          <PhCornersIn v-if="fullscreen" :size="22" /><PhCornersOut v-else :size="22" />
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.player {
  border-radius: var(--r-card);
  overflow: hidden;
  background: #000;
}
.player:focus-visible {
  outline: none;
}
.surface {
  aspect-ratio: 16 / 9;
  background: #000;
  cursor: pointer;
}
.video {
  width: 100%;
  height: 100%;
  object-fit: contain;
}
.video::cue {
  font-size: 0.9em;
  background: rgba(0, 0, 0, 0.7);
}
.controls {
  padding: 12px 12px 4px;
  background: var(--side);
}
.buttons {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  margin-top: 6px;
}
.icon-btn {
  color: var(--ink);
}
.ten {
  position: absolute;
  font-size: 8px;
  font-weight: 700;
  line-height: 1;
}
.time {
  margin-left: 6px;
  font-size: 13px;
  color: var(--ink2);
}
.grow {
  flex: 1;
}
.text-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-height: 44px;
  padding: 0 10px;
  border-radius: 12px;
  font-size: 14px;
  font-weight: 500;
}
.text-btn[aria-pressed='true'],
.icon-btn[aria-pressed='true'] {
  color: var(--ink);
}
.text-btn[aria-pressed='false'] {
  color: var(--ink2);
}
.skip[aria-pressed='true'] {
  background: var(--fill);
}

/* 全屏：画面占满，控制条浮在底部（半透明磨砂） */
.player.fullscreen {
  display: flex;
  flex-direction: column;
  border-radius: 0;
}
.fullscreen .surface {
  flex: 1;
  min-height: 0;
  aspect-ratio: auto;
}
.fullscreen .controls {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  background: var(--glass);
  -webkit-backdrop-filter: saturate(180%) blur(20px);
  backdrop-filter: saturate(180%) blur(20px);
}
/* 并排时这一栏窄：“跳过闲话”只留图标，控制条排在一行里 */
.docked .skip-label {
  display: none;
}
/* 并排、竖屏：画面不超过屏幕高度的三分之一多一点，两边留黑边，下面的单元还有地方 */
@media (max-width: 1023px) {
  .docked:not(.fullscreen) .surface {
    aspect-ratio: auto;
    height: min(56.25vw, 34dvh);
  }
}
@media (max-width: 599px) {
  .player {
    border-radius: 0;
  }
  .controls {
    padding: 10px 6px 2px;
  }
  .pip,
  .skip span {
    display: none;
  }
  .time {
    font-size: 12px;
  }
}
</style>
