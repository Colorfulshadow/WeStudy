<script setup lang="ts">
// 红笔判定：对 / 半对 / 错。三个手写笔画，不用图标库；靠形状区分，不只靠颜色。
import { computed } from 'vue'

export type Verdict = 'correct' | 'partial' | 'wrong'

const {
  verdict,
  size = 22,
  animated = false,
} = defineProps<{
  verdict: Verdict
  size?: number
  /** 像红笔当场画出来（提交后的判定用） */
  animated?: boolean
}>()

const STROKES: Record<Verdict, string[]> = {
  correct: ['M4 13.5c2 1.6 3.6 3.4 5 5.5 3.2-5.6 6.9-10 11.5-14'],
  partial: ['M4 13.5c2 1.6 3.6 3.4 5 5.5 3.2-5.6 6.9-10 11.5-14', 'M11.5 8.5l5.5 5'],
  wrong: ['M5.5 5.5c4.2 3.8 8.3 8 12.5 13', 'M18.5 5c-4.2 4.3-8.4 8.8-13 14'],
}
const LABELS: Record<Verdict, string> = { correct: '对', partial: '半对', wrong: '错' }

const strokes = computed(() => STROKES[verdict])
</script>

<template>
  <svg
    class="mark"
    :class="{ 'mark-draw': animated }"
    :width="size"
    :height="size"
    viewBox="0 0 24 24"
    role="img"
    :aria-label="LABELS[verdict]"
  >
    <path v-for="(d, index) in strokes" :key="index" :d="d" :style="{ animationDelay: `${0.05 + index * 0.27}s` }" />
  </svg>
</template>

<style scoped>
.mark {
  flex: none;
  fill: none;
  stroke: var(--red);
  stroke-width: 2.4;
  stroke-linecap: round;
  stroke-linejoin: round;
}
.mark-draw path {
  stroke-dasharray: 60;
  stroke-dashoffset: 60;
  animation: mark-draw 0.3s ease-out forwards;
}
@keyframes mark-draw {
  to {
    stroke-dashoffset: 0;
  }
}
@media (prefers-reduced-motion: reduce) {
  .mark-draw path {
    stroke-dashoffset: 0;
    animation: none;
  }
}
</style>
