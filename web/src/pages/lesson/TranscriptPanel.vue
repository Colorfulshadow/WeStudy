<script setup lang="ts">
// 字幕列表：按单元分组（单元标题可以点），跟着播放高亮，搜索后逐个跳到命中的句子。
import { PhCaretDown, PhCaretUp, PhMagnifyingGlass } from '@phosphor-icons/vue'
import { useQuery } from '@tanstack/vue-query'
import { computed, nextTick, shallowRef, useTemplateRef, watch } from 'vue'

import { type Sentence, transcriptQuery } from '@/api/queries'
import type { StripSegment } from '@/components/TimeStrip.vue'
import { clock } from '@/lib/time'

const { lessonId, segments, positionMs } = defineProps<{
  lessonId: number
  segments: StripSegment[]
  positionMs: number
}>()

const emit = defineEmits<{ seek: [ms: number] }>()

const transcript = useQuery(() => transcriptQuery(lessonId))
const sentences = computed<Sentence[]>(() => transcript.data.value?.sentences ?? [])

// ---------- 按单元分组；不属于任何单元的片段是闲话 ----------

interface Line {
  index: number
  sentence: Sentence
}
interface Group {
  key: string
  segment: StripSegment | null
  lines: Line[]
}

const groups = computed<Group[]>(() => {
  const result: Group[] = []
  let cursor = 0
  sentences.value.forEach((sentence, index) => {
    while (cursor < segments.length && sentence.s >= segments[cursor]!.endMs) cursor += 1
    const candidate = segments[cursor]
    const segment = candidate && sentence.s >= candidate.startMs ? candidate : null
    const last = result.at(-1)
    if (last && last.segment === segment) last.lines.push({ index, sentence })
    else result.push({ key: `${segment?.idx ?? 'talk'}-${index}`, segment, lines: [{ index, sentence }] })
  })
  return result
})

// ---------- 搜索 ----------

const q = shallowRef('')
const needle = computed(() => q.value.trim().toLowerCase())
const matches = computed(() => {
  if (!needle.value) return []
  const found: number[] = []
  sentences.value.forEach((sentence, index) => {
    if (sentence.t.toLowerCase().includes(needle.value)) found.push(index)
  })
  return found
})
const matchSet = computed(() => new Set(matches.value))
const matchAt = shallowRef(0)
watch(needle, () => (matchAt.value = 0))

/** 把一句话按搜索词切开，命中的部分加底色 */
function parts(text: string): { text: string; hit: boolean }[] {
  const lower = text.toLowerCase()
  const result: { text: string; hit: boolean }[] = []
  let from = 0
  for (;;) {
    const at = lower.indexOf(needle.value, from)
    if (at === -1) break
    if (at > from) result.push({ text: text.slice(from, at), hit: false })
    result.push({ text: text.slice(at, at + needle.value.length), hit: true })
    from = at + needle.value.length
  }
  if (from < text.length) result.push({ text: text.slice(from), hit: false })
  return result
}

function jumpMatch(delta: number) {
  const total = matches.value.length
  if (!total) return
  matchAt.value = (matchAt.value + delta + total) % total
  const index = matches.value[matchAt.value]!
  following.value = false
  scrollToLine(index)
  emit('seek', sentences.value[index]!.s)
}

// ---------- 跟随播放 ----------

const list = useTemplateRef<HTMLElement>('list')
/** 手动滚动后停止跟随，出现「回到当前位置」 */
const following = shallowRef(true)
let programmatic = 0

const activeIndex = computed(() => {
  // 二分找最后一句“开始时间 ≤ 播放位置”的
  const all = sentences.value
  let low = 0
  let high = all.length - 1
  let found = -1
  while (low <= high) {
    const middle = (low + high) >> 1
    if (all[middle]!.s <= positionMs) {
      found = middle
      low = middle + 1
    } else {
      high = middle - 1
    }
  }
  return found
})

function lineElement(index: number): HTMLElement | null {
  return list.value?.querySelector<HTMLElement>(`[data-line="${index}"]`) ?? null
}

/**
 * 把这一句滚到列表中间。列表自己能滚时（电脑上、并排时）只滚列表：scrollIntoView 会连页面一起滚，
 * 并排时右边的单元就被字幕一句一句带着往下走，没讲到就滚到了底。
 * 手机和平板上的视频视图里列表跟着页面滚，那时滚的就是页面。
 */
function scrollToLine(index: number) {
  const element = lineElement(index)
  const box = list.value
  if (!element || !box) return
  programmatic = performance.now()
  if (getComputedStyle(box).overflowY !== 'visible') {
    const offset = element.getBoundingClientRect().top - box.getBoundingClientRect().top
    const top = box.scrollTop + offset - (box.clientHeight - element.offsetHeight) / 2
    box.scrollTo({ top, behavior: 'smooth' })
    return
  }
  element.scrollIntoView({ block: 'center', behavior: 'smooth' })
}

// 几千句字幕：高亮直接改这一句的 class，不让整张列表重新比对
watch(
  [activeIndex, () => sentences.value.length],
  async ([now], [before]) => {
    await nextTick()
    if (before !== undefined) lineElement(before)?.classList.remove('on')
    lineElement(now)?.classList.add('on')
    if (following.value && now >= 0) scrollToLine(now)
  },
  { immediate: true },
)

function onUserScroll() {
  // 我们自己发起的滚动（跟随、跳到命中处）不算手动
  if (performance.now() - programmatic > 700) following.value = false
}

function resumeFollow() {
  following.value = true
  if (activeIndex.value >= 0) scrollToLine(activeIndex.value)
}
</script>

<template>
  <section class="panel" aria-label="字幕">
    <div class="search">
      <label class="search-box">
        <PhMagnifyingGlass :size="16" />
        <input
          v-model="q"
          type="search"
          placeholder="搜索字幕"
          aria-label="搜索字幕"
          @keydown.enter.prevent="jumpMatch($event.shiftKey ? -1 : 1)"
        />
      </label>
      <template v-if="needle">
        <span class="count num" aria-live="polite">{{ matches.length ? `${matchAt + 1}/${matches.length}` : '没有' }}</span>
        <button type="button" class="icon-btn" aria-label="上一处" :disabled="!matches.length" @click="jumpMatch(-1)">
          <PhCaretUp :size="18" />
        </button>
        <button type="button" class="icon-btn" aria-label="下一处" :disabled="!matches.length" @click="jumpMatch(1)">
          <PhCaretDown :size="18" />
        </button>
      </template>
    </div>

    <div ref="list" class="list" @wheel.passive="onUserScroll" @touchmove.passive="onUserScroll">
      <p v-if="transcript.isSuccess.value && !sentences.length" class="none">这节课还没有字幕</p>
      <div v-for="group in groups" :key="group.key" class="group" :class="{ talk: !group.segment }">
        <button v-if="group.segment" type="button" class="group-head" @click="emit('seek', group.segment.startMs)">
          <b class="num">{{ group.segment.idx }}</b>
          <span class="group-title">{{ group.segment.title }}</span>
          <span class="num">{{ clock(group.segment.startMs) }}</span>
        </button>
        <button
          v-for="line in group.lines"
          :key="line.index"
          type="button"
          class="line"
          :data-line="line.index"
          @click="emit('seek', line.sentence.s)"
        >
          <span class="at num">{{ clock(line.sentence.s) }}</span>
          <span v-if="matchSet.has(line.index)" class="text">
            <template v-for="(part, at) in parts(line.sentence.t)" :key="at">
              <mark v-if="part.hit">{{ part.text }}</mark><template v-else>{{ part.text }}</template>
            </template>
          </span>
          <span v-else class="text">{{ line.sentence.t }}</span>
        </button>
      </div>
    </div>

    <button v-if="!following && sentences.length" type="button" class="follow" @click="resumeFollow">回到当前位置</button>
  </section>
</template>

<style scoped>
.panel {
  position: relative;
  display: flex;
  flex-direction: column;
  min-height: 0;
}
.search {
  flex: none;
  display: flex;
  align-items: center;
  gap: 2px;
  padding-bottom: 8px;
}
.search-box {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 40px;
  padding: 0 12px;
  border-radius: var(--r-pill);
  background: var(--fill);
  color: var(--ink3);
}
.search-box:focus-within {
  outline: 2px solid var(--focus);
  outline-offset: 1px;
}
.search-box input {
  flex: 1;
  min-width: 0;
  border: 0;
  background: none;
  font-size: 14px;
  color: var(--ink);
  outline: none;
}
.count {
  padding: 0 6px;
  font-size: 13px;
  color: var(--ink2);
}
.list {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
}
.none {
  padding: 24px 0;
  color: var(--ink2);
}
.group-head {
  position: sticky;
  top: 0;
  z-index: 1;
  display: flex;
  align-items: baseline;
  gap: 10px;
  width: 100%;
  min-height: 44px;
  padding: 10px 8px 6px;
  background: var(--bg);
  font-size: 13px;
  color: var(--ink2);
  text-align: left;
}
.group-head b {
  color: var(--ink);
}
.group-title {
  flex: 1;
  font-size: 15px;
  font-weight: 600;
  color: var(--ink);
}
.line {
  display: flex;
  gap: 12px;
  width: 100%;
  min-height: 44px;
  padding: 8px;
  border-radius: 8px;
  font-size: 15px;
  line-height: 24px;
  color: var(--ink2);
  text-align: left;
}
/* 闲话：颜色更浅 */
.talk .line {
  color: var(--ink3);
}
.line.on {
  background: var(--fill);
  color: var(--ink);
  font-weight: 600;
}
@media (hover: hover) {
  .line:hover:not(.on) {
    background: color-mix(in srgb, var(--fill) 55%, transparent);
  }
}
.at {
  flex: none;
  width: 58px;
  font-size: 13px;
  font-weight: 400;
  color: var(--ink3);
}
.text {
  flex: 1;
  min-width: 0;
}
mark {
  border-radius: 3px;
  background: color-mix(in srgb, var(--amber) 35%, transparent);
  color: inherit;
}
.follow {
  position: absolute;
  left: 50%;
  bottom: 12px;
  transform: translateX(-50%);
  min-height: 36px;
  padding: 0 14px;
  border-radius: var(--r-pill);
  background: var(--ink);
  color: var(--on-solid);
  font-size: 14px;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.2);
}
@media (max-width: 1023px) {
  /* 手机和平板：列表跟着页面滚，“回到当前位置”钉在屏幕底部 */
  .list {
    overflow: visible;
  }
  .group-head {
    position: static;
  }
  .follow {
    position: fixed;
    bottom: calc(16px + var(--bottom));
  }
}
</style>
