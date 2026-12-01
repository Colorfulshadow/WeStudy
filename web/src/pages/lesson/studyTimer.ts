// “你用了多久”：只计算页面在前台、并且 2 分钟内有操作的时间。视频在播放也算有操作（课时页调 touch）。
import { onBeforeUnmount, onMounted } from 'vue'

const IDLE_AFTER = 120_000
const REPORT_EVERY = 30 // 攒够这么多秒报一次
const ACTIVITY = ['pointerdown', 'keydown', 'scroll', 'touchstart'] as const

export function useStudyTimer(report: (seconds: number) => void) {
  let lastActive = Date.now()
  let seconds = 0
  let timer = 0

  const touch = () => (lastActive = Date.now())
  const flush = () => {
    if (!seconds) return
    report(seconds)
    seconds = 0
  }
  const tick = () => {
    if (document.visibilityState !== 'visible' || Date.now() - lastActive > IDLE_AFTER) return
    seconds += 1
    if (seconds >= REPORT_EVERY) flush()
  }
  const onVisibility = () => {
    if (document.visibilityState === 'hidden') flush()
    else touch()
  }

  onMounted(() => {
    timer = window.setInterval(tick, 1000)
    ACTIVITY.forEach((name) => window.addEventListener(name, touch, { passive: true, capture: true }))
    document.addEventListener('visibilitychange', onVisibility)
  })
  onBeforeUnmount(() => {
    window.clearInterval(timer)
    ACTIVITY.forEach((name) => window.removeEventListener(name, touch, { capture: true }))
    document.removeEventListener('visibilitychange', onVisibility)
    flush()
  })

  return { touch }
}
