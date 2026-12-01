// Markdown + LaTeX → 清理过的 HTML。模型输出的内容、用户写的内容都经过这里才显示。
//
// 先把公式整段取出来、换成占位符，再交给 Markdown：表格按 | 分列、* 和 _ 当强调、\ 当转义，
// 都碰不到公式里面（表格里写 $O(|V|^2)$ 不会被切开）。代码块和行内代码里的 $ 不算公式。
//
// 支持的写法（模型看到的说明在 prompts/common.md「写法」）：段落、列表、任务列表、加粗、斜体、删除线、
// 行内代码、带语言的代码块（上色）、表格、引用、提示块（> [!TIP]）、小标题、分隔线、脚注、链接；
// 公式 $…$、$$…$$、\(…\)、\[…\]；plot / tree / gantt / mermaid 代码块画成图（diagram/）。
// 加粗挨着中文标点也认（“**注意：**后面”）。原文里的 HTML 不认（按文字显示），图片链接不显示，缩进不算代码块。
// 不支持 ==高亮== 和 ~上下标~：408 的正文里 p==q、1~2 个很常见，会被误认。
import DOMPurify from 'dompurify'
import katex from 'katex'
import markdownIt, { type MarkdownIt, type StateCore, type Token } from 'markdown-it'
import cjkFriendly from 'markdown-it-cjk-friendly'
import footnote from 'markdown-it-footnote'

import { renderCode } from './code'
import { FIGURE_BLOCK, renderFigure } from './diagram'
import { escapeHtml } from './diagram/common'

interface Formula {
  tex: string
  display: boolean
}

/** 一次渲染取出来的公式，跟着 markdown-it 的 env 传到各条规则里 */
type RichEnv = { formulas: Formula[] }

// ---------- 公式 ----------

// 占位符用 Unicode 私用区的字符：Markdown 不把它当成任何语法，正文里也不会出现
const OPEN = String.fromCharCode(0xe000)
const CLOSE = String.fromCharCode(0xe001)
const PLACEHOLDER = new RegExp(`${OPEN}(\\d+)${CLOSE}`, 'g')
const FENCE = /^(?:[ \t]*>)*[ \t]*(`{3,}|~{3,})/
const BLANK_LINE = /\n[ \t]*\n/

/** 把公式换成占位符。代码块整块原样留着，其余的行交给 replaceMath。 */
export function extractMath(source: string): { text: string; formulas: Formula[] } {
  const formulas: Formula[] = []
  const out: string[] = []
  let prose: string[] = []
  const flush = () => {
    if (prose.length) out.push(replaceMath(prose.join('\n'), formulas))
    prose = []
  }
  let fence = ''
  for (const line of source.split('\n')) {
    const marker = FENCE.exec(line)?.[1]
    if (fence) {
      out.push(line)
      const rest = marker ? line.slice(line.indexOf(marker) + marker.length) : ''
      if (marker && marker[0] === fence[0] && marker.length >= fence.length && !rest.trim()) fence = ''
    } else if (marker) {
      flush()
      out.push(line)
      fence = marker
    } else {
      prose.push(line)
    }
  }
  flush()
  return { text: out.join('\n'), formulas }
}

function replaceMath(text: string, formulas: Formula[]): string {
  let out = ''
  let i = 0
  while (i < text.length) {
    if (text.startsWith('\\$', i)) {
      out += '\\$' // 转义的 $ 是钱数之类，不是公式
      i += 2
      continue
    }
    if (text[i] === '`') {
      const end = codeSpanEnd(text, i)
      out += text.slice(i, end)
      i = end
      continue
    }
    const math = mathAt(text, i)
    if (math) {
      formulas.push(math.formula)
      out += `${OPEN}${formulas.length - 1}${CLOSE}`
      i = math.end
      continue
    }
    out += text[i]
    i += 1
  }
  return out
}

/** 行内代码到哪里结束：和开头一样长的一串反引号，不跨段落；找不到时这串反引号就是普通字符。 */
function codeSpanEnd(text: string, start: number): number {
  let run = start
  while (text[run] === '`') run += 1
  const ticks = run - start
  const paragraph = text.slice(run).search(BLANK_LINE)
  const limit = paragraph === -1 ? text.length : run + paragraph
  for (let i = run; i < limit; i += 1) {
    if (text[i] !== '`') continue
    let end = i
    while (text[end] === '`') end += 1
    if (end - i === ticks) return end
    i = end
  }
  return run
}

const PAIRS: [open: string, close: string, display: boolean][] = [
  ['$$', '$$', true],
  ['\\[', '\\]', true],
  ['\\(', '\\)', false],
]

function mathAt(text: string, start: number): { formula: Formula; end: number } | null {
  const pair = PAIRS.find(([open]) => text.startsWith(open, start))
  if (pair) {
    const [open, close, display] = pair
    const end = text.indexOf(close, start + open.length)
    const tex = end === -1 ? '' : text.slice(start + open.length, end).trim()
    return tex ? { formula: { tex, display }, end: end + close.length } : null
  }
  if (text[start] !== '$') return null
  // $…$：开头后面、结尾前面不能是空白，结尾后面不能紧跟数字（“$5 和 $10” 不是公式），不跨段落
  for (let i = start + 1; i < text.length; i += 1) {
    if (text[i] === '\\') {
      i += 1
      continue
    }
    if (text.startsWith('\n\n', i)) return null
    if (text[i] !== '$') continue
    const tex = text.slice(start + 1, i)
    if (!tex.trim() || /^\s|\s$/.test(tex) || /\d/.test(text[i + 1] ?? '')) return null
    return { formula: { tex, display: false }, end: i + 1 }
  }
  return null
}

const ATTR_ESCAPES: Record<string, string> = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }

function renderMath({ tex, display }: Formula): string {
  const html = katex.renderToString(tex, {
    displayMode: display,
    throwOnError: false, // 写错的公式显示成红色的原文，不让整段内容消失
    strict: 'ignore',
    trust: false,
  })
  // 原文记在公式上：选中一段内容提问时，公式按 LaTeX 发出去（lib/selection.ts）
  const source = tex.replace(/[&<>"]/g, (char) => ATTR_ESCAPES[char]!)
  const marked = html.replace('<span class="katex">', `<span class="katex" data-tex="${source}">`)
  return display ? `<span class="math-block">${marked}</span>` : marked
}

// ---------- Markdown ----------

// 这两个插件的类型按的是 @types/markdown-it，和 markdown-it 15 自带的类型对不上；运行时是同一个东西
const plugins = [cjkFriendly, footnote] as unknown as ((md: MarkdownIt) => void)[]

const markdown = markdownIt({ html: false, linkify: false, breaks: true })
// 不认图片；缩进也不算代码块：代码一律写在 ``` 里，正文行首的空格不会把一段变成代码
markdown.disable(['image', 'code'])
for (const plugin of [...plugins, callouts, taskLists]) markdown.use(plugin)

markdown.renderer.rules.text = (tokens, index, _options, env) => {
  const { formulas } = env as RichEnv
  return escapeHtml(tokens[index]!.content).replace(PLACEHOLDER, (_, n: string) => renderMath(formulas[Number(n)]!))
}

// plot / tree / gantt / mermaid 代码块画成图（见 diagram/index.ts），其余代码块按语言上色
markdown.renderer.rules.fence = (tokens, index) => {
  const token = tokens[index]!
  const lang = token.info.trim().split(/\s+/)[0] ?? ''
  return renderFigure(lang, token.content, (text) => renderSource(text, true)) ?? renderCode(token.content, lang)
}

// 小标题降两级：正文在卡片里，# 也只是卡片里的小标题
markdown.renderer.rules.heading_open = (tokens, index) => `<h${level(tokens[index]!.tag)}>`
markdown.renderer.rules.heading_close = (tokens, index) => `</h${level(tokens[index]!.tag)}>\n`
function level(tag: string): number {
  return Math.min(6, Number(tag.slice(1)) + 2)
}

markdown.renderer.rules.link_open = (tokens, index, options, _env, self) => {
  tokens[index]!.attrSet('target', '_blank')
  tokens[index]!.attrSet('rel', 'noopener noreferrer')
  return self.renderToken(tokens, index, options)
}

// 脚注只编号、列在最后，不做页内跳转：跳转会带着横向翻页的单元一起滚
markdown.renderer.rules.footnote_ref = (tokens, index) =>
  `<sup class="footnote-ref">[${meta<{ id: number }>(tokens[index]!).id + 1}]</sup>`
markdown.renderer.rules.footnote_block_open = () => '<ol class="footnotes">\n'
markdown.renderer.rules.footnote_block_close = () => '</ol>\n'
markdown.renderer.rules.footnote_open = () => '<li>'
markdown.renderer.rules.footnote_anchor = () => ''

/** 提示块：> [!NOTE] 说明、[!TIP] 技巧、[!IMPORTANT] 重点、[!WARNING] 注意、[!CAUTION] 易错；标记后面可以写标题。 */
const CALLOUTS: Record<string, string> = { note: '说明', tip: '技巧', important: '重点', warning: '注意', caution: '易错' }
const CALLOUT_MARK = /^\[!(\w+)\][ \t]*([^\n]*)\n?/

function meta<T>(token: Token): T {
  return token.meta as T
}

function callouts(md: MarkdownIt): void {
  md.core.ruler.after('block', 'callout', (state: StateCore) => {
    const tokens = state.tokens
    tokens.forEach((token, index) => {
      const inline = tokens[index + 2]
      if (token.type !== 'blockquote_open' || tokens[index + 1]?.type !== 'paragraph_open' || !inline) return
      const match = CALLOUT_MARK.exec(inline.content)
      const kind = match?.[1]?.toLowerCase() ?? ''
      if (!match || !(kind in CALLOUTS)) return
      inline.content = inline.content.slice(match[0].length)
      if (!inline.content.trim()) {
        // 标记单独成了一段：这一段不显示
        tokens[index + 1]!.hidden = true
        tokens[index + 3]!.hidden = true
      }
      token.meta = { callout: kind, title: match[2]!.trim() || CALLOUTS[kind] }
      let depth = 0
      for (const other of tokens.slice(index)) {
        if (other.type === 'blockquote_open') depth += 1
        if (other.type === 'blockquote_close' && --depth === 0) {
          other.meta = { callout: kind }
          break
        }
      }
    })
  })
  md.renderer.rules.blockquote_open = (tokens, index, options, env, self) => {
    const callout = meta<{ callout: string; title: string } | null>(tokens[index]!)
    if (!callout) return self.renderToken(tokens, index, options)
    // 只带公式过去：带着整个 env 的话，脚注插件会把脚注列表在标题后面再输出一遍
    const title = md.renderInline(callout.title, { formulas: (env as RichEnv).formulas })
    return `<div class="callout ${callout.callout}"><p class="callout-title">${title}</p>\n`
  }
  md.renderer.rules.blockquote_close = (tokens, index, options, _env, self) =>
    tokens[index]!.meta ? '</div>\n' : self.renderToken(tokens, index, options)
}

/** 任务列表：- [ ] 没做、- [x] 做了。 */
function taskLists(md: MarkdownIt): void {
  md.core.ruler.after('inline', 'task_list', (state: StateCore) => {
    const tokens = state.tokens
    tokens.forEach((inline, index) => {
      const item = tokens[index - 2]
      const first = inline.children?.[0]
      if (inline.type !== 'inline' || item?.type !== 'list_item_open' || first?.type !== 'text') return
      const match = /^\[([ xX])\][ \t]+/.exec(first.content)
      if (!match) return
      first.content = first.content.slice(match[0].length)
      const box = new state.Token('task_box', 'input', 0)
      box.meta = { done: match[1] !== ' ' }
      inline.children!.unshift(box)
      item.attrJoin('class', 'task')
    })
  })
  md.renderer.rules.task_box = (tokens, index) =>
    `<input type="checkbox" disabled${meta<{ done: boolean }>(tokens[index]!).done ? ' checked' : ''}> `
}

function renderSource(source: string, inline: boolean): string {
  const { text, formulas } = extractMath(source)
  const env: RichEnv = { formulas }
  return inline ? markdown.renderInline(text, env) : markdown.render(text, env)
}

const cache = new Map<string, string>()
const CACHE_LIMIT = 400

/** inline：标题、题面里的一行（不包 <p>，图换成“〔图〕”）。 */
export function renderRich(source: string, inline = false): string {
  const key = `${inline ? 'i' : 'b'}:${source}`
  const cached = cache.get(key)
  if (cached !== undefined) return cached
  const raw = inline ? renderSource(source.replace(FIGURE_BLOCK, '〔图〕').trim(), true) : renderSource(source, false)
  const html = DOMPurify.sanitize(raw, { USE_PROFILES: { html: true, mathMl: true, svg: true }, ADD_ATTR: ['target'] })
  if (cache.size >= CACHE_LIMIT) cache.clear()
  cache.set(key, html)
  return html
}
