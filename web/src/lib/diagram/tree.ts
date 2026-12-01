// ```tree 代码块 → 树：二叉树（左右孩子位置固定）、表达式树、哈夫曼树、概率树、并查集的森林……
// 一行一个节点，缩进表示父子；`_` 是空位（只有右孩子时左边写 `_`）。`|` 后面是选项，见 prompts/common.md。
// 流程图那样的自动布局（Mermaid）不保证左右孩子的顺序，所以树单独画。

import { COLOR_WORDS, n, splitBars, unit, type Color, type Pt } from './common'
import { estimateSize, figureHtml, place, type Pending } from './labels'

export interface TreeNode {
  text: string
  /** 空位：占一个位置但不画 */
  empty: boolean
  children: TreeNode[]
  /** 连到父节点的那条边上写的字（哈夫曼编码的 0/1、概率） */
  edge: string
  color: Color | null
  /** red / black：红黑树的节点颜色；hl：突出显示（刚插入、要删除的节点） */
  fill: 'red' | 'black' | 'hl' | null
  dash: boolean
}

const EMPTY = new Set(['_', '∅', '·'])

/** 解析成若干棵树（森林）；一个节点都没有时返回 null。 */
export function parseTree(source: string): TreeNode[] | null {
  const roots: TreeNode[] = []
  const stack: { indent: number; node: TreeNode }[] = []
  for (const raw of source.replace(/\t/g, '    ').split('\n')) {
    const body = raw.trim()
    if (!body || body.startsWith('#') || body.startsWith('//')) continue
    // 模型有时会写成 Markdown 列表
    const text = body.replace(/^[-*+]\s+/, '')
    const indent = raw.length - raw.trimStart().length
    const [head = '', ...options] = splitBars(text)
    const node: TreeNode = {
      text: head,
      empty: EMPTY.has(head),
      children: [],
      edge: '',
      color: null,
      fill: null,
      dash: false,
    }
    for (const option of options) {
      const word = option.toLowerCase()
      if (!option) continue
      else if (word === 'red' || word === 'black' || word === 'hl') node.fill = word
      else if (word === 'dash' || word === 'dashed') node.dash = true
      else if (Object.hasOwn(COLOR_WORDS, word)) node.color = COLOR_WORDS[word]!
      else if (!node.edge) node.edge = option
    }
    while (stack.length && stack.at(-1)!.indent >= indent) stack.pop()
    const parent = stack.at(-1)?.node
    if (parent) parent.children.push(node)
    else roots.push(node)
    stack.push({ indent, node })
  }
  return roots.some((root) => !root.empty) ? roots : null
}

interface Placed {
  node: TreeNode
  x: number
  y: number
  /** 节点外形的半宽、半高；圆的两个都等于半径 */
  hw: number
  hh: number
  round: boolean
  parent: Placed | null
}

const LEVEL = 60
const PAD = 14

/** 从中心沿 toward 走到节点外形边上要走多远。 */
function reach(p: Placed, [ux, uy]: Pt): number {
  if (p.round) return p.hw
  const tx = Math.abs(ux) > 1e-9 ? p.hw / Math.abs(ux) : Infinity
  const ty = Math.abs(uy) > 1e-9 ? p.hh / Math.abs(uy) : Infinity
  return Math.min(tx, ty)
}

/**
 * 布局：叶子（包括空位）从左到右一格一格排，父节点在第一个和最后一个孩子中间。
 * 二叉搜索树这样排出来，横向顺序正好就是中序。
 */
export function renderTree(source: string, renderLabel: (text: string) => string): string | null {
  const roots = parseTree(source)
  if (!roots) return null
  const sizeOf = (node: TreeNode): Pt => (node.empty ? [0, 0] : estimateSize(node.text))
  const all: TreeNode[] = []
  const collect = (node: TreeNode) => {
    all.push(node)
    node.children.forEach(collect)
  }
  roots.forEach(collect)
  const widest = Math.max(...all.map((node) => sizeOf(node)[0]))
  const slot = Math.max(44, Math.min(widest + 24, 160))

  const placed: Placed[] = []
  let next = 0
  let depthMax = 0
  const lay = (node: TreeNode, depth: number, parent: Placed | null): Placed => {
    const [w] = sizeOf(node)
    const round = w <= 30
    const self: Placed = {
      node,
      x: 0,
      y: PAD + 17 + depth * LEVEL,
      hw: round ? 17 : w / 2 + 10,
      hh: round ? 17 : 15,
      round,
      parent,
    }
    depthMax = Math.max(depthMax, depth)
    placed.push(self)
    const kids = node.children.map((child) => lay(child, depth + 1, self))
    if (!kids.length) {
      self.x = PAD + (next + 0.5) * slot
      next += 1
    } else {
      self.x = (kids[0]!.x + kids.at(-1)!.x) / 2
    }
    return self
  }
  roots.forEach((root, i) => {
    if (i > 0) next += 0.5 // 森林里的树之间多空半格
    lay(root, 0, null)
  })

  const width = Math.round(PAD * 2 + next * slot)
  const height = Math.round(PAD * 2 + 34 + depthMax * LEVEL)
  const edges: string[] = []
  const shapes: string[] = []
  const labels: Pending[] = []
  for (const p of placed) {
    if (p.node.empty) continue
    const { node } = p
    const color = node.color ?? 'ink'
    if (p.parent) {
      const q = p.parent
      const toward = unit(p.x - q.x, p.y - q.y)
      const from: Pt = [q.x + toward[0] * reach(q, toward), q.y + toward[1] * reach(q, toward)]
      const to: Pt = [p.x - toward[0] * reach(p, toward), p.y - toward[1] * reach(p, toward)]
      const dash = node.dash ? ' dash' : ''
      edges.push(`<path class="tree-edge${dash}" d="M${n(from[0])} ${n(from[1])}L${n(to[0])} ${n(to[1])}"/>`)
      if (node.edge) {
        // 边上的字放在边的外侧：往左下的边写在左边，往右下的写在右边
        const middle: Pt = [(from[0] + to[0]) / 2, (from[1] + to[1]) / 2]
        const side: Pt = toward[0] < -0.05 ? [-1, -0.2] : [1, -0.2]
        labels.push({ text: node.edge, className: 'tree-edge-label', spots: [{ at: middle, toward: unit(...side) }] })
      }
    }
    const fill = node.fill ? ` ${node.fill}` : ''
    shapes.push(
      p.round
        ? `<circle class="tree-node ${color}${fill}" cx="${n(p.x)}" cy="${n(p.y)}" r="${n(p.hw)}"/>`
        : `<rect class="tree-node ${color}${fill}" x="${n(p.x - p.hw)}" y="${n(p.y - p.hh)}" width="${n(p.hw * 2)}" height="${n(p.hh * 2)}" rx="8"/>`,
    )
    labels.push({ text: node.text, className: `tree-text ${color}${fill}`, spots: [{ at: [p.x, p.y], toward: null }] })
  }
  return figureHtml({
    kind: 'tree',
    width,
    height,
    svg: edges.join('') + shapes.join(''),
    labels: place(labels, [], [-1e6, -1e6, 1e6, 1e6], renderLabel),
    maxWidth: width,
    scaleText: true,
  })
}
