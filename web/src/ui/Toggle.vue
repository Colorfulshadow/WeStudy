<script setup lang="ts">
import { SwitchRoot, SwitchThumb } from 'reka-ui'
import { useId } from 'vue'

const { label, hint, disabled = false } = defineProps<{
  label: string
  hint?: string
  disabled?: boolean
}>()

const model = defineModel<boolean>({ required: true })
const id = useId()
</script>

<template>
  <div class="toggle">
    <label class="toggle-text" :for="id">
      <span class="toggle-label">{{ label }}</span>
      <span v-if="hint" class="toggle-hint">{{ hint }}</span>
    </label>
    <SwitchRoot :id="id" v-model="model" class="toggle-root" :disabled="disabled">
      <SwitchThumb class="toggle-thumb" />
    </SwitchRoot>
  </div>
</template>

<style scoped>
.toggle {
  display: flex;
  align-items: center;
  gap: 16px;
  min-height: 44px;
}
.toggle-text {
  flex: 1;
  min-width: 0;
  display: grid;
  gap: 2px;
}
.toggle-label {
  font-size: 15px;
}
.toggle-hint {
  font-size: 13px;
  color: var(--ink2);
}
.toggle-root {
  position: relative;
  flex: none;
  width: 46px;
  height: 28px;
  border-radius: var(--r-pill);
  background: var(--todo);
  transition: background var(--t-fast);
}
.toggle-root[data-state='checked'] {
  background: var(--ink);
}
.toggle-thumb {
  display: block;
  width: 24px;
  height: 24px;
  margin: 2px;
  border-radius: 50%;
  background: #fff;
  box-shadow: var(--shadow);
  transition: transform 0.2s var(--ease-spring);
}
.toggle-thumb[data-state='checked'] {
  transform: translateX(18px);
  background: var(--on-solid);
}
</style>
