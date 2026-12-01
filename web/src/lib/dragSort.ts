// 拖动把手调整列表顺序（课时列表的“调整顺序”、上传面板的文件列表）。
// 用指针事件，鼠标、手指、手写笔都一样；把手聚焦时按 ↑ ↓ 也能移动。
import { type Ref, onBeforeUnmount, shallowRef } from 'vue'

export function useDragSort<T>(items: Ref<T[]>) {
  /** 正在拖的那一行现在排在第几（没在拖时是 null） */
  const dragging = shallowRef<number | null>(null)

  let startY = 0
  let rowHeight = 1
  let origin = 0

  function move(from: number, to: number) {
    if (to < 0 || to >= items.value.length || to === from) return
    const next = [...items.value]
    const [item] = next.splice(from, 1)
    next.splice(to, 0, item!)
    items.value = next
  }

  function onMove(event: PointerEvent) {
    if (dragging.value === null) return
    const shift = Math.round((event.clientY - startY) / rowHeight)
    const target = Math.min(items.value.length - 1, Math.max(0, origin + shift))
    if (target !== dragging.value) {
      move(dragging.value, target)
      dragging.value = target
    }
  }

  function stop() {
    dragging.value = null
    window.removeEventListener('pointermove', onMove)
    window.removeEventListener('pointerup', stop)
    window.removeEventListener('pointercancel', stop)
  }

  /** 在把手上按下：@pointerdown="sort.start($event, index)"。行元素要带 data-sort-row。 */
  function start(event: PointerEvent, index: number) {
    if (event.pointerType === 'mouse' && event.button !== 0) return
    const row = (event.currentTarget as HTMLElement).closest<HTMLElement>('[data-sort-row]')
    if (!row) return
    event.preventDefault()
    rowHeight = Math.max(1, row.offsetHeight)
    startY = event.clientY
    origin = index
    dragging.value = index
    // 监听 window 而不是捕获指针：行在列表里换位置时，元素会被移动，指针捕获会丢
    window.addEventListener('pointermove', onMove)
    window.addEventListener('pointerup', stop)
    window.addEventListener('pointercancel', stop)
  }

  /** 键盘：@keydown.up.prevent="sort.nudge(index, -1)" */
  function nudge(index: number, delta: -1 | 1) {
    move(index, index + delta)
  }

  onBeforeUnmount(stop)

  return { dragging, start, nudge }
}
