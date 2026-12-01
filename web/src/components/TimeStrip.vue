<script setup lang="ts">
// 时间条：把整节课画成一条，每个单元按它在视频里的时长占一段，单元之间的斜纹是闲话。
// 三处用同一个组件：课时页顶部（units）、继续学习卡片（mini）、视频进度条（seek，多一个播放头）。
import { computed, shallowRef, useTemplateRef } from 'vue'

import { clock, spanMinutes, tickLabel, ticks } from '@/lib/time'

import VerdictMark, { type Verdict } from './VerdictMark.vue'

export interface StripSegment {
  idx: number
  title: string
  startMs: number
  endMs: number
  state: 'done' | 'current' | 'todo'
  verdict?: Verdict | null
}

const {
  durationMs,
  segments,
  mode = 'units',
  positionMs = 0,
} = defineProps<{
  durationMs: number
  segments: StripSegment[]
  mode?: 'units' | 'mini' | 'seek'
  /** 播放头的位置（seek 模式） */
  positionMs?: number
}>()

const emit = defineEmits<{
  /** 去学这个单元 */
  select: [idx: number]
  /** 拖到视频的这一刻 */
  seek: [ms: number]
}>()

const total = computed(() => Math.max(1, durationMs))
const percent = (ms: number) => `${(Math.min(Math.max(ms, 0), total.value) / total.value) * 100}%`

const marks = computed(() => ticks(durationMs))

// ---------- units：点一段看详情 ----------

const openIdx = shallowRef<number | null>(null)
const open = computed(() => segments.find((segment) => segment.idx === openIdx.value) ?? null)
const popStyle = computed(() => {
  const segment = open.value
  if (!segment) return undefined
  const center = ((segment.startMs + segment.endMs) / 2 / total.value) * 100
  // 气泡以这一段的中点为中心，但不超出时间条两端
  return { left: `clamp(0px, calc(${center}% - 120px), calc(100% - 240px))` }
})

function stateLabel(segment: StripSegment): string {
  if (segment.state === 'current') return '正在学'
  return segment.state === 'done' ? '已学' : '未学'
}

function onSegmentClick(event: MouseEvent, segment: StripSegment) {
  // 鼠标：悬停已经看到详情，点一下直接去学。手指：第一下看详情，气泡里再点“学这个单元”。
  const touch = (event as PointerEvent).pointerType && (event as PointerEvent).pointerType !== 'mouse'
  if (touch) {
    openIdx.value = openIdx.value === segment.idx ? null : segment.idx
    return
  }
  openIdx.value = null
  if (segment.state !== 'current') emit('select', segment.idx)
}

function onSegmentHover(event: PointerEvent, segment: StripSegment | null) {
  if (event.pointerType === 'mouse') openIdx.value = segment?.idx ?? null
}

function choose(segment: StripSegment) {
  openIdx.value = null
  emit('select', segment.idx)
}

// ---------- seek：视频进度条 ----------

const track = useTemplateRef<HTMLElement>('track')
const hoverMs = shallowRef<number | null>(null)
let dragging = false

function msAt(event: PointerEvent): number {
  const rect = track.value!.getBoundingClientRect()
  const ratio = Math.min(1, Math.max(0, (event.clientX - rect.left) / rect.width))
  return Math.round(ratio * durationMs)
}

function onSeekDown(event: PointerEvent) {
  if (event.pointerType === 'mouse' && event.button !== 0) return
  dragging = true
  track.value!.setPointerCapture(event.pointerId)
  emit('seek', msAt(event))
}
function onSeekMove(event: PointerEvent) {
  hoverMs.value = msAt(event)
  if (dragging) emit('seek', hoverMs.value)
}
function onSeekUp() {
  dragging = false
}
function onSeekKey(event: KeyboardEvent) {
  const step = event.shiftKey ? 60_000 : 10_000
  if (event.key === 'ArrowRight') emit('seek', Math.min(durationMs, positionMs + step))
  else if (event.key === 'ArrowLeft') emit('seek', Math.max(0, positionMs - step))
  else return
  event.preventDefault()
  event.stopPropagation()
}

const hoverSegment = computed(() => {
  const at = hoverMs.value
  if (at === null) return null
  return segments.find((segment) => at >= segment.startMs && at < segment.endMs) ?? null
})
</script>

<template>
  <!-- 继续学习卡片上的缩小版：只有色块 -->
  <div v-if="mode === 'mini'" class="mini" aria-hidden="true">
    <i
      v-for="segment in segments"
      :key="segment.idx"
      :class="segment.state"
      :style="{ left: percent(segment.startMs), width: percent(segment.endMs - segment.startMs) }"
    />
  </div>

  <!-- 视频进度条 -->
  <div
    v-else-if="mode === 'seek'"
    ref="track"
    class="strip strip-seek"
    role="slider"
    tabindex="0"
    aria-label="播放进度"
    :aria-valuemin="0"
    :aria-valuemax="Math.round(durationMs / 1000)"
    :aria-valuenow="Math.round(positionMs / 1000)"
    :aria-valuetext="clock(positionMs)"
    @pointerdown="onSeekDown"
    @pointermove="onSeekMove"
    @pointerup="onSeekUp"
    @pointercancel="onSeekUp"
    @pointerleave="hoverMs = null"
    @keydown="onSeekKey"
  >
    <span
      v-for="segment in segments"
      :key="segment.idx"
      class="s"
      :class="segment.state"
      :style="{ left: percent(segment.startMs), width: percent(segment.endMs - segment.startMs) }"
    />
    <span class="head" :style="{ left: percent(positionMs) }" />
    <span v-if="hoverMs !== null" class="seek-tip num" :style="{ left: percent(hoverMs) }">
      {{ clock(hoverMs) }}<template v-if="hoverSegment"> · {{ hoverSegment.title }}</template>
    </span>
  </div>

  <!-- 课时页顶部 -->
  <div v-else class="strip-wrap" @pointerleave="onSegmentHover($event, null)">
    <div class="strip" :aria-label="`${segments.length} 个单元在视频中的位置`">
      <button
        v-for="segment in segments"
        :key="segment.idx"
        type="button"
        class="s num"
        :class="segment.state"
        :style="{ left: percent(segment.startMs), width: percent(segment.endMs - segment.startMs) }"
        :aria-label="`第 ${segment.idx} 单元 ${segment.title}，${stateLabel(segment)}`"
        :aria-current="segment.state === 'current' ? 'true' : undefined"
        @click="onSegmentClick($event, segment)"
        @pointerenter="onSegmentHover($event, segment)"
        @focus="openIdx = segment.idx"
        @blur="openIdx = null"
      >
        {{ segment.idx }}
        <VerdictMark v-if="segment.verdict" class="mk" :verdict="segment.verdict" :size="15" />
      </button>
      <div v-if="open" class="pop" role="status" :style="popStyle">
        <b>第 {{ open.idx }} 单元　{{ open.title }}</b>
        <span class="num">视频 {{ clock(open.startMs) }}–{{ clock(open.endMs) }} · {{ spanMinutes(open.startMs, open.endMs) }}</span>
        <button v-if="open.state !== 'current'" type="button" class="pop-go" @click="choose(open)">学这个单元 ›</button>
      </div>
    </div>
    <div class="ticks num" aria-hidden="true">
      <span v-for="at in marks" :key="at" :style="{ left: percent(at) }">{{ tickLabel(at) }}</span>
    </div>
  </div>
</template>

<style scoped>
.strip {
  position: relative;
  height: 26px;
  border-radius: 7px;
  background: repeating-linear-gradient(135deg, var(--hatch1) 0 3px, var(--hatch2) 3px 6px);
}
.s {
  position: absolute;
  top: 0;
  bottom: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 5px;
  font-size: 12px;
  font-weight: 600;
  color: var(--ink2);
  background: var(--todo);
  transition: transform var(--t-fast);
}
@media (hover: hover) {
  button.s:hover {
    transform: translateY(-1px);
  }
}
.s.done {
  background: var(--ink);
  color: var(--bg);
}
.s.current {
  background: var(--bg);
  color: var(--ink);
  box-shadow: inset 0 0 0 2px var(--ink);
}
.mk {
  position: absolute;
  top: -17px;
  left: 50%;
  transform: translateX(-50%);
  stroke-width: 2.6;
}
.ticks {
  position: relative;
  height: 18px;
  margin-top: 4px;
  font-size: 11px;
  color: var(--ink3);
}
.ticks span {
  position: absolute;
  top: 0;
  transform: translateX(-50%);
}
.ticks span:first-child {
  transform: none;
}
.ticks span:last-child {
  transform: translateX(-100%);
}
.pop {
  position: absolute;
  z-index: 15;
  top: 34px;
  width: 240px;
  padding: 10px 12px;
  border-radius: var(--r-card);
  background: var(--bg);
  box-shadow: var(--shadow-pop);
  font-size: 13px;
  color: var(--ink2);
  display: grid;
  gap: 2px;
}
.pop b {
  font-size: 15px;
  color: var(--ink);
}
.pop-go {
  justify-self: start;
  min-height: 36px;
  margin-top: 4px;
  padding: 0 12px;
  border-radius: var(--r-pill);
  background: var(--fill);
  color: var(--ink);
  font-size: 14px;
  font-weight: 500;
}

/* 缩小版 */
.mini {
  position: relative;
  height: 6px;
  border-radius: 3px;
  background: repeating-linear-gradient(135deg, var(--hatch1) 0 2px, var(--hatch2) 2px 4px);
}
.mini i {
  position: absolute;
  top: 0;
  bottom: 0;
  border-radius: 2px;
  background: var(--todo);
}
.mini i.done {
  background: var(--ink);
}
.mini i.current {
  background: var(--ink2);
}

/* 视频进度条：比课时页顶部的细，点和拖都能跳 */
.strip-seek {
  height: 14px;
  border-radius: 5px;
  cursor: pointer;
  touch-action: none;
}
.strip-seek .s {
  border-radius: 3px;
  pointer-events: none;
}
.head {
  position: absolute;
  top: -4px;
  bottom: -4px;
  width: 4px;
  margin-left: -2px;
  border-radius: 2px;
  background: var(--red);
  pointer-events: none;
}
.seek-tip {
  position: absolute;
  bottom: 22px;
  transform: translateX(-50%);
  padding: 4px 8px;
  border-radius: 8px;
  background: var(--ink);
  color: var(--on-solid);
  font-size: 12px;
  white-space: nowrap;
  pointer-events: none;
}

@media (max-width: 599px) {
  .strip:not(.strip-seek) {
    height: 18px;
    border-radius: 5px;
  }
  .strip:not(.strip-seek) .s {
    font-size: 0;
    border-radius: 4px;
  }
  .mk,
  .ticks {
    display: none;
  }
}
</style>
