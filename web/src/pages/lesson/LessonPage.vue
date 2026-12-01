<script setup lang="ts">
// 课时：按单元学知识点和例题、做题；需要时看老师原话。专注版式，不显示侧边栏。
import { PhCaretDown, PhCaretLeft } from '@phosphor-icons/vue'
import { useMutation, useQuery } from '@tanstack/vue-query'
import { computed, nextTick, onBeforeUnmount, shallowRef, useTemplateRef, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import { errorMessage } from '@/api/client'
import {
  continueLesson,
  courseDocumentsQuery,
  deleteLesson,
  keys,
  type LessonDetail,
  type LessonProgress,
  lessonQuery,
  type PageRef,
  putProgress,
  queryClient,
  questionsQuery,
  renameLesson,
  reprepareLesson,
  unitQuery,
} from '@/api/queries'
import AskSelection from '@/components/ask/AskSelection.vue'
import LessonStatus from '@/components/LessonStatus.vue'
import RichText from '@/components/RichText.vue'
import TimeStrip, { type StripSegment } from '@/components/TimeStrip.vue'
import type { Verdict } from '@/components/VerdictMark.vue'
import { useMediaQuery } from '@/lib/mediaQuery'
import { clock, minutesLabel } from '@/lib/time'
import { useSessionStore } from '@/stores/session'
import Button from '@/ui/Button.vue'
import Dialog from '@/ui/Dialog.vue'
import Field from '@/ui/Field.vue'
import Menu, { type MenuItem } from '@/ui/Menu.vue'
import Segmented from '@/ui/Segmented.vue'
import Sheet from '@/ui/Sheet.vue'
import { toast } from '@/ui/toaster'

import LessonDone from './LessonDone.vue'
import MaterialsPanel from './MaterialsPanel.vue'
import PreparingState from './PreparingState.vue'
import { useStudyTimer } from './studyTimer'
import UnitPager from './UnitPager.vue'
import UnitRail from './UnitRail.vue'
import VideoView from './VideoView.vue'

const { lessonId } = defineProps<{ lessonId: number }>()

const route = useRoute()
const router = useRouter()
const session = useSessionStore()

const query = useQuery(() => lessonQuery(lessonId))
const lesson = computed(() => query.data.value)
const units = computed(() => lesson.value?.units ?? [])
/** 单元整理好一个就能学一个；一个都没好之前显示“正在整理” */
const anyReady = computed(() => units.value.some((unit) => unit.ready))
const canEdit = computed(() => lesson.value?.role === 'owner' || lesson.value?.role === 'editor')

// ---------- 当前单元、页、视图 ----------
// 单元和视图写在地址里（/lessons/12?unit=3、/lessons/12?view=video&t=4324），刷新、收藏后不变。
// 三个视图：学习（单元）、视频（视频 + 字幕）、并排（视频 + 字幕和单元同时在屏幕上）。

type View = 'study' | 'video' | 'split'

function queryNumber(name: string): number | null {
  const value = route.query[name]
  const parsed = typeof value === 'string' ? Number(value) : Number.NaN
  return Number.isFinite(parsed) ? parsed : null
}

const currentIdx = computed(() => {
  const wanted = queryNumber('unit') ?? lesson.value?.progress.unit_idx ?? 1
  const ready = units.value.filter((unit) => unit.ready)
  if (ready.some((unit) => unit.idx === wanted)) return wanted
  return ready[0]?.idx ?? 1
})
const currentUnit = computed(() => units.value.find((unit) => unit.idx === currentIdx.value && unit.ready))
const view = computed<View>(() => {
  const value = route.query.view
  return value === 'video' || value === 'split' ? value : 'study'
})

const tab = shallowRef(0)
/** 做题时题目和纸正好放满一屏：页面底部不再额外留空，免得多滚一截把题目推到标签栏下面 */
const fitting = shallowRef(false)
/** 视频播到哪了（毫秒）：并排时单元跟着它换 */
const videoMs = shallowRef(0)
/** 刚让地址换去的单元：地址过一会儿才更新，这期间视频跟着跳过来不算“视频播进了别的单元” */
let goingTo: number | null = null
const done = shallowRef(false) // 学完小结
const intro = shallowRef(true) // 第一次打开的入场动效
window.setTimeout(() => (intro.value = false), 800)

function save(body: Parameters<typeof putProgress>[1]) {
  return putProgress(lessonId, body).catch(() => undefined)
}

// 第一次拿到课时数据：回到上次的单元、页和视图
let restoredFor = 0
watch(
  lesson,
  (value) => {
    if (!value || restoredFor === value.id) return
    restoredFor = value.id
    done.value = false
    videoMs.value = value.progress.video_ms
    const explicitUnit = queryNumber('unit') !== null
    tab.value = explicitUnit ? 0 : value.progress.tab
    // 上次在看视频：回到视频视图（点的是某个单元的链接时除外）；上次在并排看：还是并排
    const last = value.progress.view
    const restore = !route.query.view && (last === 'split' || (last === 'video' && !explicitUnit)) ? last : null
    // 并排打开时以地址里的单元为准：上次视频停在别的单元，就从这个单元的开头放（不然单元会跟着视频跑走）
    const unit = currentUnit.value
    const split = route.query.view === 'split' || restore === 'split'
    const align = split && route.query.t === undefined && unit && !inUnit(videoMs.value, unit) ? unit.start_ms : null
    if (align !== null) videoMs.value = align
    if (restore || align !== null) {
      const query = { ...route.query }
      if (restore) query.view = restore
      if (align !== null) query.t = String(Math.ceil(align / 1000))
      void router.replace({ query })
    }
  },
  { immediate: true },
)

const unitDetail = useQuery(() => ({
  ...unitQuery(currentUnit.value?.id ?? 0),
  enabled: !!currentUnit.value,
}))
const unit = computed(() => (unitDetail.data.value?.id === currentUnit.value?.id ? unitDetail.data.value : undefined))

// 随时提问：选中单元里的内容点「问」；在这个单元问过的，标题下面有“问过 n 次”
const asking = shallowRef(false)
const questions = useQuery(() => ({
  ...questionsQuery(currentUnit.value?.id ?? 0),
  enabled: !!currentUnit.value,
}))
const askedCount = computed(() => questions.data.value?.length ?? 0)

/**
 * 去某个单元。并排时留在并排，视频也跳到这个单元的开头（视频已经在这个单元里就不动）；
 * follow：是视频播到了这个单元、单元跟过来的，视频不用再跳。
 */
function goUnit(idx: number, options: { tab?: number; follow?: boolean } = {}) {
  done.value = false
  pickerOpen.value = false
  tab.value = options.tab ?? 0
  goingTo = idx
  const split = view.value === 'split'
  void router.replace({ query: { ...route.query, unit: idx, view: split ? 'split' : undefined, t: undefined } })
  void save({ unit_idx: idx, tab: tab.value, view: split ? 'split' : 'study' })
  window.scrollTo({ top: 0 })
  const target = units.value.find((u) => u.idx === idx)
  if (split && !options.follow && target && !inUnit(videoMs.value, target)) seekVideo(target.start_ms)
}

function setView(next: View) {
  if (next === view.value) return
  returnTo.value = null
  // 进并排时视频要和正在学的单元对上：视频不在这个单元里，就从这个单元的开头放
  const unit = currentUnit.value
  const align = next === 'split' && unit && !inUnit(videoMs.value, unit) ? unit.start_ms : null
  const mounted = !!videoView.value
  const t = align !== null && !mounted ? Math.ceil(align / 1000) : undefined
  void router.replace({ query: { ...route.query, view: next === 'study' ? undefined : next, t } })
  void save({ view: next })
  if (align !== null && mounted) seekVideo(align)
}
const viewModel = computed({ get: () => view.value, set: setView })

let tabTimer = 0
watch(tab, (value) => {
  window.clearTimeout(tabTimer)
  tabTimer = window.setTimeout(() => void save({ tab: value }), 600)
})

// ---------- 下一单元 / 上一单元 ----------

const position = computed(() => units.value.findIndex((u) => u.idx === currentIdx.value))
const previous = computed(() => units.value[position.value - 1])
const following = computed(() => units.value[position.value + 1])

/** 下一单元：这个单元记为已学（已学的三条规则见 DESIGN.md 2.2：点了下一单元、提交了练习、视频那一段看过八成）。 */
async function nextUnit() {
  const learned = currentIdx.value
  const next = following.value
  if (!next) finishAnnounced = true // 最后一个单元：学完小结会出来，不用再提示“学完了”
  if (next?.ready) goUnit(next.idx)
  await save({ learned_idx: learned })
  await queryClient.invalidateQueries({ queryKey: keys.lesson(lessonId) })
  void queryClient.invalidateQueries({ queryKey: keys.courses })
  void queryClient.invalidateQueries({ queryKey: keys.continue })
  if (!next) {
    done.value = true
    window.scrollTo({ top: 0 })
  } else if (!next.ready) {
    toast('下一个单元还在整理')
  }
}

function prevUnit() {
  if (previous.value?.ready) goUnit(previous.value.idx)
}

// ---------- 时间条 ----------

const segments = computed<StripSegment[]>(() =>
  units.value.map((u) => ({
    idx: u.idx,
    title: u.title,
    startMs: u.start_ms,
    endMs: u.end_ms,
    state: u.idx === currentIdx.value ? 'current' : u.learned ? 'done' : 'todo',
    verdict: u.verdict,
  })),
)
const learnedCount = computed(() => units.value.filter((u) => u.learned).length)
const spentMinutes = computed(() => Math.round((lesson.value?.progress.study_seconds ?? 0) / 60))

const studyTimer = useStudyTimer((seconds) => {
  void save({ add_seconds: seconds }).then((progress) => progress && applyProgress(progress))
})

/** 已经提示过“这节课学完了”（或者学完小结已经出来了） */
let finishAnnounced = false

/**
 * 记进度的回应。看视频看到的单元算已学了、这节课学完了（DESIGN.md 2.2“算已学的规则”）：
 * 时间条、单元列表、课程页、继续学习都要跟着变；看完一节课提示一下，可以直接去下一课时。
 */
function applyProgress(progress: LessonProgress) {
  const before = lesson.value
  queryClient.setQueryData(keys.lesson(lessonId), (old: LessonDetail | undefined) => (old ? { ...old, progress } : old))
  if (!before) return
  const learnedBefore = before.units.filter((u) => u.learned).map((u) => u.idx)
  if (progress.learned.join() === learnedBefore.join() && progress.finished === before.progress.finished) return
  void queryClient.invalidateQueries({ queryKey: keys.lesson(lessonId) })
  void queryClient.invalidateQueries({ queryKey: keys.courses })
  void queryClient.invalidateQueries({ queryKey: keys.continue })
  if (!progress.finished || before.progress.finished || finishAnnounced) return
  finishAnnounced = true
  const next = before.next_lesson
  const name = before.title.split(/[：:]/)[0]!.trim()
  toast(
    `${name}学完了`,
    next ? { label: '下一课时', run: () => void router.push({ name: 'lesson', params: { lessonId: next.id } }) } : undefined,
  )
}

// ---------- 人在别的单元时，题批改完了提醒一下 ----------

const VERDICT_WORDS: Record<Verdict, string> = { correct: '对', partial: '半对', wrong: '错' }
watch(units, (now, before) => {
  for (const u of now) {
    const was = before?.find((b) => b.id === u.id)
    if (was?.grading && !u.grading && u.verdict && u.idx !== currentIdx.value) {
      toast(`第 ${u.idx} 单元的题已批改：${VERDICT_WORDS[u.verdict]}`, {
        label: '去看看',
        run: () => goUnit(u.idx, { tab: 3 }),
      })
    }
  }
})

// ---------- 看老师原话（来源回看） ----------

const videoActivated = shallowRef(view.value !== 'study')
watch(view, (value) => {
  if (value !== 'study') videoActivated.value = true
})
const videoView = useTemplateRef('videoView')
/** 从哪个单元跳去看视频的；视频视图左下角显示“‹ 回到第 3 单元” */
const returnTo = shallowRef<{ idx: number; tab: number } | null>(null)
const reducedMotion = useMediaQuery('(prefers-reduced-motion: reduce)')
const jumping = shallowRef(false)

function showSource(ms: number) {
  returnTo.value = { idx: currentIdx.value, tab: tab.value }
  void router.replace({ query: { ...route.query, view: 'video', t: Math.floor(ms / 1000) } })
  void save({ view: 'video', video_ms: Math.round(ms) })
}

/** 点页边的时间戳：那枚胶囊放大成播放器。并排时视频就在旁边，直接从那一刻放。 */
function playSource(ms: number, origin: HTMLElement) {
  if (view.value === 'split') {
    seekVideo(ms, true)
    return
  }
  if (!document.startViewTransition || reducedMotion.value) {
    showSource(ms)
    return
  }
  origin.style.viewTransitionName = 'source-jump'
  const transition = document.startViewTransition(async () => {
    origin.style.viewTransitionName = ''
    jumping.value = true
    showSource(ms)
    await nextTick()
  })
  void transition.finished.finally(() => (jumping.value = false))
}

function backToUnit() {
  const target = returnTo.value
  returnTo.value = null
  void router.replace({ query: { ...route.query, view: undefined, t: undefined, unit: target?.idx ?? currentIdx.value } })
  void save({ view: 'study' })
  if (target) tab.value = target.tab
}

const startAtMs = computed(() => {
  const seconds = queryNumber('t')
  return seconds === null ? null : seconds * 1000
})

/** 视频的播放位置，连同实际播放过的几段：看视频也算学习，单元那一段看过八成就算已学 */
function onVideoTime(ms: number, watched: [number, number][]) {
  // 播放位置带小数（currentTime × 1000）；服务只收整数毫秒，以前带小数的那几次没记上
  const position = Math.round(ms)
  void save(watched.length ? { video_ms: position, watched } : { video_ms: position }).then(
    (progress) => progress && applyProgress(progress),
  )
}

/** 视频在播放：算在“你用了”里（只看视频、不动手也算） */
function onVideoPosition(ms: number) {
  videoMs.value = ms
  studyTimer.touch()
}

// ---------- 并排：视频和单元一起看 ----------
// 单元跟着视频走：视频播进下一个单元，右边（竖屏时是下面）就换成那个单元；
// 自己换了单元，视频也跳到那个单元的开头（见 goUnit）。正在做题、正在提问时不换，免得打断。

function inUnit(ms: number, unit: { start_ms: number; end_ms: number }): boolean {
  return ms >= unit.start_ms && ms < unit.end_ms
}

function seekVideo(ms: number, play = false) {
  videoMs.value = ms
  videoView.value?.seek(ms, play)
}

/** 视频现在在哪个单元里（闲话段里不在任何单元） */
const videoUnitIdx = computed(() => units.value.find((u) => inUnit(videoMs.value, u))?.idx ?? null)
watch(videoUnitIdx, (idx) => {
  if (view.value !== 'split' || idx === null || idx === currentIdx.value || idx === goingTo) return
  if (tab.value === 3 || asking.value || done.value) return
  if (units.value.find((u) => u.idx === idx)?.ready) goUnit(idx, { follow: true })
})

// 竖屏并排：视频钉在顶栏下面，单元的标签栏要吸在视频下面，所以要知道视频这一块有多高
const narrow = useMediaQuery('(max-width: 1023px)')
const dockPx = shallowRef(0)
let dockObserver: ResizeObserver | undefined
watch(
  [() => videoView.value?.$el as HTMLElement | undefined, () => view.value === 'split' && narrow.value],
  ([element, stacked]) => {
    dockObserver?.disconnect()
    dockObserver = undefined
    dockPx.value = 0
    if (!element || !stacked) return
    dockObserver = new ResizeObserver(() => (dockPx.value = Math.round(element.offsetHeight)))
    dockObserver.observe(element)
  },
  { flush: 'post' },
)
onBeforeUnmount(() => dockObserver?.disconnect())

// ---------- 课时菜单（⋯）：重命名、从头重新整理、删除 ----------

const menuItems = computed<MenuItem[]>(() => {
  // 学到哪是自己的事：谁都能标；改课时只有能编辑的人
  const started = !!lesson.value && (lesson.value.row.learned_count > 0 || lesson.value.progress.watched_percent > 0)
  const items: MenuItem[] = lesson.value?.progress.finished
    ? [{ key: 'unfinish', label: '标为没学过' }]
    : [{ key: 'finish', label: '标为已学完' }, ...(started ? [{ key: 'unfinish', label: '标为没学过' }] : [])]
  if (!canEdit.value) return items
  return [
    ...items,
    { key: 'rename', label: '重命名', divided: true },
    {
      key: 'reprepare',
      label: '从头重新整理',
      disabled: !lesson.value?.has_transcript || lesson.value.row.status === 'processing',
    },
    { key: 'delete', label: '删除课时', danger: true, divided: true },
  ]
})
const renaming = shallowRef(false)
const newTitle = shallowRef('')
const confirmingDelete = shallowRef(false)

/** 自己标：已学完（全部单元都算已学）；没学过（已学的、看过的都清掉，从头开始） */
async function markFinished(finished: boolean) {
  const progress = await save({ finished })
  if (!progress) return
  finishAnnounced = true
  applyProgress(progress)
  toast(finished ? '已标为学完' : '已标为没学过')
}

function onMenu(key: string) {
  if (key === 'finish' || key === 'unfinish') {
    void markFinished(key === 'finish')
  } else if (key === 'rename') {
    newTitle.value = lesson.value?.title ?? ''
    renaming.value = true
  } else if (key === 'reprepare') {
    reprepare.mutate()
  } else if (key === 'delete') {
    confirmingDelete.value = true
  }
}

const refreshLesson = () => {
  void queryClient.invalidateQueries({ queryKey: keys.courses })
  return queryClient.invalidateQueries({ queryKey: keys.lesson(lessonId) })
}

/** 不需要确认：新内容出来之前旧单元照常能学，出来以后顶部提示“内容已更新 · 切换”。 */
const reprepare = useMutation({
  mutationFn: () => reprepareLesson(lessonId),
  onSuccess: () => {
    if (anyReady.value) toast('正在重新整理，整理好之前照常能学')
    return refreshLesson()
  },
  onError: (error) => toast(errorMessage(error)),
})

// ---------- 整理到一半停下了：原因和「继续」 ----------

const resume = useMutation({
  mutationFn: () => continueLesson(lessonId),
  onSuccess: refreshLesson,
  onError: (error) => toast(errorMessage(error)),
})
/** 已经有单元可学、但后台还在整理或中断了：顶栏下面用一行说明 */
const working = computed(() => {
  const row = lesson.value?.row
  if (!row || !anyReady.value) return null
  if (row.status === 'processing') return { row, action: '' as const }
  if (row.status !== 'interrupted') return null
  if (row.interrupt_reason === 'no_model') return { row, action: session.isAdmin ? ('model' as const) : ('' as const) }
  return { row, action: canEdit.value ? ('resume' as const) : ('' as const) }
})

const rename = useMutation({
  mutationFn: () => renameLesson(lessonId, newTitle.value),
  onSuccess: (updated) => {
    queryClient.setQueryData(keys.lesson(lessonId), updated)
    void queryClient.invalidateQueries({ queryKey: keys.courses })
    renaming.value = false
  },
})

const remove = useMutation({
  mutationFn: () => deleteLesson(lessonId),
  onSuccess: async () => {
    const courseId = lesson.value!.course.id
    confirmingDelete.value = false
    await router.replace({ name: 'course', params: { courseId } })
    queryClient.removeQueries({ queryKey: keys.lesson(lessonId) })
    void queryClient.invalidateQueries({ queryKey: keys.courses })
  },
})

// ---------- 内容已更新 · 切换 ----------

async function switchVersion() {
  await save({ switch_version: true })
  await queryClient.invalidateQueries({ queryKey: keys.lesson(lessonId) })
  goUnit(1)
}

// ---------- 资料面板 ----------

const courseDocuments = useQuery(() => ({
  ...courseDocumentsQuery(lesson.value?.course.id ?? 0),
  enabled: !!lesson.value,
}))
const hasDocuments = computed(() => (courseDocuments.data.value?.length ?? 0) > 0)
const materialsOpen = shallowRef(false)
const materialsPage = shallowRef<PageRef | null>(null)
/** 点顶栏的「资料」，或者点页边的“资料 P.126”（直接看那一页） */
function openMaterials(page: PageRef | null) {
  materialsPage.value = page
  materialsOpen.value = true
}

const pickerOpen = shallowRef(false)
const viewOptions: { value: View; label: string }[] = [
  { value: 'study', label: '学习' },
  { value: 'split', label: '并排' },
  { value: 'video', label: '视频' },
]
</script>

<template>
  <div
    v-if="lesson"
    class="lesson"
    :class="[
      `view-${view}`,
      { 'is-practice': tab === 3 && view === 'study' && !done, fitting: fitting && view !== 'video' && !done },
    ]"
  >
    <header class="topbar">
      <RouterLink class="back" :to="{ name: 'course', params: { courseId: lesson.course.id } }">
        <PhCaretLeft :size="18" /><span>{{ lesson.course.name }}</span>
      </RouterLink>
      <p class="title">{{ lesson.title }}</p>
      <Segmented v-model="viewModel" class="views" size="sm" label="视图" :options="viewOptions" />
      <Button v-if="hasDocuments" class="materials" variant="text" @click="openMaterials(null)">资料</Button>
      <Menu :items="menuItems" label="课时的更多操作" @select="onMenu" />
    </header>

    <p v-if="lesson.update_available" class="update" role="status">
      内容已更新
      <button type="button" @click="switchVersion">切换</button>
    </p>
    <p v-else-if="working" class="update" role="status">
      <LessonStatus :row="working.row" />
      <button v-if="working.action === 'resume'" type="button" :disabled="resume.isPending.value" @click="resume.mutate()">
        继续
      </button>
      <RouterLink v-else-if="working.action === 'model'" to="/settings/model">去设置</RouterLink>
    </p>

    <div class="body">
      <!-- 视频视图和并排的左栏（竖屏时是顶上）用同一个播放器：第一次打开后保持挂载，切换时不重新加载视频 -->
      <VideoView
        v-if="videoActivated"
        v-show="view !== 'study'"
        ref="videoView"
        class="video-pane"
        :lesson="lesson"
        :segments="segments"
        :active="view !== 'study'"
        :docked="view === 'split'"
        :start-at-ms="startAtMs"
        :return-idx="returnTo?.idx ?? null"
        :class="{ jumping }"
        @back="backToUnit"
        @time="onVideoTime"
        @position="onVideoPosition"
      />

      <!-- 学习视图；并排时在右边一栏（竖屏时在视频下面） -->
      <div v-show="view !== 'video'" class="study">
        <template v-if="anyReady">
          <div v-if="view !== 'split'" class="band">
            <p v-if="lesson.summary" class="band-summary">{{ lesson.summary }}</p>
            <p class="band-meta num">
              <span>原视频<b>{{ clock(lesson.row.duration_ms) }}</b></span>
              <span>预计学完<b>{{ minutesLabel(lesson.estimated_minutes) }}</b></span>
              <span class="band-right">
                已学<b>{{ learnedCount }}/{{ units.length }}</b> 单元<template v-if="spentMinutes">，用了 {{ spentMinutes }} 分钟</template>
              </span>
            </p>
            <TimeStrip :duration-ms="lesson.row.duration_ms" :segments="segments" @select="goUnit" />
          </div>

          <div class="wrap">
            <UnitRail class="rail" :units="units" :current-idx="currentIdx" :model-ready="lesson.model_ready" @select="goUnit" />
            <main class="main">
              <LessonDone v-if="done" :lesson="lesson" @review="done = false" />
              <template v-else-if="currentUnit">
                <button type="button" class="unit-picker" @click="pickerOpen = true">
                  第 {{ currentUnit.idx }}/{{ units.length }} 单元 · <b>{{ currentUnit.title }}</b><PhCaretDown :size="16" />
                </button>
                <p class="kicker num">
                  第 {{ currentUnit.idx }} 单元 · 视频 {{ clock(currentUnit.start_ms) }}–{{ clock(currentUnit.end_ms) }}
                </p>
                <h1>{{ currentUnit.title }}</h1>
                <template v-if="unit">
                  <p class="goal"><RichText :source="unit.goal" inline /></p>
                  <p v-if="askedCount" class="asked">
                    <button type="button" @click="asking = true">问过 {{ askedCount }} 次</button>
                  </p>
                  <AskSelection v-model:open="asking" :unit-id="unit.id">
                    <UnitPager
                      v-model:tab="tab"
                      :unit="unit"
                      :has-prev="!!previous?.ready"
                      :next-title="following?.title"
                      :intro="intro"
                      :dock-px="dockPx"
                      :video-ms="view === 'split' ? videoMs : null"
                      @source="playSource"
                      @open-page="openMaterials"
                      @next-unit="nextUnit"
                      @prev-unit="prevUnit"
                      @fitting="fitting = $event"
                    />
                  </AskSelection>
                </template>
              </template>
            </main>
          </div>
        </template>
        <div v-else class="wrap wrap-single">
          <PreparingState
            :lesson="lesson"
            :is-admin="session.isAdmin"
            :can-edit="canEdit"
            :resuming="resume.isPending.value"
            @resume="resume.mutate()"
            @watch="setView('video')"
          />
        </div>
      </div>
    </div>

    <Sheet v-model:open="pickerOpen" :title="`${units.length} 个单元`">
      <UnitRail :units="units" :current-idx="currentIdx" :model-ready="lesson.model_ready" @select="goUnit" />
    </Sheet>

    <MaterialsPanel
      v-model:open="materialsOpen"
      :course-id="lesson.course.id"
      :unit-pages="unit?.pages ?? []"
      :initial="materialsPage"
    />

    <Dialog v-model:open="renaming" title="重命名" size="sm">
      <form id="rename-lesson" @submit.prevent="rename.mutate()">
        <Field v-model="newTitle" label="课时标题" required :maxlength="200" :error="rename.isError.value ? errorMessage(rename.error.value) : undefined" />
      </form>
      <template #footer>
        <Button variant="text" @click="renaming = false">取消</Button>
        <Button variant="solid" type="submit" form="rename-lesson" :busy="rename.isPending.value">保存</Button>
      </template>
    </Dialog>

    <Dialog v-model:open="confirmingDelete" :title="`删除「${lesson.title.split(/[：:]/)[0]}」？`" size="sm">
      <p class="confirm-text">视频、字幕、单元和所有人的作答都会删除。</p>
      <p v-if="remove.isError.value" class="confirm-error" role="alert">{{ errorMessage(remove.error.value) }}</p>
      <template #footer>
        <Button variant="text" @click="confirmingDelete = false">取消</Button>
        <Button variant="danger" :busy="remove.isPending.value" @click="remove.mutate()">删除</Button>
      </template>
    </Dialog>
  </div>

  <div v-else-if="query.isError.value" class="missing">
    <p>{{ errorMessage(query.error.value) }}</p>
    <Button to="/">回到课程库</Button>
  </div>
</template>

<style scoped>
.topbar {
  position: sticky;
  top: var(--top);
  z-index: 20;
  display: flex;
  align-items: center;
  gap: 12px;
  height: var(--topbar-h);
  padding: 0 8px 0 16px;
  background: var(--glass);
  -webkit-backdrop-filter: saturate(180%) blur(20px);
  backdrop-filter: saturate(180%) blur(20px);
  border-bottom: 1px solid var(--line);
}
.back {
  display: flex;
  align-items: center;
  gap: 2px;
  min-height: 44px;
  max-width: 34%;
  padding: 0 6px;
  color: var(--ink2);
  white-space: nowrap;
}
.back span {
  overflow: hidden;
  text-overflow: ellipsis;
}
.title {
  flex: 1;
  min-width: 0;
  font-weight: 600;
  text-align: center;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.views {
  flex: none;
  width: 192px;
}
.materials {
  flex: none;
}
.update {
  display: flex;
  justify-content: center;
  gap: 12px;
  padding: 8px 16px;
  background: var(--side);
  font-size: 14px;
  color: var(--ink2);
}
.update button,
.update a {
  font-weight: 600;
  color: var(--ink);
  text-decoration: underline;
  text-underline-offset: 3px;
}
.band {
  max-width: 1180px;
  margin: 0 auto;
  padding: 18px 32px 6px;
}
.band-summary {
  max-width: 760px;
  margin-bottom: 8px;
  font-size: 15px;
  line-height: 24px;
  color: var(--ink2);
}
.band-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 6px 22px;
  margin-bottom: 22px;
  font-size: 13px;
  color: var(--ink2);
}
.band-meta b {
  margin-left: 6px;
  font-size: 17px;
  font-weight: 600;
  color: var(--ink);
}
.band-right {
  margin-left: auto;
}
.wrap {
  display: grid;
  grid-template-columns: 216px minmax(0, 1fr);
  gap: 56px;
  max-width: 1180px;
  margin: 0 auto;
  padding: 22px 32px 120px;
}
.wrap-single {
  grid-template-columns: minmax(0, 1fr);
}
.rail {
  position: sticky;
  top: calc(var(--top) + 76px);
  align-self: start;
  max-height: calc(100dvh - var(--top) - 96px);
  overflow-y: auto;
}
.main {
  min-width: 0;
}
/* 单元选择：窄屏和并排时代替左边的单元列表 */
.unit-picker {
  display: none;
  align-items: center;
  gap: 6px;
  min-height: 44px;
  font-size: 14px;
  color: var(--ink2);
}
.unit-picker b {
  font-weight: 600;
  color: var(--ink);
}
.kicker {
  font-size: 13px;
  color: var(--ink2);
}
.main h1 {
  margin: 4px 0 6px;
}
.goal {
  font-size: 17px;
  color: var(--ink2);
  text-wrap: balance;
}
.asked button {
  min-height: 32px;
  font-size: 13px;
  color: var(--ink2);
  text-decoration: underline;
  text-underline-offset: 3px;
}
.confirm-text {
  color: var(--ink2);
}
.confirm-error {
  margin-top: 8px;
  font-size: 14px;
  color: var(--red);
}
.missing {
  min-height: 100dvh;
  display: grid;
  place-content: center;
  justify-items: center;
  gap: 16px;
  color: var(--ink2);
}

/* 并排：左边一栏是视频和字幕（吸在顶栏下面、占满屏幕高度），右边一栏是单元，跟着页面滚。
   右边没有时间条和单元列表（视频的进度条就是按单元分段的），换单元用“第 3/8 单元”。 */
.view-split .body {
  display: grid;
  grid-template-columns: minmax(380px, 44%) minmax(0, 1fr);
  align-items: start;
}
.view-split .video-pane {
  grid-column: 1;
  grid-row: 1;
}
.view-split .study {
  grid-column: 2;
  grid-row: 1;
  min-width: 0;
}
.view-split .wrap {
  grid-template-columns: minmax(0, 1fr);
  max-width: 760px;
  margin: 0 auto;
  padding: 12px 28px 120px;
}
.view-split .wrap > .rail,
.view-split .kicker {
  display: none;
}
.view-split .unit-picker {
  display: flex;
}
/* 做题时题目和纸放满一屏：底部留白由“做一题”那一页自己算（正好让出底部固定栏） */
.lesson.fitting .wrap {
  padding-bottom: 0;
}
/* 1024–1279px 做题时隐藏单元列表，给作答区让出宽度 */
@media (min-width: 1024px) and (max-width: 1279px) {
  .is-practice .wrap {
    grid-template-columns: minmax(0, 1fr);
  }
  .is-practice .rail {
    display: none;
  }
}
@media (max-width: 1023px) {
  .wrap {
    grid-template-columns: minmax(0, 1fr);
    max-width: 744px;
    padding: 12px 24px 140px;
  }
  .band {
    max-width: 744px;
    padding: 14px 24px 4px;
  }
  .wrap > .rail,
  .kicker {
    display: none;
  }
  .unit-picker {
    display: flex;
  }
}
/* 竖屏并排：视频钉在顶栏下面，单元在下面接着排 */
@media (max-width: 1023px) {
  .view-split .body {
    display: block;
  }
  .view-split .wrap {
    max-width: 744px;
    margin: 0 auto;
    padding: 8px 24px 140px;
  }
}
@media (max-width: 599px) {
  .topbar {
    gap: 4px;
    padding: 0 4px 0 8px;
  }
  .views {
    width: 156px;
  }
  .view-split .wrap {
    padding: 4px 16px 140px;
  }
  .back {
    max-width: none;
    flex: 1;
    min-width: 0;
  }
  .title {
    display: none;
  }
  .band {
    padding: 10px 16px 2px;
  }
  .band-meta {
    gap: 2px 14px;
    margin-bottom: 8px;
  }
  .band-meta b {
    font-size: 15px;
  }
  .band-right {
    display: none;
  }
  .wrap {
    padding: 6px 16px 140px;
  }
  .goal {
    font-size: 16px;
  }
}
</style>
