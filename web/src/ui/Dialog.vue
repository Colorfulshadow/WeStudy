<script setup lang="ts">
// 居中的面板（上传、到期重做、删除确认）。手机上从底部升起、几乎占满屏幕。
import { PhX } from '@phosphor-icons/vue'
import { DialogClose, DialogContent, DialogOverlay, DialogPortal, DialogRoot, DialogTitle } from 'reka-ui'

import { useSwipeToClose } from './swipeToClose'

const { title, size = 'md' } = defineProps<{
  title: string
  size?: 'sm' | 'md' | 'lg'
}>()

const open = defineModel<boolean>('open', { required: true })
const swipe = useSwipeToClose(() => (open.value = false))
</script>

<template>
  <DialogRoot v-model:open="open">
    <DialogPortal>
      <DialogOverlay class="ov-scrim" />
      <DialogContent
        class="ov-panel ov-center"
        :class="`ov-${size}`"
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
