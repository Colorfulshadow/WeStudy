<script setup lang="ts">
import { PhDotsThree } from '@phosphor-icons/vue'
import {
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuPortal,
  DropdownMenuRoot,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from 'reka-ui'
import type { Component } from 'vue'

export interface MenuItem {
  key: string
  label: string
  icon?: Component
  danger?: boolean
  disabled?: boolean
  /** 在这一项上面加一条分隔线 */
  divided?: boolean
}

const {
  items,
  label,
  align = 'end',
} = defineProps<{
  items: MenuItem[]
  /** 默认触发按钮（⋯）给读屏用的名字 */
  label: string
  align?: 'start' | 'end'
}>()

const emit = defineEmits<{ select: [key: string] }>()
</script>

<template>
  <DropdownMenuRoot>
    <DropdownMenuTrigger as-child>
      <slot>
        <button type="button" class="icon-btn" :aria-label="label"><PhDotsThree :size="22" weight="bold" /></button>
      </slot>
    </DropdownMenuTrigger>
    <DropdownMenuPortal>
      <DropdownMenuContent class="menu" :align="align" :side-offset="6" :collision-padding="8">
        <template v-for="item in items" :key="item.key">
          <DropdownMenuSeparator v-if="item.divided" class="menu-sep" />
          <DropdownMenuItem
            class="menu-item"
            :class="{ 'menu-danger': item.danger }"
            :disabled="item.disabled"
            @select="emit('select', item.key)"
          >
            <component :is="item.icon" v-if="item.icon" :size="18" />
            {{ item.label }}
          </DropdownMenuItem>
        </template>
      </DropdownMenuContent>
    </DropdownMenuPortal>
  </DropdownMenuRoot>
</template>

<!-- 不加 scoped：弹出的菜单被挪到 body 下面渲染，Vue 给本组件加的范围标记落在外层的定位容器上，
     落不到菜单这个框自己身上，带 scoped 的话框的背景、阴影、内边距都不生效（面板的样式放在
     base.css 里也是同一个原因）。类名都以 menu 开头，全站只有这里用。 -->
<style>
.menu {
  z-index: 60;
  min-width: 180px;
  padding: 6px;
  border-radius: var(--r-card);
  background: var(--bg);
  box-shadow: var(--shadow-pop);
  transform-origin: var(--reka-dropdown-menu-content-transform-origin);
  animation: menu-in 0.14s var(--ease-out);
}
.menu-item {
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: 40px;
  padding: 0 12px;
  border-radius: 8px;
  font-size: 15px;
  cursor: default;
  user-select: none;
}
.menu-item[data-highlighted] {
  background: var(--fill);
  outline: none;
}
.menu-item[data-disabled] {
  opacity: 0.35;
}
.menu-danger {
  color: var(--red);
}
.menu-sep {
  height: 1px;
  margin: 6px 0;
  background: var(--line);
}
@keyframes menu-in {
  from {
    opacity: 0;
    transform: scale(0.96);
  }
}
@media (pointer: coarse) {
  .menu-item {
    min-height: 44px;
  }
}
</style>
