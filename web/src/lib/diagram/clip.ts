// 裁剪（屏幕坐标）：线条和填色只画在框里。

import { n, type Pt } from './common'

export type Box = { x0: number; y0: number; x1: number; y1: number }

/** Liang–Barsky：线段在框里的部分，没有就返回 null。 */
export function clipSegment(a: Pt, b: Pt, box: Box): [Pt, Pt] | null {
  const dx = b[0] - a[0]
  const dy = b[1] - a[1]
  let t0 = 0
  let t1 = 1
  const edges: [number, number][] = [
    [-dx, a[0] - box.x0],
    [dx, box.x1 - a[0]],
    [-dy, a[1] - box.y0],
    [dy, box.y1 - a[1]],
  ]
  for (const [p, q] of edges) {
    if (p === 0) {
      if (q < 0) return null
      continue
    }
    const r = q / p
    if (p < 0) t0 = Math.max(t0, r)
    else t1 = Math.min(t1, r)
    if (t0 > t1) return null
  }
  return [
    [a[0] + t0 * dx, a[1] + t0 * dy],
    [a[0] + t1 * dx, a[1] + t1 * dy],
  ]
}

/** Sutherland–Hodgman：多边形在框里的部分（用于填色）。 */
export function clipPolygon(points: Pt[], box: Box): Pt[] {
  const inside: [(p: Pt) => boolean, (a: Pt, b: Pt) => Pt][] = [
    [(p) => p[0] >= box.x0, (a, b) => at(a, b, (box.x0 - a[0]) / (b[0] - a[0]))],
    [(p) => p[0] <= box.x1, (a, b) => at(a, b, (box.x1 - a[0]) / (b[0] - a[0]))],
    [(p) => p[1] >= box.y0, (a, b) => at(a, b, (box.y0 - a[1]) / (b[1] - a[1]))],
    [(p) => p[1] <= box.y1, (a, b) => at(a, b, (box.y1 - a[1]) / (b[1] - a[1]))],
  ]
  function at(a: Pt, b: Pt, t: number): Pt {
    return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]
  }
  let result = points
  for (const [isIn, cross] of inside) {
    const next: Pt[] = []
    result.forEach((current, i) => {
      const previous = result[(i + result.length - 1) % result.length]!
      if (isIn(current)) {
        if (!isIn(previous)) next.push(cross(previous, current))
        next.push(current)
      } else if (isIn(previous)) {
        next.push(cross(previous, current))
      }
    })
    result = next
    if (!result.length) break
  }
  return result
}

/** 折线（null 表示断开）裁剪后的 path。 */
export function strokePath(points: (Pt | null)[], box: Box): string {
  let d = ''
  let last: Pt | null = null
  for (let i = 1; i < points.length; i += 1) {
    const a = points[i - 1]
    const b = points[i]
    if (!a || !b) continue
    const clipped = clipSegment(a, b, box)
    if (!clipped) continue
    const [from, to] = clipped
    if (!last || Math.abs(last[0] - from[0]) > 0.01 || Math.abs(last[1] - from[1]) > 0.01) {
      d += `M${n(from[0])} ${n(from[1])}`
    }
    d += `L${n(to[0])} ${n(to[1])}`
    last = to
  }
  return d
}

export function fillPath(points: Pt[]): string {
  if (points.length < 3) return ''
  return `M${points.map(([x, y]) => `${n(x)} ${n(y)}`).join('L')}Z`
}
