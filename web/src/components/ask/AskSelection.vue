<script setup lang="ts">
// 选中单元里的一段文字，旁边浮出「问」，点了打开提问面板。平时什么都不显示。
import { PhChatCircleText } from '@phosphor-icons/vue'
import { computed, shallowRef, useTemplateRef, watch } from 'vue'

import { useTextSelection } from '@/lib/selection'

import AskSheet from './AskSheet.vue'

const { unitId } = defineProps<{ unitId: number }>()
/** 提问面板开着没有：外面的“问过 n 次”也能打开它 */
const open = defineModel<boolean>('open', { default: false })

const CHIP_WIDTH = 64
const CHIP_HEIGHT = 44
const GAP = 8

const root = useTemplateRef<HTMLElement>('root')
const { quote, point, clear } = useTextSelection(root)
/** 点「问」那一刻选中的内容 */
const asked = shallowRef('')

// 放在选区最后一行的下面，放不下就放到选区上面；左右不出屏幕
const chipStyle = computed(() => {
  const at = point.value
  if (!at || open.value) return null
  const left = Math.min(Math.max(at.x - CHIP_WIDTH / 2, GAP), window.innerWidth - CHIP_WIDTH - GAP)
  const below = at.y + GAP
  const top = below + CHIP_HEIGHT > window.innerHeight - GAP ? Math.max(at.top - CHIP_HEIGHT - GAP, GAP) : below
  return { left: `${left}px`, top: `${top}px` }
})

function ask() {
  asked.value = quote.value
  clear()
  document.getSelection()?.removeAllRanges()
  open.value = true
}

watch(open, (value) => {
  if (!value) asked.value = ''
})
</script>

<template>
  <div ref="root" class="ask-scope"><slot /></div>
  <Teleport to="body">
    <button v-if="chipStyle" type="button" class="ask-chip" :style="chipStyle" @pointerdown.prevent @click="ask">
      <PhChatCircleText :size="18" weight="bold" />问
    </button>
  </Teleport>
  <AskSheet v-model:open="open" :unit-id="unitId" :quote="asked" />
</template>

<style scoped>
.ask-scope {
  min-width: 0;
}
.ask-chip {
  position: fixed;
  z-index: 45; /* 盖在内容上，在面板（50）下面 */
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  width: 64px;
  height: 44px;
  border-radius: var(--r-pill);
  background: var(--ink);
  color: var(--bg);
  font-size: 15px;
  font-weight: 600;
  box-shadow: var(--shadow-pop);
}
</style>
