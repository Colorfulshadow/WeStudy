<script setup lang="ts">
// 提问面板：这个单元问过的问题和回答，底部写新问题。平时关着，选中内容点「问」或点“问过 n 次”才打开。
import { useQuery } from '@tanstack/vue-query'
import { computed, nextTick, shallowRef, useTemplateRef, watch } from 'vue'

import { errorMessage } from '@/api/client'
import {
  askQuestion,
  deleteQuestion,
  keys,
  queryClient,
  type QuestionOut,
  questionsQuery,
  retryQuestion,
} from '@/api/queries'
import Button from '@/ui/Button.vue'
import Sheet from '@/ui/Sheet.vue'
import { toast } from '@/ui/toaster'

import AskItem from './AskItem.vue'

const { unitId, quote = '' } = defineProps<{
  unitId: number
  /** 打开时选中的内容；没选（点“问过 n 次”打开）就是空的 */
  quote?: string
}>()
const open = defineModel<boolean>('open', { required: true })

const QUICK = ['讲细一点', '举个例子', '为什么是这样'] as const

const query = useQuery(() => ({ ...questionsQuery(unitId), enabled: open.value }))
const history = computed(() => query.data.value ?? [])

/** 这一问要带上的选中内容：问过一次就清掉，接着问就是追问 */
const pending = shallowRef('')
const text = shallowRef('')
const sending = shallowRef(false)
const placeholder = computed(() => (pending.value ? '想问什么？不写就讲讲选中的这段' : '接着问……'))

watch(
  open,
  (value) => {
    if (!value) return
    pending.value = quote
    text.value = ''
  },
  { immediate: true },
)

// 新的问题和回答出来时，滚到最后
const end = useTemplateRef<HTMLElement>('end')
watch(
  () => [open.value, history.value.length, history.value.at(-1)?.status] as const,
  async ([isOpen]) => {
    if (!isOpen) return
    await nextTick()
    end.value?.scrollIntoView({ block: 'end' })
  },
)

function updateCache(update: (old: QuestionOut[]) => QuestionOut[]) {
  queryClient.setQueryData(keys.questions(unitId), (old: QuestionOut[] | undefined) => update(old ?? []))
}

async function send(question: string) {
  const body = { quote: pending.value, question: question.trim() }
  if (!body.quote && !body.question) {
    toast('写下想问的')
    return
  }
  if (sending.value) return
  sending.value = true
  try {
    const created = await askQuestion(unitId, body)
    updateCache((old) => [...old, created])
    pending.value = ''
    text.value = ''
    void queryClient.invalidateQueries({ queryKey: keys.questions(unitId) })
  } catch (error) {
    toast(errorMessage(error))
  } finally {
    sending.value = false
  }
}

/** 回车发出去；中文输入法还在选字时的回车不算，Shift + 回车换行 */
function onEnter(event: KeyboardEvent) {
  if (event.isComposing || event.shiftKey) return
  event.preventDefault()
  void send(text.value)
}

async function retry(question: QuestionOut) {
  try {
    const updated = await retryQuestion(question.id)
    updateCache((old) => old.map((q) => (q.id === updated.id ? updated : q)))
    void queryClient.invalidateQueries({ queryKey: keys.questions(unitId) })
  } catch (error) {
    toast(errorMessage(error))
  }
}

async function remove(question: QuestionOut) {
  try {
    await deleteQuestion(question.id)
    updateCache((old) => old.filter((q) => q.id !== question.id))
  } catch (error) {
    toast(errorMessage(error))
  }
}
</script>

<template>
  <Sheet v-model:open="open" title="提问">
    <p v-if="!history.length && !pending" class="empty">选中单元里的一段文字，点旁边的「问」。</p>
    <AskItem
      v-for="question in history"
      :key="question.id"
      :question="question"
      @retry="retry(question)"
      @remove="remove(question)"
    />
    <div ref="end" />
    <template #footer>
      <form class="composer" @submit.prevent="send(text)">
        <div v-if="pending" class="pending">
          <span class="pending-text">{{ pending }}</span>
          <button type="button" class="pending-drop" @click="pending = ''">不带这段</button>
        </div>
        <div class="quick">
          <button v-for="item in QUICK" :key="item" type="button" class="chip" :disabled="sending" @click="send(item)">
            {{ item }}
          </button>
        </div>
        <div class="row">
          <textarea
            v-model="text"
            class="input"
            rows="2"
            aria-label="问题"
            :placeholder="placeholder"
            @keydown.enter="onEnter"
          />
          <Button type="submit" variant="solid" :busy="sending">问</Button>
        </div>
      </form>
    </template>
  </Sheet>
</template>

<style scoped>
.empty {
  color: var(--ink2);
}
/* 只有一列且最小宽度是 0：选中的内容再长也不会把整个输入区撑得比面板宽（iPad 上字打到屏幕外面去） */
.composer {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 8px;
  width: 100%;
  min-width: 0;
}
.pending {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  font-size: 13px;
  line-height: 20px;
  color: var(--ink2);
}
/* 选中的内容最多显示两行，长公式、长网址也照样换行 */
.pending-text {
  flex: 1;
  min-width: 0;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  overflow-wrap: anywhere;
  padding-left: 8px;
  border-left: 3px solid var(--fill);
}
.pending-drop {
  flex: none;
  min-height: 32px;
  color: var(--ink2);
  text-decoration: underline;
}
.quick {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.chip {
  min-height: 32px;
  padding: 0 12px;
  border-radius: var(--r-pill);
  background: var(--fill);
  font-size: 14px;
}
.chip:disabled {
  opacity: 0.5;
}
.row {
  display: flex;
  align-items: flex-end;
  gap: 8px;
}
.input {
  flex: 1;
  min-width: 0;
  width: 100%;
  min-height: 44px;
  max-height: 160px;
  padding: 10px 12px;
  border-radius: var(--r-ctl);
  border: 1px solid var(--line);
  background: var(--bg);
  font-size: 16px;
  line-height: 24px;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  resize: vertical;
}
.input:focus-visible {
  outline: 2px solid var(--focus);
  outline-offset: 0;
  border-color: transparent;
}
</style>
