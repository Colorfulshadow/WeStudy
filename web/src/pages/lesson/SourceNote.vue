<script setup lang="ts">
// 页边的来源，像讲义的旁注：老师讲到这里的时刻、匹配到的资料页。正文干净，来源仍然一眼可见。
import { PhPlay } from '@phosphor-icons/vue'
import { computed } from 'vue'

import type { PageRef } from '@/api/queries'
import { clock } from '@/lib/time'

const { sourceMs, pages = [] } = defineProps<{
  sourceMs?: number | null
  pages?: PageRef[]
}>()

const emit = defineEmits<{
  /** 从这一刻看老师原话 */
  play: [ms: number, origin: HTMLElement]
  openPage: [page: PageRef]
}>()

/** 同一份资料里连着的页合成一个标签：P.126–128 */
const pageChips = computed(() => {
  const chips: { first: PageRef; label: string }[] = []
  const byDocument = new Map<number, PageRef[]>()
  for (const page of pages) byDocument.set(page.document_id, [...(byDocument.get(page.document_id) ?? []), page])
  for (const list of byDocument.values()) {
    const sorted = [...list].sort((a, b) => a.page_no - b.page_no)
    const first = sorted[0]!
    const last = sorted.at(-1)!
    const range = first.page_no === last.page_no ? `${first.page_no}` : `${first.page_no}–${last.page_no}`
    chips.push({ first, label: `资料 P.${range}` })
  }
  return chips
})
</script>

<template>
  <aside v-if="sourceMs != null || pageChips.length" class="note">
    <button
      v-if="sourceMs != null"
      type="button"
      class="chip num"
      :aria-label="`看老师讲这一段，从 ${clock(sourceMs)} 开始播放`"
      @click="emit('play', sourceMs, $event.currentTarget as HTMLElement)"
    >
      <PhPlay :size="10" weight="fill" />{{ clock(sourceMs) }}
    </button>
    <button
      v-for="chip in pageChips"
      :key="chip.first.document_id"
      type="button"
      class="chip num"
      :title="chip.first.document_title"
      @click="emit('openPage', chip.first)"
    >
      {{ chip.label }}
    </button>
  </aside>
  <span v-else />
</template>

<style scoped>
.note {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
  padding-top: 2px;
}
.chip {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 28px;
  padding: 0 10px;
  border-radius: var(--r-pill);
  border: 1px solid var(--line);
  font-size: 13px;
  color: var(--ink2);
  white-space: nowrap;
}
/* 看起来是 28px 高的小胶囊，点击区上下各多出 8px */
.chip::after {
  content: '';
  position: absolute;
  inset: -8px -4px;
}
@container unit (max-width: 839px) {
  /* 没有页边一栏时（窄屏、并排），来源变成段落末尾的一排小胶囊 */
  .note {
    flex-direction: row;
    flex-wrap: wrap;
    margin-top: 6px;
  }
}
</style>
