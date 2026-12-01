// ```gantt 代码块 → 时间轴上的条形：进程调度的甘特图、指令流水线的时空图。
// 一行一个对象：`P1: 0-3, 7-9`；段后面可以写字：`I1: 0-1 IF, 1-2 ID`。时间是数（时刻、时钟周期），不是日期——
// Mermaid 的甘特图按日期算，用来画调度时起点会算错。

import { n, PALETTE, type Color } from './common'
import { estimateSize, figureHtml, place, type Pending } from './labels'

interface Segment {
  start: number
  end: number
  text: string
}

export interface GanttRow {
  name: string
  segments: Segment[]
}

const SEGMENT = /^(-?\d+(?:\.\d+)?)\s*(?:-|–|~|\.\.|到)\s*(-?\d+(?:\.\d+)?)\s*(.*)$/

/** 解析；一段都没有时返回 null。 */
export function parseGantt(source: string): GanttRow[] | null {
  const rows: GanttRow[] = []
  for (const raw of source.split('\n')) {
    const line = raw.trim()
    if (!line || line.startsWith('#') || line.startsWith('//')) continue
    const colon = line.search(/[:：]/)
    if (colon <= 0) continue
    const segments: Segment[] = []
    for (const part of line.slice(colon + 1).split(/[,，;；]/)) {
      const match = SEGMENT.exec(part.trim())
      if (!match) continue
      const start = Number(match[1])
      const end = Number(match[2])
      if (end > start) segments.push({ start, end, text: match[3]!.trim() })
    }
    if (segments.length) rows.push({ name: line.slice(0, colon).trim(), segments })
  }
  return rows.length ? rows : null
}

const W = 480
const ROW = 32
const BAR = 22

function tickStep(span: number): number {
  const raw = span / 12
  if (raw <= 1) return 1
  const magnitude = 10 ** Math.floor(Math.log10(raw))
  return ([1, 2, 5, 10].find((m) => m * magnitude >= raw) ?? 10) * magnitude
}

export function renderGantt(source: string, renderLabel: (text: string) => string): string | null {
  const rows = parseGantt(source)
  if (!rows) return null
  const all = rows.flatMap((row) => row.segments)
  const lo = Math.min(0, ...all.map((s) => s.start))
  const hi = Math.max(...all.map((s) => s.end))
  const gutter = Math.min(140, Math.max(...rows.map((row) => estimateSize(row.name)[0])) + 16)
  const left = gutter
  const right = W - 16
  const top = 8
  const bottom = top + rows.length * ROW
  const height = bottom + 30
  const sx = (t: number) => left + ((t - lo) / (hi - lo)) * (right - left)

  // 段上写了字（IF、ID……）就按字分颜色，同一个阶段同一种颜色；没写字就按行分颜色
  const byText = all.some((s) => s.text)
  const colors = new Map<string, Color>()
  const colorOf = (key: string): Color => {
    if (!colors.has(key)) colors.set(key, PALETTE[colors.size % PALETTE.length]!)
    return colors.get(key)!
  }

  const svg: string[] = []
  const labels: Pending[] = []
  const step = tickStep(hi - lo)
  let grid = ''
  for (let t = Math.ceil(lo / step) * step; t <= hi + 1e-9; t += step) {
    const x = sx(t)
    grid += `M${n(x)} ${top}V${bottom + 4}`
    labels.push({ text: String(Number(t.toPrecision(10))), className: 'plot-num', spots: [{ at: [x, bottom + 4], toward: [0, 1] }] })
  }
  svg.push(`<path class="plot-grid" d="${grid}"/>`)
  svg.push(`<path class="plot-axis" d="M${left} ${bottom}H${right}"/>`)
  rows.forEach((row, i) => {
    const middle = top + i * ROW + ROW / 2
    labels.push({ text: row.name, className: 'gantt-name', spots: [{ at: [8, middle], toward: [1, 0] }] })
    for (const segment of row.segments) {
      const x0 = sx(segment.start)
      const x1 = sx(segment.end)
      const color = colorOf(byText ? segment.text || '·' : row.name)
      svg.push(
        `<rect class="gantt-bar ${color}" x="${n(x0 + 1)}" y="${n(middle - BAR / 2)}" width="${n(Math.max(1, x1 - x0 - 2))}" height="${BAR}" rx="4"/>`,
      )
      if (segment.text) {
        labels.push({ text: segment.text, className: 'gantt-text', spots: [{ at: [(x0 + x1) / 2, middle], toward: null }] })
      }
    }
  })
  return figureHtml({
    kind: 'gantt',
    width: W,
    height,
    svg: svg.join(''),
    labels: place(labels, [], [-1e6, -1e6, 1e6, 1e6], renderLabel),
    maxWidth: W,
    scaleText: true,
  })
}
