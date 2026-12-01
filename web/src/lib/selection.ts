import { onBeforeUnmount, onMounted, shallowRef, type ShallowRef } from 'vue'

/** 选中的内容最多发这么多字给模型（和后端的上限一致） */
export const MAX_QUOTE = 2000

/** 选中的内容转成文字：公式还原成 LaTeX（lib/rich.ts 记在 data-tex 上），图换成“〔图〕”，空白合并。 */
export function quoteOf(range: Range): string {
  const fragment = range.cloneContents()
  fragment.querySelectorAll<HTMLElement>('[data-tex]').forEach((node) => {
    node.replaceWith(`$${node.dataset.tex ?? ''}$`)
  })
  // 只选到半个公式时没有 data-tex：只留看得见的那一半，不要 MathML 里重复的那份
  fragment.querySelectorAll('.katex-mathml').forEach((node) => node.remove())
  fragment.querySelectorAll('svg, figure').forEach((node) => node.replaceWith('〔图〕'))
  return (fragment.textContent ?? '').replace(/\s+/g, ' ').trim().slice(0, MAX_QUOTE)
}

export interface SelectionPoint {
  /** 选区最后一行的右下角（视口坐标） */
  x: number
  y: number
  /** 选区第一行的上沿：下面放不下时放到上面 */
  top: number
}

/**
 * 在 root 里选中文字时给出选中的内容和位置；选区不在 root 里、在输入框里、或者取消了选择，就清空。
 * 滚动时先收起，停下来再按新位置给出。
 */
export function useTextSelection(root: Readonly<ShallowRef<HTMLElement | null>>) {
  const quote = shallowRef('')
  const point = shallowRef<SelectionPoint | null>(null)
  let timer = 0

  function read() {
    const selection = document.getSelection()
    const container = root.value
    if (!selection || selection.isCollapsed || selection.rangeCount === 0 || !container) return clear()
    const range = selection.getRangeAt(0)
    const common = range.commonAncestorContainer
    const element = common instanceof Element ? common : common.parentElement
    if (!element || !container.contains(element) || element.closest('textarea, input, [contenteditable="true"]')) {
      return clear()
    }
    const text = quoteOf(range)
    if (!text) return clear()
    const rects = [...range.getClientRects()].filter((rect) => rect.width > 0 || rect.height > 0)
    const first = rects[0] ?? range.getBoundingClientRect()
    const last = rects.at(-1) ?? first
    quote.value = text
    point.value = { x: last.right, y: last.bottom, top: first.top }
  }

  function clear() {
    quote.value = ''
    point.value = null
  }

  function schedule() {
    window.clearTimeout(timer)
    timer = window.setTimeout(read, 150)
  }

  function onScroll() {
    point.value = null
    schedule()
  }

  onMounted(() => {
    document.addEventListener('selectionchange', schedule)
    window.addEventListener('scroll', onScroll, { passive: true, capture: true })
    window.addEventListener('resize', onScroll)
  })
  onBeforeUnmount(() => {
    window.clearTimeout(timer)
    document.removeEventListener('selectionchange', schedule)
    window.removeEventListener('scroll', onScroll, { capture: true })
    window.removeEventListener('resize', onScroll)
  })

  return { quote, point, clear }
}
