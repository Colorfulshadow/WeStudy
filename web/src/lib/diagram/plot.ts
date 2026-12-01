// ```plot 代码块 → 坐标图：函数图像、参数方程、隐函数、区域、点线向量、几何图形、数轴。
// 模型只写数学对象，坐标和曲线都在这里算，所以图是准的；颜色用设计变量，跟随深浅色。
// 写法见 prompts/common.md 的「画图」。

import { clipPolygon, clipSegment, fillPath, strokePath, type Box } from './clip'
import {
  along,
  arrowHead,
  asMath,
  COLOR_WORDS,
  escapeHtml,
  n,
  NAME,
  PALETTE,
  sampleRange,
  splitBars,
  splitTop,
  unit,
  UP_RIGHT,
  type Color,
  type Pt,
  type Range,
} from './common'
import { compile, evaluate, type Fn } from './expr'
import { around, figureHtml, place, type Pending, type Rect, type Spot } from './labels'

interface Options {
  label: string
  color: Color | null
  dash: boolean
  fill: boolean
  open: boolean
  right: boolean
  ranges: Record<string, Range>
}

interface Common {
  label: string
  color: Color
  dash: boolean
}

type Item = Common &
  (
    | { kind: 'f'; fn: Fn; domain: Range | null }
    | { kind: 'curve'; x: Fn; y: Fn; t: Range }
    | { kind: 'eq'; fn: Fn }
    | { kind: 'area'; lower: Fn; upper: Fn; domain: Range | null }
    | { kind: 'point'; at: Pt; open: boolean }
    | { kind: 'segment' | 'line' | 'ray' | 'vector'; from: Pt; to: Pt }
    | { kind: 'polygon'; points: Pt[]; fill: boolean }
    | { kind: 'circle'; center: Pt; radius: number; fill: boolean }
    | { kind: 'angle'; arm1: Pt; vertex: Pt; arm2: Pt; right: boolean }
    | { kind: 'text'; at: Pt }
  )

interface Axis {
  range: Range | null
  step: number | null
  name: string
}

interface Spec {
  x: Axis
  y: Axis
  /** both：坐标系；x：数轴（只有横轴）；none：纯几何图 */
  axes: 'both' | 'x' | 'none'
  grid: boolean
  items: Item[]
}

/** -3 .. 3、-pi, pi、[0, 2pi] */
function parseRange(text: string): Range {
  let body = text.trim()
  if (/^\[.*\]$/.test(body)) body = body.slice(1, -1)
  const parts = body.includes('..') ? body.split('..') : splitTop(body)
  if (parts.length !== 2) throw new Error(`范围写法不对：${text}`)
  const lo = evaluate(parts[0]!)
  const hi = evaluate(parts[1]!)
  if (!(hi > lo)) throw new Error(`范围写法不对：${text}`)
  return [lo, hi]
}

/** 一串点：(1, 2) -> (3, 4)、A B C、O, A。返回点和没用完的部分（圆的半径）。 */
function parsePoints(text: string, named: ReadonlyMap<string, Pt>): { points: Pt[]; rest: string } {
  const points: Pt[] = []
  let at = 0
  while (at < text.length) {
    const ch = text[at]!
    if (/[\s,，>→-]/.test(ch)) {
      at += 1
    } else if (ch === '(' || ch === '（') {
      let depth = 0
      let end = at
      for (; end < text.length; end += 1) {
        if ('(（'.includes(text[end]!)) depth += 1
        if (')）'.includes(text[end]!)) depth -= 1
        if (depth === 0) break
      }
      const parts = splitTop(text.slice(at + 1, end))
      if (parts.length !== 2) throw new Error(`点的写法不对：${text}`)
      points.push([evaluate(parts[0]!), evaluate(parts[1]!)])
      at = end + 1
    } else {
      const word = /^[A-Za-z][A-Za-z0-9_']*/.exec(text.slice(at))
      const point = word ? named.get(word[0]) : undefined
      if (!word || !point) break
      points.push(point)
      at += word[0].length
    }
  }
  return { points, rest: text.slice(at).replace(/^[\s,，]+/, '') }
}

/** x: 0..2、t = 0..pi；写不成范围的（比如标注 y=x^2）返回 null。 */
function rangeOption(part: string): [string, Range] | null {
  const match = /^([xyt])\s*[:=：]\s*(.+)$/.exec(part)
  if (!match) return null
  try {
    return [match[1]!, parseRange(match[2]!)]
  } catch {
    return null
  }
}

/** point: A(1, 2) 这种名字写在前面的写法。 */
function namedHead(head: string): { name: string; coords: string } | null {
  const match = /^([A-Za-z][A-Za-z0-9_']*)\s*([(（].*)$/.exec(head)
  return match ? { name: match[1]!, coords: match[2]! } : null
}

function parseOptions(parts: string[]): Options {
  const options: Options = { label: '', color: null, dash: false, fill: false, open: false, right: false, ranges: {} }
  for (const part of parts) {
    const word = part.toLowerCase()
    if (!part) continue
    const range = rangeOption(part)
    if (range) options.ranges[range[0]] = range[1]
    else if (word === 'dash' || word === 'dashed') options.dash = true
    else if (word === 'fill') options.fill = true
    else if (word === 'open') options.open = true
    else if (word === 'right') options.right = true
    else if (Object.hasOwn(COLOR_WORDS, word)) options.color = COLOR_WORDS[word]!
    else if (!range && !options.label) options.label = part
  }
  return options
}

export function parsePlot(source: string): Spec | null {
  const spec: Spec = {
    x: { range: null, step: null, name: '' },
    y: { range: null, step: null, name: '' },
    axes: 'both',
    grid: true,
    items: [],
  }
  const lines = source
    .split('\n')
    .map((line) => line.trim())
    .filter((line) => line && !line.startsWith('#') && !line.startsWith('//'))
    .map((line) => /^([A-Za-z]+)\s*[:：]\s*(.*)$/.exec(line))
    .filter((match) => match !== null)
    .map((match) => ({ kind: match[1]!.toLowerCase(), parts: splitBars(match[2]!) }))

  // 先登记有名字的点，后面的线段、多边形可以直接写名字
  const named = new Map<string, Pt>()
  for (const { kind, parts } of lines) {
    if (kind !== 'point') continue
    try {
      const prefixed = namedHead(parts[0]!)
      const { points } = parsePoints(prefixed?.coords ?? parts[0]!, named)
      const label = prefixed?.name ?? parts.slice(1).find((part) => NAME.test(part))
      if (points[0] && label) named.set(label, points[0])
    } catch {
      // 写错的行在下面跳过
    }
  }

  let recognized = 0
  let nextColor = 0
  let lastCurve: Color = 'c1'
  const pickColor = (options: Options) => (lastCurve = options.color ?? PALETTE[nextColor++ % PALETTE.length]!)

  for (const { kind, parts } of lines) {
    try {
      const head = parts[0]!
      if (kind === 'x' || kind === 'y') {
        const axis = spec[kind]
        axis.range = parseRange(head)
        for (const part of parts.slice(1)) {
          if (!part) continue
          try {
            axis.step = Math.abs(evaluate(part)) || null
          } catch {
            axis.name = part
          }
        }
        recognized += 1
        continue
      }
      if (kind === 'axes' || kind === 'grid') {
        const off = /^(off|none|no|false|hide|关|无)$/i.test(head)
        if (kind === 'grid') spec.grid = !off
        else spec.axes = off ? 'none' : /^x$/i.test(head) ? 'x' : 'both'
        recognized += 1
        continue
      }
      const options = parseOptions(parts.slice(1))
      const common = { label: options.label, dash: options.dash }
      const ink = options.color ?? 'ink'
      const points = () => parsePoints(head, named).points
      let item: Item
      switch (kind) {
        case 'f':
          item = { kind, ...common, color: pickColor(options), fn: compile(head), domain: options.ranges.x ?? null }
          break
        case 'curve': {
          const [x, y] = splitTop(head)
          if (!x || !y) throw new Error('参数方程要写 x(t), y(t)')
          const t = options.ranges.t ?? [0, 2 * Math.PI]
          item = { kind, ...common, color: pickColor(options), x: compile(x, ['t']), y: compile(y, ['t']), t }
          break
        }
        case 'eq': {
          const sides = head.split('=')
          if (sides.length !== 2) throw new Error('方程要有一个等号')
          const left = compile(sides[0]!, ['x', 'y'])
          const right = compile(sides[1]!, ['x', 'y'])
          item = { kind, ...common, color: pickColor(options), fn: (env) => left(env) - right(env) }
          break
        }
        case 'area': {
          const bounds = splitTop(head)
          const upper = compile(bounds[0]!)
          const lower = bounds[1] ? compile(bounds[1]) : () => 0
          item = { kind, ...common, color: options.color ?? lastCurve, lower, upper, domain: options.ranges.x ?? null }
          break
        }
        case 'point': {
          const prefixed = namedHead(head)
          const at = parsePoints(prefixed?.coords ?? head, named).points[0]
          if (!at) throw new Error('缺少点')
          item = { kind, ...common, label: options.label || prefixed?.name || '', color: ink, at, open: options.open }
          break
        }
        case 'segment':
        case 'line':
        case 'ray':
        case 'vector': {
          const found = points()
          // vector: (2, 1) 只写终点时从原点出发
          const [from, to] = kind === 'vector' && found.length === 1 ? [[0, 0] as Pt, found[0]!] : found
          if (!from || !to) throw new Error('要两个点')
          const color = kind === 'segment' ? ink : pickColor(options)
          item = { kind, ...common, color, from, to }
          break
        }
        case 'polygon': {
          const found = points()
          if (found.length < 3) throw new Error('多边形至少三个点')
          item = { kind, ...common, color: ink, points: found, fill: options.fill }
          break
        }
        case 'circle': {
          const { points: found, rest } = parsePoints(head, named)
          if (!found[0]) throw new Error('缺少圆心')
          const radius = evaluate(rest)
          if (!(radius > 0)) throw new Error('半径要大于 0')
          item = { kind, ...common, color: ink, center: found[0], radius, fill: options.fill }
          break
        }
        case 'angle': {
          const [arm1, vertex, arm2] = points()
          if (!arm1 || !vertex || !arm2) throw new Error('角要三个点')
          item = { kind, ...common, color: ink, arm1, vertex, arm2, right: options.right }
          break
        }
        case 'text': {
          const at = points()[0]
          if (!at || !options.label) throw new Error('文字要有位置和内容')
          item = { kind, ...common, color: ink, at }
          break
        }
        default:
          continue
      }
      spec.items.push(item)
      recognized += 1
    } catch {
      // 一行写错只少画这一样，不让整张图消失
    }
  }
  return recognized ? spec : null
}

const W = 480
const SAMPLES = 600
const GEOMETRIC = new Set(['curve', 'eq', 'vector', 'polygon', 'circle', 'angle'])

function explicitPoints(item: Item): Pt[] {
  switch (item.kind) {
    case 'point':
    case 'text':
      return [item.at]
    case 'segment':
    case 'line':
    case 'ray':
    case 'vector':
      return [item.from, item.to]
    case 'polygon':
      return item.points
    case 'circle': {
      const [cx, cy] = item.center
      return [
        [cx - item.radius, cy - item.radius],
        [cx + item.radius, cy + item.radius],
      ]
    }
    case 'angle':
      return [item.arm1, item.vertex, item.arm2]
    case 'curve':
      return sampleRange(item.t[0], item.t[1], 200)
        .map((t): Pt => [item.x({ t }), item.y({ t })])
        .filter(([x, y]) => Number.isFinite(x) && Number.isFinite(y))
    default:
      return []
  }
}

function span(values: number[]): Range | null {
  if (!values.length) return null
  return [Math.min(...values), Math.max(...values)]
}

/** 留白，并在代价不大时把 0 包进来（课本的图通常画出原点）。 */
function settle(range: Range | null, withZero: boolean, fallback: Range): Range {
  if (!range) return fallback
  let [lo, hi] = range
  if (hi - lo < 1e-9) {
    lo -= 1
    hi += 1
  }
  if (withZero && lo > 0 && hi / (hi - lo) <= 1.6) lo = 0
  if (withZero && hi < 0 && -lo / (hi - lo) <= 1.6) hi = 0
  const pad = (hi - lo) * 0.12
  return [lo - pad, hi + pad]
}

function quantile(sorted: number[], q: number): number {
  return sorted[Math.min(sorted.length - 1, Math.max(0, Math.round(q * (sorted.length - 1))))]!
}

function autoY(spec: Spec, x: Range, explicit: Pt[]): Range | null {
  const values = explicit.map(([, y]) => y)
  for (const item of spec.items) {
    if (item.kind !== 'f' && item.kind !== 'area') continue
    const [lo, hi] = item.domain ?? x
    for (const at of sampleRange(Math.max(lo, x[0]), Math.min(hi, x[1]), 200)) {
      const ys = item.kind === 'f' ? [item.fn({ x: at })] : [item.lower({ x: at }), item.upper({ x: at })]
      values.push(...ys.filter(Number.isFinite))
    }
  }
  if (!values.length) return null
  const sorted = values.sort((a, b) => a - b)
  const full: Range = [sorted[0]!, sorted.at(-1)!]
  // 1/x、tan x 这类在边上冲到无穷的，按中间 90% 定范围
  const inner: Range = [quantile(sorted, 0.05), quantile(sorted, 0.95)]
  return full[1] - full[0] > 4 * Math.max(inner[1] - inner[0], 1e-9) ? inner : full
}

interface View {
  x: Range
  y: Range
  width: number
  height: number
  left: number
  right: number
  top: number
  bottom: number
  axisX: number // x 轴所在的 y 值
  axisY: number // y 轴所在的 x 值
  sx: (x: number) => number
  sy: (y: number) => number
}

function layout(spec: Spec): View {
  const explicit = spec.items.flatMap(explicitPoints)
  const domains = spec.items.flatMap((item) => ('domain' in item && item.domain ? item.domain : []))
  const axes = spec.axes !== 'none'
  let x = spec.x.range ?? settle(span([...explicit.map(([px]) => px), ...domains]), axes, [-5, 5])
  if (spec.axes === 'x') return numberLine(x)
  let y = spec.y.range ?? settle(autoY(spec, x, explicit), axes, [-5, 5])

  const zeroX = x[0] <= 0 && x[1] >= 0
  const zeroY = y[0] <= 0 && y[1] >= 0
  // 轴不在 0 处时贴着边画，刻度数字要占地方
  const left = axes && !zeroX ? 34 : 16
  const bottom = axes && !zeroY ? 26 : 16
  const top = 16
  const right = 18
  const innerW = W - left - right

  let innerH = (innerW * (y[1] - y[0])) / (x[1] - x[0])
  const equal = !axes || spec.items.some((item) => GEOMETRIC.has(item.kind))
  if (equal) {
    // 几何图形、向量要等比例，否则直角不直、圆不圆：太扁或太高时放宽另一个方向
    const widen = (range: Range, size: number): Range => {
      const middle = (range[0] + range[1]) / 2
      return [middle - size / 2, middle + size / 2]
    }
    if (innerH > innerW * 1.2) {
      x = widen(x, ((y[1] - y[0]) * innerW) / (innerW * 1.2))
      innerH = innerW * 1.2
    } else if (innerH < innerW * 0.45) {
      y = widen(y, ((x[1] - x[0]) * innerW * 0.45) / innerW)
      innerH = innerW * 0.45
    }
  } else {
    innerH = Math.min(innerW * 0.85, Math.max(innerW * 0.5, innerH))
  }
  const height = Math.round(innerH + top + bottom)
  const xs = x
  const ys = y
  return {
    x,
    y,
    width: W,
    height,
    left,
    right: W - right,
    top,
    bottom: height - bottom,
    axisX: ys[0] <= 0 && ys[1] >= 0 ? 0 : ys[0],
    axisY: xs[0] <= 0 && xs[1] >= 0 ? 0 : xs[0],
    sx: (v) => left + ((v - xs[0]) / (xs[1] - xs[0])) * innerW,
    sy: (v) => top + ((ys[1] - v) / (ys[1] - ys[0])) * innerH,
  }
}

/** 数轴：只有横轴，矮矮一条；纵向 -1..1 只是给区间、空心点、标注留地方。 */
function numberLine(x: Range): View {
  const [left, right, top, bottom] = [16, 18, 18, 28]
  const innerW = W - left - right
  const innerH = 44
  const height = innerH + top + bottom
  return {
    x,
    y: [-1, 1],
    width: W,
    height,
    left,
    right: W - right,
    top,
    bottom: height - bottom,
    axisX: 0,
    axisY: x[0],
    sx: (v) => left + ((v - x[0]) / (x[1] - x[0])) * innerW,
    sy: (v) => top + ((1 - v) / 2) * innerH,
  }
}

/** 刻度：1、2、5 × 10^k；给了步长且是 π 的倍数时写成 π/2、π…… */
function ticks(range: Range, step: number | null, count: number): { value: number; text: string }[] {
  let size = step
  if (!size) {
    const raw = (range[1] - range[0]) / count
    const magnitude = 10 ** Math.floor(Math.log10(raw))
    size = ([1, 2, 5, 10].find((m) => m * magnitude >= raw) ?? 10) * magnitude
  }
  if ((range[1] - range[0]) / size > 60) return []
  const twelfths = step === null ? 0 : (step / Math.PI) * 12
  const piStep = twelfths >= 1 && Math.abs(twelfths - Math.round(twelfths)) < 1e-6
  const result: { value: number; text: string }[] = []
  for (let k = Math.ceil(range[0] / size - 1e-9); k * size <= range[1] + 1e-9; k += 1) {
    const value = k * size
    if (Math.abs(value) < size * 1e-6) {
      result.push({ value: 0, text: '0' })
      continue
    }
    result.push({ value, text: piStep ? piText(value) : numberText(value) })
  }
  return result
}

function numberText(value: number): string {
  return String(Number(value.toPrecision(10))).replace('-', '−')
}

function piText(value: number): string {
  const ratio = value / Math.PI
  for (let den = 1; den <= 12; den += 1) {
    const num = Math.round(ratio * den)
    if (Math.abs(ratio * den - num) > 1e-6) continue
    const sign = num < 0 ? '−' : ''
    const top = Math.abs(num) === 1 ? 'π' : `${Math.abs(num)}π`
    return den === 1 ? `${sign}${top}` : `${sign}${top}/${den}`
  }
  return numberText(value)
}

/** 隐函数 F(x, y) = 0：网格上走一遍（marching squares），线性插值出等值线。返回屏幕坐标的小线段。 */
function contour(fn: Fn, view: View): [Pt, Pt][] {
  const cols = 120
  const rows = Math.max(12, Math.round((cols * (view.bottom - view.top)) / (view.right - view.left)))
  const [x0, x1] = view.x
  const [y0, y1] = view.y
  const dx = (x1 - x0) / cols
  const dy = (y1 - y0) / rows
  const value: number[][] = []
  for (let j = 0; j <= rows; j += 1) {
    const row: number[] = []
    for (let i = 0; i <= cols; i += 1) row.push(fn({ x: x0 + i * dx, y: y0 + j * dy }))
    value.push(row)
  }
  const result: [Pt, Pt][] = []
  const cross = (xa: number, ya: number, va: number, xb: number, yb: number, vb: number): Pt => {
    const t = va / (va - vb)
    return [xa + (xb - xa) * t, ya + (yb - ya) * t]
  }
  for (let j = 0; j < rows; j += 1) {
    for (let i = 0; i < cols; i += 1) {
      const a = value[j]![i]!
      const b = value[j]![i + 1]!
      const c = value[j + 1]![i + 1]!
      const e = value[j + 1]![i]!
      if (![a, b, c, e].every(Number.isFinite)) continue
      const xa = x0 + i * dx
      const ya = y0 + j * dy
      // 四条边依次是下、右、上、左
      const edges: Pt[] = []
      if (a > 0 !== b > 0) edges.push(cross(xa, ya, a, xa + dx, ya, b))
      if (b > 0 !== c > 0) edges.push(cross(xa + dx, ya, b, xa + dx, ya + dy, c))
      if (c > 0 !== e > 0) edges.push(cross(xa + dx, ya + dy, c, xa, ya + dy, e))
      if (e > 0 !== a > 0) edges.push(cross(xa, ya + dy, e, xa, ya, a))
      let pairs: [Pt, Pt][] = []
      if (edges.length === 2) pairs = [[edges[0]!, edges[1]!]]
      else if (edges.length === 4) {
        // 鞍点：看格子中心和左下角是否同号
        const center = fn({ x: xa + dx / 2, y: ya + dy / 2 })
        pairs =
          center > 0 === a > 0
            ? [
                [edges[0]!, edges[1]!],
                [edges[2]!, edges[3]!],
              ]
            : [
                [edges[3]!, edges[0]!],
                [edges[1]!, edges[2]!],
              ]
      }
      const limit = Math.max(Math.abs(a), Math.abs(b), Math.abs(c), Math.abs(e))
      for (const [p, q] of pairs) {
        // 1/x 这种穿过极点的变号不是曲线
        const middle = fn({ x: (p[0] + q[0]) / 2, y: (p[1] + q[1]) / 2 })
        if (!(Math.abs(middle) <= limit)) continue
        result.push([
          [view.sx(p[0]), view.sy(p[1])],
          [view.sx(q[0]), view.sy(q[1])],
        ])
      }
    }
  }
  return result
}

/**
 * 画成 HTML 字符串（交给 DOMPurify 清理后显示）。renderLabel 把标注里的 Markdown 和 $公式$ 变成 HTML。
 * 一行都认不出来时原样显示代码。
 */
export function renderPlot(source: string, renderLabel: (text: string) => string): string {
  const spec = parsePlot(source)
  if (!spec) return `<pre class="plot-raw"><code>${escapeHtml(source)}</code></pre>`
  const view = layout(spec)
  const box: Box = { x0: view.left, y0: view.top, x1: view.right, y1: view.bottom }
  const { sx, sy } = view
  const svg: string[] = []
  const fixed: Pending[] = []
  const pending: Pending[] = []
  const pin = (text: string, at: Pt, toward: Pt, className: string) => fixed.push({ text, className, spots: [{ at, toward }] })
  // 画过的线条上取的点：标注尽量不压在上面
  const obstacles: Pt[] = []
  const inBox = ([x, y]: Pt) => x >= box.x0 - 0.5 && x <= box.x1 + 0.5 && y >= box.y0 - 0.5 && y <= box.y1 + 0.5
  const toScreen = ([x, y]: Pt): Pt => [sx(x), sy(y)]
  const block = (points: Pt[]) => obstacles.push(...points.filter(inBox))
  const ask = (text: string, spots: Spot[], className = '') => {
    if (text && spots.length) pending.push({ text: asMath(text), className, spots })
  }

  // 网格和坐标轴
  const xTicks = ticks(view.x, spec.x.step, Math.max(4, Math.round((box.x1 - box.x0) / 60)))
  const yTicks = ticks(view.y, spec.y.step, Math.max(3, Math.round((box.y1 - box.y0) / 55)))
  if (spec.grid && spec.axes !== 'x') {
    let d = ''
    for (const { value } of xTicks) d += `M${n(sx(value))} ${n(box.y0)}V${n(box.y1)}`
    for (const { value } of yTicks) d += `M${n(box.x0)} ${n(sy(value))}H${n(box.x1)}`
    svg.push(`<path class="plot-grid" d="${d}"/>`)
  }
  if (spec.axes === 'x') {
    // 数轴：所有刻度都标数字（包括 0），没有纵轴
    const ay = sy(0)
    const xEnd = view.width - 4
    svg.push(`<path class="plot-axis" d="M4 ${n(ay)}H${n(xEnd)}"/>`)
    svg.push(`<path class="plot-axis-head" d="${arrowHead([xEnd, ay], [1, 0], 8)}"/>`)
    for (const { value, text } of xTicks) {
      const px = sx(value)
      if (px > xEnd - 16 || px < 6) continue
      svg.push(`<path class="plot-tick" d="M${n(px)} ${n(ay - 3)}v6"/>`)
      pin(text, [px, ay + 2], [0, 1], 'plot-num')
    }
    if (spec.x.name) pin(spec.x.name, [xEnd - 2, ay], [0, 1], 'plot-axis-name')
  } else if (spec.axes === 'both') {
    const ax = sx(view.axisY)
    const ay = sy(view.axisX)
    const xEnd = view.width - 4
    const yEnd = 4
    svg.push(`<path class="plot-axis" d="M${n(box.x0 - 6)} ${n(ay)}H${n(xEnd)}M${n(ax)} ${n(box.y1 + 6)}V${n(yEnd)}"/>`)
    svg.push(`<path class="plot-axis-head" d="${arrowHead([xEnd, ay], [1, 0], 8)}${arrowHead([ax, yEnd], [0, -1], 8)}"/>`)
    block([...along([box.x0, ay], [box.x1, ay], 80), ...along([ax, box.y0], [ax, box.y1], 80)])
    const atOrigin = view.axisX === 0 && view.axisY === 0
    // 贴着框边的刻度不标数字，免得挤在角上
    for (const { value, text } of xTicks) {
      const px = sx(value)
      if ((value === 0 && atOrigin) || px > xEnd - 20 || px < box.x0 + 6 || Math.abs(px - ax) < 1) continue
      svg.push(`<path class="plot-tick" d="M${n(px)} ${n(ay)}v-4"/>`)
      pin(text, [px, ay], [0, 1], 'plot-num')
    }
    for (const { value, text } of yTicks) {
      const py = sy(value)
      if ((value === 0 && atOrigin) || py < yEnd + 20 || py > box.y1 - 6 || Math.abs(py - ay) < 1) continue
      svg.push(`<path class="plot-tick" d="M${n(ax)} ${n(py)}h4"/>`)
      pin(text, [ax, py], [-1, 0], 'plot-num')
    }
    if (atOrigin) pin('$O$', [ax, ay], unit(-1, 1), 'plot-num')
    pin(asMath(spec.x.name || 'x'), [xEnd - 2, ay], [0, 1], 'plot-axis-name')
    pin(asMath(spec.y.name || 'y'), [ax, yEnd + 2], unit(1, 0.3), 'plot-axis-name')
  }

  // 有名字的点连着哪些线：标注放在这些线的反方向，不压在线和直角记号上
  const edgesAt = (p: Pt): Pt[] => {
    const result: Pt[] = []
    const near = (q: Pt) => Math.abs(q[0] - p[0]) < 1e-9 && Math.abs(q[1] - p[1]) < 1e-9
    for (const item of spec.items) {
      const ends: [Pt, Pt][] =
        item.kind === 'segment' || item.kind === 'vector' || item.kind === 'ray' || item.kind === 'line'
          ? [[item.from, item.to]]
          : item.kind === 'polygon'
            ? item.points.map((q, i): [Pt, Pt] => [q, item.points[(i + 1) % item.points.length]!])
            : item.kind === 'angle'
              ? [
                  [item.vertex, item.arm1],
                  [item.vertex, item.arm2],
                ]
              : []
      for (const [a, b] of ends) {
        const sa = toScreen(a)
        const sb = toScreen(b)
        if (near(a)) result.push(unit(sb[0] - sa[0], sb[1] - sa[1]))
        if (near(b)) result.push(unit(sa[0] - sb[0], sa[1] - sb[1]))
      }
    }
    return result
  }

  // 先画填色，再画线，最后画点，点不会被线盖住
  const layers: Record<'fill' | 'line' | 'dot', string[]> = { fill: [], line: [], dot: [] }

  for (const item of spec.items) {
    const cls = `${item.color}${item.dash ? ' dash' : ''}`
    switch (item.kind) {
      case 'f': {
        const [lo, hi] = item.domain ?? view.x
        const points: (Pt | null)[] = []
        let previous: Pt | null = null
        for (const x of sampleRange(Math.max(lo, view.x[0]), Math.min(hi, view.x[1]), SAMPLES)) {
          const y = item.fn({ x })
          const point: Pt | null = Number.isFinite(y) ? [sx(x), sy(y)] : null
          // 渐近线两侧（一个冲出上边、一个冲出下边）不连
          if (point && previous) {
            const jump = (point[1] < box.y0 && previous[1] > box.y1) || (point[1] > box.y1 && previous[1] < box.y0)
            if (jump) points.push(null)
          }
          points.push(point)
          previous = point
        }
        layers.line.push(`<path class="plot-curve ${cls}" d="${strokePath(points, box)}"/>`)
        const visible = points.filter((p): p is Pt => p !== null && inBox(p))
        block(visible)
        // 候选：曲线右段优先，放在曲线上方，不行再放下方
        const spots: Spot[] = []
        for (const side of [1, -1]) {
          for (const fraction of [0.85, 0.7, 0.95, 0.55, 0.4, 0.25, 0.1]) {
            const i = Math.floor((visible.length - 1) * fraction)
            const p = visible[i]
            const q = visible[Math.min(visible.length - 1, i + 3)]
            const r = visible[Math.max(0, i - 3)]
            if (!p || !q || !r) continue
            const normal = unit(q[1] - r[1], -(q[0] - r[0]) || -1)
            spots.push({ at: p, toward: [normal[0] * side, normal[1] * side] })
          }
        }
        ask(item.label, spots, item.color)
        break
      }
      case 'curve':
      case 'eq': {
        let visible: Pt[]
        if (item.kind === 'curve') {
          const points = sampleRange(item.t[0], item.t[1], SAMPLES).map((t): Pt | null => {
            const x = item.x({ t })
            const y = item.y({ t })
            return Number.isFinite(x) && Number.isFinite(y) ? [sx(x), sy(y)] : null
          })
          layers.line.push(`<path class="plot-curve ${cls}" d="${strokePath(points, box)}"/>`)
          visible = points.filter((p): p is Pt => p !== null && inBox(p))
        } else {
          const pieces = contour(item.fn, view)
          const d = pieces.map(([p, q]) => `M${n(p[0])} ${n(p[1])}L${n(q[0])} ${n(q[1])}`).join('')
          layers.line.push(`<path class="plot-curve ${cls}" d="${d}"/>`)
          visible = pieces.map(([p]) => p).filter(inBox)
        }
        block(visible)
        if (!visible.length) break
        // 候选：曲线上靠右上的几处，往曲线外侧放
        const cx = visible.reduce((sum, [x]) => sum + x, 0) / visible.length
        const cy = visible.reduce((sum, [, y]) => sum + y, 0) / visible.length
        const step = Math.max(1, Math.floor(visible.length / 16))
        const spots = visible
          .filter((_, i) => i % step === 0)
          .sort((a, b) => b[0] - b[1] - (a[0] - a[1]))
          .slice(0, 10)
          .map((p): Spot => ({ at: p, toward: unit(p[0] - cx || 1, p[1] - cy || -1) }))
        ask(item.label, spots, item.color)
        break
      }
      case 'area': {
        const [lo, hi] = item.domain ?? view.x
        const xs = sampleRange(Math.max(lo, view.x[0]), Math.min(hi, view.x[1]), 240)
        const upper = xs.map((x): Pt => [sx(x), sy(item.upper({ x }))])
        const lower = xs.map((x): Pt => [sx(x), sy(item.lower({ x }))]).reverse()
        const shape = clipPolygon(
          [...upper, ...lower].filter(([x, y]) => Number.isFinite(x) && Number.isFinite(y)),
          box,
        )
        layers.fill.push(`<path class="plot-fill ${item.color}" d="${fillPath(shape)}"/>`)
        if (shape.length) {
          const cx = shape.reduce((sum, [x]) => sum + x, 0) / shape.length
          const cy = shape.reduce((sum, [, y]) => sum + y, 0) / shape.length
          ask(item.label, [{ at: [cx, cy], toward: null }], item.color)
        }
        break
      }
      case 'point': {
        const p = toScreen(item.at)
        if (!inBox(p)) break
        layers.dot.push(`<circle class="plot-dot ${item.color}${item.open ? ' open' : ''}" cx="${n(p[0])}" cy="${n(p[1])}" r="3.6"/>`)
        const edges = edgesAt(item.at)
        const away = edges.length ? unit(-edges.reduce((s, [x]) => s + x, 0), -edges.reduce((s, [, y]) => s + y, 0)) : UP_RIGHT
        ask(item.label, around(away).map((toward): Spot => ({ at: p, toward })))
        break
      }
      case 'segment':
      case 'line':
      case 'ray':
      case 'vector': {
        const a = toScreen(item.from)
        const b = toScreen(item.to)
        const toward = unit(b[0] - a[0], b[1] - a[1])
        const normal = unit(toward[1], -toward[0])
        // 法向朝上的一侧优先
        const side: Pt = normal[1] > 0 ? [-normal[0], -normal[1]] : normal
        const other: Pt = [-side[0], -side[1]]
        if (item.kind === 'segment') {
          layers.line.push(`<path class="plot-line ${cls}" d="${strokePath([a, b], box)}"/>`)
          block(along(a, b, 40))
          const spots = [0.5, 0.35, 0.65].flatMap((t): Spot[] => {
            const at: Pt = [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]
            return [
              { at, toward: side },
              { at, toward: other },
            ]
          })
          ask(item.label, spots, item.color)
        } else if (item.kind === 'vector') {
          const length = Math.hypot(b[0] - a[0], b[1] - a[1])
          const head = Math.min(11, length * 0.4)
          const shaft: Pt = [b[0] - toward[0] * head * 0.8, b[1] - toward[1] * head * 0.8]
          layers.line.push(`<path class="plot-line ${cls}" d="${strokePath([a, shaft], box)}"/>`)
          if (inBox(b) && head > 2) layers.line.push(`<path class="plot-head ${item.color}" d="${arrowHead(b, toward, head)}"/>`)
          block(along(a, b, 40))
          const tipSide = (s: Pt): Spot => ({ at: b, toward: unit(toward[0] + s[0] * 0.8, toward[1] + s[1] * 0.8) })
          const middle: Pt = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]
          ask(
            item.label,
            [tipSide(side), tipSide(other), { at: b, toward }, { at: middle, toward: side }, { at: middle, toward: other }],
            item.color,
          )
        } else {
          const far = 4 * (view.width + view.height)
          const start: Pt = item.kind === 'ray' ? a : [a[0] - toward[0] * far, a[1] - toward[1] * far]
          const end: Pt = [a[0] + toward[0] * far, a[1] + toward[1] * far]
          layers.line.push(`<path class="plot-line ${cls}" d="${strokePath([start, end], box)}"/>`)
          const clipped = clipSegment(start, end, box)
          if (!clipped) break
          const [p, q] = clipped
          block(along(p, q, 60))
          const spots = [0.85, 0.65, 0.4, 0.2].flatMap((t): Spot[] => {
            const at: Pt = [p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t]
            return [
              { at, toward: side },
              { at, toward: other },
            ]
          })
          ask(item.label, spots, item.color)
        }
        break
      }
      case 'polygon': {
        const points = item.points.map(toScreen)
        if (item.fill) layers.fill.push(`<path class="plot-fill ${item.color}" d="${fillPath(clipPolygon(points, box))}"/>`)
        layers.line.push(`<path class="plot-line ${cls}" d="${strokePath([...points, points[0]!], box)}"/>`)
        points.forEach((p, i) => block(along(p, points[(i + 1) % points.length]!, 30)))
        const cx = points.reduce((sum, [x]) => sum + x, 0) / points.length
        const cy = points.reduce((sum, [, y]) => sum + y, 0) / points.length
        ask(item.label, [{ at: [cx, cy], toward: null }], item.color)
        break
      }
      case 'circle': {
        const [cx, cy] = item.center
        const points = sampleRange(0, 2 * Math.PI, 180).map(
          (t): Pt => [sx(cx + item.radius * Math.cos(t)), sy(cy + item.radius * Math.sin(t))],
        )
        if (item.fill) layers.fill.push(`<path class="plot-fill ${item.color}" d="${fillPath(clipPolygon(points, box))}"/>`)
        layers.line.push(`<path class="plot-line ${cls}" d="${strokePath(points, box)}"/>`)
        block(points)
        const spots = [1, 3, 0, 2, 7, 5, 6, 4].map((k): Spot => {
          const t = (k * Math.PI) / 4
          return { at: toScreen([cx + item.radius * Math.cos(t), cy + item.radius * Math.sin(t)]), toward: [Math.cos(t), -Math.sin(t)] }
        })
        ask(item.label, spots, item.color)
        break
      }
      case 'angle': {
        const o = toScreen(item.vertex)
        const a = toScreen(item.arm1)
        const b = toScreen(item.arm2)
        const r = Math.min(18, Math.hypot(a[0] - o[0], a[1] - o[1]) * 0.45, Math.hypot(b[0] - o[0], b[1] - o[1]) * 0.45)
        const ua = unit(a[0] - o[0], a[1] - o[1])
        const ub = unit(b[0] - o[0], b[1] - o[1])
        let mark: Pt[]
        if (item.right) {
          const s = r * 0.7
          mark = [
            [o[0] + ua[0] * s, o[1] + ua[1] * s],
            [o[0] + (ua[0] + ub[0]) * s, o[1] + (ua[1] + ub[1]) * s],
            [o[0] + ub[0] * s, o[1] + ub[1] * s],
          ]
        } else {
          const start = Math.atan2(ua[1], ua[0])
          let sweep = Math.atan2(ub[1], ub[0]) - start
          while (sweep > Math.PI) sweep -= 2 * Math.PI
          while (sweep <= -Math.PI) sweep += 2 * Math.PI
          mark = sampleRange(0, 1, 24).map((k): Pt => [o[0] + r * Math.cos(start + sweep * k), o[1] + r * Math.sin(start + sweep * k)])
        }
        layers.line.push(`<path class="plot-mark ${item.color}" d="${strokePath(mark, box)}"/>`)
        const bisector = unit(ua[0] + ub[0], ua[1] + ub[1])
        ask(item.label, [{ at: [o[0] + bisector[0] * (r + 2), o[1] + bisector[1] * (r + 2)], toward: bisector }], item.color)
        break
      }
      case 'text':
        ask(item.label, [{ at: toScreen(item.at), toward: null }], item.color)
        break
    }
  }
  svg.push(...layers.fill, ...layers.line, ...layers.dot)

  const frame: Rect = [0, 0, view.width, view.height]
  return figureHtml({
    kind: 'graph',
    width: view.width,
    height: view.height,
    svg: svg.join(''),
    labels: place([...fixed, ...pending], obstacles, frame, renderLabel),
    // 高图不要太大：最高约 400px
    maxWidth: Math.min(460, (400 * view.width) / view.height),
  })
}
