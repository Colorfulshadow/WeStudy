// 手机上的面板：按住标题栏往下拉可以关闭（Dialog 和 Sheet 共用）。
import { computed, shallowRef } from 'vue'

const CLOSE_AFTER = 96 // 拉过这么多像素就关闭
const PHONE = '(max-width: 599px)'

export function useSwipeToClose(close: () => void) {
  const offset = shallowRef(0)
  let startY = 0
  let pointer = -1

  function onPointerdown(event: PointerEvent) {
    if (event.pointerType === 'mouse' || !window.matchMedia(PHONE).matches) return
    if ((event.target as HTMLElement).closest('button')) return
    pointer = event.pointerId
    startY = event.clientY
  }
  function onPointermove(event: PointerEvent) {
    if (event.pointerId !== pointer) return
    offset.value = Math.max(0, event.clientY - startY)
  }
  function onPointerup(event: PointerEvent) {
    if (event.pointerId !== pointer) return
    pointer = -1
    const shouldClose = offset.value > CLOSE_AFTER
    offset.value = 0
    if (shouldClose) close()
  }

  const style = computed(() =>
    offset.value ? { transform: `translateY(${offset.value}px)`, transition: 'none' } : undefined,
  )

  return {
    style,
    handlers: {
      pointerdown: onPointerdown,
      pointermove: onPointermove,
      pointerup: onPointerup,
      pointercancel: onPointerup,
    },
  }
}
