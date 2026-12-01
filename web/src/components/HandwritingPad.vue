<script lang="ts">
// 识别到手写笔以后，整个应用里手指都不再留笔迹（换一道题也一样），改成拖动纸面
let penSeen = false
</script>

<script setup lang="ts">
// 手写板：浏览器 Pointer Events + Canvas 2D，笔画外形用 perfect-freehand（DESIGN.md 2.2、D14）。
// 纸是一整张往下延伸的长纸（像无边记那样拖着纸走，不翻页）；屏幕上的画布只有窗口那么大，
// 滚动时按偏移重画，长纸也不占多少内存。
// 笔迹数据、撤销和切图在 lib/ink.ts；这里只管落笔、拖纸、画图、导出。
import { PhArrowArcLeft, PhArrowArcRight, PhCaretDown, PhEraser, PhPencilSimple } from '@phosphor-icons/vue'
import { getStroke } from 'perfect-freehand'
import { PopoverContent, PopoverPortal, PopoverRoot, PopoverTrigger } from 'reka-ui'
import { computed, onBeforeUnmount, onMounted, reactive, shallowRef, useTemplateRef, watch } from 'vue'

import {
  InkDocument,
  type InkPoint,
  type InkStroke,
  MAX_HEIGHT,
  PAGE_WIDTH,
  sliceRanges,
  strokeBounds,
  strokeWidth,
} from '@/lib/ink'
import { toast } from '@/ui/toaster'
import Toggle from '@/ui/Toggle.vue'

const { fill = false } = defineProps<{
  /** 纸的窗口撑满外面给的高度（做题时题目钉在上面，纸占剩下的地方）；不给就是 4:3 */
  fill?: boolean
}>()

/** 笔迹（InkDocument.serialize 的文本），用作草稿 */
const model = defineModel<string>({ required: true })

const sheet = useTemplateRef<HTMLElement>('sheet')
const inkCanvas = useTemplateRef<HTMLCanvasElement>('ink') // 已经写完的笔画
const liveCanvas = useTemplateRef<HTMLCanvasElement>('live') // 正在写的这一笔

let document_ = InkDocument.parse(model.value)
let lastEmitted = model.value
const tool = shallowRef<'pen' | 'eraser'>('pen')
// InkDocument 不是响应式的；界面要用的几项状态在每次变化后同步到这里
const ui = reactive({
  empty: true,
  canUndo: false,
  canRedo: false,
  dotOffset: 0, // 点阵背景跟着纸走
  thumbTop: 0, // 滚动条的位置和长度（占窗口高度的百分比）
  thumbSize: 100,
  scrollable: false,
  atEnd: false, // 纸写到最长了
})

const EXPORT_INK = '#1d1d1f'
let inkColor = EXPORT_INK

// ---------- 笔 ----------
// 笔的粗细按屏幕上的大小定（CSS 像素，笔压适中时的直径），落笔时换算成纸面坐标记在这一笔上。
// 以前粗细是纸面上的固定值：铺满时纸在屏幕上放大到 1.2–1.8 倍，同一支笔就跟着粗了这么多，
// 转弯处的圆头、平滑的距离也一起放大，写出来又糊又像一段段弧线（2026-10-24 你在 iPad 上发现的）。
// 现在不管纸放多大，落笔时在屏幕上一样粗；纸缩放时已经写好的字跟着纸一起缩放，像真的纸。

const PEN_WIDTHS = { fine: 1.8, medium: 2.4, bold: 3.4 } as const
type PenWidth = keyof typeof PEN_WIDTHS
const PEN_CHOICES = Object.keys(PEN_WIDTHS) as PenWidth[]
const WIDTH_LABELS: Record<PenWidth, string> = { fine: '细', medium: '中', bold: '粗' }
/** 橡皮在屏幕上的半径（CSS 像素） */
const ERASER_PX = 12
const PEN_KEY = 'westudy.pen'

function readPen(): { width: PenWidth; pressure: boolean } {
  try {
    const saved = JSON.parse(localStorage.getItem(PEN_KEY) ?? '{}') as { width?: string; pressure?: boolean }
    return {
      width: saved.width && saved.width in PEN_WIDTHS ? (saved.width as PenWidth) : 'medium',
      pressure: saved.pressure !== false,
    }
  } catch {
    return { width: 'medium', pressure: true }
  }
}
/** 这台设备上笔的设置：粗细、要不要笔压 */
const pen = reactive(readPen())
watch(pen, () => {
  try {
    localStorage.setItem(PEN_KEY, JSON.stringify(pen))
  } catch {
    // 记不住只影响下一次
  }
})
const penMenu = shallowRef(false)

// ---------- 纸和窗口 ----------

/** 纸面坐标 → 屏幕 CSS 像素的比例（纸宽 1200 撑满窗口宽度） */
let scale = 1
/** 窗口能看到多高的纸（纸面坐标） */
let viewHeight = 900
/** 窗口顶部在纸上的位置（纸面坐标） */
let scrollY = 0
/** 写到的最下面，每次笔迹变化后更新 */
let contentBottom = 0

/** 纸有多长：写到哪里，下面就再接上大半屏空白；最长 MAX_HEIGHT。 */
function paperHeight(): number {
  return Math.min(MAX_HEIGHT, Math.max(viewHeight, contentBottom + viewHeight * 0.8))
}

function maxScroll(): number {
  return Math.max(0, paperHeight() - viewHeight)
}

function scrollTo(y: number) {
  // 撤销让纸变短时不把窗口硬拽回去：已经在纸外面的位置只许往回滚
  const limit = Math.max(maxScroll(), Math.min(scrollY, y))
  const next = Math.max(0, Math.min(limit, y))
  if (next === scrollY) return
  scrollY = next
  applyView()
}

/** 改了窗口位置或大小：两块画布换上新的偏移，重画，更新滚动条。 */
function applyView() {
  for (const canvas of [inkCanvas.value, liveCanvas.value]) {
    if (!canvas) continue
    const k = canvas.width / PAGE_WIDTH
    canvas.getContext('2d')!.setTransform(k, 0, 0, k, 0, -scrollY * k)
  }
  const length = Math.max(paperHeight(), scrollY + viewHeight)
  ui.scrollable = length > viewHeight + 1
  ui.thumbSize = (viewHeight / length) * 100
  ui.thumbTop = (scrollY / length) * 100
  ui.atEnd = paperHeight() >= MAX_HEIGHT && scrollY >= maxScroll() - 1
  ui.dotOffset = -((scrollY * scale) % 22)
  redraw()
  clearLive() // 偏移变了，上一帧记下的那块已经不在原处
  drawLive()
}

/** 让 [top, bottom] 这段落在窗口里（撤销、重做发生在看不见的地方时） */
function reveal(range: [number, number] | null) {
  if (!range) return
  const [top, bottom] = range
  if (bottom < scrollY || top > scrollY + viewHeight) scrollTo((top + bottom) / 2 - viewHeight / 2)
}

// ---------- 画图 ----------

const paths = new WeakMap<InkStroke, Path2D>()

/**
 * 笔画外形（perfect-freehand）。参照 tldraw（笔压 0.62）、Excalidraw（0.6）的手写笔设置，按写字而不是画画调稳：
 * - thinning 0.35：笔压只让粗细在约 0.75–1.35 倍之间变，一用力不会糊成一团；
 * - streamline 0.25：Apple Pencil 每秒 240 个点本来就准，少拉平，笔迹紧跟笔尖，横折这样的急转弯不被拉成弧线；
 * - smoothing 0.45：轮廓上的点留密一点。
 */
const STROKE_OPTIONS = { thinning: 0.35, smoothing: 0.45, streamline: 0.25, simulatePressure: false, last: true }

/** 一笔的轮廓（纸面坐标）。extra：还没真的写到、预测出来的几个点，只画不存 */
function outlineOf(stroke: InkStroke, extra: InkPoint[] = []): number[][] {
  return getStroke(extra.length ? [...stroke.pts, ...extra] : stroke.pts, { ...STROKE_OPTIONS, size: strokeWidth(stroke) })
}

function pathFrom(outline: number[][]): Path2D {
  const path = new Path2D()
  if (!outline.length) return path
  path.moveTo(outline[0]![0]!, outline[0]![1]!)
  // 过相邻两点的中点画二次曲线，轮廓没有折角
  for (let i = 1; i < outline.length; i++) {
    const [x0, y0] = outline[i]!
    const [x1, y1] = outline[(i + 1) % outline.length]!
    path.quadraticCurveTo(x0!, y0!, (x0! + x1!) / 2, (y0! + y1!) / 2)
  }
  path.closePath()
  return path
}

const buildPath = (stroke: InkStroke): Path2D => pathFrom(outlineOf(stroke))

function pathOf(stroke: InkStroke): Path2D {
  let path = paths.get(stroke)
  if (!path) {
    path = buildPath(stroke)
    paths.set(stroke, path)
  }
  return path
}

function clear(canvas: HTMLCanvasElement) {
  const context = canvas.getContext('2d')!
  context.save()
  context.setTransform(1, 0, 0, 1, 0, 0)
  context.clearRect(0, 0, canvas.width, canvas.height)
  context.restore()
}

function redraw() {
  const canvas = inkCanvas.value
  if (!canvas) return
  clear(canvas)
  const context = canvas.getContext('2d')!
  context.fillStyle = inkColor
  const bottom = scrollY + viewHeight
  for (const stroke of document_.strokes) {
    const [top, end] = strokeBounds(stroke)
    if (end >= scrollY && top <= bottom) context.fill(pathOf(stroke)) // 窗口外的不画
  }
}

/** 正在写的这一笔上一帧画在哪（纸面坐标）。下一帧只擦这一块：铺满时画布很大，不必每帧整张擦 */
let liveArea: [x0: number, y0: number, x1: number, y1: number] | null = null

function clearLive() {
  if (liveCanvas.value) clear(liveCanvas.value)
  liveArea = null
}

function drawLive() {
  liveFrame = 0
  const canvas = liveCanvas.value
  if (!canvas) return
  const context = canvas.getContext('2d')!
  if (liveArea) {
    const [x0, y0, x1, y1] = liveArea
    context.clearRect(x0 - 2, y0 - 2, x1 - x0 + 4, y1 - y0 + 4)
    liveArea = null
  }
  if (!active?.stroke?.pts.length) return
  const outline = outlineOf(active.stroke, active.predicted)
  if (!outline.length) return
  let [x0, y0, x1, y1] = [Infinity, Infinity, -Infinity, -Infinity]
  for (const [x, y] of outline) {
    x0 = Math.min(x0, x!)
    y0 = Math.min(y0, y!)
    x1 = Math.max(x1, x!)
    y1 = Math.max(y1, y!)
  }
  liveArea = [x0, y0, x1, y1]
  context.fillStyle = inkColor
  context.fill(pathFrom(outline))
}

/** 窗口大小变了（旋转屏幕、分屏、改窗口大小）：笔迹按比例重画，不变形、不丢，窗口顶部还在纸上同一处。 */
function resize() {
  const box = sheet.value?.getBoundingClientRect()
  if (!box?.width) return
  const ratio = window.devicePixelRatio || 1
  scale = box.width / PAGE_WIDTH
  viewHeight = box.height / scale
  for (const canvas of [inkCanvas.value, liveCanvas.value]) {
    if (!canvas) continue
    canvas.width = Math.round(box.width * ratio)
    canvas.height = Math.round(box.height * ratio)
  }
  readInkColor()
  applyView()
}

function readInkColor() {
  if (sheet.value) inkColor = getComputedStyle(sheet.value).getPropertyValue('--stroke').trim() || EXPORT_INK
}

function sync(changed: boolean) {
  ui.empty = document_.isEmpty
  ui.canUndo = document_.canUndo
  ui.canRedo = document_.canRedo
  contentBottom = document_.bottom
  applyView()
  if (changed) {
    lastEmitted = document_.serialize()
    model.value = lastEmitted
  }
}

// 草稿从外面换了（读到服务器上的草稿、提交后换新纸）：重新读入，回到纸的开头
watch(model, (value) => {
  if (value === lastEmitted) return
  lastEmitted = value
  document_ = InkDocument.parse(value)
  scrollY = 0
  sync(false)
})

// ---------- 落笔 ----------

interface ActiveStroke {
  id: number
  erasing: boolean
  stroke: InkStroke | null
  pointerType: string
  startedAt: number
  /** 落笔时画布在屏幕上的位置：写字时纸不动，不用每个点都量一次 */
  box: DOMRect
  /** 平滑过的笔压；还没读到真的笔压时是 null */
  pressure: number | null
  /** 浏览器预测的下几个点：先画出来，笔迹更跟手；只画不存，下一帧换成真的点 */
  predicted: InkPoint[]
}
let active: ActiveStroke | null = null
let liveFrame = 0

function toPage(event: PointerEvent): [number, number] {
  const box = active?.box ?? liveCanvas.value!.getBoundingClientRect()
  return [(event.clientX - box.left) / scale, (event.clientY - box.top) / scale + scrollY]
}

/** 这一笔的粗细（纸面坐标）：屏幕上要多粗，除以纸现在放大的倍数 */
function penWidth(): number {
  return Math.round(Math.min(16, Math.max(1.2, PEN_WIDTHS[pen.width] / scale)) * 100) / 100
}

/**
 * 笔压。Apple Pencil 在 Safari 里给的是“力度 / 最大力度”，写字时大多在 0.1–0.4：先过一条曲线（0.6 次方），
 * 让平常写字的力度落在 0.5 上下（正常粗细），再和前一个点平滑一下，不会一下粗一下细。
 * 手指、鼠标，或者关了笔压：固定 0.5。
 */
function pressureOf(event: PointerEvent, current: ActiveStroke): number {
  if (event.pointerType !== 'pen' || !pen.pressure || !(event.pressure > 0)) return current.pressure ?? 0.5
  const curved = Math.pow(Math.min(1, event.pressure), 0.6)
  if (current.pressure === null) {
    // 落笔那一下有时读不到笔压：前面已经记下的点用第一个真的笔压补上
    current.stroke?.pts.forEach((point) => (point[2] = curved))
    current.pressure = curved
  } else {
    current.pressure += (curved - current.pressure) * 0.35
  }
  return current.pressure
}

function addPoint(event: PointerEvent) {
  if (!active) return
  const [x, y] = toPage(event)
  if (active.erasing) {
    if (document_.eraseAt(x, y, ERASER_PX / scale)) redraw()
    return
  }
  const pressure = pressureOf(event, active)
  const points = active.stroke!.pts
  const last = points.at(-1)
  if (last && Math.abs(last[0] - x) < 0.6 && Math.abs(last[1] - y) < 0.6) return
  points.push([x, y, pressure])
}

// 手写笔悬在纸上方、还没碰到时（Safari 16.1 起，M2 以后的 iPad Pro 等支持 Apple Pencil 悬停）：
// 显示笔尖会落在哪、有多粗；橡皮显示擦得到的范围
const hover = reactive({ on: false, x: 0, y: 0 })
const hoverSize = computed(() => (tool.value === 'eraser' ? ERASER_PX * 2 : PEN_WIDTHS[pen.width]))

function showHover(event: PointerEvent) {
  const box = liveCanvas.value!.getBoundingClientRect()
  hover.on = true
  hover.x = event.clientX - box.left
  hover.y = event.clientY - box.top
}

// 落笔期间，手掌搁在纸外面拖动也不能滚动页面
function stopTouchScroll(event: TouchEvent) {
  event.preventDefault()
}
function blockScroll(on: boolean) {
  if (on) document.addEventListener('touchmove', stopTouchScroll, { passive: false })
  else document.removeEventListener('touchmove', stopTouchScroll)
}

function capture(event: PointerEvent) {
  try {
    liveCanvas.value!.setPointerCapture(event.pointerId)
  } catch {
    // 合成事件没有真实指针，捕获不了也照常写
  }
}

function onPointerDown(event: PointerEvent) {
  stopGlide()
  if (event.pointerType === 'pen' && !penSeen) {
    penSeen = true
    toast('已识别手写笔，手指不会在纸上留下笔迹，可以用来拖动纸面')
  }
  if (event.pointerType === 'touch') {
    event.preventDefault()
    capture(event)
    fingers.set(event.pointerId, event.clientY)
    if (penSeen) {
      // 用笔的人：手指只拖纸
      if (!active) startDrag()
      return
    }
    if (fingers.size === 2 && active?.pointerType === 'touch' && event.timeStamp - active.startedAt < TWO_FINGER_WINDOW) {
      // 两根手指几乎同时落下：是在拖纸，不是写字，刚开始的那一笔不要
      cancelStroke()
      startDrag()
      return
    }
    if (drag) {
      drag.lastY = averageFinger()
      return
    }
    if (fingers.size > 1) return // 写字时第二个触点（另一根手指、手掌）被忽略
  }
  if (active || drag) return // 一次只认一个落笔点
  if (event.pointerType === 'mouse' && event.button !== 0) return
  event.preventDefault()
  capture(event)
  // 笔杆上的橡皮按钮（button 5）直接当橡皮用
  const erasing = tool.value === 'eraser' || event.button === 5 || (event.buttons & 32) === 32
  active = {
    id: event.pointerId,
    erasing,
    stroke: erasing ? null : { pts: [], w: penWidth() },
    pointerType: event.pointerType,
    startedAt: event.timeStamp,
    box: liveCanvas.value!.getBoundingClientRect(),
    pressure: null,
    predicted: [],
  }
  hover.on = false
  penMenu.value = false
  blockScroll(true)
  addPoint(event)
  liveFrame ||= requestAnimationFrame(drawLive)
}

function onPointerMove(event: PointerEvent) {
  if (fingers.has(event.pointerId)) {
    fingers.set(event.pointerId, event.clientY)
    if (drag) {
      event.preventDefault()
      moveDrag(event.timeStamp)
      return
    }
  }
  if (!active || event.pointerId !== active.id) {
    if (event.pointerType === 'pen' && !active && event.buttons === 0) showHover(event)
    return
  }
  event.preventDefault()
  // 浏览器把一帧里的多个采样点合并了，取回来线条才平滑（Apple Pencil 每秒 240 个点，一帧里有好几个）
  const samples = event.getCoalescedEvents?.() ?? []
  if (samples.length) samples.forEach(addPoint)
  else addPoint(event)
  if (active.stroke) {
    const pressure = active.stroke.pts.at(-1)?.[2] ?? 0.5
    active.predicted = (event.getPredictedEvents?.() ?? []).map((sample): InkPoint => [...toPage(sample), pressure])
  }
  liveFrame ||= requestAnimationFrame(drawLive)
}

/** 抬笔，或者被系统打断（来电、系统手势、切出应用）：已经写下的部分保留。 */
function finish(event: PointerEvent) {
  if (fingers.delete(event.pointerId) && drag) {
    if (fingers.size) drag.lastY = averageFinger()
    else endDrag()
  }
  if (!active || event.pointerId !== active.id) return
  const done = active
  active = null
  blockScroll(false)
  if (done.erasing) document_.endErase()
  else if (done.stroke) document_.addStroke(done.stroke)
  clearLive()
  sync(true)
}

/** 丢掉正在写的这一笔（发现其实是两指拖纸）。橡皮已经擦掉的照常算一步，可以撤销。 */
function cancelStroke() {
  if (!active) return
  if (active.erasing) document_.endErase()
  active = null
  blockScroll(false)
  clearLive()
  sync(true)
}

// ---------- 拖纸 ----------
// 手指：用笔的人一根手指就拖；只用手指写的人两指拖。鼠标和触控板：滚轮，或者拖右边的滚动条。

/** 第二根手指在第一根落下后这么短的时间内落下，算两指拖纸（毫秒） */
const TWO_FINGER_WINDOW = 250
/** 纸上的手指：pointerId → 当前的 clientY */
const fingers = new Map<number, number>()
let drag: { lastY: number; lastTime: number; velocity: number } | null = null
let glideFrame = 0

function averageFinger(): number {
  let sum = 0
  for (const y of fingers.values()) sum += y
  return sum / fingers.size
}

function startDrag() {
  drag = { lastY: averageFinger(), lastTime: performance.now(), velocity: 0 }
}

function moveDrag(time: number) {
  if (!drag) return
  const y = averageFinger()
  const delta = (drag.lastY - y) / scale // 手指往上推，纸往上走
  const elapsed = Math.max(1, time - drag.lastTime)
  // 速度取最近几次移动的平滑值，松手后按它滑一段
  drag.velocity = drag.velocity * 0.6 + (delta / elapsed) * 0.4
  drag.lastY = y
  drag.lastTime = time
  scrollTo(scrollY + delta)
}

function endDrag() {
  const velocity = drag && performance.now() - drag.lastTime < 80 ? drag.velocity : 0
  drag = null
  if (Math.abs(velocity) > 0.05) glide(velocity)
}

/** 松手后的惯性：速度逐渐衰减，碰到纸的两头就停 */
function glide(velocity: number) {
  let last = performance.now()
  const step = (now: number) => {
    const elapsed = now - last
    last = now
    const before = scrollY
    scrollTo(scrollY + velocity * elapsed)
    velocity *= Math.pow(0.94, elapsed / 16)
    glideFrame = Math.abs(velocity) > 0.02 && scrollY !== before ? requestAnimationFrame(step) : 0
  }
  glideFrame = requestAnimationFrame(step)
}

function stopGlide() {
  if (glideFrame) cancelAnimationFrame(glideFrame)
  glideFrame = 0
}

function onWheel(event: WheelEvent) {
  if (event.ctrlKey) return // 触控板捏合缩放：交给浏览器
  if (active) {
    event.preventDefault()
    return
  }
  stopGlide()
  const unit = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? viewHeight * scale : 1
  const before = scrollY
  scrollTo(scrollY + (event.deltaY * unit) / scale)
  // 纸滚到头了：让页面接着滚
  if (scrollY !== before) event.preventDefault()
}

let thumbDrag: { id: number; startY: number; startScroll: number } | null = null

function onThumbDown(event: PointerEvent) {
  if (event.pointerType === 'mouse' && event.button !== 0) return
  event.preventDefault()
  event.stopPropagation()
  stopGlide()
  ;(event.currentTarget as HTMLElement).setPointerCapture?.(event.pointerId)
  thumbDrag = { id: event.pointerId, startY: event.clientY, startScroll: scrollY }
}
function onThumbMove(event: PointerEvent) {
  if (!thumbDrag || event.pointerId !== thumbDrag.id) return
  const track = sheet.value!.clientHeight
  const length = Math.max(paperHeight(), scrollY + viewHeight)
  scrollTo(thumbDrag.startScroll + ((event.clientY - thumbDrag.startY) / track) * length)
}
function onThumbUp(event: PointerEvent) {
  if (thumbDrag?.id === event.pointerId) thumbDrag = null
}

// ---------- 工具栏 ----------

function undo() {
  const range = document_.undo()
  sync(true)
  reveal(range)
}
function redo() {
  const range = document_.redo()
  sync(true)
  reveal(range)
}
function clearAll() {
  if (ui.empty) return
  document_.clear()
  scrollY = 0
  sync(true)
  toast('已清空，可以撤销')
}

function onKeydown(event: KeyboardEvent) {
  if (!(event.ctrlKey || event.metaKey) || event.key.toLowerCase() !== 'z') return
  // 光标在打字框里时不拦截；手写板不在屏幕上时也不管
  if ((event.target as HTMLElement).closest?.('input, textarea, [contenteditable]')) return
  if (!sheet.value?.offsetParent) return
  event.preventDefault()
  if (event.shiftKey) redo()
  else undo()
}

// ---------- 导出 ----------

/**
 * 交给模型的图片：只导出写了字的部分，太长时在两行字之间切开，每张不超过 1200×1600。
 * 永远是白底黑字，不管屏幕是深色还是浅色。
 */
async function exportImages(): Promise<Blob[]> {
  const blobs: Blob[] = []
  for (const [top, bottom] of sliceRanges(document_.strokes)) {
    const canvas = document.createElement('canvas')
    canvas.width = PAGE_WIDTH
    canvas.height = bottom - top
    const context = canvas.getContext('2d')!
    context.fillStyle = '#ffffff'
    context.fillRect(0, 0, canvas.width, canvas.height)
    context.translate(0, -top)
    context.fillStyle = EXPORT_INK
    for (const stroke of document_.strokes) {
      const [a, b] = strokeBounds(stroke)
      if (b >= top && a <= bottom) context.fill(buildPath(stroke))
    }
    const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, 'image/png'))
    if (blob) blobs.push(blob)
  }
  return blobs
}

defineExpose({ exportImages, isEmpty: () => document_.isEmpty })

// ---------- 生命周期 ----------

let observer: ResizeObserver | undefined
const darkScheme = window.matchMedia('(prefers-color-scheme: dark)')
function onSchemeChange() {
  readInkColor()
  redraw()
}

onMounted(() => {
  observer = new ResizeObserver(resize)
  observer.observe(sheet.value!)
  darkScheme.addEventListener('change', onSchemeChange)
  document.addEventListener('keydown', onKeydown)
  sync(false)
})
onBeforeUnmount(() => {
  observer?.disconnect()
  darkScheme.removeEventListener('change', onSchemeChange)
  document.removeEventListener('keydown', onKeydown)
  blockScroll(false)
  stopGlide()
  if (liveFrame) cancelAnimationFrame(liveFrame)
})
</script>

<template>
  <div class="pad" :class="{ fill }">
    <div class="tools" role="toolbar" aria-label="手写工具">
      <!-- 笔：已经选着笔时再点一下，弹出粗细和笔压 -->
      <PopoverRoot v-model:open="penMenu">
        <PopoverTrigger v-if="tool === 'pen'" as-child>
          <button type="button" aria-pressed="true"><PhPencilSimple :size="20" />笔<PhCaretDown :size="12" class="caret" /></button>
        </PopoverTrigger>
        <button v-else type="button" aria-pressed="false" @click="tool = 'pen'">
          <PhPencilSimple :size="20" />笔<PhCaretDown :size="12" class="caret" />
        </button>
        <PopoverPortal>
          <PopoverContent class="pen-menu" side="bottom" align="start" :side-offset="6" :collision-padding="8">
            <p class="pen-menu-label">粗细</p>
            <div class="widths" role="radiogroup" aria-label="笔的粗细">
              <button
                v-for="key in PEN_CHOICES"
                :key="key"
                type="button"
                role="radio"
                :aria-checked="pen.width === key"
                @click="pen.width = key"
              >
                <span class="swatch" :style="{ height: `${PEN_WIDTHS[key]}px` }" />{{ WIDTH_LABELS[key] }}
              </button>
            </div>
            <Toggle v-model="pen.pressure" label="笔压" hint="手写笔用力写粗一点，轻写细一点" />
          </PopoverContent>
        </PopoverPortal>
      </PopoverRoot>
      <button type="button" :aria-pressed="tool === 'eraser'" @click="tool = 'eraser'"><PhEraser :size="20" />橡皮</button>
      <span class="sep" />
      <button type="button" aria-label="撤销" :disabled="!ui.canUndo" @click="undo"><PhArrowArcLeft :size="20" /></button>
      <button type="button" aria-label="重做" :disabled="!ui.canRedo" @click="redo"><PhArrowArcRight :size="20" /></button>
      <button type="button" aria-label="清空纸面" :disabled="ui.empty" @click="clearAll">清空</button>
      <!-- 外面放在工具栏右头的按钮（铺满 / 收起，铺满时还有提示、提交） -->
      <template v-if="$slots.end">
        <span class="fill-gap" />
        <slot name="end" />
      </template>
    </div>
    <div
      ref="sheet"
      class="sheet"
      :class="{ erasing: tool === 'eraser' }"
      :style="{ backgroundPositionY: `${11 + ui.dotOffset}px` }"
      @wheel="onWheel"
    >
      <canvas ref="ink" />
      <canvas
        ref="live"
        class="live"
        aria-label="手写纸"
        @pointerdown="onPointerDown"
        @pointermove="onPointerMove"
        @pointerup="finish"
        @pointercancel="finish"
        @lostpointercapture="finish"
        @pointerleave="hover.on = false"
        @contextmenu.prevent
      />
      <!-- 手写笔悬停时笔尖会落在哪：笔是一个和笔迹一样粗的点，橡皮是擦得到的圈 -->
      <div
        v-show="hover.on"
        class="hover"
        :class="{ erase: tool === 'eraser' }"
        aria-hidden="true"
        :style="{
          width: `${hoverSize}px`,
          height: `${hoverSize}px`,
          transform: `translate(${hover.x - hoverSize / 2}px, ${hover.y - hoverSize / 2}px)`,
        }"
      />
      <p v-if="ui.empty" class="hint">
        在这里写解答
        <span>纸可以一直往下写：两指上下拖动纸面（用笔时一指），或用滚轮</span>
      </p>
      <p v-if="ui.atEnd" class="end">纸写到底了</p>
      <div
        v-show="ui.scrollable"
        class="scrollbar"
        aria-hidden="true"
        :style="{ top: `${ui.thumbTop}%`, height: `${ui.thumbSize}%` }"
        @pointerdown="onThumbDown"
        @pointermove="onThumbMove"
        @pointerup="onThumbUp"
        @pointercancel="onThumbUp"
      />
    </div>
  </div>
</template>

<style scoped>
.pad {
  -webkit-user-select: none;
  user-select: none;
  -webkit-touch-callout: none;
}
.tools {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 2px;
  margin-bottom: 8px;
}
.tools button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  min-width: 44px;
  min-height: 40px;
  padding: 0 10px;
  border-radius: 10px;
  font-size: 13px;
  color: var(--ink2);
}
.tools button[aria-pressed='true'] {
  background: var(--fill);
  color: var(--ink);
}
.fill-gap {
  flex: 1;
}
.caret {
  margin-left: -2px;
  opacity: 0.6;
}
/* 笔的设置（粗细、笔压）：从「笔」下面弹出来。弹层由 Reka 渲染在 body 下，外框拿不到 scoped 的标记 */
:global(.pen-menu) {
  width: 260px;
  padding: 12px 14px 6px;
  border-radius: 14px;
  background: var(--bg);
  box-shadow: var(--shadow-pop);
}
.pen-menu-label {
  font-size: 13px;
  color: var(--ink2);
}
.widths {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 6px;
  margin: 6px 0 8px;
}
.widths button {
  display: grid;
  justify-items: center;
  align-content: center;
  gap: 6px;
  min-height: 52px;
  border-radius: 10px;
  font-size: 13px;
  color: var(--ink2);
}
.widths button[aria-checked='true'] {
  background: var(--fill);
  color: var(--ink);
}
.swatch {
  width: 28px;
  border-radius: 99px;
  background: var(--ink);
}
/* 悬停的笔尖：不挡落笔（pointer-events: none），跟着笔走不做过渡 */
.hover {
  position: absolute;
  top: 0;
  left: 0;
  border-radius: 50%;
  background: var(--stroke);
  opacity: 0.45;
  pointer-events: none;
}
.hover.erase {
  background: transparent;
  border: 1.5px solid var(--ink3);
  opacity: 1;
}
.sep {
  width: 1px;
  height: 20px;
  margin: 0 4px;
  background: var(--line);
}
/* 纸的窗口：4:3，点阵背景跟着纸走；写字时不滚动页面、不缩放、不弹选字菜单 */
.sheet {
  position: relative;
  width: 100%;
  aspect-ratio: 4 / 3;
  border-radius: var(--r-card);
  background-color: var(--paper);
  background-image: radial-gradient(var(--dot) 1px, transparent 1.2px);
  background-size: 22px 22px;
  background-position-x: 11px;
  box-shadow: 0 0 0 1px var(--line);
  overflow: hidden;
  touch-action: none;
  overscroll-behavior: contain;
}
/* 撑满：外面是一列 flex，纸的窗口占掉剩下的高度 */
.pad.fill {
  flex: 1 1 0;
  display: flex;
  flex-direction: column;
  min-height: 0;
}
.fill .tools {
  flex: none;
}
.fill .sheet {
  flex: 1;
  min-height: 200px;
  aspect-ratio: auto;
}
.sheet canvas {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
}
.live {
  touch-action: none;
  cursor: crosshair;
}
.erasing .live {
  cursor: cell;
}
.hint {
  position: absolute;
  left: 16px;
  right: 16px;
  top: 40%;
  text-align: center;
  color: var(--ink3);
  pointer-events: none;
}
.hint span {
  display: block;
  margin-top: 6px;
  font-size: 13px;
}
.end {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 8px;
  text-align: center;
  font-size: 13px;
  color: var(--ink3);
  pointer-events: none;
}
/* 滚动条：看得见纸有多长、现在在哪；鼠标可以拖。命中区比看到的宽。 */
.scrollbar {
  position: absolute;
  right: 0;
  width: 16px;
  cursor: grab;
  touch-action: none;
}
.scrollbar::after {
  content: '';
  position: absolute;
  top: 4px;
  bottom: 4px;
  right: 4px;
  width: 4px;
  border-radius: 2px;
  background: var(--ink3);
  opacity: 0.5;
}
</style>
