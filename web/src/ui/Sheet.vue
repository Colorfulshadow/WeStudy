<script setup lang="ts">
// 从右侧滑出的面板（课程设置、成员、错题、资料）。手机上从底部升起、几乎占满屏幕。
import { PhX } from '@phosphor-icons/vue'
import { DialogClose, DialogContent, DialogOverlay, DialogPortal, DialogRoot, DialogTitle } from 'reka-ui'

import { useSwipeToClose } from './swipeToClose'

const { title, wide = false } = defineProps<{
  title: string
  wide?: boolean
}>()

const open = defineModel<boolean>('open', { required: true })
const swipe = useSwipeToClose(() => (open.value = false))
</script>

<template>
  <DialogRoot v-model:open="open">
    <DialogPortal>
      <DialogOverlay class="ov-scrim" />
      <DialogContent
        class="ov-panel ov-side"
        :class="{ 'ov-side-wide': wide }"
        :style="swipe.style.value"
        :aria-describedby="undefined"
      >
        <header class="ov-head" v-on="swipe.handlers">
          <DialogTitle class="ov-title">{{ title }}</DialogTitle>
          <DialogClose class="icon-btn" aria-label="关闭"><PhX :size="20" /></DialogClose>
        </header>
        <div class="ov-body"><slot /></div>
        <footer v-if="$slots.footer" class="ov-foot"><slot name="footer" /></footer>
      </DialogContent>
    </DialogPortal>
  </DialogRoot>
</template>
