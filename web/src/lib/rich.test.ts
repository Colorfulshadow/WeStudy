// @vitest-environment jsdom
import { describe, expect, it } from 'vitest'

import { extractMath, renderRich } from './rich'

function dom(html: string): HTMLElement {
  const root = document.createElement('div')
  root.innerHTML = html
  return root
}

describe('公式', () => {
  it('行内公式和独立公式都交给 KaTeX', () => {
    const html = renderRich('取 $u=\\ln x$，则\n\n$$\\int u\\,dv=uv-\\int v\\,du$$\n\n定积分同样成立。')
    expect(html.match(/class="katex"/g)?.length).toBe(2)
    expect(html).toContain('math-block')
    expect(html).toContain('定积分同样成立')
  })

  it('\\( \\) 和 \\[ \\] 也认', () => {
    expect(renderRich('设 \\(x>0\\)。')).toContain('katex')
    expect(renderRich('\\[\nx^2\n\\]')).toContain('math-block')
  })

  it('跨行的 $$ 写在列表里也是一个公式', () => {
    const root = dom(renderRich('1. 由\n   $$\n   a^2+b^2\n   $$\n   得到结论\n2. 下一步'))
    expect(root.querySelectorAll('ol > li')).toHaveLength(2)
    expect(root.querySelector('li .math-block')?.querySelector('[data-tex]')?.getAttribute('data-tex')).toBe('a^2+b^2')
  })

  it('钱数不是公式；转义的 $ 是普通字符', () => {
    const html = renderRich('一本 $5，两本 $10。价格写成 \\$3。')
    expect(html).not.toContain('katex')
    expect(html).toContain('$5')
    expect(html).toContain('$3')
  })

  it('公式里的 * _ \\ 不会被当成 Markdown', () => {
    const root = dom(renderRich('$a_1 * b_2 * c_3$ 和 $x\\\\y$'))
    expect(root.querySelector('em')).toBeNull()
    expect([...root.querySelectorAll('[data-tex]')].map((node) => node.getAttribute('data-tex'))).toEqual([
      'a_1 * b_2 * c_3',
      'x\\\\y',
    ])
  })

  it('原文记在 data-tex 上（选中提问时还原成 LaTeX）', () => {
    const root = dom(renderRich('$a<b$'))
    expect(root.querySelector('[data-tex]')?.getAttribute('data-tex')).toBe('a<b')
  })

  it('写错的公式不会让整段消失', () => {
    const html = renderRich('前面 $\\frac{1}{$ 后面')
    expect(html).toContain('前面')
    expect(html).toContain('后面')
  })

  it('代码块和行内代码里的 $ 不是公式', () => {
    const { text, formulas } = extractMath('`echo $HOME` 和 $x$\n\n```bash\necho $PATH $1\n```\n$y$')
    expect(formulas.map((f) => f.tex)).toEqual(['x', 'y'])
    expect(text).toContain('`echo $HOME`')
    expect(text).toContain('echo $PATH $1')
  })
})

describe('表格', () => {
  it('单元格里的公式带竖线也不会把表格切开', () => {
    const source = [
      '| | 邻接矩阵 | 邻接表 |',
      '|---|---|---|',
      '| 空间复杂度 | $O(|V|^2)$ | 无向 $O(|V|+2|E|)$，有向 $O(|V|+|E|)$ |',
      '| 适用 | 稠密图 | 稀疏图 |',
    ].join('\n')
    const root = dom(renderRich(source))
    const rows = root.querySelectorAll('tbody tr')
    expect(rows).toHaveLength(2)
    const cells = rows[0]!.querySelectorAll('td')
    expect(cells).toHaveLength(3)
    expect(cells[1]!.querySelector('[data-tex]')?.getAttribute('data-tex')).toBe('O(|V|^2)')
    expect(cells[2]!.querySelectorAll('[data-tex]')).toHaveLength(2)
  })

  it('对齐方式照写', () => {
    const root = dom(renderRich('| a | b |\n|:-:|--:|\n| 1 | 2 |'))
    expect(root.querySelector('td')?.getAttribute('style')).toContain('center')
  })
})

describe('代码', () => {
  it('写了语言的代码块上色，标出语言', () => {
    const root = dom(renderRich('```c\nint main(void) {\n  printf("%d\\n", 1);\n}\n```'))
    expect(root.querySelector('.code-lang')?.textContent).toBe('C')
    expect(root.querySelector('.hljs-type')?.textContent).toBe('int')
    expect(root.querySelector('.hljs-string')?.textContent).toBe('"%d\\n"')
    expect(root.querySelector('pre')?.textContent).toContain('printf("%d\\n", 1);')
  })

  it('没写语言、不认识的语言：原样显示', () => {
    const plain = dom(renderRich('```\na < b && c\n```'))
    expect(plain.querySelector('.code-lang')).toBeNull()
    expect(plain.querySelector('pre')?.textContent).toBe('a < b && c\n')
    const unknown = dom(renderRich('```pascal\nbegin end\n```'))
    expect(unknown.querySelector('.code-lang')?.textContent).toBe('pascal')
  })

  it('汇编用短名字', () => {
    expect(dom(renderRich('```x86asm\nmov eax, 1\n```')).querySelector('.code-lang')?.textContent).toBe('x86 汇编')
    expect(dom(renderRich('```asm\nmov eax, 1\n```')).querySelector('.code-lang')?.textContent).toBe('x86 汇编')
  })

  it('缩进不算代码块', () => {
    const root = dom(renderRich('第一段\n\n    行首空了四格 $x$'))
    expect(root.querySelector('pre')).toBeNull()
    expect(root.querySelector('[data-tex]')).not.toBeNull()
  })

  it('代码里的 HTML 照原样显示', () => {
    const root = dom(renderRich('```html\n<title>首页</title>\n```'))
    expect(root.querySelector('title')).toBeNull()
    expect(root.querySelector('pre')?.textContent).toContain('<title>首页</title>')
  })
})

describe('扩展写法', () => {
  it('提示块：默认标题和自己写的标题', () => {
    const root = dom(renderRich('> [!WARNING]\n> 换元以后要换限。\n\n> [!TIP] 记法 $a^2$\n> 先写原函数。'))
    const blocks = root.querySelectorAll('.callout')
    expect(blocks).toHaveLength(2)
    expect(blocks[0]!.classList).toContain('warning')
    expect(blocks[0]!.querySelector('.callout-title')?.textContent).toBe('注意')
    expect(blocks[0]!.textContent).toContain('换元以后要换限')
    expect(blocks[1]!.querySelector('.callout-title [data-tex]')).not.toBeNull()
    expect(root.querySelector('blockquote')).toBeNull()
  })

  it('有脚注时提示块里不会多出一份脚注列表', () => {
    const root = dom(renderRich('> [!CAUTION] 标题\n> 内容[^1]\n\n[^1]: 注释'))
    expect(root.querySelectorAll('ol.footnotes')).toHaveLength(1)
    expect(root.querySelector('.callout ol')).toBeNull()
  })

  it('普通引用还是引用', () => {
    expect(dom(renderRich('> 老师原话')).querySelector('blockquote')?.textContent).toContain('老师原话')
  })

  it('任务列表', () => {
    const root = dom(renderRich('- [x] 求原函数\n- [ ] 代入上下限'))
    const boxes = root.querySelectorAll<HTMLInputElement>('li.task input[type="checkbox"]')
    expect(boxes).toHaveLength(2)
    expect(boxes[0]!.checked).toBe(true)
    expect(boxes[1]!.checked).toBe(false)
    expect(root.textContent).toContain('代入上下限')
  })

  it('删除线、小标题降级、分隔线', () => {
    const root = dom(renderRich('# 结论\n\n换元必换限，~~不用换限~~\n\n---\n\n范围 1~2 个，3~4 个'))
    expect(root.querySelector('h3')?.textContent).toBe('结论')
    expect(root.querySelector('s')?.textContent).toBe('不用换限')
    expect(root.querySelector('hr')).not.toBeNull()
    expect(root.textContent).toContain('1~2 个，3~4 个')
  })

  it('加粗挨着中文标点也认', () => {
    const root = dom(renderRich('**解决什么问题：**判断条件；**“一化”**是主体'))
    expect([...root.querySelectorAll('strong')].map((node) => node.textContent)).toEqual(['解决什么问题：', '“一化”'])
    expect(root.textContent).not.toContain('**')
  })

  it('C 的比较不会被当成高亮', () => {
    const root = dom(renderRich('空表时 head->next==head，满时 p==q。'))
    expect(root.querySelector('mark')).toBeNull()
    expect(root.textContent).toContain('head->next==head，满时 p==q')
  })

  it('脚注只编号，不做页内跳转', () => {
    const root = dom(renderRich('结论成立[^1]。\n\n[^1]: 见教材第 3 页。'))
    expect(root.querySelector('sup.footnote-ref')?.textContent).toBe('[1]')
    expect(root.querySelector('ol.footnotes li')?.textContent).toContain('见教材第 3 页')
    expect(root.querySelector('a')).toBeNull()
  })

  it('链接在新窗口打开；图片不显示', () => {
    const root = dom(renderRich('[教材](https://example.com) ![图](https://example.com/a.png)'))
    expect(root.querySelector('a')?.getAttribute('target')).toBe('_blank')
    expect(root.querySelector('img')).toBeNull()
  })
})

describe('安全和一行的模式', () => {
  it('inline 模式不包段落，图换成“〔图〕”', () => {
    const html = renderRich('计算 $\\int_0^1 x\\,dx$\n```plot\nf: x\n```', true)
    expect(html.startsWith('计算')).toBe(true)
    expect(html).not.toContain('<p>')
    expect(html).toContain('〔图〕')
  })

  it('原文里的 HTML 和脚本不会被执行', () => {
    const html = renderRich('<img src=x onerror="alert(1)"><script>alert(2)</script> **加粗**')
    expect(html).not.toContain('<img')
    expect(html).not.toContain('<script')
    expect(html).toContain('<strong>加粗</strong>')
  })

  it('javascript: 链接不认', () => {
    expect(dom(renderRich('[点我](javascript:alert(1))')).querySelector('a')).toBeNull()
  })
})
