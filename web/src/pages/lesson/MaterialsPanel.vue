<script setup lang="ts">
// 资料面板：本单元匹配到的页；搜本课程的全部资料；看某一页的图；在新标签页打开整本。
import { PhArrowSquareOut, PhCaretLeft, PhCaretRight, PhMagnifyingGlass } from '@phosphor-icons/vue'
import { useQuery } from '@tanstack/vue-query'
import { computed, shallowRef, watch } from 'vue'

import {
  courseDocumentsQuery,
  documentFileUrl,
  documentPageUrl,
  documentSearchQuery,
  type PageRef,
} from '@/api/queries'
import Sheet from '@/ui/Sheet.vue'

const { courseId, unitPages, initial } = defineProps<{
  courseId: number
  /** 当前单元匹配到的页 */
  unitPages: PageRef[]
  /** 打开时先看这一页（点了页边的“资料 P.126”） */
  initial: PageRef | null
}>()
const open = defineModel<boolean>('open', { required: true })

const documents = useQuery(() => ({ ...courseDocumentsQuery(courseId), enabled: open.value }))

// ---------- 正在看的那一页 ----------

const current = shallowRef<{ documentId: number; title: string; page: number } | null>(null)
function show(documentId: number, title: string, page: number) {
  current.value = { documentId, title, page }
}
const pageCount = computed(
  () => documents.data.value?.find((document) => document.id === current.value?.documentId)?.page_count ?? 0,
)
function turn(delta: number) {
  const now = current.value
  if (!now) return
  const next = now.page + delta
  if (next >= 1 && (!pageCount.value || next <= pageCount.value)) current.value = { ...now, page: next }
}

// 打开面板：先看点的那一页；没有指定就看本单元匹配到的第一页
watch(open, (value) => {
  if (!value) return
  const first = initial ?? unitPages[0] ?? null
  current.value = first ? { documentId: first.document_id, title: first.document_title, page: first.page_no } : null
  text.value = ''
  q.value = ''
})

// ---------- 搜索 ----------

const text = shallowRef('')
const q = shallowRef('')
let timer = 0
function onInput() {
  window.clearTimeout(timer)
  timer = window.setTimeout(() => (q.value = text.value.trim()), 250)
}
const search = useQuery(() => documentSearchQuery(courseId, q.value))
const hits = computed(() => (q.value ? (search.data.value ?? []) : []))
</script>

<template>
  <Sheet v-model:open="open" title="资料" wide>
    <div class="materials">
      <div v-if="unitPages.length" class="matched">
        <span class="matched-h">本单元</span>
        <button
          v-for="page in unitPages"
          :key="`${page.document_id}-${page.page_no}`"
          type="button"
          class="page-chip num"
          :class="{ on: current?.documentId === page.document_id && current.page === page.page_no }"
          :title="page.document_title"
          @click="show(page.document_id, page.document_title, page.page_no)"
        >
          P.{{ page.page_no }}
        </button>
      </div>

      <label class="search">
        <PhMagnifyingGlass :size="16" />
        <input
          v-model="text"
          type="search"
          placeholder="搜本课程的资料"
          aria-label="搜本课程的资料"
          @input="onInput"
        />
      </label>
      <ul v-if="hits.length" class="hits">
        <li v-for="hit in hits" :key="`${hit.document_id}-${hit.page_no}`">
          <button type="button" class="hit" @click="show(hit.document_id, hit.document_title, hit.page_no)">
            <span class="hit-where num">{{ hit.document_title }} · P.{{ hit.page_no }}</span>
            <span class="hit-text">{{ hit.snippet }}</span>
          </button>
        </li>
      </ul>
      <p v-else-if="q && search.isSuccess.value" class="empty">资料里没有找到“{{ q }}”</p>

      <figure v-if="current" class="viewer">
        <figcaption class="viewer-head">
          <span class="viewer-title num">{{ current.title }} · 第 {{ current.page }} 页</span>
          <button type="button" class="icon-btn" aria-label="上一页" :disabled="current.page <= 1" @click="turn(-1)">
            <PhCaretLeft :size="18" />
          </button>
          <button
            type="button"
            class="icon-btn"
            aria-label="下一页"
            :disabled="!!pageCount && current.page >= pageCount"
            @click="turn(1)"
          >
            <PhCaretRight :size="18" />
          </button>
          <a
            class="icon-btn"
            :href="documentFileUrl(current.documentId, current.page)"
            target="_blank"
            rel="noopener"
            aria-label="在新标签页打开整本"
            title="在新标签页打开整本"
          >
            <PhArrowSquareOut :size="18" />
          </a>
        </figcaption>
        <img
          :key="`${current.documentId}-${current.page}`"
          class="viewer-image"
          :src="documentPageUrl(current.documentId, current.page)"
          :alt="`${current.title} 第 ${current.page} 页`"
        />
      </figure>
      <p v-else-if="!q && documents.isSuccess.value" class="empty">
        {{ documents.data.value?.length ? '这个单元没有匹配到资料页，可以在上面搜' : '这门课还没有资料' }}
      </p>
    </div>
  </Sheet>
</template>

<style scoped>
.materials {
  display: grid;
  gap: 14px;
}
.matched {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.matched-h {
  font-size: 13px;
  color: var(--ink2);
}
.page-chip {
  min-height: 36px;
  padding: 0 14px;
  border-radius: var(--r-pill);
  background: var(--fill);
  font-size: 14px;
  font-weight: 500;
}
.page-chip.on {
  background: var(--ink);
  color: var(--on-solid);
}
.search {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 40px;
  padding: 0 12px;
  border-radius: var(--r-pill);
  background: var(--fill);
  color: var(--ink3);
}
.search:focus-within {
  outline: 2px solid var(--focus);
  outline-offset: 2px;
}
.search input {
  flex: 1;
  min-width: 0;
  border: 0;
  background: none;
  font-size: 15px;
  color: var(--ink);
  outline: none;
}
.hit {
  display: grid;
  gap: 2px;
  width: 100%;
  padding: 8px;
  border-radius: 8px;
  text-align: left;
}
@media (hover: hover) {
  .hit:hover {
    background: var(--side);
  }
}
.hit-where {
  font-size: 13px;
  color: var(--ink2);
}
.hit-text {
  font-size: 14px;
  overflow-wrap: anywhere;
}
.viewer-head {
  display: flex;
  align-items: center;
  gap: 2px;
}
.viewer-title {
  flex: 1;
  min-width: 0;
  font-size: 13px;
  color: var(--ink2);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.viewer-image {
  width: 100%;
  min-height: 240px;
  border-radius: 8px;
  box-shadow: 0 0 0 1px var(--line);
  background: #fff;
}
.empty {
  padding: 8px 0;
  color: var(--ink2);
}
@media (pointer: coarse) {
  .search input {
    font-size: 16px;
  }
}
</style>
