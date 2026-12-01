<script setup lang="ts">
import { computed } from 'vue'

const { value, size = 18 } = defineProps<{
  /** 0–1；不传表示进度未知（转圈） */
  value?: number
  size?: number
}>()

const R = 8
const LENGTH = 2 * Math.PI * R
const offset = computed(() => LENGTH * (1 - Math.min(1, Math.max(0, value ?? 0.25))))
</script>

<template>
  <svg
    class="ring"
    :class="{ 'ring-spin': value === undefined }"
    :width="size"
    :height="size"
    viewBox="0 0 20 20"
    aria-hidden="true"
  >
    <circle class="ring-track" cx="10" cy="10" :r="R" />
    <circle
      class="ring-value"
      cx="10"
      cy="10"
      :r="R"
      :stroke-dasharray="LENGTH"
      :stroke-dashoffset="offset"
    />
  </svg>
</template>

<style scoped>
.ring {
  flex: none;
  fill: none;
  stroke-width: 2.4;
  transform: rotate(-90deg);
}
.ring-track {
  stroke: var(--todo);
}
.ring-value {
  stroke: var(--ink);
  stroke-linecap: round;
  transition: stroke-dashoffset 0.3s linear;
}
.ring-spin {
  animation: ring-spin 0.9s linear infinite;
}
@keyframes ring-spin {
  to {
    transform: rotate(270deg);
  }
}
</style>
