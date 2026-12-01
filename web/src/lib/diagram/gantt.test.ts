import { describe, expect, it } from 'vitest'

import { parseGantt, renderGantt } from './gantt'

const label = (text: string) => `[${text}]`
const lines = (...rows: string[]) => rows.join('\n')

describe('甘特图、时空图', () => {
  it('一行一个对象，段可以带阶段名；写反了的段和不认识的行跳过', () => {
    const rows = parseGantt(lines('P1: 0-3, 7-9', 'I1：0~1 IF，1..2 ID', 'P2: 5-4', '随便一行'))
    expect(rows).toEqual([
      {
        name: 'P1',
        segments: [
          { start: 0, end: 3, text: '' },
          { start: 7, end: 9, text: '' },
        ],
      },
      {
        name: 'I1',
        segments: [
          { start: 0, end: 1, text: 'IF' },
          { start: 1, end: 2, text: 'ID' },
        ],
      },
    ])
  })

  it('段的位置按时间算：起点 7 的段在起点 0 的段右边', () => {
    const html = renderGantt(lines('P1: 0-3, 7-9', 'P2: 3-7'), label)!
    const xs = [...html.matchAll(/<rect class="gantt-bar[^"]*" x="([\d.]+)"/g)].map((m) => Number(m[1]))
    expect(xs[0]!).toBeLessThan(xs[2]!)
    expect(xs[2]!).toBeLessThan(xs[1]!)
    expect(html).toContain('[9]')
  })

  it('同一个阶段名同一种颜色', () => {
    const html = renderGantt(lines('I1: 0-1 IF, 1-2 ID', 'I2: 1-2 IF, 2-3 ID'), label)!
    const colors = [...html.matchAll(/gantt-bar (c\d)/g)].map((m) => m[1])
    expect(colors).toEqual(['c1', 'c2', 'c1', 'c2'])
  })

  it('没有时间段时返回 null', () => {
    expect(renderGantt('只是文字', label)).toBeNull()
  })
})
