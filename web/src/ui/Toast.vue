<script setup lang="ts">
import { currentToast, dismissToast } from './toaster'

function runAction() {
  currentToast.value?.action?.run()
  dismissToast()
}
</script>

<template>
  <Transition name="toast">
    <div v-if="currentToast" :key="currentToast.id" class="toast" role="status">
      <span>{{ currentToast.text }}</span>
      <button v-if="currentToast.action" type="button" class="toast-action" @click="runAction">
        {{ currentToast.action.label }}
      </button>
    </div>
  </Transition>
</template>

<style scoped>
.toast {
  position: fixed;
  left: 50%;
  bottom: calc(var(--bottom) + 84px);
  z-index: 80;
  display: flex;
  align-items: center;
  gap: 12px;
  max-width: calc(100vw - 32px);
  padding: 10px 16px;
  border-radius: var(--r-pill);
  background: var(--ink);
  color: var(--on-solid);
  font-size: 14px;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.2);
  transform: translateX(-50%);
}
.toast-action {
  min-height: 28px;
  font-weight: 600;
  text-decoration: underline;
  text-underline-offset: 3px;
}
.toast-enter-active,
.toast-leave-active {
  transition:
    opacity 0.25s ease-out,
    transform 0.25s ease-out;
}
.toast-enter-from,
.toast-leave-to {
  opacity: 0;
  transform: translate(-50%, 8px);
}
</style>
