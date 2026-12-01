import { describe, expect, it } from 'vitest'

import { parseTree, renderTree } from './tree'

const label = (text: string) => `[${text}]`
const lines = (...rows: string[]) => rows.join('\n')

/** 每个节点的圆心横坐标（按出现顺序）。 */
function centers(html: string): number[] {
  return [...html.matchAll(/<(?:circle|rect) class="tree-node[^"]*" (?:cx="([\d.]+)"|x="([\d.]+)" y="[\d.]+" width="([\d.]+)")/g)].map(
    (match) => (match[1] ? Number(match[1]) : Number(match[2]) + Number(match[3]) / 2),
  )
}

describe('树', () => {
  it('缩进表示父子，_ 是空位，| 后面是边上的字和颜色', () => {
    const roots = parseTree(lines('8', '  3', '    _', '    6 | 1', '  10 | red'))
    expect(roots).toHaveLength(1)
    const [left, right] = roots![0]!.children
    expect(left!.children.map((child) => [child.text, child.empty, child.edge])).toEqual([
      ['_', true, ''],
      ['6', false, '1'],
    ])
    expect(right!.fill).toBe('red')
  })

  it('只有右孩子时画在父节点右下方；二叉搜索树从左到右是中序', () => {
    const html = renderTree(lines('8', '  3', '    1', '    6', '  10', '    _', '    14'), label)!
    const [root, three, one, six, ten, fourteen] = centers(html)
    expect(one!).toBeLessThan(three!)
    expect(three!).toBeLessThan(six!)
    expect(six!).toBeLessThan(root!)
    expect(root!).toBeLessThan(ten!)
    expect(ten!).toBeLessThan(fourteen!)
  })

  it('Markdown 列表的写法也认；多棵树并排（森林）', () => {
    const roots = parseTree(lines('- 1', '  - 2', '- 3', '  - 4', '  - 5'))
    expect(roots?.map((root) => root.text)).toEqual(['1', '3'])
  })

  it('长的节点画成圆角矩形，边上的字和节点文字都叠在上面', () => {
    const html = renderTree(lines('根节点', '  左 | 0', '  右 | 1'), label)!
    expect(html).toContain('<rect class="tree-node')
    expect(html).toContain('[0]')
    expect(html).toContain('plot-scaled')
  })

  it('没有节点时返回 null', () => {
    expect(renderTree('# 只有注释\n_', label)).toBeNull()
  })
})
