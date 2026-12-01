// 手写铺满：作答时题卡离开页面，铺满整个屏幕——题目留在上面一条，下面全是纸。
// 每台设备记住自己的选择（平板默认铺满）。进出时从题卡在页面上的位置展开、收回（clip-path，纸的大小一步到位，
// 笔迹只按新的宽度重画一次）。题卡搬到 <body> 下面靠 Teleport，组件和笔迹都不重建。
import { nextTick, onBeforeUnmount, onMounted, readonly, shallowRef, watch } from 'vue'

const KEY = 'westudy.writingFocus'
const FULL = 'inset(0px 0px 0px 0px round 0px)'

function readWanted(): boolean {
  try {
    const saved = localStorage.getItem(KEY)
    if (saved === '1' || saved === '0') return saved === '1'
  } catch {
    // 读不了本机偏好就按设备猜
  }
  // 平板（触屏、短边 ≥ 600）默认铺满；手机和电脑默认不铺
  return window.matchMedia('(pointer: coarse)').matches && Math.min(screen.width, screen.height) >= 600
}

/** 屏幕上的一个矩形 → 只露出这一块的 clip-path（超出屏幕的部分截掉） */
function insetOf(box: DOMRect): string {
  const width = window.innerWidth
  const height = window.innerHeight
  const top = Math.min(Math.max(box.top, 0), height)
  const left = Math.min(Math.max(box.left, 0), width)
  const right = Math.min(Math.max(width - box.right, 0), width - left)
  const bottom = Math.min(Math.max(height - box.bottom, 0), height - top)
  return `inset(${top}px ${right}px ${bottom}px ${left}px round 16px)`
}

/**
 * @param allowed 现在能不能铺满（课时页上作答、手写、地方够大）
 * @param anchor 题卡在页面上的位置（题卡搬走以后它还占着原来的地方）
 * @param layer 题卡本身（铺满时搬到 body 下面）
 */
export function useWritingFocus(
  allowed: () => boolean,
  anchor: () => HTMLElement | null,
  layer: () => HTMLElement | null,
) {
  /** 这台设备上想不想铺满 */
  const wanted = shallowRef(readWanted())
  /** 题卡现在在铺满的那一层里 */
  const on = shallowRef(false)
  /** 题卡所在的页面显示着（切到视频视图时学习视图被藏起来，铺满的那一层也要跟着收回去） */
  const shown = shallowRef(true)
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)')
  let running: Animation | null = null

  function remember(value: boolean) {
    wanted.value = value
    try {
      localStorage.setItem(KEY, value ? '1' : '0')
    } catch {
      // 记不住只影响下一次
    }
  }

  /** 铺满时后面的页面不跟着滚 */
  function lockPage(lock: boolean) {
    document.documentElement.style.overflow = lock ? 'hidden' : ''
  }

  async function enter() {
    running?.cancel()
    const from = anchor()?.getBoundingClientRect()
    on.value = true
    lockPage(true)
    await nextTick()
    const element = layer()
    if (!element || !from?.height || reduced.matches) return
    running = element.animate([{ clipPath: insetOf(from) }, { clipPath: FULL }], {
      duration: 320,
      easing: 'cubic-bezier(0.2, 0.8, 0.2, 1)',
    })
  }

  /** animated：自己点了“收起”，收回到页面上原来的位置；交了、换了作答方式这些直接回去 */
  async function leave(animated: boolean) {
    running?.cancel()
    const element = layer()
    const to = anchor()?.getBoundingClientRect()
    if (animated && element && to?.height && !reduced.matches) {
      const animation = element.animate([{ clipPath: FULL }, { clipPath: insetOf(to) }], {
        duration: 220,
        easing: 'cubic-bezier(0.4, 0, 1, 1)',
        fill: 'forwards',
      })
      running = animation
      try {
        await animation.finished
      } catch {
        return // 收到一半又铺满了
      }
      animation.cancel() // 和搬回页面在同一帧里：搬回去以后不再带着这个裁切
    }
    on.value = false
    lockPage(false)
  }

  watch(
    () => wanted.value && shown.value && allowed(),
    (target) => {
      if (target && !on.value) void enter()
      else if (!target && on.value) void leave(!wanted.value)
    },
    { immediate: true },
  )

  function onKeydown(event: KeyboardEvent) {
    if (event.key !== 'Escape' || !on.value || event.defaultPrevented) return
    if (document.querySelector('[role="dialog"]')) return // 先关上面的面板
    remember(false)
  }

  // 题卡在页面上的那块藏起来（display: none）时 ResizeObserver 会报一次大小变成 0
  const observer = new ResizeObserver(([entry]) => {
    shown.value = !entry || entry.target.getClientRects().length > 0
  })
  watch(
    anchor,
    (element, before) => {
      if (before) observer.unobserve(before)
      if (element) observer.observe(element)
      else shown.value = true
    },
    { flush: 'post' },
  )
  onMounted(() => document.addEventListener('keydown', onKeydown))
  onBeforeUnmount(() => {
    document.removeEventListener('keydown', onKeydown)
    observer.disconnect()
    running?.cancel()
    if (on.value) lockPage(false)
  })

  return {
    /** 题卡现在铺满着 */
    on: readonly(on),
    open: () => remember(true),
    close: () => remember(false),
  }
}
