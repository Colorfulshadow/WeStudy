<script setup lang="ts">
// 做题：题目、作答方式（手写 / 打字 / 拍照）、提示、提交（再确认一次）、批改结果；
// 交过以后可以“再做一次”（新纸）或“接着改”（在上一次的作答上改，批改时对照着说改得怎样）。
// 课时页上手写时可以“铺满”：题卡盖住整个屏幕，题目一条在上面，下面全是纸（writingFocus.ts）。
// 用在课时页的“做一题”、错题面板、到期重做。
import { PhCamera, PhCornersIn, PhCornersOut, PhX } from '@phosphor-icons/vue'
import { useQuery } from '@tanstack/vue-query'
import { computed, onBeforeUnmount, shallowRef, useTemplateRef, watch } from 'vue'

import { errorMessage } from '@/api/client'
import {
  type AnswerMode,
  type AttemptOut,
  attemptImageUrl,
  deleteDraft,
  fetchAttemptImages,
  fetchSolution,
  keys,
  markMistake,
  type PracticeState,
  practiceQuery,
  putDraft,
  queryClient,
  regradeAttempt,
  revealHint,
  reviseAttempt,
  submitAttempt,
} from '@/api/queries'
import { shrinkPhoto } from '@/lib/image'
import { shortDate } from '@/lib/time'
import Button from '@/ui/Button.vue'
import Dialog from '@/ui/Dialog.vue'
import ProgressRing from '@/ui/ProgressRing.vue'
import Segmented from '@/ui/Segmented.vue'
import Sheet from '@/ui/Sheet.vue'
import { toast } from '@/ui/toaster'

import AttemptHistory from './AttemptHistory.vue'
import HandwritingPad from './HandwritingPad.vue'
import RichText from './RichText.vue'
import VerdictMark, { type Verdict } from './VerdictMark.vue'
import { useWritingFocus } from './writingFocus'

const {
  itemId,
  nextLabel,
  externalActions = false,
  review = false,
  fit = false,
} = defineProps<{
  itemId: number
  /** 批改后的主按钮文字（例如“下一单元：区间再现 ›”）；不给就不显示 */
  nextLabel?: string
  /** “提交”和“下一步”这两个主按钮由外面提供（课时页在手机和平板上的底部固定栏） */
  externalActions?: boolean
  /** 在错题本里重做：直接从空白的作答区开始，之前的作答展开在上面；答对了显示“已掌握” */
  review?: boolean
  /**
   * 作答时放进外面给的高度里：题目（连同提示、参考）在上面一直看得到，太长就在自己的框里滚；
   * 纸或打字框占满剩下的地方，两块不重叠。手写时还可以“铺满”整个屏幕。
   */
  fit?: boolean
}>()

const emit = defineEmits<{
  next: []
  /** 这次作答批改完了 */
  graded: [verdict: Verdict]
}>()

defineSlots<{
  /** 题目下面的参考（窄屏的「看例题和方法」） */
  reference?: () => unknown
  /** 铺满时「例题和方法」面板里的内容 */
  drawer?: () => unknown
  /** 提交旁边的按钮（换一道同类题……） */
  'extra-actions'?: () => unknown
  /** 出题没成功时的按钮 */
  'failed-actions'?: () => unknown
}>()

const MODE_KEY = 'westudy.answerMode'
const MAX_PHOTOS = 4
const VERDICT_WORDS: Record<Verdict, string> = { correct: '对', partial: '半对', wrong: '错' }

const query = useQuery(() => practiceQuery(itemId))
const state = computed(() => query.data.value)
const attempts = computed(() => state.value?.attempts ?? [])
const latest = computed(() => attempts.value.at(-1))

// ---------- 现在是哪一步 ----------

/** 已经交过，又写一次：点了“再做一次”（空白）或“接着改”（在上一次的作答上改） */
const redoing = shallowRef(false)
/** 接着改的是哪次作答（草稿里记着）；从空白开始写时没有 */
const base = computed(() => {
  const id = redoing.value ? state.value?.draft?.base_attempt_id : null
  return id ? (attempts.value.find((attempt) => attempt.id === id) ?? null) : null
})
const phase = computed<'loading' | 'pending' | 'answering' | 'grading' | 'graded' | 'failed'>(() => {
  if (!state.value) return 'loading'
  // “换一道同类题”：模型还在出题，或者没出成
  if (state.value.item.status !== 'ready') return 'pending'
  const attempt = latest.value
  if (!attempt || redoing.value) return 'answering'
  return attempt.status
})
const verdict = computed(() => (phase.value === 'graded' ? (latest.value!.verdict as Verdict) : null))
/** 题目钉在上面、作答区撑满（只在作答时；交了以后照常往下排） */
const fitting = computed(() => fit && phase.value === 'answering')

// ---------- 作答 ----------

function defaultMode(): AnswerMode {
  try {
    const saved = localStorage.getItem(MODE_KEY)
    if (saved === 'hand' || saved === 'type' || saved === 'photo') return saved
  } catch {
    // 读不了本机偏好就按设备猜
  }
  // 平板默认手写，手机和电脑默认打字
  const coarse = window.matchMedia('(pointer: coarse)').matches
  return coarse && Math.min(screen.width, screen.height) >= 600 ? 'hand' : 'type'
}

const mode = shallowRef<AnswerMode>(defaultMode())
const text = shallowRef('')
const ink = shallowRef('')
const photos = shallowRef<{ blob: Blob; url: string }[]>([])
const busy = shallowRef(false)
const pad = useTemplateRef('pad')

const imagesSupported = computed(() => state.value?.images_supported ?? true)
const modeOptions = computed(() => [
  { value: 'hand' as const, label: '手写', disabled: !imagesSupported.value },
  { value: 'type' as const, label: '打字' },
  { value: 'photo' as const, label: '拍照', disabled: !imagesSupported.value },
])
const effectiveMode = computed<AnswerMode>(() => (imagesSupported.value ? mode.value : 'type'))

// ---------- 手写铺满 ----------

const anchor = useTemplateRef('anchor')
const cardEl = useTemplateRef('cardEl')
/** 能铺满：课时页上作答（外面给了一屏的高度）、用手写 */
const canFocus = computed(() => fitting.value && effectiveMode.value === 'hand')
const {
  on: focused,
  open: openFocus,
  close: closeFocus,
} = useWritingFocus(
  () => canFocus.value,
  () => anchor.value,
  () => cardEl.value,
)
/** 铺满时的「例题和方法」面板 */
const drawerOpen = shallowRef(false)

function chooseMode(value: AnswerMode) {
  mode.value = value
  try {
    localStorage.setItem(MODE_KEY, value)
  } catch {
    // 记不住偏好不影响作答
  }
}

function clearPhotos() {
  photos.value.forEach((photo) => URL.revokeObjectURL(photo.url))
  photos.value = []
}

function resetAnswer() {
  text.value = ''
  ink.value = ''
  clearPhotos()
}

// 换了一道题：从这道题的草稿开始
let draftLoadedFor = 0
watch(
  [() => itemId, state],
  ([id, current]) => {
    if (!current || current.item.id !== id || draftLoadedFor === id) return
    draftLoadedFor = id
    const last = current.attempts.at(-1)
    const draft = current.draft
    // 错题本里重做从空白开始；交过以后又写到一半的（再做一次、接着改）回来接着写
    redoing.value = !!last && last.status !== 'grading' && (review || !!draft)
    resetAnswer()
    solution.value = null
    showSolution.value = false
    if (draft) {
      text.value = draft.text
      ink.value = draft.strokes
      mode.value = draft.mode
      // 照片不进草稿：拍照作答接着改时，把那次的照片再取回来
      const photoBase = draft.mode === 'photo' && current.attempts.find((a) => a.id === draft.base_attempt_id)
      if (photoBase) void loadPhotos(id, photoBase)
    } else {
      // 服务器上没有草稿时，用本机留的笔迹（离线时写的）
      ink.value = readLocalInk(id)
    }
  },
  { immediate: true },
)

// ---------- 草稿自动保存 ----------

const inkKey = (id: number) => `westudy.ink.${id}`
function readLocalInk(id: number): string {
  try {
    return localStorage.getItem(inkKey(id)) ?? ''
  } catch {
    return ''
  }
}
function writeLocalInk(id: number, value: string) {
  try {
    if (value) localStorage.setItem(inkKey(id), value)
    else localStorage.removeItem(inkKey(id))
  } catch {
    // 本机存不下就只存服务器
  }
}

let saveTimer = 0
let composing = false
let pendingSave: (() => Promise<unknown>) | null = null

function scheduleSave(delay: number) {
  const id = itemId
  const body = { mode: effectiveMode.value, text: text.value, strokes: ink.value }
  pendingSave = () => putDraft(id, body).catch(() => undefined)
  window.clearTimeout(saveTimer)
  saveTimer = window.setTimeout(flushSave, delay)
}
function flushSave() {
  window.clearTimeout(saveTimer)
  const save = pendingSave
  pendingSave = null
  void save?.()
}

/** 打字：停止输入 1 秒后保存；中文输入法还在选字时不保存。 */
function onTextInput() {
  if (!composing) scheduleSave(1000)
}
function onCompositionEnd() {
  composing = false
  scheduleSave(1000)
}

/** 手写：每写完一笔保存一次（本机马上存，服务器稍等一下合并连续几笔）。 */
watch(ink, (value) => {
  if (phase.value !== 'answering' || draftLoadedFor !== itemId) return
  writeLocalInk(itemId, value)
  scheduleSave(600)
})

watch(() => itemId, flushSave, { flush: 'pre' })
document.addEventListener('visibilitychange', flushSave)
onBeforeUnmount(() => {
  flushSave()
  document.removeEventListener('visibilitychange', flushSave)
  clearPhotos()
})

// ---------- 拍照 ----------

async function onPhotos(event: Event) {
  const input = event.target as HTMLInputElement
  const files = [...(input.files ?? [])].slice(0, MAX_PHOTOS - photos.value.length)
  input.value = ''
  try {
    const added = await Promise.all(
      files.map(async (file) => {
        const blob = await shrinkPhoto(file)
        return { blob, url: URL.createObjectURL(blob) }
      }),
    )
    photos.value = [...photos.value, ...added]
  } catch {
    toast('这张图片打不开')
  }
}

function removePhoto(index: number) {
  URL.revokeObjectURL(photos.value[index]!.url)
  photos.value = photos.value.filter((_, i) => i !== index)
}

/** 把一次拍照作答的照片放回作答区（接着改） */
async function loadPhotos(id: number, attempt: AttemptOut) {
  try {
    const blobs = await fetchAttemptImages(attempt)
    if (itemId !== id) return
    clearPhotos()
    photos.value = blobs.map((blob) => ({ blob, url: URL.createObjectURL(blob) }))
  } catch (error) {
    toast(errorMessage(error))
  }
}

// ---------- 提示 ----------

const hints = computed(() => state.value?.hints ?? [])
const canHint = computed(() => hints.value.length < (state.value?.item.hint_total ?? 0))

async function moreHint() {
  try {
    const result = await revealHint(itemId)
    patchState((old) => ({ ...old, hints: result.hints }))
  } catch (error) {
    toast(errorMessage(error))
  }
}

function patchState(update: (old: PracticeState) => PracticeState) {
  queryClient.setQueryData(keys.practice(itemId), (old: PracticeState | undefined) => (old ? update(old) : old))
}

// ---------- 提交 ----------

function hasAnswer(): boolean {
  if (effectiveMode.value === 'type') return text.value.trim().length > 0
  if (effectiveMode.value === 'photo') return photos.value.length > 0
  return pad.value ? !pad.value.isEmpty() : false
}

/** 交之前再问一次：提交按钮在平板的右下角，写字时手掌很容易碰到 */
const confirming = shallowRef(false)

function submit() {
  if (phase.value !== 'answering' || busy.value) return
  if (!hasAnswer()) {
    toast('还没有写解答')
    return
  }
  confirming.value = true
}

async function send() {
  confirming.value = false
  if (phase.value !== 'answering' || busy.value) return
  busy.value = true
  window.clearTimeout(saveTimer)
  pendingSave = null
  try {
    const answerMode = effectiveMode.value
    const images =
      answerMode === 'hand'
        ? await pad.value!.exportImages()
        : answerMode === 'photo'
          ? photos.value.map((photo) => photo.blob)
          : []
    const attempt = await submitAttempt(itemId, { mode: answerMode, text: text.value, strokes: ink.value, images })
    writeLocalInk(itemId, '')
    patchState((old) => ({ ...old, draft: null, hints: [], attempts: [...old.attempts, attempt] }))
    redoing.value = false
    resetAnswer()
    // 提交了本单元的练习就算“已学”，课时和课程的进度要跟着变
    void queryClient.invalidateQueries({ queryKey: keys.lesson(state.value!.item.lesson_id) })
    void queryClient.invalidateQueries({ queryKey: keys.continue })
  } catch (error) {
    toast(errorMessage(error))
  } finally {
    busy.value = false
  }
}

// 批改完的那一刻
watch(
  () => (latest.value ? `${latest.value.id}:${latest.value.status}` : ''),
  (now, before) => {
    const attempt = latest.value
    if (!attempt || attempt.status !== 'graded' || !before?.endsWith(':grading')) return
    if (!before.startsWith(`${attempt.id}:`)) return
    const result = attempt.verdict as Verdict
    emit('graded', result)
    void queryClient.invalidateQueries({ queryKey: keys.lesson(state.value!.item.lesson_id) })
    void queryClient.invalidateQueries({ queryKey: keys.courses })
    void queryClient.invalidateQueries({ queryKey: keys.mistakes })
  },
)

async function regrade(attempt: AttemptOut) {
  try {
    const updated = await regradeAttempt(attempt.id)
    patchState((old) => ({ ...old, attempts: old.attempts.map((a) => (a.id === updated.id ? updated : a)) }))
  } catch (error) {
    toast(errorMessage(error))
  }
}

/** 再做一次：一张新纸从空白开始；草稿里写过的、记着的“接着改”都清掉 */
function again() {
  window.clearTimeout(saveTimer)
  pendingSave = null
  resetAnswer()
  patchState((old) => ({ ...old, draft: null }))
  void deleteDraft(itemId).catch(() => undefined)
  redoing.value = true
}

// ---------- 接着改：在上一次的作答上改，批改时对照着上一次评价 ----------

const fetchingBase = shallowRef(false)

async function revise(attempt: AttemptOut) {
  if (fetchingBase.value) return
  // 改到一半点了“取消”，又点“接着改”：接着刚才写的
  if (state.value?.draft?.base_attempt_id === attempt.id) {
    redoing.value = true
    return
  }
  fetchingBase.value = true
  try {
    const draft = await reviseAttempt(attempt.id)
    resetAnswer()
    mode.value = draft.mode
    text.value = draft.text
    ink.value = draft.strokes
    if (draft.mode === 'photo') await loadPhotos(itemId, attempt)
    patchState((old) => ({ ...old, draft }))
    redoing.value = true
  } catch (error) {
    toast(errorMessage(error))
  } finally {
    fetchingBase.value = false
  }
}

/** 不写了，回去看批改结果。写了的留在草稿里：再点“接着改”接着写，点“再做一次”才清掉 */
function stopRedo() {
  flushSave()
  redoing.value = false
}

// ---------- 错题本：批改完自己决定加不加 ----------

const marking = shallowRef(false)

async function mark(keep: boolean) {
  if (marking.value) return
  marking.value = true
  try {
    const result = await markMistake(itemId, keep)
    patchState((old) => ({ ...old, in_mistakes: result.in_mistakes }))
    toast(keep ? `已加入错题本 · ${state.value!.item.method}` : '已移出错题本')
    void queryClient.invalidateQueries({ queryKey: keys.mistakes })
    void queryClient.invalidateQueries({ queryKey: keys.courses })
  } catch (error) {
    toast(errorMessage(error))
  } finally {
    marking.value = false
  }
}

// ---------- 参考解答、历次作答 ----------

const solution = shallowRef<string | null>(null)
const showSolution = shallowRef(false)

async function toggleSolution() {
  showSolution.value = !showSolution.value
  if (!showSolution.value || solution.value !== null) return
  try {
    solution.value = (await fetchSolution(itemId)).solution
  } catch (error) {
    showSolution.value = false
    toast(errorMessage(error))
  }
}

/** 正在看的这次作答之前的那些 */
const earlier = computed(() => (redoing.value ? attempts.value : attempts.value.slice(0, -1)))

defineExpose({ submit, phase, busy, focused })
</script>

<template>
  <!-- 题卡在页面上的位置：铺满时题卡搬到 body 下面，这里还占着原来的地方 -->
  <div v-if="state" ref="anchor" class="anchor" :class="{ fit: fitting }">
    <Teleport to="body" :disabled="!focused">
      <div ref="cardEl" class="card" :class="{ fit: fitting, focus: focused }">
        <!-- 题目和它下面的提示、评价、参考。撑满作答时这一块钉在上面，太长就在自己的框里滚 -->
        <div class="head">
          <div class="question">
            <div class="prompt" role="heading" aria-level="3"><RichText :source="state.item.prompt" /></div>
            <template v-if="verdict">
              <span class="verdict-word">{{ VERDICT_WORDS[verdict] }}</span>
              <VerdictMark :key="latest!.id" :verdict="verdict" :size="40" animated />
            </template>
          </div>

          <p v-for="(hint, index) in hints" :key="index" class="hint">
            <span>提示 {{ index + 1 }}：</span><RichText :source="hint" inline />
          </p>

          <!-- 出题中 / 没出成：换一道同类题，或者这个单元的第一道题 -->
          <div v-if="phase === 'pending'" class="feedback" :role="state.item.status === 'failed' ? 'alert' : 'status'">
            <p v-if="state.item.status === 'generating'" class="waiting">
              <ProgressRing :size="16" />{{ state.item.origin === 'variant' ? '正在出一道同类题' : '正在给这个单元出题' }}
            </p>
            <template v-else>
              <p class="waiting">出题没成功：{{ state.item.error || '出错了' }}</p>
              <div class="actions"><slot name="failed-actions" /></div>
            </template>
          </div>

          <!-- 接着改：在哪次的解答上改，当时的评价（改的就是这些） -->
          <div v-if="base" class="feedback">
            <p class="base-title">
              在 {{ shortDate(base.created_at) }} 的解答上接着改
              <VerdictMark v-if="base.status === 'graded' && base.verdict" :verdict="base.verdict as Verdict" :size="20" />
            </p>
            <div v-if="base.comment" class="line"><b>评价</b><RichText :source="base.comment" /></div>
            <div v-if="base.next_step" class="line"><b>下一步</b><RichText :source="base.next_step" /></div>
          </div>

          <AttemptHistory v-if="review" :attempts="earlier" open />

          <!-- 批改中 / 批改失败 / 批改结果 -->
          <div v-if="phase === 'grading'" class="feedback" role="status">
            <p v-if="latest!.blocked === 'no_model'" class="waiting">答案已保存。还没有配置模型，配置后会自动批改。</p>
            <p v-else class="waiting"><ProgressRing :size="16" />{{ review ? '批改中' : '批改中，可以先去下一单元' }}</p>
            <div v-if="nextLabel && !externalActions" class="actions">
              <span class="grow" />
              <Button variant="soft" @click="emit('next')">{{ nextLabel }}</Button>
            </div>
          </div>
          <div v-else-if="phase === 'failed'" class="feedback" role="alert">
            <p class="waiting">批改没成功：{{ latest!.error || '出错了' }}</p>
            <div class="actions">
              <Button v-if="latest!.can_revise" variant="text" :busy="fetchingBase" @click="revise(latest!)">接着改</Button>
              <Button variant="text" @click="again">再做一次</Button>
              <span class="grow" />
              <Button variant="soft" @click="regrade(latest!)">重新批改</Button>
            </div>
          </div>
          <div v-else-if="phase === 'graded'" class="feedback">
            <div v-if="latest!.change" class="line"><b>修改</b><RichText :source="latest!.change" /></div>
            <div v-if="latest!.comment" class="line"><b>评价</b><RichText :source="latest!.comment" /></div>
            <div v-if="latest!.next_step" class="line"><b>下一步</b><RichText :source="latest!.next_step" /></div>
            <p v-if="review && state.in_mistakes && verdict === 'correct'" class="added mastered">已掌握</p>
            <p v-else-if="state.in_mistakes" class="added">
              {{ review ? '留在错题本里' : '已加入错题本' }} · {{ state.item.method }}
            </p>
            <div class="actions">
              <Button v-if="latest!.can_revise" variant="text" :busy="fetchingBase" @click="revise(latest!)">接着改</Button>
              <Button variant="text" @click="again">再做一次</Button>
              <Button variant="text" :aria-expanded="showSolution" @click="toggleSolution">参考解答</Button>
              <Button v-if="!state.in_mistakes" variant="text" :busy="marking" @click="mark(true)">加入错题本</Button>
              <Button v-else-if="!review" variant="text" :busy="marking" @click="mark(false)">移出错题本</Button>
              <span class="grow" />
              <Button v-if="nextLabel && !externalActions" variant="solid" @click="emit('next')">{{ nextLabel }}</Button>
            </div>
            <div v-if="showSolution && solution !== null" class="solution"><RichText :source="solution" /></div>
          </div>

          <!-- 铺满时这两样放进「例题和方法」面板，上面这一条只留题目、提示和接着改的评价 -->
          <slot v-if="!focused" name="reference" />
          <!-- 撑满作答时，之前的作答也放在上面这一块里，不占写字的地方 -->
          <AttemptHistory v-if="!review && fitting && !focused" :attempts="earlier" />
        </div>

        <!-- 作答区 -->
        <div v-if="phase === 'answering'" class="answer">
          <Segmented
            v-if="!focused"
            class="modes"
            size="sm"
            label="作答方式"
            :model-value="effectiveMode"
            :options="modeOptions"
            @update:model-value="chooseMode"
          />
          <p v-if="!imagesSupported && !focused" class="note">当前模型不支持图片</p>

          <HandwritingPad v-show="effectiveMode === 'hand'" ref="pad" v-model="ink" :fill="fitting">
            <!-- 铺满时提示、提交都在纸上面这一行，离手掌远；还能看例题和方法、收起 -->
            <template v-if="focused" #end>
              <Button v-if="$slots.drawer" variant="text" @click="drawerOpen = true">例题和方法</Button>
              <Button v-if="canHint" variant="text" @click="moreHint">提示</Button>
              <Button v-if="redoing" variant="text" @click="stopRedo">取消</Button>
              <Button variant="text" @click="closeFocus"><PhCornersIn :size="18" />收起</Button>
              <Button variant="solid" :busy="busy" @click="submit">提交</Button>
            </template>
            <template v-else-if="canFocus" #end>
              <Button variant="text" @click="openFocus"><PhCornersOut :size="18" />铺满</Button>
            </template>
          </HandwritingPad>
          <textarea
            v-show="effectiveMode === 'type'"
            v-model="text"
            class="typed"
            aria-label="解答"
            placeholder="写下解答，公式可以用 $...$"
            @input="onTextInput"
            @compositionstart="composing = true"
            @compositionend="onCompositionEnd"
          />
          <div v-show="effectiveMode === 'photo'" class="photos">
            <figure v-for="(photo, index) in photos" :key="photo.url" class="photo">
              <img :src="photo.url" :alt="`照片 ${index + 1}`" />
              <button type="button" class="photo-remove" :aria-label="`去掉照片 ${index + 1}`" @click="removePhoto(index)">
                <PhX :size="16" weight="bold" />
              </button>
            </figure>
            <label v-if="photos.length < MAX_PHOTOS" class="photo-add">
              <PhCamera :size="28" />
              <span>{{ photos.length ? '再加一张' : '拍照或选一张照片' }}</span>
              <input type="file" accept="image/*" capture="environment" multiple class="sr-only" @change="onPhotos" />
            </label>
          </div>

          <div v-if="!focused" class="actions answer-actions">
            <Button v-if="canHint" variant="text" @click="moreHint">提示</Button>
            <Button v-if="redoing && (!review || base)" variant="text" @click="stopRedo">取消</Button>
            <span class="grow" />
            <slot name="extra-actions" />
            <Button v-if="!externalActions" variant="solid" :busy="busy" @click="submit">提交</Button>
          </div>
        </div>

        <!-- 已提交的这次作答：只读 -->
        <div v-else-if="latest" class="submitted">
          <p v-if="latest.mode === 'type'" class="submitted-text">{{ latest.text }}</p>
          <img
            v-for="index in latest.image_count"
            v-else
            :key="index"
            class="submitted-image"
            :src="attemptImageUrl(latest.id, index)"
            :alt="`我的解答 第 ${index} 页`"
            loading="lazy"
          />
        </div>

        <AttemptHistory v-if="!review && !fitting" :attempts="earlier" />

        <Sheet v-if="$slots.drawer" v-model:open="drawerOpen" title="例题和方法" wide>
          <slot name="drawer" />
          <AttemptHistory :attempts="earlier" />
        </Sheet>

        <Dialog v-model:open="confirming" title="提交这次解答？" size="sm">
          <p class="confirm-text">
            {{ base ? '这次是在上一次的解答上改的，批改时会对照上一次，说说改得怎样。' : '提交后开始批改。' }}
          </p>
          <template #footer>
            <Button variant="text" @click="confirming = false">再看看</Button>
            <Button variant="solid" @click="send">提交</Button>
          </template>
        </Dialog>
      </div>
    </Teleport>
  </div>
</template>

<style scoped>
.anchor,
.card {
  min-width: 0;
}
.anchor.fit {
  height: 100%;
}
/* 撑满作答：题目这一块在上面（最多占四成高度，长了自己滚），作答区占剩下的，两块不重叠 */
.card.fit {
  display: flex;
  flex-direction: column;
  height: 100%;
}
.fit .head {
  flex: 0 1 auto;
  min-height: 0;
  max-height: 42%;
  overflow-y: auto;
  overscroll-behavior: contain;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--line);
}
.fit .answer {
  flex: 1 1 0;
  min-height: 0;
  display: flex;
  flex-direction: column;
}
.fit .modes {
  align-self: flex-start;
  margin: 10px 0 8px;
}
.fit .typed {
  flex: 1;
  min-height: 120px;
  resize: none;
}
.fit .photos {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  align-content: start;
}
.fit .answer-actions {
  flex: none;
  margin-top: 8px;
}
/*
 * 手写铺满：题卡搬到 body 下面盖住整个屏幕（顶栏、标签栏、底部固定栏都在下面）。
 * 题目这一条最多占三成高度，长了自己滚；纸占剩下的全部。宽屏上整块最宽 1240px，居中。
 */
.card.focus {
  position: fixed;
  inset: 0;
  z-index: 42; /* 盖住顶栏、底部固定栏和上传面板（40）；面板（50）、提示条（80）在它上面 */
  height: auto;
  padding: calc(var(--top) + 12px) max(16px, calc((100vw - 1240px) / 2)) calc(var(--bottom) + 12px);
  background: var(--bg);
  overscroll-behavior: contain;
}
.focus .head {
  max-height: min(30%, 280px);
}
.focus .answer {
  padding-top: 10px;
}
.question {
  display: flex;
  align-items: flex-start;
  gap: 12px;
}
.prompt {
  flex: 1;
  min-width: 0;
  font-size: 19px;
  line-height: 30px;
  font-weight: 600;
}
.verdict-word {
  flex: none;
  padding-top: 6px;
  color: var(--red);
  font-weight: 600;
}
.hint {
  margin-top: 4px;
  font-size: 15px;
  color: var(--ink2);
}
.feedback {
  margin-top: 14px;
  padding-top: 14px;
  border-top: 1px solid var(--line);
  font-size: 15px;
  line-height: 26px;
}
.line {
  display: flex;
  gap: 12px;
}
.line b {
  flex: none;
  width: 48px;
  color: var(--ink2);
  font-weight: 600;
}
.base-title {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 2px;
  color: var(--ink2);
}
.confirm-text {
  color: var(--ink2);
}
.added {
  margin-top: 8px;
  font-size: 13px;
  color: var(--red);
}
.waiting {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--ink2);
}
.actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 12px;
}
.grow {
  flex: 1;
}
.solution {
  margin-top: 10px;
  padding: 12px 14px;
  border-radius: var(--r-card);
  background: var(--side);
}
.modes {
  display: inline-grid;
  margin: 14px 0 12px;
}
.note {
  margin: -6px 0 10px;
  font-size: 13px;
  color: var(--ink2);
}
.typed {
  display: block;
  width: 100%;
  min-height: 150px;
  padding: 12px 14px;
  border-radius: var(--r-card);
  border: 1px solid var(--line);
  background: var(--bg);
  font-size: 17px;
  line-height: 30px;
  resize: vertical;
}
.typed:focus-visible {
  outline: 2px solid var(--focus);
  outline-offset: 0;
  border-color: transparent;
  border-radius: var(--r-card);
}
.photos {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
  gap: 10px;
}
.photo {
  position: relative;
  aspect-ratio: 4 / 3;
  border-radius: var(--r-card);
  overflow: hidden;
  background: var(--fill);
}
.photo img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.photo-remove {
  position: absolute;
  top: 6px;
  right: 6px;
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border-radius: 50%;
  background: rgba(0, 0, 0, 0.55);
  color: #fff;
}
.photo-add {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  min-height: 150px;
  border-radius: var(--r-card);
  border: 1.5px dashed var(--line);
  color: var(--ink2);
  cursor: pointer;
}
.photo-add:only-child {
  grid-column: 1 / -1;
}
.photo-add:focus-within {
  outline: 2px solid var(--focus);
}
.submitted {
  margin-top: 14px;
  display: grid;
  gap: 10px;
}
.submitted-text {
  padding: 12px 14px;
  border-radius: var(--r-card);
  background: var(--side);
  font-size: 17px;
  line-height: 30px;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.submitted-image {
  width: 100%;
  border-radius: var(--r-card);
  box-shadow: 0 0 0 1px var(--line);
  background: #fff;
}
.mastered {
  color: var(--ink);
  font-weight: 600;
}
</style>
