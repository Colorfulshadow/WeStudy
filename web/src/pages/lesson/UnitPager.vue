<script setup lang="ts">
// 单元的四页：讲解 / 老师的重点 / 例题 / 做一题。先把知识点从头讲清楚，再看老师强调什么、怎么做题。
// 点标签、左右滑、键盘（← → 或 1–4）都能切。
// 左右滑用浏览器原生的横向滚动 + scroll-snap（DESIGN.md D15）。
import {
  computed,
  nextTick,
  onBeforeUnmount,
  onMounted,
  shallowRef,
  useTemplateRef,
  watch,
} from 'vue'

import type { PageRef, UnitDetail } from '@/api/queries'
import PracticeCard from '@/components/PracticeCard.vue'
import RichText from '@/components/RichText.vue'
import type { Verdict } from '@/components/VerdictMark.vue'
import { useMediaQuery } from '@/lib/mediaQuery'
import { useSessionStore } from '@/stores/session'
import Button from '@/ui/Button.vue'
import ProgressRing from '@/ui/ProgressRing.vue'
import Segmented from '@/ui/Segmented.vue'

import ReferencePanel from './ReferencePanel.vue'
import SourceNote from './SourceNote.vue'
import { useUnitPractice } from './unitPractice'

const {
  unit,
  hasPrev,
  nextTitle,
  intro,
  dockPx = 0,
  videoMs = null,
} = defineProps<{
  unit: UnitDetail
  hasPrev: boolean
  /** 下一个单元的标题；最后一个单元时不给 */
  nextTitle?: string
  /** 第一次打开课时页：标题先出现，讲解依次跟上 */
  intro?: boolean
  /** 顶栏下面还钉着的东西有多高（竖屏并排时的视频）：标签栏吸在它下面 */
  dockPx?: number
  /** 并排时视频播到哪（毫秒）：讲解、老师的重点和例题跟着它走；不并排时不给 */
  videoMs?: number | null
}>()

const emit = defineEmits<{
  /** 看老师原话：从这一刻开始播放 */
  source: [ms: number, origin: HTMLElement]
  openPage: [page: PageRef]
  nextUnit: []
  prevUnit: []
  graded: [verdict: Verdict]
  /** 做题时题目和纸正好放满一屏（外面就不用再在页面底部留空了） */
  fitting: [on: boolean]
}>()

/** 0 讲解 1 老师的重点 2 例题 3 做一题 */
const tab = defineModel<number>('tab', { required: true })

const PRACTICE = 3
const TAB_KEYS = ['explain', 'points', 'examples', 'practice'] as const
const TAG_LABELS: Record<string, string> = { ai: 'AI 补充', standard: '标准知识', outline: '仅讲框架' }

const root = useTemplateRef<HTMLElement>('root')
const pager = useTemplateRef<HTMLElement>('pager')
const tabsWrap = useTemplateRef<HTMLElement>('tabsWrap')
const bottombar = useTemplateRef<HTMLElement>('bottombar')
const card = useTemplateRef('card')

/** ≥ 1024px：页内自带“下一步”按钮；更窄时用底部固定栏 */
const wide = useMediaQuery('(min-width: 1024px)')
/** 这一栏有多宽（并排时比屏幕窄得多）：够宽时做题左右分栏，参考在左边 */
const width = shallowRef(0)
const besideRef = computed(() => wide.value && width.value >= 760)
const reducedMotion = useMediaQuery('(prefers-reduced-motion: reduce)')

const tabOptions = computed(() => [
  { value: TAB_KEYS[0], label: '讲解' },
  { value: TAB_KEYS[1], label: '老师的重点' },
  { value: TAB_KEYS[2], label: '例题', count: unit.body.examples.length },
  { value: TAB_KEYS[3], label: '做一题' },
])
const tabKey = computed({
  get: () => TAB_KEYS[tab.value]!,
  set: (key) => go(TAB_KEYS.indexOf(key)),
})

// ---------- 切页 ----------

const height = shallowRef<string | undefined>()
function pages(): HTMLElement[] {
  return pager.value ? ([...pager.value.children] as HTMLElement[]) : []
}
/** 四页高度不同：容器跟着当前页的高度走 */
function fitHeight() {
  const page = pages()[tab.value]
  if (page) height.value = `${page.offsetHeight}px`
}

/**
 * “做一题”这一页滚到位以后才锁住左右滑：Safari 里滚动途中把容器锁住，会打断滚动、弹回原来那页，
 * 停下来时又按停的位置把标签切回去，结果怎么点都到不了“做一题”。
 */
const arrived = shallowRef(true)
/** 程序正在滚向的那一页；用户自己滑动时是 null */
let target: number | null = null

function arrive() {
  target = null
  arrived.value = true
}

function scrollToTab(instant: boolean) {
  const element = pager.value
  if (!element) return
  const left = tab.value * element.clientWidth
  fitHeight()
  if (instant || reducedMotion.value || Math.abs(element.scrollLeft - left) < 1) {
    element.scrollTo({ left, behavior: 'auto' })
    arrive()
    return
  }
  target = tab.value
  element.scrollTo({ left, behavior: 'smooth' })
}

/**
 * 页面滚到哪里时标签栏正好吸在顶上。标签栏吸住以后它自己的位置就不准了，
 * 用它下面的 pager 原本在哪来算（标签栏紧贴在 pager 上面）。
 */
function stuckScrollY(): number | null {
  const wrap = tabsWrap.value
  const element = pager.value
  if (!wrap || !element) return null
  const stickyTop = Number.parseFloat(getComputedStyle(wrap).top) || 0
  return element.getBoundingClientRect().top + window.scrollY - wrap.offsetHeight - stickyTop
}

/** 切页后回到这一页的开头：如果已经滚过了标签栏，就滚回标签栏吸顶的位置 */
function backToTop(instant: boolean) {
  const y = stuckScrollY()
  if (y !== null && window.scrollY > y + 1) {
    window.scrollTo({ top: y, behavior: instant || reducedMotion.value ? 'auto' : 'smooth' })
  }
}

/** 做题时（撑满一屏）：标签栏吸到顶上，题目和整张纸都在屏幕里；往上、往下都滚过去 */
function stickTabs() {
  const y = stuckScrollY()
  if (y !== null && Math.abs(window.scrollY - y) > 1) {
    window.scrollTo({ top: y, behavior: reducedMotion.value ? 'auto' : 'smooth' })
  }
}

function go(index: number) {
  if (index < 0 || index > PRACTICE || index === tab.value) return
  tab.value = index
}

/** 切到“做一题”后等 pager 的高度动画走完再吸一次：从矮的那页切过来时，动画中途页面还不够长，滚不到位 */
let stickAfterResize = false

watch(tab, async (value) => {
  arrived.value = false
  await nextTick()
  scrollToTab(false)
  if (value === PRACTICE && fitting.value) {
    stickAfterResize = true
    stickTabs()
  } else {
    stickAfterResize = false
    backToTop(false)
  }
})

function onPagerTransitionEnd(event: TransitionEvent) {
  if (event.target !== pager.value || event.propertyName !== 'height' || !stickAfterResize) return
  stickAfterResize = false
  if (tab.value === PRACTICE && fitting.value) stickTabs()
}

// 换了单元：回到页面顶部，标签滑块和页面直接到位
watch(
  () => unit.id,
  async () => {
    await nextTick()
    scrollToTab(true)
  },
)

/** 滚动停下：用户滑的，看停在哪一页；程序滚的，没到位（被打断了）就直接放到位，不改标签 */
let settleTimer = 0
function settle() {
  const element = pager.value
  if (!element || !element.clientWidth) return
  if (target !== null) {
    const left = target * element.clientWidth
    if (Math.abs(element.scrollLeft - left) >= 1) element.scrollTo({ left, behavior: 'auto' })
    arrive()
    return
  }
  const index = Math.min(PRACTICE, Math.max(0, Math.round(element.scrollLeft / element.clientWidth)))
  if (index !== tab.value) tab.value = index
}
/** 程序滚动途中用户上手了：交给用户 */
function takeOver() {
  target = null
}
const HAS_SCROLLEND = 'onscrollend' in (window as object)
function onScroll() {
  // 不支持 scrollend 的浏览器：滚动停了 120ms 就算停下
  if (HAS_SCROLLEND) return
  window.clearTimeout(settleTimer)
  settleTimer = window.setTimeout(settle, 120)
}

function onKeydown(event: KeyboardEvent) {
  if (event.altKey || event.ctrlKey || event.metaKey || event.defaultPrevented) return
  const target = event.target as HTMLElement
  // 在打字、在手写纸上、焦点在并排的视频那一栏里、有面板开着、或者学习视图没显示时，不抢键盘
  if (target.closest('input, textarea, select, [contenteditable], canvas, [role="dialog"], [role="menu"], [role="slider"], [data-keys="video"]')) return
  if (document.querySelector('[role="dialog"]') || !root.value?.offsetParent) return
  if (card.value?.focused) return // 手写铺满着：翻页的键不管用，先收起
  if (event.key === 'ArrowRight') go(tab.value + 1)
  else if (event.key === 'ArrowLeft') go(tab.value - 1)
  else if (event.key >= '1' && event.key <= '4') go(Number(event.key) - 1)
  else return
  event.preventDefault()
}

let observer: ResizeObserver | undefined
let chrome: ResizeObserver | undefined
function onResize() {
  measureFit()
  scrollToTab(true)
}
onMounted(() => {
  // 页面内容变高变矮（展开参考、出现提示、出现评价）时，容器高度跟着变
  observer = new ResizeObserver(fitHeight)
  pages().forEach((page) => observer!.observe(page))
  // 标签栏、底部固定栏的高度变了（换行、横竖屏）、这一栏宽度变了（切到并排）：重新量
  chrome = new ResizeObserver(() => {
    width.value = root.value?.clientWidth ?? 0
    measureFit()
  })
  if (root.value) chrome.observe(root.value)
  if (tabsWrap.value) chrome.observe(tabsWrap.value)
  if (bottombar.value) chrome.observe(bottombar.value)
  window.addEventListener('resize', onResize)
  document.addEventListener('keydown', onKeydown)
  window.addEventListener('wheel', onUserScroll, { passive: true })
  window.addEventListener('touchmove', onUserScroll, { passive: true })
  document.addEventListener('keydown', onScrollKey)
  measureFit()
  scrollToTab(true)
})
onBeforeUnmount(() => {
  observer?.disconnect()
  chrome?.disconnect()
  window.removeEventListener('resize', onResize)
  document.removeEventListener('keydown', onKeydown)
  window.removeEventListener('wheel', onUserScroll)
  window.removeEventListener('touchmove', onUserScroll)
  document.removeEventListener('keydown', onScrollKey)
  window.clearTimeout(settleTimer)
})

// ---------- 并排：讲解、老师的重点和例题跟着视频走 ----------
// 每块讲解、每条重点、每道例题大多记着老师讲它的时刻（页边的「▶ 1:12:04」）。视频播到哪一条，那一条就标“正在讲”，
// 不在屏幕上面那一截时滚过去。刚自己滚过页面（8 秒内）、正在选字提问、开着面板时不滚，免得抢页面。

const LEAVE_ALONE_MS = 8000
let touchedAt = Number.NEGATIVE_INFINITY

/** 页边时间不晚于视频位置的那些里，最晚的一条；视频不在这个单元里就没有 */
function speaking(items: { source_ms?: number | null }[]): number | null {
  if (videoMs === null || videoMs < unit.start_ms || videoMs >= unit.end_ms) return null
  let found: number | null = null
  let foundMs = -1
  items.forEach((item, index) => {
    const ms = item.source_ms
    if (ms !== null && ms !== undefined && ms <= videoMs && ms >= foundMs) {
      found = index
      foundMs = ms
    }
  })
  return found
}
const speakingExplain = computed(() => speaking(unit.body.explain))
const speakingPoint = computed(() => speaking(unit.body.points))
const speakingExample = computed(() => speaking(unit.body.examples))

function followSpeaker(page: number, index: number) {
  if (performance.now() - touchedAt < LEAVE_ALONE_MS) return
  if (document.querySelector('[role="dialog"]') || !root.value?.offsetParent) return
  const selection = document.getSelection()
  if (selection && !selection.isCollapsed) return
  const block = pages()[page]?.querySelectorAll<HTMLElement>('.block')[index]
  const wrap = tabsWrap.value
  if (!block || !wrap) return
  // 内容能看到的那一截：吸顶的标签栏下面到底部固定栏上面；这一条已经在上面四成里就不动
  const top = (Number.parseFloat(getComputedStyle(wrap).top) || 0) + wrap.offsetHeight
  const bottom = window.innerHeight - barPx.value
  const y = block.getBoundingClientRect().top
  if (y >= top && y <= top + (bottom - top) * 0.4) return
  window.scrollTo({ top: window.scrollY + y - top - 12, behavior: reducedMotion.value ? 'auto' : 'smooth' })
}

watch([speakingExplain, speakingPoint, speakingExample], (now, before) => {
  const index = now[tab.value]
  if (tab.value < PRACTICE && index !== null && index !== undefined && index !== before[tab.value]) {
    followSpeaker(tab.value, index)
  }
})

/** 自己滚页面（在视频那一栏里滚字幕不算） */
function onUserScroll(event: Event) {
  if ((event.target as Element | null)?.closest?.('[data-keys="video"]')) return
  touchedAt = performance.now()
}
const SCROLL_KEYS = new Set(['ArrowUp', 'ArrowDown', 'PageUp', 'PageDown', 'Home', 'End', ' '])
function onScrollKey(event: KeyboardEvent) {
  if (SCROLL_KEYS.has(event.key)) onUserScroll(event)
}

// ---------- 还没有练习题的单元：翻到“做一题”时出一道 ----------

const session = useSessionStore()
const missing = useUnitPractice(
  () => unit,
  () => tab.value === PRACTICE,
)

// ---------- 底部固定栏（手机和平板）和页内的“下一步” ----------

const PREV_LABELS = ['‹ 上一单元', '‹ 讲解', '‹ 重点', '‹ 例题']
const NEXT_LABELS = ['老师的重点 ›', '例题 ›', '做一题 ›']

// 写明返回类型：fitting 传给题卡，题卡的类型要从模板里推出来，不写明 TS 会绕成一个圈推断不出来
const phase = computed((): string => card.value?.phase ?? 'answering')
const nextUnitLabel = computed(() => (nextTitle ? `下一单元：${nextTitle} ›` : '学完这节课 ›'))

// ---------- 做题时题目一直看得到：题目和纸正好放满标签栏下面的一屏 ----------
// 平板和电脑上作答时，“做一题”这一页的高度 = 屏幕高度 − 顶栏和标签栏 − 底部固定栏，
// 题目在上面（长了在自己的框里滚），纸占剩下的；标签栏吸顶时两块都在屏幕里，谁也不挡谁。
// 手机上地方太小，照常往下排。

/** 撑满时这一页里能放题目和作答区的高度（px） */
const fitPx = shallowRef(0)
/** 底部固定栏的高度：撑满时这一页的底部留出这么多，最后一行不被它挡住 */
const barPx = shallowRef(0)
const FIT_MIN = 460
const PAGE_TOP = 16 // .page 的上内边距
const FIT_GAP = 8
const roomyWidth = useMediaQuery('(min-width: 600px)')

function measureFit() {
  const wrap = tabsWrap.value
  if (!wrap) return
  const stickyTop = Number.parseFloat(getComputedStyle(wrap).top) || 0
  const bar = bottombar.value
  barPx.value = bar && getComputedStyle(bar).display !== 'none' ? bar.offsetHeight : 0
  fitPx.value = Math.floor(window.innerHeight - stickyTop - wrap.offsetHeight - PAGE_TOP - barPx.value - FIT_GAP)
}

const fitting = computed(
  (): boolean =>
    roomyWidth.value &&
    fitPx.value >= FIT_MIN &&
    tab.value === PRACTICE &&
    !!unit.practice_id &&
    phase.value === 'answering',
)
watch(fitting, (value) => emit('fitting', value), { immediate: true })
// 交过以后点「再做一次」「接着改」，又开始作答：和切到这一页时一样，把题目和纸放满一屏
watch(phase, async (value, before) => {
  if (value !== 'answering' || (before !== 'graded' && before !== 'failed') || tab.value !== PRACTICE) return
  await nextTick()
  if (!fitting.value) return
  stickAfterResize = true
  stickTabs()
})
// 竖屏并排时视频那一块变高变矮：标签栏吸的位置跟着变，能用的高度重新算
watch(
  () => dockPx,
  async () => {
    await nextTick()
    measureFit()
  },
)

const barNext = computed(() => {
  if (tab.value < PRACTICE) return { label: NEXT_LABELS[tab.value]!, solid: tab.value === 2 }
  if (unit.practice_id && phase.value === 'answering') return { label: '提交', solid: true }
  return { label: nextTitle ? '下一单元 ›' : '学完这节课 ›', solid: true }
})

function onBarPrev() {
  if (tab.value === 0) emit('prevUnit')
  else go(tab.value - 1)
}
function onBarNext() {
  if (tab.value < PRACTICE) go(tab.value + 1)
  else if (unit.practice_id && phase.value === 'answering') void card.value?.submit()
  else emit('nextUnit')
}
</script>

<template>
  <div ref="root" class="unit-pager" :class="{ intro }">
    <div ref="tabsWrap" class="tabs-wrap" :style="dockPx ? { top: `calc(var(--top) + var(--topbar-h) + ${dockPx}px)` } : undefined">
      <Segmented v-model="tabKey" class="tabs" label="单元内容" :options="tabOptions" />
    </div>

    <div
      ref="pager"
      class="pager"
      :class="{ locked: tab === PRACTICE && arrived }"
      :style="{ height }"
      @scrollend="settle"
      @scroll.passive="onScroll"
      @touchstart.passive="takeOver"
      @wheel.passive="takeOver"
      @transitionend="onPagerTransitionEnd"
    >
      <!-- 讲解：先弄清楚的词、一块一块讲清楚、要记住的 -->
      <section class="page" aria-label="讲解" :inert="tab !== 0">
        <dl v-if="unit.body.terms.length" class="terms">
          <p class="terms-h">先弄清楚几个词</p>
          <div v-for="(term, index) in unit.body.terms" :key="index">
            <dt>{{ term.term }}</dt>
            <dd><RichText :source="term.body" /></dd>
          </div>
        </dl>
        <div
          v-for="(block, index) in unit.body.explain"
          :key="index"
          class="block"
          :class="{ now: index === speakingExplain }"
        >
          <div>
            <h3>
              <span class="n num">{{ index + 1 }}</span><RichText :source="block.title" inline />
              <span v-if="block.tag" class="tag">{{ TAG_LABELS[block.tag] }}</span>
              <span v-if="index === speakingExplain" class="tag speaking">正在讲</span>
            </h3>
            <RichText class="body" :source="block.body" />
            <details v-if="block.detail" class="detail">
              <summary>讲细一点</summary>
              <RichText class="body" :source="block.detail" />
            </details>
          </div>
          <SourceNote
            :source-ms="block.source_ms"
            :pages="index === 0 ? unit.pages : []"
            @play="(ms, origin) => emit('source', ms, origin)"
            @open-page="emit('openPage', $event)"
          />
        </div>
        <section v-if="unit.body.remember.length" class="remember" aria-label="记住">
          <p class="remember-h">记住</p>
          <ul>
            <li v-for="(line, index) in unit.body.remember" :key="index"><RichText :source="line" inline /></li>
          </ul>
        </section>
        <div class="next-row"><Button variant="soft" @click="go(1)">老师的重点 ›</Button></div>
      </section>

      <!-- 老师的重点：考点、强调、口诀、思路（以前的讲义是方法的三条），可以略过的 -->
      <section class="page" aria-label="老师的重点" :inert="tab !== 1">
        <div
          v-for="(point, index) in unit.body.points"
          :key="index"
          class="block"
          :class="{ now: index === speakingPoint }"
        >
          <div class="point-row">
            <b>{{ point.label }}</b>
            <div>
              <RichText class="body" :source="point.body" />
              <span v-if="index === speakingPoint" class="tag speaking">正在讲</span>
            </div>
          </div>
          <SourceNote :source-ms="point.source_ms" @play="(ms, origin) => emit('source', ms, origin)" />
        </div>
        <p v-if="!unit.body.points.length" class="none">这个单元没有单独列出老师的重点</p>
        <p v-if="unit.body.skip" class="skip"><b>可以略过</b><RichText :source="unit.body.skip" inline /></p>
        <div class="next-row"><Button variant="soft" @click="go(2)">例题 ›</Button></div>
      </section>

      <!-- 例题 -->
      <section class="page" aria-label="例题" :inert="tab !== 2">
        <div
          v-for="(example, index) in unit.body.examples"
          :key="index"
          class="block"
          :class="{ now: index === speakingExample }"
        >
          <div>
            <h3>
              <span class="n num">例 {{ index + 1 }}</span><RichText :source="example.title" inline />
              <span v-if="example.tag" class="tag">{{ TAG_LABELS[example.tag] }}</span>
              <span v-if="index === speakingExample" class="tag speaking">正在讲</span>
            </h3>
            <RichText v-if="example.body" class="body" :source="example.body" />
            <ol v-if="example.steps?.length" class="steps">
              <li v-for="(step, at) in example.steps" :key="at"><b>{{ step.label }}</b><RichText class="body" :source="step.body" /></li>
            </ol>
          </div>
          <SourceNote :source-ms="example.source_ms" @play="(ms, origin) => emit('source', ms, origin)" />
        </div>
        <p v-if="!unit.body.examples.length" class="none">这个单元没有例题</p>
        <div class="next-row"><Button variant="solid" @click="go(3)">做一题 ›</Button></div>
      </section>

      <!-- 做一题 -->
      <section
        class="page"
        aria-label="做一题"
        :inert="tab !== PRACTICE"
        :style="fitting ? { paddingBottom: `${barPx + FIT_GAP}px` } : undefined"
      >
        <div
          v-if="unit.practice_id"
          class="practice"
          :class="{ split: besideRef, fit: fitting }"
          :style="fitting ? { height: `${fitPx}px` } : undefined"
        >
          <ReferencePanel v-if="besideRef" class="side-ref" :body="unit.body" />
          <PracticeCard
            ref="card"
            :item-id="unit.practice_id"
            :next-label="nextUnitLabel"
            :external-actions="!wide"
            :fit="fitting"
            @next="emit('nextUnit')"
            @graded="emit('graded', $event)"
          >
            <template v-if="!besideRef" #reference><ReferencePanel :body="unit.body" inline /></template>
            <template #drawer><ReferencePanel :body="unit.body" /></template>
            <template #failed-actions><Button variant="soft" @click="missing.request()">再出一次</Button></template>
          </PracticeCard>
        </div>
        <template v-else>
          <div v-if="missing.failure.value" class="none" role="alert">
            <p>{{ missing.failure.value.message }}</p>
            <RouterLink v-if="missing.failure.value.code === 'no_model' && session.isAdmin" class="link" to="/settings/model">
              去设置
            </RouterLink>
            <Button v-else-if="missing.failure.value.code !== 'no_model'" variant="soft" @click="missing.request()">
              再试一次
            </Button>
          </div>
          <p v-else class="none waiting" role="status"><ProgressRing :size="16" />正在给这个单元出题</p>
          <div class="next-row"><Button variant="solid" @click="emit('nextUnit')">{{ nextUnitLabel }}</Button></div>
        </template>
      </section>
    </div>

    <!-- 手写铺满时被盖住了：提交用铺满那一层自己的 -->
    <div ref="bottombar" class="bottombar" :inert="!!card?.focused">
      <Button variant="text" size="lg" :disabled="tab === 0 && !hasPrev" @click="onBarPrev">{{ PREV_LABELS[tab] }}</Button>
      <Button :variant="barNext.solid ? 'solid' : 'soft'" size="lg" :busy="card?.busy" @click="onBarNext">
        {{ barNext.label }}
      </Button>
    </div>
  </div>
</template>

<style scoped>
/* 标签栏滚动时吸在顶栏下面，随时一点就到 */
.tabs-wrap {
  position: sticky;
  top: calc(var(--top) + var(--topbar-h));
  z-index: 10;
  margin-top: 18px;
  padding: 10px 0;
  background: var(--bg);
}
.tabs {
  max-width: 480px;
}
.pager {
  /* 正文按这一栏的宽度排（并排时这一栏比屏幕窄）：来源放页边还是段落末尾，见下面的 @container */
  container: unit / inline-size;
  display: flex;
  align-items: flex-start;
  overflow-x: auto;
  overflow-y: hidden;
  scroll-snap-type: x mandatory;
  scrollbar-width: none;
  overscroll-behavior-x: contain;
  transition: height 0.25s ease;
}
.pager::-webkit-scrollbar {
  display: none;
}
/* “做一题”这一页不能左右滑，防止写字时手掌把页面滑走 */
.pager.locked {
  overflow-x: hidden;
}
.page {
  flex: 0 0 100%;
  min-width: 0;
  padding: 16px 2px 8px;
  scroll-snap-align: start;
  scroll-snap-stop: always;
}
/* 正文一栏 + 页边一栏（来源） */
.block {
  display: grid;
  grid-template-columns: minmax(0, 680px) 150px;
  column-gap: 36px;
  margin-bottom: 22px;
}
.block h3 {
  margin-bottom: 4px;
  font-size: 17px;
  line-height: 28px;
  font-weight: 600;
}
.n {
  display: inline-block;
  min-width: 26px;
  margin-right: 6px;
  color: var(--ink3);
  font-weight: 500;
}
/* 并排时老师正在讲的这一条 */
.now .n {
  color: var(--ink);
}
.tag.speaking {
  background: var(--ink);
  color: var(--on-solid);
}
.body {
  font-size: 17px;
  line-height: 30px;
}
.steps li,
.point-row {
  display: flex;
  gap: 12px;
}
.steps b,
.point-row b {
  flex: none;
  font-size: 15px;
  line-height: 30px;
  font-weight: 600;
  color: var(--ink2);
}
.steps b {
  width: 44px;
}
.point-row b {
  width: 88px;
}
.point-row > div {
  min-width: 0;
}
/* 先弄清楚几个词：讲解前面一小块，词在左、解释在右 */
.terms {
  max-width: 680px;
  margin: 0 0 22px;
  padding: 12px 16px;
  border-radius: var(--r-card);
  background: var(--side);
  font-size: 16px;
  line-height: 28px;
}
.terms-h,
.remember-h {
  margin-bottom: 4px;
  font-size: 13px;
  font-weight: 600;
  letter-spacing: 0.04em;
  color: var(--ink2);
}
.terms > div {
  display: flex;
  gap: 12px;
}
.terms dt {
  flex: none;
  min-width: 4em;
  font-weight: 600;
}
.terms dd {
  min-width: 0;
}
/* 讲细一点：推导和细节，默认收起 */
.detail {
  margin-top: 8px;
  border-left: 2px solid var(--line);
  padding-left: 14px;
}
.detail > summary {
  min-height: 44px;
  display: flex;
  align-items: center;
  cursor: pointer;
  font-size: 15px;
  font-weight: 500;
  color: var(--ink2);
  list-style: none;
}
.detail > summary::-webkit-details-marker {
  display: none;
}
/* 收起时箭头朝右，展开后朝下 */
.detail > summary::after {
  content: '';
  width: 7px;
  height: 7px;
  margin-left: 8px;
  border-right: 1.5px solid currentColor;
  border-bottom: 1.5px solid currentColor;
  transform: rotate(-45deg);
  transition: transform 0.2s;
}
.detail[open] > summary::after {
  transform: rotate(45deg) translate(-2px, -2px);
}
.detail > summary:focus-visible {
  outline: 2px solid var(--focus);
  outline-offset: 2px;
}
.remember {
  max-width: 680px;
  margin: 4px 0 22px;
  padding: 12px 16px;
  border: 1px solid var(--ink);
  border-radius: var(--r-card);
}
.remember ul {
  padding-left: 1.2em;
  font-size: 16px;
  line-height: 28px;
}
.skip {
  display: flex;
  gap: 12px;
  max-width: 680px;
  margin-bottom: 16px;
  font-size: 15px;
  line-height: 28px;
  color: var(--ink2);
}
.skip b {
  flex: none;
  width: 88px;
  font-weight: 600;
}
.none {
  padding: 8px 0 16px;
  color: var(--ink2);
}
.none.waiting {
  display: flex;
  align-items: center;
  gap: 8px;
}
.none .link {
  font-weight: 600;
  color: var(--ink);
  text-decoration: underline;
  text-underline-offset: 3px;
}
.next-row {
  display: flex;
  justify-content: flex-end;
  max-width: 680px;
  margin-top: 8px;
}
.practice {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 24px;
}
.practice.split {
  grid-template-columns: minmax(0, 5fr) minmax(0, 7fr);
  align-items: start;
}
/* 撑满一屏作答：两栏一样高，左边的参考自己滚 */
.practice.fit {
  grid-template-rows: minmax(0, 1fr);
  align-items: stretch;
}
.practice.fit .side-ref {
  min-height: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
}
.bottombar {
  display: none;
}

/* 第一次打开：知识点依次出现（间隔 50ms，总长不超过 400ms） */
.intro .page:first-child .block {
  animation: block-in 0.3s var(--ease-out) backwards;
}
.intro .page:first-child .block:nth-child(1) {
  animation-delay: 0.05s;
}
.intro .page:first-child .block:nth-child(2) {
  animation-delay: 0.1s;
}
.intro .page:first-child .block:nth-child(n + 3) {
  animation-delay: 0.15s;
}
@keyframes block-in {
  from {
    opacity: 0;
    transform: translateY(6px);
  }
}

@container unit (max-width: 839px) {
  .block {
    grid-template-columns: minmax(0, 680px);
  }
}
@media (max-width: 1023px) {
  .next-row {
    display: none;
  }
  .bottombar {
    position: fixed;
    left: 0;
    right: 0;
    bottom: 0;
    z-index: 20;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding: 10px 16px calc(10px + var(--bottom));
    background: var(--glass);
    -webkit-backdrop-filter: saturate(180%) blur(20px);
    backdrop-filter: saturate(180%) blur(20px);
    border-top: 1px solid var(--line);
  }
}
@media (max-width: 599px) {
  .tabs-wrap {
    margin-top: 12px;
    padding: 8px 0;
  }
  .tabs {
    max-width: none;
  }
  .body {
    font-size: 16px;
    line-height: 28px;
  }
  .steps b,
  .point-row b {
    width: auto;
    min-width: 40px;
    line-height: 28px;
  }
  .point-row,
  .skip,
  .terms > div {
    flex-direction: column;
    gap: 0;
  }
}
@media (prefers-reduced-motion: reduce) {
  .pager,
  .detail > summary::after {
    transition: none;
  }
}
</style>
