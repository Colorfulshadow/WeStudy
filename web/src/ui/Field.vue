<script setup lang="ts">
import { useId } from 'vue'

interface Props {
  label: string
  type?: 'text' | 'email' | 'password' | 'url' | 'number'
  placeholder?: string
  autocomplete?: string
  error?: string
  hint?: string
  required?: boolean
  disabled?: boolean
  /** 标签在左、输入框在右（设置页的分组表单） */
  inline?: boolean
  /** 提示已有的值（<datalist>） */
  suggestions?: string[]
  maxlength?: number
}

const {
  label,
  type = 'text',
  placeholder,
  autocomplete = 'off',
  error,
  hint,
  required = false,
  disabled = false,
  inline = false,
  suggestions,
  maxlength,
} = defineProps<Props>()

const model = defineModel<string>({ required: true })
const id = useId()
</script>

<template>
  <div class="field" :class="{ 'field-inline': inline }">
    <label class="field-label" :for="id">{{ label }}</label>
    <div class="field-control">
      <slot :id="id">
        <input
          :id="id"
          v-model="model"
          class="field-input"
          :type="type"
          :placeholder="placeholder"
          :autocomplete="autocomplete"
          :required="required"
          :disabled="disabled"
          :maxlength="maxlength"
          :list="suggestions ? `${id}-list` : undefined"
          :aria-invalid="error ? true : undefined"
          :aria-describedby="error || hint ? `${id}-note` : undefined"
        />
        <datalist v-if="suggestions" :id="`${id}-list`">
          <option v-for="item in suggestions" :key="item" :value="item" />
        </datalist>
      </slot>
      <p v-if="error" :id="`${id}-note`" class="field-note field-error" role="alert">{{ error }}</p>
      <p v-else-if="hint" :id="`${id}-note`" class="field-note">{{ hint }}</p>
    </div>
  </div>
</template>

<style scoped>
.field {
  display: grid;
  gap: 6px;
}
.field-inline {
  grid-template-columns: 96px minmax(0, 1fr);
  align-items: start;
  gap: 12px;
}
.field-inline .field-label {
  padding-top: 10px;
}
.field-label {
  font-size: 13px;
  color: var(--ink2);
}
.field-control {
  min-width: 0;
}
.field-input {
  width: 100%;
  min-height: 40px;
  padding: 0 12px;
  border-radius: var(--r-ctl);
  border: 1px solid var(--line);
  background: var(--bg);
  font-size: 15px;
  transition: border-color var(--t-fast);
}
.field-input::placeholder {
  color: var(--ink3);
}
.field-input:focus-visible {
  outline: 2px solid var(--focus);
  outline-offset: 0;
  border-color: transparent;
  border-radius: var(--r-ctl);
}
.field-input[aria-invalid='true'] {
  border-color: var(--red);
}
.field-note {
  margin-top: 6px;
  font-size: 13px;
  color: var(--ink2);
}
.field-error {
  color: var(--red);
}
@media (pointer: coarse) {
  .field-input {
    min-height: 44px;
    font-size: 16px; /* iOS 上小于 16px 的输入框聚焦时会放大页面 */
  }
}
@media (max-width: 599px) {
  .field-inline {
    grid-template-columns: minmax(0, 1fr);
    gap: 6px;
  }
  .field-inline .field-label {
    padding-top: 0;
  }
}
</style>
