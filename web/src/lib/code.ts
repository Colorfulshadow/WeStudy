// 代码块：写了语言的按语言上色（highlight.js），没写或不认识的原样显示。
// 只登记 408 和常见课程里会出现的语言，整个 highlight.js 太大。
import hljs from 'highlight.js/lib/core'
import armasm from 'highlight.js/lib/languages/armasm'
import bash from 'highlight.js/lib/languages/bash'
import c from 'highlight.js/lib/languages/c'
import cpp from 'highlight.js/lib/languages/cpp'
import java from 'highlight.js/lib/languages/java'
import javascript from 'highlight.js/lib/languages/javascript'
import json from 'highlight.js/lib/languages/json'
import makefile from 'highlight.js/lib/languages/makefile'
import mipsasm from 'highlight.js/lib/languages/mipsasm'
import plaintext from 'highlight.js/lib/languages/plaintext'
import python from 'highlight.js/lib/languages/python'
import shell from 'highlight.js/lib/languages/shell'
import sql from 'highlight.js/lib/languages/sql'
import typescript from 'highlight.js/lib/languages/typescript'
import verilog from 'highlight.js/lib/languages/verilog'
import x86asm from 'highlight.js/lib/languages/x86asm'
import xml from 'highlight.js/lib/languages/xml'

import { escapeHtml } from './diagram/common'

const LANGUAGES = {
  armasm,
  bash,
  c,
  cpp,
  java,
  javascript,
  json,
  makefile,
  mipsasm,
  plaintext,
  python,
  shell,
  sql,
  typescript,
  verilog,
  x86asm,
  xml,
}
for (const [name, language] of Object.entries(LANGUAGES)) hljs.registerLanguage(name, language)
hljs.registerAliases(['asm'], { languageName: 'x86asm' })

/** 代码块角上标的语言名：highlight.js 自带的名字里这几个太长 */
const LABELS: Record<string, string> = {
  'ARM Assembly': 'ARM 汇编',
  'MIPS Assembly': 'MIPS 汇编',
  'Intel x86 Assembly': 'x86 汇编',
  'HTML, XML': 'HTML / XML',
  'Plain text': '',
  'Shell Session': 'Shell',
}

export function renderCode(code: string, lang: string): string {
  const name = lang.toLowerCase()
  const language = name ? hljs.getLanguage(name) : undefined
  const body = language ? hljs.highlight(code, { language: name, ignoreIllegals: true }).value : escapeHtml(code)
  const label = language?.name ? (LABELS[language.name] ?? language.name) : lang
  const head = label ? `<span class="code-lang">${escapeHtml(label)}</span>` : ''
  return `<div class="code-block">${head}<pre><code class="hljs">${body}</code></pre></div>`
}
