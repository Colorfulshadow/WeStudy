// 标注（文字、公式）叠在 SVG 上面的 HTML 里：估大小、挑位置、生成外框。

import { n, type Pt } from './common'

/** 标注放在锚点的哪个方向（屏幕坐标的单位向量）；null 是居中。 */
export interface Spot {
  at: Pt
  toward: Pt | null
}

export interface Label extends Spot {
  html: string
  className: string
}

export interface Pending {
  text: string
  className: string
  /** 按偏好排好的候选位置，挑和别的标注、线条重叠最少的那个 */
  spots: Spot[]
}

export const GAP = 6

/** 八个方向，离 preferred 越近越靠前。 */
export function around(preferred: Pt): Pt[] {
  const base = Math.atan2(preferred[1], preferred[0])
  return [0, 1, -1, 2, -2, 3, -3, 4].map((k): Pt => [Math.cos(base + (k * Math.PI) / 4), Math.sin(base + (k * Math.PI) / 4)])
}

/** 粗估标注的大小（屏幕单位）：中文一个字约 15，其余约 8.5；带分式的更高。 */
export function estimateSize(text: string): Pt {
  const plain = text
    .replace(/\$/g, '')
    .replace(/\\d?frac/g, '')
    .replace(/\\[a-zA-Z]+/g, 'x')
    .replace(/[{}^_\\ ]/g, '')
  // 中日韩文字和全角符号
  const width = [...plain].reduce((sum, ch) => sum + (/[\u3000-\u9fff\uff00-\uffef]/.test(ch) ? 15 : 8.5), 0)
  const fraction = /\\d?frac/.test(text)
  return [fraction ? width * 0.65 + 6 : width + 4, fraction ? 32 : /[\^_]/.test(text) ? 22 : 19]
}

export type Rect = [x0: number, y0: number, x1: number, y1: number]

export function rectOf({ at, toward }: Spot, [w, h]: Pt): Rect {
  const [ux, uy] = toward ?? [0, 0]
  const gap = toward ? GAP : 0
  const x0 = at[0] + ((-50 + 50 * ux) / 100) * w + ux * gap
  const y0 = at[1] + ((-50 + 50 * uy) / 100) * h + uy * gap
  return [x0, y0, x0 + w, y0 + h]
}

export function overlap(a: Rect, b: Rect): number {
  const w = Math.min(a[2], b[2]) - Math.max(a[0], b[0])
  const h = Math.min(a[3], b[3]) - Math.max(a[1], b[1])
  return w > 0 && h > 0 ? w * h : 0
}

/**
 * 依次给每个标注挑位置：和已放好的标注重叠最重，压线次之，出框也扣分，同样好时取靠前的候选。
 * 只有一个候选的（刻度数字、坐标轴名）放在最前面，就等于固定位置。
 */
export function place(items: Pending[], obstacles: Pt[], frame: Rect, renderLabel: (text: string) => string): Label[] {
  const placed: Rect[] = []
  const labels: Label[] = []
  for (const { text, className, spots } of items) {
    if (!text || !spots.length) continue
    const size = estimateSize(text)
    const area = size[0] * size[1]
    let best = spots[0]!
    let bestScore = Infinity
    spots.forEach((spot, rank) => {
      const rect = rectOf(spot, size)
      let score = rank * 0.5
      for (const other of placed) score += (overlap(rect, other) / area) * 100
      score += (1 - overlap(rect, frame) / area) * 60
      for (const [x, y] of obstacles) if (x > rect[0] && x < rect[2] && y > rect[1] && y < rect[3]) score += 1.5
      if (score < bestScore) {
        bestScore = score
        best = spot
      }
    })
    placed.push(rectOf(best, size))
    labels.push({ ...best, html: renderLabel(text), className })
  }
  return labels
}

const pct = (v: number, total: number) => `${Math.round((v / total) * 10000) / 100}%`

/**
 * 外框：SVG 按宽度缩放，标注按百分比定位。maxWidth 是图的自然宽度上限；
 * scaleText：标注字号跟着图一起缩（树的节点文字要待在圆圈里），否则字号不变。
 */
export function figureHtml(options: {
  kind: string
  width: number
  height: number
  svg: string
  labels: Label[]
  maxWidth: number
  scaleText?: boolean
}): string {
  const { kind, width, height, svg, labels, maxWidth, scaleText = false } = options
  const overlay = labels
    .filter(({ at: [x, y] }) => x >= -1 && x <= width + 1 && y >= -1 && y <= height + 1)
    .map(({ html, at, toward, className }) => {
      const [ux, uy] = toward ?? [0, 0]
      const shift = toward
        ? `translate(${Math.round(-50 + 50 * ux)}%,${Math.round(-50 + 50 * uy)}%) translate(${n(ux * GAP)}px,${n(uy * GAP)}px)`
        : 'translate(-50%,-50%)'
      const style = `left:${pct(at[0], width)};top:${pct(at[1], height)};transform:${shift}`
      return `<span class="plot-label ${className}" style="${style}">${html}</span>`
    })
    .join('')
  const box = scaleText ? ` plot-scaled" style="aspect-ratio:${width}/${height};--w:${width}` : `" style="aspect-ratio:${width}/${height}`
  return (
    `<figure class="plot plot-${kind}" style="max-width:${Math.round(maxWidth)}px">` +
    `<div class="plot-box${box}">` +
    `<svg viewBox="0 0 ${width} ${height}" aria-hidden="true">${svg}</svg>` +
    overlay +
    `</div></figure>`
  )
}
