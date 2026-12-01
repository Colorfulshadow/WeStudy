// @vitest-environment jsdom
import { describe, expect, it } from 'vitest'

import { renderRich } from '../rich'
import { parsePlot, renderPlot } from './plot'

const label = (text: string) => `[${text}]`

describe('代码块', () => {
  it('认出各类对象，写错的行跳过', () => {
    const spec = parsePlot(
      [
        'x: -pi .. pi | pi/2',
        'f: sin(x) | $y=\\sin x$',
        'f: 这不是表达式',
        'point: A(1, 2)',
        'segment: A -> (0, 0) | dash',
        'vector: (2, 1) | $\\boldsymbol{u}$',
        'area: x^2, 0 | x: 0..1',
        'eq: x^2/4 + y^2 = 1',
        'curve: cos(t), sin(t) | t: 0..pi',
        'circle: (0, 0), 2',
        'polygon: (0,0) (1,0) (1,1) | fill',
        'angle: (1,0), (0,0), (0,1) | right',
        'text: (1, 1) | $D$',
      ].join('\n'),
    )
    expect(spec?.items.map((item) => item.kind)).toEqual([
      'f',
      'point',
      'segment',
      'vector',
      'area',
      'eq',
      'curve',
      'circle',
      'polygon',
      'angle',
      'text',
    ])
    expect(spec?.x.step).toBeCloseTo(Math.PI / 2)
  })

  it('标注里的 y=x^2 不当成范围；公式里的 |x| 不当成分隔', () => {
    const spec = parsePlot('f: x^2 | y=x^2\nf: abs(x) | $y=|x|$')
    expect(spec?.items.map((item) => item.label)).toEqual(['y=x^2', '$y=|x|$'])
  })

  it('一行都不认识时原样显示代码', () => {
    const html = renderPlot('随便写的 <b>字</b>', label)
    expect(html).toContain('plot-raw')
    expect(html).toContain('&lt;b&gt;')
  })

  it('画出 SVG 和标注', () => {
    const html = renderPlot('x: -2..2\nf: x^2 | $y=x^2$\npoint: (1, 1) | P', label)
    expect(html).toContain('<svg viewBox="0 0 480 ')
    expect(html).toContain('plot-curve c1')
    expect(html).toContain('[$y=x^2$]')
    expect(html).toContain('[$P$]')
    expect(html).toContain('[$O$]')
  })

  it('π 的倍数作刻度', () => {
    const html = renderPlot('x: -2pi .. 2pi | pi/2\nf: tan(x)', label)
    expect(html).toContain('[π/2]')
    expect(html).toContain('[3π/2]')
    expect(html).toContain('[−π]')
  })

  it('数轴：只有横轴，0 也标数字，空心点', () => {
    const html = renderPlot(['axes: x', 'x: -3..3', 'point: (1, 0) | open', 'segment: (-2, 0) -> (1, 0) | blue'].join('\n'), label)
    expect(html).not.toContain('plot-grid')
    expect(html).toContain('[0]')
    expect(html).toContain('plot-dot ink open')
    expect(html).not.toContain('[$y$]')
  })

  it('渐近线两侧不连起来', () => {
    const html = renderPlot('x: -3..3\ny: -3..3\nf: 1/x', label)
    const d = /plot-curve c1" d="([^"]*)"/.exec(html)?.[1] ?? ''
    expect(d.match(/M/g)?.length).toBe(2)
  })
})

describe('放进 Markdown', () => {
  it('plot 代码块画成图，经过清理还在', () => {
    const html = renderRich('如图：\n\n```plot\nx: -1..3\nf: x^2 - 2x | $y=x^2-2x$\n```\n\n求面积。')
    expect(html).toContain('<svg')
    expect(html).toContain('<path')
    expect(html).toContain('class="katex"')
    expect(html).toContain('求面积')
  })

  it('一行的地方用〔图〕代替', () => {
    expect(renderRich('如图 ```plot\nf: x\n``` 求斜率', true)).toBe('如图 〔图〕 求斜率')
  })

  it('树和 Mermaid 也认；Mermaid 先放占位，原文经过转义', () => {
    const lines = (...rows: string[]) => rows.join('\n')
    const tree = renderRich(lines('```tree', '8', '  3', '  10', '```'))
    expect(tree).toContain('tree-node')
    const flow = renderRich(lines('```mermaid', 'flowchart LR', '  A[<b>x</b>] --> B', '```'))
    expect(flow).toContain('data-diagram="mermaid"')
    expect(flow).toContain('&lt;b&gt;')
    const inline = renderRich(lines('看 ```mermaid', 'flowchart LR', 'A-->B', '``` 和 ```tree', 'A', '```'), true)
    expect(inline).toBe('看 〔图〕 和 〔图〕')
  })

  it('别的代码块照常显示', () => {
    expect(renderRich('```c\nint a;\n```')).toContain('<pre><code class="hljs">')
  })
})
