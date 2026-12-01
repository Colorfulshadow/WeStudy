// 几种图共用的小工具：坐标类型、颜色、按 | 切分、点名变斜体、数字格式、箭头。

export type Pt = readonly [number, number]
export type Range = [number, number]

export type Color = 'c1' | 'c2' | 'c3' | 'c4' | 'gray' | 'ink'
export const PALETTE: Color[] = ['c1', 'c2', 'c3', 'c4']
export const COLOR_WORDS: Record<string, Color> = {
  blue: 'c1',
  orange: 'c2',
  green: 'c3',
  purple: 'c4',
  gray: 'gray',
  grey: 'gray',
  black: 'ink',
}

/** 按 | 切开，但公式 $…$ 里的 |x| 不切。 */
export function splitBars(line: string): string[] {
  const parts: string[] = []
  let current = ''
  let math = false
  for (let i = 0; i < line.length; i += 1) {
    const ch = line[i]!
    if (ch === '$' && line[i - 1] !== '\\') math = !math
    if (ch === '|' && !math) {
      parts.push(current.trim())
      current = ''
    } else {
      current += ch
    }
  }
  parts.push(current.trim())
  return parts
}

/** 按括号外面的逗号切开。 */
export function splitTop(text: string): string[] {
  const parts: string[] = []
  let depth = 0
  let current = ''
  for (const ch of text) {
    if ('([{'.includes(ch)) depth += 1
    if (')]}'.includes(ch)) depth -= 1
    if ((ch === ',' || ch === '，') && depth === 0) {
      parts.push(current.trim())
      current = ''
    } else {
      current += ch
    }
  }
  parts.push(current.trim())
  return parts
}

export const NAME = /^[A-Za-z][A-Za-z0-9_']*$/

/** 点名 A、P_0 按公式里的斜体显示。 */
export function asMath(label: string): string {
  return NAME.test(label) ? `$${label}$` : label
}

export function sampleRange(lo: number, hi: number, count: number): number[] {
  return Array.from({ length: count + 1 }, (_, i) => lo + ((hi - lo) * i) / count)
}

export const n = (v: number) => String(Math.round(v * 10) / 10)

export function unit(dx: number, dy: number): Pt {
  const length = Math.hypot(dx, dy) || 1
  return [dx / length, dy / length]
}

export const UP_RIGHT = unit(1, -1)
export function arrowHead(tip: Pt, toward: Pt, size: number): string {
  const [ux, uy] = toward
  const baseX = tip[0] - ux * size
  const baseY = tip[1] - uy * size
  const half = size * 0.42
  return `M${n(tip[0])} ${n(tip[1])}L${n(baseX - uy * half)} ${n(baseY + ux * half)}L${n(baseX + uy * half)} ${n(baseY - ux * half)}Z`
}

export function escapeHtml(text: string): string {
  return text.replace(/[&<>"]/g, (ch) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[ch]!)
}

/** 从 a 到 b 均匀取点（标注避让线条用）。 */
export function along(a: Pt, b: Pt, count: number): Pt[] {
  return sampleRange(0, 1, count).map((t): Pt => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t])
}
