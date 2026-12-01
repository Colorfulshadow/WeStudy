<script setup lang="ts">
// 到期重做：一次一题，提交 → 看评价 → 下一题；做完给一句小结。
import { computed, shallowRef, watch } from 'vue'

import { errorMessage } from '@/api/client'
import { fetchDue, keys, type MistakeFilter, type MistakeOut, queryClient } from '@/api/queries'
import PracticeCard from '@/components/PracticeCard.vue'
import type { Verdict } from '@/components/VerdictMark.vue'
import Button from '@/ui/Button.vue'
import Dialog from '@/ui/Dialog.vue'
import { toast } from '@/ui/toaster'

import { useVariant } from './useVariant'

const { filter } = defineProps<{ filter: Pick<MistakeFilter, 'course' | 'subject'> }>()
const open = defineModel<boolean>('open', { required: true })

// 打开时把今天到期的题取下来，做的过程中这份名单不变
const items = shallowRef<MistakeOut[]>([])
const index = shallowRef(0)
const verdicts = shallowRef(new Map<number, Verdict>())

watch(open, async (value) => {
  if (!value) return
  items.value = []
  index.value = 0
  verdicts.value = new Map()
  try {
    items.value = await fetchDue(filter)
  } catch (error) {
    toast(errorMessage(error))
    open.value = false
  }
})

const current = computed(() => items.value[index.value] ?? null)
const finished = computed(() => items.value.length > 0 && index.value >= items.value.length)
const { itemId, isVariant, swapping, swap, backToOriginal } = useVariant(() => current.value?.item_id ?? null)

const title = computed(() => {
  if (finished.value || !items.value.length) return '到期重做'
  return `到期重做 ${index.value + 1} / ${items.value.length}`
})
const where = computed(() => {
  const mistake = current.value
  if (!mistake) return ''
  return `${mistake.method} · ${mistake.course_name} ${mistake.lesson_title.split(/[：:]/)[0]!.trim()}`
})

function onGraded(verdict: Verdict) {
  const mistake = current.value
  if (!mistake) return
  verdicts.value = new Map(verdicts.value).set(mistake.id, verdict)
}

function next() {
  index.value += 1
  if (finished.value) void queryClient.invalidateQueries({ queryKey: keys.mistakes })
}

/** “今天的 5 题做完了 · 对 3 题 · 明天到期 2 题” */
const summary = computed(() => {
  const right = [...verdicts.value.values()].filter((verdict) => verdict === 'correct').length
  const again = verdicts.value.size - right
  const parts = [`今天的 ${items.value.length} 题做完了`, `对 ${right} 题`]
  if (again) parts.push(`明天到期 ${again} 题`)
  const waiting = items.value.length - verdicts.value.size
  if (waiting) parts.push(`${waiting} 题还在批改`)
  return parts.join(' · ')
})
</script>

<template>
  <Dialog v-model:open="open" :title="title" size="lg">
    <template v-if="current && itemId !== null">
      <p class="where">{{ where }}</p>
      <PracticeCard
        :key="itemId"
        :item-id="itemId"
        review
        :next-label="index + 1 < items.length ? '下一题 ›' : '完成'"
        @graded="onGraded"
        @next="next"
      >
        <template #extra-actions>
          <Button v-if="isVariant" variant="text" @click="backToOriginal">回到原题</Button>
          <Button variant="text" :busy="swapping" @click="swap">换一道同类题</Button>
        </template>
        <template #failed-actions>
          <Button variant="text" @click="backToOriginal">回到原题</Button>
          <Button variant="soft" :busy="swapping" @click="swap">再试一次</Button>
        </template>
      </PracticeCard>
    </template>
    <div v-else-if="finished" class="done">
      <p class="done-text num">{{ summary }}</p>
      <Button variant="solid" @click="open = false">好</Button>
    </div>
  </Dialog>
</template>

<style scoped>
.where {
  margin-bottom: 10px;
  font-size: 13px;
  color: var(--ink2);
}
.done {
  display: grid;
  justify-items: start;
  gap: 20px;
  padding: 40px 0;
}
.done-text {
  font-size: 20px;
  line-height: 28px;
  font-weight: 600;
}
</style>
