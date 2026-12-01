<script setup lang="ts">
// Markdown + 公式 + 图：单元正文、题目、评价、错题。
import 'katex/dist/katex.min.css'
import '@/styles/figures.css'

import { computed, nextTick, useTemplateRef, watch } from 'vue'

import { hydrateMermaid } from '@/lib/diagram/mermaid'
import { useMediaQuery } from '@/lib/mediaQuery'
import { renderRich } from '@/lib/rich'

const { source, inline = false } = defineProps<{
  source: string
  /** 一行内容（标题、题面），不包段落 */
  inline?: boolean
}>()

const html = computed(() => renderRich(source, inline))

// 流程图这类（Mermaid）要挂上页面以后才画；深浅色变了要用新颜色重画，换一个 key 让内容重新放进来
const root = useTemplateRef<HTMLElement>('root')
const dark = useMediaQuery('(prefers-color-scheme: dark)')
const pending = computed(() => !inline && html.value.includes('diagram-pending'))
const key = computed(() => (pending.value ? (dark.value ? 'dark' : 'light') : 'static'))
watch(
  [html, key],
  async () => {
    if (!pending.value) return
    await nextTick()
    if (root.value) await hydrateMermaid(root.value, dark.value)
  },
  { immediate: true, flush: 'post' },
)
</script>

<template>
  <!-- renderRich 的输出经过 DOMPurify 清理，原文里的 HTML 不会被执行 -->
  <!-- eslint-disable vue/no-v-html -->
  <span v-if="inline" class="rich rich-inline" v-html="html" />
  <div v-else :key="key" ref="root" class="rich" v-html="html" />
  <!-- eslint-enable vue/no-v-html -->
</template>

<style scoped>
/* 正文的写法见 lib/rich.ts；图和表格的样式在 styles/figures.css */
.rich :deep(:is(p, ul, ol, h3, h4, h5, h6, blockquote, .callout, hr, .footnotes) + :is(p, ul, ol, h3, h4, h5, h6, blockquote, .callout, .footnotes)) {
  margin-top: 6px;
}
.rich :deep(ul),
.rich :deep(ol) {
  padding-left: 1.4em;
}
.rich :deep(ul) {
  list-style: disc;
}
.rich :deep(ol) {
  list-style: decimal;
}
.rich :deep(li.task) {
  margin-left: -1.4em;
  list-style: none;
}
.rich :deep(li.task input) {
  margin: 0 0.35em 0 0;
  vertical-align: -0.1em;
  accent-color: var(--ink2);
}
.rich :deep(strong) {
  font-weight: 600;
}
.rich :deep(mark) {
  padding: 0 2px;
  border-radius: 3px;
  background: color-mix(in srgb, var(--amber) 22%, transparent);
  color: inherit;
}
.rich :deep(s) {
  color: var(--ink3);
}
.rich :deep(a) {
  color: var(--focus);
}
/* 小标题：# 到 ### 都只比正文略大一点（卡片里已经有标题了） */
.rich :deep(:is(h3, h4, h5, h6)) {
  margin-top: 12px;
  font-size: 1em;
  font-weight: 600;
}
.rich :deep(h3) {
  font-size: 1.08em;
}
.rich :deep(hr) {
  margin: 12px 0;
  border: 0;
  border-top: 1px solid var(--line);
}
.rich :deep(blockquote) {
  padding-left: 12px;
  border-left: 3px solid var(--line);
  color: var(--ink2);
}

/* 提示块：> [!TIP]。红色只留给判题，“易错”用橙色 */
.rich :deep(.callout) {
  --tone: var(--plot-1);
  margin: 10px 0;
  padding: 8px 12px;
  border-left: 3px solid var(--tone);
  border-radius: 0 var(--r-ctl) var(--r-ctl) 0;
  background: color-mix(in srgb, var(--tone) 8%, transparent);
}
.rich :deep(.callout.tip) {
  --tone: var(--plot-3);
}
.rich :deep(.callout.important) {
  --tone: var(--plot-4);
}
.rich :deep(.callout.warning) {
  --tone: var(--amber);
}
.rich :deep(.callout.caution) {
  --tone: var(--plot-2);
}
.rich :deep(.callout-title) {
  margin-bottom: 2px;
  color: var(--tone);
  font-size: 0.92em;
  font-weight: 600;
}

.rich :deep(code) {
  padding: 1px 5px;
  border-radius: 5px;
  background: var(--fill);
  font-family: var(--mono);
  font-size: 0.88em;
}
/* 代码块：太宽时自己横向滚动 */
.rich :deep(.code-block) {
  margin: 10px 0;
  border-radius: var(--r-ctl);
  background: var(--side);
  box-shadow: inset 0 0 0 1px var(--line);
}
.rich :deep(.code-lang) {
  display: block;
  padding: 6px 12px 0;
  color: var(--ink3);
  font-size: 12px;
}
.rich :deep(.code-block pre) {
  padding: 8px 12px 10px;
  overflow-x: auto;
  overscroll-behavior-x: contain;
  font-family: var(--mono);
  font-size: 13px;
  line-height: 1.6;
  tab-size: 4;
}
.rich :deep(.code-block code) {
  padding: 0;
  background: none;
  font-size: inherit;
}
.rich :deep(:is(.hljs-keyword, .hljs-built_in, .hljs-meta, .hljs-selector-tag)) {
  color: var(--plot-4);
}
.rich :deep(:is(.hljs-type, .hljs-title, .hljs-name, .hljs-section)) {
  color: var(--plot-1);
}
.rich :deep(:is(.hljs-string, .hljs-regexp, .hljs-attr, .hljs-symbol)) {
  color: var(--plot-3);
}
.rich :deep(:is(.hljs-number, .hljs-literal)) {
  color: var(--plot-2);
}
.rich :deep(:is(.hljs-comment, .hljs-quote)) {
  color: var(--ink3);
  font-style: italic;
}

.rich :deep(.footnote-ref) {
  color: var(--ink2);
  font-size: 0.75em;
}
.rich :deep(.footnotes) {
  margin-top: 10px;
  padding-top: 6px;
  border-top: 1px solid var(--line);
  color: var(--ink2);
  font-size: 0.88em;
}
.rich :deep(.katex) {
  font-size: 1.08em;
}
/* 独立成行的公式：居中，太宽时自己横向滚动，不带着整页滑走 */
.rich :deep(.math-block) {
  display: block;
  padding: 10px 0;
  overflow-x: auto;
  overflow-y: hidden;
  overscroll-behavior-x: contain;
  text-align: center;
}
.rich :deep(.katex-display) {
  margin: 0;
}
.rich :deep(.katex-error) {
  color: var(--red);
}
</style>
