import { describe, expect, it } from 'vitest'

import {
  EXPORT_MARGIN,
  InkDocument,
  type InkStroke,
  MAX_HEIGHT,
  MIN_SLICE,
  SLICE_HEIGHT,
  sliceRanges,
  strokeBounds,
  strokeHit,
} from './ink'

function line(x: number, y: number): InkStroke {
  return {
    pts: [
      [x, y, 0.5],
      [x + 40, y, 0.5],
    ],
  }
}

/** 文档里的笔画（用起点坐标代表一笔），方便比较 */
function snapshot(document: InkDocument): string {
  return JSON.stringify(document.strokes.map((stroke) => `${stroke.pts[0]![0]},${stroke.pts[0]![1]}`))
}

describe('手写笔迹模型', () => {
  it('落笔出线，撤销和重做', () => {
    const document = new InkDocument()
    expect(document.isEmpty).toBe(true)
    document.addStroke(line(10, 10))
    document.addStroke(line(10, 60))
    expect(document.strokes).toHaveLength(2)
    document.undo()
    expect(document.strokes).toHaveLength(1)
    document.redo()
    expect(document.strokes).toHaveLength(2)
    expect(document.canRedo).toBe(false)
  })

  it('没有点的一笔不算数', () => {
    const document = new InkDocument()
    document.addStroke({ pts: [] })
    expect(document.canUndo).toBe(false)
  })

  it('橡皮擦掉碰到的整笔，一次手势算一步撤销，撤销后回到原来的顺序', () => {
    const document = new InkDocument()
    const strokes = [line(10, 10), line(10, 30), line(10, 200)]
    strokes.forEach((stroke) => document.addStroke(stroke))
    expect(document.eraseAt(30, 12)).toBe(true) // 碰到第 1 笔
    expect(document.eraseAt(30, 32)).toBe(true) // 同一手势里又碰到第 2 笔
    expect(document.eraseAt(600, 600)).toBe(false)
    document.endErase()
    expect(document.strokes).toEqual([strokes[2]])
    document.undo()
    expect(document.strokes).toEqual(strokes)
    document.redo()
    expect(document.strokes).toEqual([strokes[2]])
  })

  it('清空可以撤销', () => {
    const document = new InkDocument()
    document.addStroke(line(10, 10))
    document.clear()
    expect(document.isEmpty).toBe(true)
    document.undo()
    expect(document.strokes).toHaveLength(1)
  })

  it('长纸：写在很下面也算，撤销时告诉界面变化在哪里', () => {
    const document = new InkDocument()
    document.addStroke(line(10, 10))
    document.addStroke(line(10, 3000))
    expect(document.bottom).toBe(strokeBounds(line(10, 3000))[1])
    const range = document.undo()!
    expect(range[0]).toBeLessThan(3000)
    expect(range[1]).toBeGreaterThan(3000)
    expect(document.undo()![1]).toBeLessThan(100)
    expect(document.undo()).toBeNull()
  })

  it('存草稿再读回来，笔迹不变（坐标保留一位小数）', () => {
    const document = new InkDocument()
    document.addStroke({ pts: [[10.123, 20.987, 0.456]] })
    document.addStroke(line(5, 2000))
    const restored = InkDocument.parse(document.serialize())
    expect(restored.strokes).toHaveLength(2)
    expect(restored.strokes[0]!.pts[0]).toEqual([10.1, 21, 0.46])
    expect(restored.strokes[1]!.pts[0]).toEqual([5, 2000, 0.5])
    expect(restored.canUndo).toBe(false)
    expect(InkDocument.parse('不是 JSON').isEmpty).toBe(true)
    expect(InkDocument.parse('').isEmpty).toBe(true)
    expect(new InkDocument().serialize()).toBe('')
  })

  it('记了粗细的笔画存起来再读回来，粗细还在；没记的照旧是点的数组', () => {
    const document = new InkDocument()
    document.addStroke({ pts: [[10, 10, 0.5]], w: 3.456 })
    document.addStroke(line(5, 100))
    const text = document.serialize()
    expect(JSON.parse(text)[0][0]).toEqual({ w: 3.46, p: [[10, 10, 0.5]] })
    expect(Array.isArray(JSON.parse(text)[0][1])).toBe(true)
    const restored = InkDocument.parse(text)
    expect(restored.strokes[0]).toEqual({ pts: [[10, 10, 0.5]], w: 3.46 })
    expect(restored.strokes[1]!.w).toBeUndefined()
    // 坏掉的一笔不要，别的照常
    expect(InkDocument.parse(JSON.stringify([[{ w: 3 }, { w: 'x', p: [[1, 2, 0.5]] }]])).strokes).toEqual([{ pts: [[1, 2, 0.5]] }])
  })

  it('笔画越粗，上下范围留得越多；橡皮的半径可以按屏幕上的大小给', () => {
    expect(strokeBounds({ pts: [[0, 100, 0.5]], w: 3 })).toEqual([92, 108]) // 细笔也至少留 8
    expect(strokeBounds({ pts: [[0, 100, 0.5]], w: 14 })).toEqual([86, 114])
    const document = new InkDocument()
    document.addStroke(line(10, 10))
    expect(document.eraseAt(30, 40, 16)).toBe(false)
    expect(document.eraseAt(30, 40, 40)).toBe(true)
  })

  it('以前按页存的草稿：一页接一页往下排', () => {
    const legacy = JSON.stringify([[[[10, 10, 0.5]]], [], [[[20, 30, 0.5]]]])
    const restored = InkDocument.parse(legacy)
    expect(restored.strokes.map((stroke) => stroke.pts[0])).toEqual([
      [10, 10, 0.5],
      [20, 1830, 0.5],
    ])
  })

  it('只有一个点的笔画也能被橡皮碰到', () => {
    expect(strokeHit({ pts: [[100, 100, 0.5]] }, 108, 100, 16)).toBe(true)
    expect(strokeHit({ pts: [[100, 100, 0.5]] }, 140, 100, 16)).toBe(false)
  })

  it('随机操作 200 次：每一步撤销都回到上一步的样子，重做都回到下一步的样子', () => {
    // 固定种子的伪随机数，失败时可以重现
    let seed = 20261005
    const random = () => {
      seed = (seed * 1664525 + 1013904223) % 4294967296
      return seed / 4294967296
    }
    const document = new InkDocument()
    const history: string[] = [snapshot(document)]

    for (let step = 0; step < 200; step++) {
      const before = snapshot(document)
      const roll = random()
      if (roll < 0.5) {
        document.addStroke(line(Math.floor(random() * 1000), Math.floor(random() * 4000)))
      } else if (roll < 0.68) {
        const target = document.strokes[Math.floor(random() * document.strokes.length)]
        if (target) document.eraseAt(target.pts[0]![0] + 10, target.pts[0]![1])
        document.endErase()
      } else if (roll < 0.76) {
        document.clear()
      } else if (roll < 0.9) {
        // 撤销后的内容必须和上一步记录的一样
        if (document.canUndo) {
          document.undo()
          history.pop()
          expect(snapshot(document)).toBe(history.at(-1)!)
        }
        continue
      } else {
        // 没有可重做的东西时，重做什么都不变
        if (!document.canRedo) {
          document.redo()
          expect(snapshot(document)).toBe(before)
        }
        continue
      }
      // 只在真的改了内容时才记一步
      const after = snapshot(document)
      if (after !== before) history.push(after)
    }

    // 循环可能停在几次撤销之后：先重做完，记下最远的样子
    while (document.canRedo) document.redo()
    const latest = snapshot(document)
    // 一路撤销到底：回到空白纸
    while (document.canUndo) document.undo()
    expect(document.strokes).toEqual([])
    // 再一路重做到底：回到最远的样子
    while (document.canRedo) document.redo()
    expect(snapshot(document)).toBe(latest)
  })
})

describe('导出切图', () => {
  it('空白纸不导出', () => {
    expect(sliceRanges([])).toEqual([])
  })

  it('写得不长：一张图，只包住写了字的部分', () => {
    const [range, ...rest] = sliceRanges([line(10, 300), line(10, 500)])
    expect(rest).toEqual([])
    expect(range![0]).toBeGreaterThan(200)
    expect(range![1] - range![0]).toBeLessThan(400)
  })

  it('写得长：在两行字之间切开，每张不超过上限', () => {
    // 每 60 一行，只在 1400 附近留一大段空白
    const strokes: InkStroke[] = []
    for (let y = 20; y < 1360; y += 60) strokes.push(line(10, y))
    for (let y = 1500; y < 3000; y += 60) strokes.push(line(10, y))
    const ranges = sliceRanges(strokes)
    expect(ranges.length).toBeGreaterThan(1)
    const cut = ranges[0]![1]
    expect(cut).toBeGreaterThan(1360)
    expect(cut).toBeLessThan(1500)
    for (const [top, bottom] of ranges) expect(bottom - top).toBeLessThanOrEqual(SLICE_HEIGHT)
    // 每一笔都完整地落在某一张图里
    for (const stroke of strokes) {
      const [a, b] = strokeBounds(stroke)
      expect(ranges.some(([top, bottom]) => a >= top && b <= bottom)).toBe(true)
    }
  })

  it('写满整张纸也最多 4 张图', () => {
    const strokes: InkStroke[] = []
    for (let y = 10; y < MAX_HEIGHT; y += 20) strokes.push(line(10, y)) // 密得没有空行，只能硬切
    const ranges = sliceRanges(strokes)
    expect(ranges.length).toBeLessThanOrEqual(4)
    expect(ranges[0]![1] - ranges[0]![0]).toBeGreaterThanOrEqual(MIN_SLICE)
    expect(ranges.at(-1)![1]).toBeGreaterThanOrEqual(MAX_HEIGHT - 20)
    expect(ranges.at(-1)![1]).toBeLessThanOrEqual(MAX_HEIGHT + EXPORT_MARGIN)
  })
})
