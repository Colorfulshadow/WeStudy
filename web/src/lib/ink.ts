// 手写笔迹的数据模型：一张往下延伸的长纸、整笔擦除、撤销 / 重做、导出时怎么切图。
// 纯逻辑，不碰 DOM，画图和滚动在 HandwritingPad.vue。

/** 一个点：纸面坐标（纸宽固定 1200，往下最长 MAX_HEIGHT）加笔压 0–1 */
export type InkPoint = [x: number, y: number, pressure: number]
export interface InkStroke {
  pts: InkPoint[]
  /**
   * 这一笔的粗细（纸面坐标，笔压适中时的直径）。落笔时按屏幕上的粗细换算：纸在屏幕上放得越大，
   * 换算出来越细，所以不管页面上还是铺满，写出来在屏幕上一样粗。2026-10-24 以前的笔画没有这一项。
   */
  w?: number
}

export const PAGE_WIDTH = 1200
/** 纸最长写到这里（约 5 张 4:3 的纸），导出时最多切成 4 张图 */
export const MAX_HEIGHT = 4800
/** 导出的每张图最高这么多，长边不超过约 1600px（DESIGN.md 2.2） */
export const SLICE_HEIGHT = 1600
/** 切图时在 [MIN_SLICE, SLICE_HEIGHT] 之间找没有笔迹的空行下刀，不把一行字切成两半 */
export const MIN_SLICE = 1200
/** 导出时内容四周留的白边 */
export const EXPORT_MARGIN = 40
/** 橡皮碰到多近算擦到（纸面坐标） */
export const ERASER_RADIUS = 16
/** 以前的草稿按页存，每页 1200×900；读进来时一页接一页往下排 */
const LEGACY_PAGE_HEIGHT = 900
/** 笔画外形比中心线粗出来的部分，算上下范围时留出来 */
const STROKE_PAD = 8
/** 没记粗细的笔画（2026-10-24 以前写的）按这个粗细画 */
export const LEGACY_WIDTH = 5.2

export const strokeWidth = (stroke: InkStroke): number => stroke.w ?? LEGACY_WIDTH

type Operation =
  | { type: 'add'; stroke: InkStroke }
  | { type: 'erase'; items: { stroke: InkStroke; index: number }[] }
  | { type: 'clear'; previous: InkStroke[] }

function distanceToSegment(px: number, py: number, a: InkPoint, b: InkPoint): number {
  const dx = b[0] - a[0]
  const dy = b[1] - a[1]
  const lengthSquared = dx * dx + dy * dy
  const t = lengthSquared
    ? Math.max(0, Math.min(1, ((px - a[0]) * dx + (py - a[1]) * dy) / lengthSquared))
    : 0
  return Math.hypot(a[0] + t * dx - px, a[1] + t * dy - py)
}

export function strokeHit(stroke: InkStroke, x: number, y: number, radius: number): boolean {
  const points = stroke.pts
  for (let i = 0; i < points.length; i++) {
    const a = points[i]!
    const b = points[i + 1] ?? a
    if (distanceToSegment(x, y, a, b) <= radius) return true
  }
  return false
}

const boundsCache = new WeakMap<InkStroke, [top: number, bottom: number]>()

/** 一笔占的上下范围（含笔画粗细）。笔画加进文档以后不再变，所以可以缓存。 */
export function strokeBounds(stroke: InkStroke): [top: number, bottom: number] {
  let bounds = boundsCache.get(stroke)
  if (!bounds) {
    let top = Infinity
    let bottom = -Infinity
    for (const [, y] of stroke.pts) {
      if (y < top) top = y
      if (y > bottom) bottom = y
    }
    const pad = Math.max(STROKE_PAD, strokeWidth(stroke))
    bounds = [top - pad, bottom + pad]
    boundsCache.set(stroke, bounds)
  }
  return bounds
}

function unionBounds(strokes: InkStroke[]): [number, number] | null {
  if (!strokes.length) return null
  let top = Infinity
  let bottom = -Infinity
  for (const stroke of strokes) {
    const [a, b] = strokeBounds(stroke)
    top = Math.min(top, a)
    bottom = Math.max(bottom, b)
  }
  return [top, bottom]
}

/**
 * 导出时把 [top, bottom] 切成几段，每段不超过 SLICE_HEIGHT。
 * 下刀处尽量落在两行字之间的空白里：在 [MIN_SLICE, SLICE_HEIGHT] 这个范围里找最宽的空白，切在它中间。
 */
export function sliceRanges(strokes: InkStroke[]): [number, number][] {
  const content = unionBounds(strokes)
  if (!content) return []
  const start = Math.max(0, Math.floor(content[0] - EXPORT_MARGIN))
  const end = Math.ceil(content[1] + EXPORT_MARGIN)
  // 有笔迹的区间，排好序并合并
  const busy: [number, number][] = []
  for (const bounds of strokes.map(strokeBounds).sort((a, b) => a[0] - b[0])) {
    const last = busy.at(-1)
    if (last && bounds[0] <= last[1]) last[1] = Math.max(last[1], bounds[1])
    else busy.push([...bounds])
  }

  const ranges: [number, number][] = []
  let from = start
  // 按笔迹的下沿判断还要不要再切：剩下的只是白边时，最后一张少留点白边，不多出一张空图
  while (content[1] - from > SLICE_HEIGHT) {
    const low = from + MIN_SLICE
    const high = from + SLICE_HEIGHT
    // [low, high] 里没有笔迹的空白段
    let best: [number, number] | null = null
    let cursor = low
    for (const [a, b] of busy) {
      if (b <= cursor) continue
      if (a >= high) break
      if (a > cursor && (!best || a - cursor > best[1] - best[0])) best = [cursor, a]
      cursor = Math.max(cursor, b)
    }
    if (cursor < high && (!best || high - cursor > best[1] - best[0])) best = [cursor, high]
    const cut = best ? Math.round((best[0] + best[1]) / 2) : high
    ranges.push([from, cut])
    from = cut
  }
  ranges.push([from, Math.min(end, from + SLICE_HEIGHT)])
  return ranges
}

export class InkDocument {
  strokes: InkStroke[] = []
  private undoStack: Operation[] = []
  private redoStack: Operation[] = []
  /** 一次擦除手势里擦掉的笔画，抬笔时合成一步撤销 */
  private erasing: { stroke: InkStroke; index: number }[] = []

  get canUndo(): boolean {
    return this.undoStack.length > 0
  }
  get canRedo(): boolean {
    return this.redoStack.length > 0
  }
  get isEmpty(): boolean {
    return this.strokes.length === 0
  }
  /** 写到的最下面（纸面坐标），空白纸是 0 */
  get bottom(): number {
    let bottom = 0
    for (const stroke of this.strokes) bottom = Math.max(bottom, strokeBounds(stroke)[1])
    return bottom
  }

  private push(operation: Operation) {
    this.undoStack.push(operation)
    this.redoStack = []
  }

  addStroke(stroke: InkStroke) {
    if (!stroke.pts.length) return
    this.strokes.push(stroke)
    this.push({ type: 'add', stroke })
  }

  /** 橡皮经过 (x, y)：擦掉碰到的整笔。返回这一下有没有擦到东西。radius 是纸面坐标（界面按屏幕上的大小换算）。 */
  eraseAt(x: number, y: number, radius = ERASER_RADIUS): boolean {
    let hit = false
    for (let i = this.strokes.length - 1; i >= 0; i--) {
      const stroke = this.strokes[i]!
      if (strokeHit(stroke, x, y, radius)) {
        this.erasing.push({ stroke, index: i })
        this.strokes.splice(i, 1)
        hit = true
      }
    }
    return hit
  }

  /** 橡皮抬起：这次手势擦掉的笔画算一步。 */
  endErase() {
    if (this.erasing.length) this.push({ type: 'erase', items: this.erasing })
    this.erasing = []
  }

  /** 清空整张纸（可以撤销，所以不用确认）。 */
  clear() {
    if (!this.strokes.length) return
    this.push({ type: 'clear', previous: [...this.strokes] })
    this.strokes = []
  }

  /** 撤销一步。返回变化发生的上下范围，让界面滚到看得见的地方；没有可撤销的返回 null。 */
  undo(): [number, number] | null {
    const operation = this.undoStack.pop()
    if (!operation) return null
    this.redoStack.push(operation)
    return this.apply(operation, true)
  }

  redo(): [number, number] | null {
    const operation = this.redoStack.pop()
    if (!operation) return null
    this.undoStack.push(operation)
    return this.apply(operation, false)
  }

  private apply(operation: Operation, undo: boolean): [number, number] | null {
    if (operation.type === 'add') {
      if (undo) this.strokes.splice(this.strokes.indexOf(operation.stroke), 1)
      else this.strokes.push(operation.stroke)
      return strokeBounds(operation.stroke)
    }
    if (operation.type === 'erase') {
      if (undo) {
        // 每个位置都是“擦掉那一刻”的位置，所以按擦掉的相反顺序放回去
        for (const item of [...operation.items].reverse()) this.strokes.splice(item.index, 0, item.stroke)
      } else {
        for (const item of operation.items) {
          const at = this.strokes.indexOf(item.stroke)
          if (at > -1) this.strokes.splice(at, 1)
        }
      }
      return unionBounds(operation.items.map((item) => item.stroke))
    }
    this.strokes = undo ? [...operation.previous] : [] // 用副本：以后的编辑不能改到撤销记录里的那一份
    return unionBounds(operation.previous)
  }

  /**
   * 存草稿用：坐标保留一位小数、笔压两位，体积小一半以上。外面套一层数组，和以前按页存的格式兼容。
   * 一笔是点的数组；记了粗细的写成 {"w": 粗细, "p": 点的数组}。
   */
  serialize(): string {
    if (this.isEmpty) return ''
    return JSON.stringify([
      this.strokes.map((stroke) => {
        const pts = stroke.pts.map(([x, y, p]) => [
          Math.round(x * 10) / 10,
          Math.round(y * 10) / 10,
          Math.round(p * 100) / 100,
        ])
        return stroke.w === undefined ? pts : { w: Math.round(stroke.w * 100) / 100, p: pts }
      }),
    ])
  }

  /** 读草稿。以前按页存的草稿一页接一页往下排。内容不对就当成空白纸，撤销记录清空。 */
  static parse(text: string): InkDocument {
    const document = new InkDocument()
    if (!text) return document
    try {
      const raw: unknown = JSON.parse(text)
      if (!Array.isArray(raw)) return document
      document.strokes = raw.flatMap((page, index): InkStroke[] => {
        if (!Array.isArray(page)) return []
        const offset = index * LEGACY_PAGE_HEIGHT
        return page
          .map((item: unknown) => readStroke(item, offset))
          .filter((stroke): stroke is InkStroke => stroke !== null && strokeBounds(stroke)[0] < MAX_HEIGHT)
      })
    } catch {
      // 坏掉的草稿：从空白开始
    }
    return document
  }
}

/** 草稿里的一笔：点的数组，或者 {w, p}；不认识的返回 null */
function readStroke(item: unknown, offset: number): InkStroke | null {
  const record = item !== null && typeof item === 'object' && !Array.isArray(item) ? (item as Record<string, unknown>) : null
  const points = Array.isArray(item) ? item : Array.isArray(record?.p) ? record.p : null
  const pts = (points ?? [])
    .filter((point): point is unknown[] => Array.isArray(point))
    .map((point): InkPoint => [Number(point[0]) || 0, (Number(point[1]) || 0) + offset, Number(point[2]) || 0.5])
  if (!pts.length) return null
  const width = Number(record?.w)
  return width > 0 ? { pts, w: width } : { pts }
}
