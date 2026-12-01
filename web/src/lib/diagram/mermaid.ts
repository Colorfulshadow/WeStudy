// ```mermaid 代码块 → 流程图、时序图、状态图、类图、ER 图、思维导图、时间线、甘特图、饼图、柱状 / 折线图。
// Mermaid 有几百 KB，页面上真有这类图时才加载；它要用浏览器量文字排版，所以 renderRich 里只放占位
// （placeholder），RichText 挂上页面以后再画（hydrate）。颜色取设计变量，深浅色切换时重画。

import DOMPurify from 'dompurify'
import type mermaidApi from 'mermaid'

import { escapeHtml } from './common'

type Mermaid = typeof mermaidApi

let loading: Promise<Mermaid> | null = null
// Mermaid 一次只能画一张（共用一个临时节点），排队画
let queue: Promise<unknown> = Promise.resolve()
const cache = new Map<string, string | null>()
let counter = 0

/** 占位：画好之前是一块浅灰底；画不出来时显示原文。 */
export function mermaidPlaceholder(source: string): string {
  return `<div class="diagram-pending" data-diagram="mermaid"><pre class="plot-raw"><code>${escapeHtml(source)}</code></pre></div>`
}

function token(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}

function config(dark: boolean) {
  const [bg, side, fill, ink, ink2, ink3] = ['--bg', '--side', '--fill', '--ink', '--ink2', '--ink3'].map(token)
  const plot = ['--plot-1', '--plot-2', '--plot-3', '--plot-4'].map(token)
  const font = token('--font')
  // 思维导图、时间线的分支颜色：四种曲线色轮流用
  const branches = Object.fromEntries(
    Array.from({ length: 12 }, (_, i) => [
      [`cScale${i}`, plot[i % 4]],
      [`cScaleLabel${i}`, dark ? '#1d1d1f' : '#ffffff'],
    ]).flat(),
  )
  return {
    startOnLoad: false,
    securityLevel: 'strict' as const,
    suppressErrorRendering: true,
    theme: 'base' as const,
    // neo 外观的节点更大、带阴影；classic 紧凑，和讲义的纸面风格一致
    look: 'classic' as const,
    // Mermaid 12 默认用 ELK 排版（直角折线，还要多下载 1.4 MB）；图论的图、流程图用 dagre 的平滑曲线更好读
    layout: 'dagre',
    fontFamily: font,
    // Mermaid 12 默认把短标签的节点撑到 120px 宽，图论里的小圆圈会变得很大
    flowchart: { minNodeWidth: 0, curve: 'basis' as const, padding: 10 },
    state: { minNodeWidth: 0 },
    xyChart: { width: 560, height: 320 },
    themeVariables: {
      darkMode: dark,
      background: bg,
      fontFamily: font,
      fontSize: '15px',
      primaryColor: side,
      primaryTextColor: ink,
      primaryBorderColor: ink3,
      secondaryColor: fill,
      tertiaryColor: bg,
      lineColor: ink2,
      textColor: ink,
      clusterBkg: side,
      clusterBorder: ink3,
      edgeLabelBackground: bg,
      noteBkgColor: fill,
      noteTextColor: ink,
      noteBorderColor: ink3,
      actorBkg: side,
      actorBorder: ink3,
      actorTextColor: ink,
      signalColor: ink2,
      signalTextColor: ink,
      labelBoxBkgColor: side,
      labelBoxBorderColor: ink3,
      ...Object.fromEntries(plot.map((color, i) => [`pie${i + 1}`, color])),
      pieOpacity: '0.9',
      pieStrokeColor: bg,
      pieOuterStrokeColor: bg,
      pieTitleTextColor: ink,
      pieSectionTextColor: dark ? '#1d1d1f' : '#ffffff',
      pieLegendTextColor: ink,
      ...branches,
      xyChart: {
        backgroundColor: bg,
        titleColor: ink,
        xAxisLabelColor: ink2,
        xAxisTitleColor: ink2,
        xAxisTickColor: ink3,
        xAxisLineColor: ink3,
        yAxisLabelColor: ink2,
        yAxisTitleColor: ink2,
        yAxisTickColor: ink3,
        yAxisLineColor: ink3,
        plotColorPalette: plot.join(','),
      },
    },
  }
}

async function load(): Promise<Mermaid> {
  loading ??= import('mermaid').then((module) => module.default)
  return loading
}

/** 画一张；画不出来（写法错）返回 null。同一段原文、同一种深浅色只画一次。 */
function draw(source: string, dark: boolean): Promise<string | null> {
  const key = `${dark ? 'd' : 'l'}:${source}`
  if (cache.has(key)) return Promise.resolve(cache.get(key)!)
  const job = queue.then(async () => {
    if (cache.has(key)) return cache.get(key)!
    const mermaid = await load()
    mermaid.initialize(config(dark))
    let svg: string | null = null
    try {
      const result = await mermaid.render(`mmd-${++counter}`, source)
      // securityLevel strict 已经清理过标签里的文字；这里再过一遍，只留 SVG 和标签用的少量 HTML
      svg = DOMPurify.sanitize(result.svg, {
        USE_PROFILES: { svg: true, svgFilters: true, html: true },
        ADD_TAGS: ['foreignObject', 'style'],
        HTML_INTEGRATION_POINTS: { foreignobject: true },
      })
    } catch {
      svg = null
    }
    cache.set(key, svg)
    return svg
  })
  queue = job.catch(() => undefined)
  return job
}

/** 把 root 里的占位都画出来。 */
export async function hydrateMermaid(root: HTMLElement, dark: boolean): Promise<void> {
  const pending = [...root.querySelectorAll<HTMLElement>('.diagram-pending[data-diagram="mermaid"]')]
  for (const element of pending) {
    const source = element.textContent ?? ''
    const svg = await draw(source, dark)
    if (!element.isConnected) continue
    if (svg) {
      const figure = document.createElement('figure')
      figure.className = 'diagram diagram-mermaid'
      figure.innerHTML = svg
      // 窄屏上最多缩到原来的七成，再宽就横向滚动，免得字小得看不清
      const width = Number(figure.querySelector('svg')?.getAttribute('viewBox')?.split(/\s+/)[2])
      if (width > 0) figure.querySelector('svg')!.style.minWidth = `${Math.round(width * 0.7)}px`
      element.replaceWith(figure)
    } else {
      // 写法错：显示原文，至少能看出想画什么
      element.classList.remove('diagram-pending')
      element.classList.add('diagram-failed')
    }
  }
}
