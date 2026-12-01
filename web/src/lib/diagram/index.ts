// 代码块里的图（写法见 prompts/common.md 的「画图」）：
//   ```plot     坐标图、几何图形、数轴（plot.ts，当场画好）
//   ```tree     树（tree.ts，当场画好）
//   ```gantt    调度甘特图、流水线时空图（gantt.ts，当场画好）
//   ```mermaid  流程图、时序图、状态图、思维导图……（mermaid.ts，先占位，挂上页面后再画）

import { escapeHtml } from './common'
import { renderGantt } from './gantt'
import { mermaidPlaceholder } from './mermaid'
import { renderPlot } from './plot'
import { renderTree } from './tree'

/** 代码块的语言是这几种之一时画成图；返回 null 表示不是图，照普通代码块显示。 */
export function renderFigure(lang: string, source: string, renderLabel: (text: string) => string): string | null {
  switch (lang.trim().toLowerCase()) {
    case 'plot':
      return renderPlot(source, renderLabel)
    case 'tree':
      return renderTree(source, renderLabel) ?? `<pre class="plot-raw"><code>${escapeHtml(source)}</code></pre>`
    case 'gantt':
      return renderGantt(source, renderLabel) ?? `<pre class="plot-raw"><code>${escapeHtml(source)}</code></pre>`
    case 'mermaid':
      return mermaidPlaceholder(source)
    default:
      return null
  }
}

/** 一行的地方（标题、提示、错题列表）放不下图。 */
export const FIGURE_BLOCK = /```(?:plot|tree|gantt|mermaid)[^\n]*\n[\s\S]*?(?:```|$)/gi
