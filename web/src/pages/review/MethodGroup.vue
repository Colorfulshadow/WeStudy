<script setup lang="ts">
// 错题本里的一组：同一个方法下的错题。
import type { MethodGroupOut, MistakeOut } from '@/api/queries'
import RichText from '@/components/RichText.vue'
import VerdictMark from '@/components/VerdictMark.vue'
import { shortDate } from '@/lib/time'

const { group } = defineProps<{ group: MethodGroupOut }>()
const emit = defineEmits<{ open: [mistake: MistakeOut] }>()

/** “第12讲：定积分的换元法” → “第12讲” */
function lessonLabel(mistake: MistakeOut): string {
  const short = mistake.lesson_title.split(/[：:]/)[0]!.trim()
  return mistake.unit_idx === null ? short : `${short} · 第 ${mistake.unit_idx} 单元`
}
</script>

<template>
  <section class="group">
    <header class="group-head">
      <h2>{{ group.method || '没有归到方法' }}</h2>
      <span class="group-count num">{{ group.mistakes.length }} 题</span>
    </header>
    <ul>
      <li v-for="mistake in group.mistakes" :key="mistake.id">
        <button type="button" class="row" :class="{ mastered: mistake.mastered }" @click="emit('open', mistake)">
          <span class="mark">
            <VerdictMark :verdict="mistake.mastered ? 'correct' : mistake.last_verdict" :size="22" />
          </span>
          <span class="prompt"><RichText :source="mistake.prompt" inline /></span>
          <span class="where num">
            <span v-if="mistake.due" class="due">今天到期</span>
            <span v-else-if="mistake.mastered" class="state">已掌握</span>
            <span>{{ lessonLabel(mistake) }}</span>
            <span class="date">{{ shortDate(mistake.updated_at) }}</span>
          </span>
        </button>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.group {
  margin-bottom: 28px;
}
.group-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  padding-bottom: 6px;
  border-bottom: 1px solid var(--line);
}
.group-head h2 {
  font-size: 17px;
  line-height: 26px;
}
.group-count {
  flex: none;
  font-size: 13px;
  color: var(--ink2);
}
.row {
  display: grid;
  grid-template-columns: 32px minmax(0, 1fr) auto;
  align-items: center;
  gap: 10px;
  min-height: 52px;
  padding: 6px 8px;
  margin: 0 -8px;
  width: calc(100% + 16px);
  border-radius: 10px;
  text-align: left;
}
@media (hover: hover) {
  .row:hover {
    background: var(--side);
  }
}
.mark {
  display: grid;
  place-items: center;
}
.prompt {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 16px;
}
.where {
  display: flex;
  align-items: center;
  gap: 14px;
  font-size: 13px;
  color: var(--ink2);
  white-space: nowrap;
}
.date {
  width: 64px;
  text-align: right;
}
.due {
  color: var(--red);
  font-weight: 600;
}
.state {
  color: var(--ink3);
}
.mastered .prompt {
  color: var(--ink2);
}
@media (max-width: 599px) {
  .row {
    grid-template-columns: 32px minmax(0, 1fr);
    padding: 8px;
  }
  .where {
    grid-column: 2;
    gap: 10px;
  }
  .date {
    width: auto;
    margin-left: auto;
  }
}
</style>
