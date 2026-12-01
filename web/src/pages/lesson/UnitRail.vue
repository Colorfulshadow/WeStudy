<script setup lang="ts">
// 单元列表：学过的单元后面是红笔记号，没学的显示预计学多久；重点、了解的单元标出来。
import type { UnitBrief } from '@/api/queries'
import VerdictMark from '@/components/VerdictMark.vue'
import { minutesLabel } from '@/lib/time'
import ProgressRing from '@/ui/ProgressRing.vue'

defineProps<{
  units: UnitBrief[]
  currentIdx: number
  /** 模型没配好时，等批改的题不转圈（配置后才会批改） */
  modelReady: boolean
}>()

const emit = defineEmits<{ select: [idx: number] }>()

const IMPORTANCE = { key: '重点', skim: '了解' } as const
</script>

<template>
  <nav class="rail" aria-label="单元">
    <p class="rail-h num">{{ units.length }} 个单元</p>
    <ol>
      <li v-for="unit in units" :key="unit.id">
        <button
          type="button"
          class="unit"
          :class="{ on: unit.idx === currentIdx, done: unit.learned }"
          :aria-current="unit.idx === currentIdx ? 'true' : undefined"
          :disabled="!unit.ready"
          @click="emit('select', unit.idx)"
        >
          <span class="n num">{{ unit.idx }}</span>
          <span class="t">{{ unit.title }}<span v-if="unit.importance" class="imp" :class="unit.importance">{{ IMPORTANCE[unit.importance] }}</span></span>
          <VerdictMark v-if="unit.verdict" :verdict="unit.verdict" :size="18" />
          <ProgressRing v-else-if="!unit.ready || (unit.grading && modelReady)" :size="14" />
          <span v-else-if="unit.learned" class="d">已学</span>
          <span v-else class="d num">{{ minutesLabel(unit.minutes) }}</span>
        </button>
      </li>
    </ol>
  </nav>
</template>

<style scoped>
.rail-h {
  margin: 0 0 8px 12px;
  font-size: 13px;
  font-weight: 500;
  color: var(--ink2);
}
.unit {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  min-height: 40px;
  padding: 0 10px 0 12px;
  border-radius: 10px;
  font-size: 14px;
  color: var(--ink2);
  text-align: left;
}
.unit.done {
  color: var(--ink);
}
.unit.on {
  background: var(--fill);
  color: var(--ink);
  font-weight: 600;
}
@media (hover: hover) {
  .unit:hover:not(.on):not(:disabled) {
    background: color-mix(in srgb, var(--fill) 55%, transparent);
  }
}
.n {
  flex: none;
  width: 16px;
  text-align: right;
  color: var(--ink3);
}
.t {
  flex: 1;
  min-width: 0;
}
.imp {
  margin-left: 6px;
  padding: 0 6px;
  border-radius: 99px;
  font-size: 11px;
  line-height: 18px;
  font-weight: 500;
  white-space: nowrap;
  vertical-align: 1px;
}
.imp.key {
  background: var(--ink);
  color: var(--on-solid);
}
.imp.skim {
  border: 1px solid var(--line);
  color: var(--ink3);
}
.d {
  flex: none;
  font-size: 12px;
  font-weight: 400;
  color: var(--ink3);
}
@media (pointer: coarse) {
  .unit {
    min-height: 44px;
  }
}
</style>
