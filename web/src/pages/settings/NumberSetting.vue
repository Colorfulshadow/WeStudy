<script setup lang="ts">
// 一个数字设置项：改完（失去焦点或按回车）就交给上层保存；填得不对就恢复原值。
import { shallowRef, useId, watch } from 'vue'

const {
  label,
  value,
  min = 0,
  max = Number.MAX_SAFE_INTEGER,
  step = 1,
  hint,
} = defineProps<{
  label: string
  value: number
  min?: number
  max?: number
  step?: number
  hint?: string
}>()

const emit = defineEmits<{ commit: [value: number] }>()

const id = useId()
// type="number" 的输入框，v-model 给回来的可能是数字，也可能是（没填完时的）字符串
const text = shallowRef<string | number>(value)
watch(
  () => value,
  (next) => (text.value = next),
)

function commit() {
  const raw = String(text.value).trim()
  const next = Number(raw)
  if (raw === '' || !Number.isFinite(next) || next < min || next > max) {
    text.value = value
    return
  }
  if (next !== value) emit('commit', next)
}
</script>

<template>
  <div class="number">
    <label class="number-label" :for="id">{{ label }}</label>
    <input
      :id="id"
      v-model="text"
      class="number-input num"
      type="number"
      inputmode="decimal"
      :min="min"
      :max="max"
      :step="step"
      :aria-describedby="hint ? `${id}-hint` : undefined"
      @change="commit"
    />
    <span v-if="hint" :id="`${id}-hint`" class="number-hint">{{ hint }}</span>
  </div>
</template>

<style scoped>
.number {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 44px;
}
.number-label {
  flex: none;
  width: 96px;
  font-size: 13px;
  color: var(--ink2);
}
.number-input {
  width: 132px;
  min-height: 40px;
  padding: 0 12px;
  border-radius: var(--r-ctl);
  border: 1px solid var(--line);
  background: var(--bg);
  font-size: 15px;
}
.number-input:focus-visible {
  outline: 2px solid var(--focus);
  outline-offset: 0;
  border-color: transparent;
  border-radius: var(--r-ctl);
}
.number-hint {
  min-width: 0;
  font-size: 13px;
  color: var(--ink2);
}
@media (pointer: coarse) {
  .number-input {
    min-height: 44px;
    font-size: 16px;
  }
}
@media (max-width: 599px) {
  .number {
    flex-wrap: wrap;
    gap: 4px 12px;
  }
  .number-label {
    width: 72px;
  }
  .number-hint {
    flex-basis: 100%;
    padding-left: 84px;
  }
}
</style>
