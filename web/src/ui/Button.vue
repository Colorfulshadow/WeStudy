<script setup lang="ts">
import { computed } from 'vue'
import { type RouteLocationRaw, RouterLink } from 'vue-router'

interface Props {
  /** 一页最多一个 solid；其余用 soft 或 text */
  variant?: 'solid' | 'soft' | 'text' | 'danger'
  size?: 'md' | 'lg'
  type?: 'button' | 'submit'
  to?: RouteLocationRaw
  disabled?: boolean
  busy?: boolean
  block?: boolean
}

const {
  variant = 'soft',
  size = 'md',
  type = 'button',
  to,
  disabled = false,
  busy = false,
  block = false,
} = defineProps<Props>()

const classes = computed(() => [
  'btn',
  `btn-${variant}`,
  { 'btn-lg': size === 'lg', 'btn-block': block, 'btn-busy': busy },
])
</script>

<template>
  <RouterLink v-if="to" :to="to" :class="classes"><slot /></RouterLink>
  <button
    v-else
    :type="type"
    :class="classes"
    :disabled="disabled || busy"
    :aria-busy="busy || undefined"
  >
    <slot />
  </button>
</template>

<style scoped>
.btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  min-height: 36px;
  padding: 0 16px;
  border-radius: var(--r-pill);
  font-size: 15px;
  font-weight: 500;
  white-space: nowrap;
  transition: transform var(--t-press);
}
.btn:active:not(:disabled) {
  transform: scale(0.97);
}
.btn-solid {
  background: var(--ink);
  color: var(--on-solid);
}
.btn-soft {
  background: var(--fill);
}
.btn-text {
  padding: 0 10px;
  color: var(--ink2);
}
.btn-danger {
  background: var(--red);
  color: #fff;
}
.btn-lg {
  min-height: 44px;
  padding: 0 20px;
}
.btn-block {
  display: flex;
  width: 100%;
}
.btn-busy {
  opacity: 0.6;
}
@media (pointer: coarse) {
  .btn {
    min-height: 44px;
  }
}
</style>
