<script setup lang="ts" generic="T extends string">
// 分段控件：几个选项里选一个，选中的那个下面有一块会滑动的底板。
// 键盘和焦点交给 Reka 的 Tabs：焦点在上面时按 ← → 直接切换。
import { TabsList, TabsRoot, TabsTrigger } from 'reka-ui'
import { computed, nextTick, useTemplateRef, watch } from 'vue'

const {
  options,
  label,
  size = 'md',
} = defineProps<{
  /** count：右上角的小数字（例如知识点的条数） */
  options: { value: T; label: string; count?: number; disabled?: boolean }[]
  /** 给读屏用的名字 */
  label: string
  size?: 'sm' | 'md'
}>()

const model = defineModel<T>({ required: true })

const index = computed(() =>
  Math.max(
    0,
    options.findIndex((option) => option.value === model.value),
  ),
)

function onUpdate(value: string | number) {
  model.value = value as T
}

// 选中项从外面变了（数字键、页内按钮、左右滑）而焦点正在这排标签上时，焦点跟到新选中的标签，
// 否则再按方向键会从旧标签的位置算起
const root = useTemplateRef('root')
watch(model, async () => {
  await nextTick()
  const element = (root.value as { $el?: HTMLElement } | null)?.$el
  if (!element?.contains(document.activeElement)) return
  element.querySelector<HTMLElement>('[role="tab"][aria-selected="true"]')?.focus({ preventScroll: true })
})
</script>

<template>
  <TabsRoot ref="root" :model-value="model" @update:model-value="onUpdate">
    <TabsList class="seg" :class="`seg-${size}`" :aria-label="label" :style="{ '--n': options.length, '--i': index }">
      <span class="seg-thumb" aria-hidden="true" />
      <TabsTrigger
        v-for="option in options"
        :key="option.value"
        class="seg-item"
        :value="option.value"
        :disabled="option.disabled"
      >
        {{ option.label }}<sup v-if="option.count" class="seg-count num">{{ option.count }}</sup>
      </TabsTrigger>
    </TabsList>
  </TabsRoot>
</template>

<style scoped>
.seg {
  position: relative;
  display: grid;
  grid-template-columns: repeat(var(--n), minmax(0, 1fr));
  height: 38px;
  padding: 3px;
  border-radius: var(--r-pill);
  background: var(--fill);
}
.seg-sm {
  height: 32px;
  padding: 2px;
}
.seg-thumb {
  position: absolute;
  top: 3px;
  bottom: 3px;
  left: 3px;
  width: calc((100% - 6px) / var(--n));
  border-radius: var(--r-pill);
  background: var(--thumb);
  box-shadow: var(--shadow);
  transform: translateX(calc(var(--i) * 100%));
  transition: transform 0.32s var(--ease-spring);
}
.seg-sm .seg-thumb {
  top: 2px;
  bottom: 2px;
  left: 2px;
  width: calc((100% - 4px) / var(--n));
}
.seg-item {
  position: relative;
  z-index: 1;
  padding: 0 14px;
  border-radius: var(--r-pill);
  font-size: 14px;
  font-weight: 500;
  color: var(--ink2);
  white-space: nowrap;
}
.seg-item[data-state='active'] {
  color: var(--ink);
  font-weight: 600;
}
.seg-count {
  margin-left: 2px;
  font-size: 11px;
  font-weight: 500;
  color: var(--ink3);
  vertical-align: 4px;
}
@media (max-width: 599px) {
  .seg-item {
    padding: 0 8px;
    font-size: 13px;
  }
  .seg-count {
    display: none;
  }
}
</style>
