// 时间的几种写法。纯函数，不依赖 Vue。

/** 视频里的时刻：4324000 → "1:12:04"；不到一小时 → "12:04" */
export function clock(ms: number): string {
  const total = Math.max(0, Math.floor(ms / 1000))
  const hours = Math.floor(total / 3600)
  const minutes = Math.floor((total % 3600) / 60)
  const seconds = total % 60
  const mm = String(minutes).padStart(hours ? 2 : 1, '0')
  const ss = String(seconds).padStart(2, '0')
  return hours ? `${hours}:${mm}:${ss}` : `${mm}:${ss}`
}

/** 估算的时长：80 分钟 → "1:20"；45 分钟 → "45 分钟" */
export function minutesLabel(minutes: number): string {
  const whole = Math.max(0, Math.round(minutes))
  if (whole < 60) return `${whole} 分钟`
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, '0')}`
}

/** 一段视频有多长（取整到分钟，至少 1 分钟）：1570000 → "26 分钟" */
export function spanMinutes(startMs: number, endMs: number): string {
  return `${Math.max(1, Math.round((endMs - startMs) / 60_000))} 分钟`
}

/** 日期：今年的只写月日，往年的带年份 */
export function shortDate(iso: string): string {
  const date = new Date(iso)
  const now = new Date()
  const monthDay = `${date.getMonth() + 1}月${date.getDate()}日`
  return date.getFullYear() === now.getFullYear() ? monthDay : `${date.getFullYear()}年${monthDay}`
}

/** 刻度上的字：只到分钟，"0:00"、"1:00"、"3:42" */
export function tickLabel(ms: number): string {
  const minutes = Math.floor(ms / 60_000)
  return `${Math.floor(minutes / 60)}:${String(minutes % 60).padStart(2, '0')}`
}

/** 刻度：按总时长挑一个合适的间隔，返回每个刻度的时刻（毫秒），包含 0 和结尾 */
export function ticks(durationMs: number): number[] {
  const minute = 60_000
  const steps = [5, 10, 15, 30, 60].map((m) => m * minute)
  const step = steps.find((s) => durationMs / s <= 5) ?? 60 * minute
  const marks: number[] = []
  for (let at = 0; at < durationMs - step * 0.4; at += step) marks.push(at)
  marks.push(durationMs)
  return marks
}
