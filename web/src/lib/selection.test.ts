// @vitest-environment jsdom
import { describe, expect, it } from 'vitest'

import { renderRich } from './rich'
import { MAX_QUOTE, quoteOf } from './selection'

function select(html: string): Range {
  const root = document.createElement('div')
  root.innerHTML = html
  document.body.append(root)
  const range = document.createRange()
  range.selectNodeContents(root)
  return range
}

describe('选中的内容转成文字', () => {
  it('公式按 LaTeX 发出去，不是渲染出来的乱码', () => {
    const range = select(renderRich('设 $u=\\ln x$，则\n\n$$\\int u\\,dv=uv-\\int v\\,du$$'))
    expect(quoteOf(range)).toBe('设 $u=\\ln x$，则 $\\int u\\,dv=uv-\\int v\\,du$')
  })

  it('公式里的引号、尖括号原样还原', () => {
    expect(quoteOf(select(renderRich('$a<b$ 且 $s="x"$')))).toBe('$a<b$ 且 $s="x"$')
  })

  it('图换成“〔图〕”，空白合并，太长截断', () => {
    expect(quoteOf(select('<p>看图</p><figure><svg></svg></figure><p>  再看   这里 </p>'))).toBe('看图〔图〕 再看 这里')
    expect(quoteOf(select(`<p>${'长'.repeat(MAX_QUOTE + 50)}</p>`))).toHaveLength(MAX_QUOTE)
  })
})
