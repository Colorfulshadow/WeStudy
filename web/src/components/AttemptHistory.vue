<script setup lang="ts">
// 之前的作答：日期、红笔判定、写了什么、评价。做题卡片里折叠着，错题面板里展开。
import type { AttemptOut } from '@/api/queries'
import { shortDate } from '@/lib/time'

import RichText from './RichText.vue'
import VerdictMark, { type Verdict } from './VerdictMark.vue'

const { attempts, open = false } = defineProps<{
  attempts: AttemptOut[]
  /** 直接展开（错题面板） */
  open?: boolean
}>()

const MODES: Record<AttemptOut['mode'], string> = { hand: '手写', type: '打字', photo: '拍照' }

function answer(attempt: AttemptOut): string {
  const what = attempt.mode === 'type' ? attempt.text : `${MODES[attempt.mode]} ${attempt.image_count} 页`
  return attempt.previous_id ? `接着改 · ${what}` : what
}
</script>

<template>
  <details v-if="attempts.length" class="history" :open="open">
    <summary class="num">之前的 {{ attempts.length }} 次作答</summary>
    <ol>
      <li v-for="attempt in attempts" :key="attempt.id">
        <span class="history-date num">{{ shortDate(attempt.created_at) }}</span>
        <div class="history-main">
          <p class="history-answer">{{ answer(attempt) }}</p>
          <RichText v-if="attempt.change" class="history-comment" :source="attempt.change" />
          <RichText v-if="attempt.comment" class="history-comment" :source="attempt.comment" />
        </div>
        <VerdictMark v-if="attempt.status === 'graded' && attempt.verdict" :verdict="attempt.verdict as Verdict" :size="20" />
        <span v-else class="history-pending">{{ attempt.status === 'grading' ? '等批改' : '没批改' }}</span>
      </li>
    </ol>
  </details>
</template>

<style scoped>
.history {
  margin-top: 16px;
  font-size: 14px;
  color: var(--ink2);
}
.history summary {
  min-height: 36px;
  display: flex;
  align-items: center;
  cursor: pointer;
}
.history li {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 8px 0;
  border-top: 1px solid var(--line);
}
.history-date {
  flex: none;
  width: 64px;
}
.history-main {
  flex: 1;
  min-width: 0;
  display: grid;
  gap: 2px;
}
.history-answer {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.history-comment {
  color: var(--ink);
}
.history-pending {
  flex: none;
  font-size: 13px;
  color: var(--ink3);
}
</style>
