<script setup lang="ts">
// 课程页的资料区：资料行、解析状态、添加（上传 PDF 或从已上传的里选）、从本课程移除。
import { PhCaretDown } from '@phosphor-icons/vue'
import { useMutation, useQuery } from '@tanstack/vue-query'
import { computed, shallowRef } from 'vue'
import { RouterLink } from 'vue-router'

import { errorMessage } from '@/api/client'
import {
  addDocument,
  courseDocumentsQuery,
  documentFileUrl,
  type DocumentRow,
  keys,
  myDocumentsQuery,
  queryClient,
  removeDocument,
  retryDocument,
} from '@/api/queries'
import { pickFiles } from '@/lib/files'
import { useSessionStore } from '@/stores/session'
import { useUploadsStore } from '@/stores/uploads'
import Button from '@/ui/Button.vue'
import Dialog from '@/ui/Dialog.vue'
import Menu, { type MenuItem } from '@/ui/Menu.vue'
import ProgressRing from '@/ui/ProgressRing.vue'
import { toast } from '@/ui/toaster'

const { courseId, canEdit } = defineProps<{ courseId: number; canEdit: boolean }>()

const session = useSessionStore()
const uploads = useUploadsStore()

const query = useQuery(() => courseDocumentsQuery(courseId))
const documents = computed(() => query.data.value ?? [])

const refresh = () => queryClient.invalidateQueries({ queryKey: keys.courseDocuments(courseId) })
const fail = (error: unknown) => toast(errorMessage(error))

// ---------- 状态 ----------

type Action = '' | 'retry' | 'recognize' | 'download'
function describe(row: DocumentRow): { text: string; tone: 'plain' | 'busy' | 'warn'; action: Action } {
  switch (row.status) {
    case 'uploading':
      return row.upload_percent === null
        ? { text: '上传未完成', tone: 'warn', action: '' }
        : { text: `上传 ${row.upload_percent}%`, tone: 'busy', action: '' }
    case 'extracting':
      return { text: '解析中', tone: 'busy', action: '' }
    case 'ocr':
      return { text: `识别扫描页 ${row.ocr_done}/${row.scanned_pages}`, tone: 'busy', action: '' }
    case 'failed':
      return { text: row.error || '解析失败', tone: 'warn', action: canEdit ? 'retry' : '' }
    default: {
      const left = row.scanned_pages - row.ocr_done
      if (left <= 0) return { text: '可检索', tone: 'plain', action: '' }
      // 识别中途出过错：写出原因（“扫描页识别中断：……”），「开始识别」从断点继续
      const text = row.error || `有 ${left} 页是扫描件`
      if (row.ocr_available) return { text, tone: 'warn', action: canEdit ? 'recognize' : '' }
      return { text, tone: 'warn', action: session.isAdmin ? 'download' : '' }
    }
  }
}

const megabytes = (bytes: number) => (bytes >= 1e6 ? `${(bytes / 1e6).toFixed(1)} MB` : `${Math.ceil(bytes / 1e3)} KB`)

// ---------- 添加 ----------

const addItems: MenuItem[] = [
  { key: 'upload', label: '上传 PDF' },
  { key: 'pick', label: '从已上传的资料中选' },
]
const picking = shallowRef(false)
const mine = useQuery(() => ({ ...myDocumentsQuery(), enabled: picking.value }))
/** 我上传过、这门课还没有的资料 */
const pickable = computed(() => {
  const here = new Set(documents.value.map((document) => document.id))
  return (mine.data.value ?? []).filter((document) => !here.has(document.id))
})

async function onAdd(key: string) {
  if (key === 'pick') {
    picking.value = true
    return
  }
  // 选好文件后自动上传、自动挂到这门课、自动解析
  await uploads.offer(await pickFiles('application/pdf,.pdf'), { courseId })
}

const pick = useMutation({
  mutationFn: (documentId: number) => addDocument(courseId, { document_id: documentId }),
  onSuccess: () => {
    picking.value = false
    return refresh()
  },
  onError: fail,
})

// ---------- 行上的操作 ----------

const rowItems: MenuItem[] = [{ key: 'remove', label: '从本课程移除', danger: true }]
const remove = useMutation({
  mutationFn: (documentId: number) => removeDocument(courseId, documentId),
  onSuccess: () => {
    void queryClient.invalidateQueries({ queryKey: keys.myDocuments })
    return refresh()
  },
  onError: fail,
})
const retry = useMutation({ mutationFn: retryDocument, onSuccess: refresh, onError: fail })
</script>

<template>
  <section v-if="documents.length || canEdit" class="docs">
    <header class="docs-head">
      <h2>资料</h2>
      <Menu v-if="canEdit" :items="addItems" label="添加资料" @select="onAdd">
        <Button variant="soft">添加资料<PhCaretDown :size="14" /></Button>
      </Menu>
    </header>
    <ul v-if="documents.length">
      <li v-for="row in documents" :key="row.id" class="doc">
        <a v-if="row.page_count" class="doc-title" :href="documentFileUrl(row.id)" target="_blank" rel="noopener">
          {{ row.title }}
        </a>
        <span v-else class="doc-title">{{ row.title }}</span>
        <span class="doc-pages num">{{ row.page_count ? `${row.page_count} 页` : megabytes(row.size) }}</span>
        <span class="doc-status num" :class="`tone-${describe(row).tone}`">
          <ProgressRing v-if="describe(row).tone === 'busy'" :size="16" />
          {{ describe(row).text }}
          <button v-if="describe(row).action === 'retry'" type="button" class="link" @click="retry.mutate(row.id)">重试</button>
          <button v-else-if="describe(row).action === 'recognize'" type="button" class="link" @click="retry.mutate(row.id)">
            开始识别
          </button>
          <RouterLink v-else-if="describe(row).action === 'download'" class="link" to="/settings/local-models">
            下载 PDF 识别模型
          </RouterLink>
        </span>
        <Menu v-if="canEdit" :items="rowItems" :label="`${row.title}的更多操作`" @select="remove.mutate(row.id)" />
      </li>
    </ul>

    <Dialog v-model:open="picking" title="从已上传的资料中选" size="sm">
      <ul v-if="pickable.length" class="pick">
        <li v-for="document in pickable" :key="document.id">
          <button type="button" class="pick-row" :disabled="pick.isPending.value" @click="pick.mutate(document.id)">
            <span class="pick-title">{{ document.title }}</span>
            <span class="pick-pages num">{{ document.page_count }} 页</span>
          </button>
        </li>
      </ul>
      <p v-else-if="mine.isSuccess.value" class="pick-empty">没有别的已上传的资料</p>
    </Dialog>
  </section>
</template>

<style scoped>
.docs {
  margin-top: 40px;
}
.docs-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-height: 44px;
  margin-bottom: 4px;
}
.doc {
  display: flex;
  align-items: center;
  gap: 16px;
  min-height: 52px;
  border-top: 1px solid var(--line);
}
.doc-title {
  flex: 1;
  min-width: 0;
  font-weight: 500;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
a.doc-title:hover {
  text-decoration: underline;
  text-underline-offset: 3px;
}
.doc-pages {
  flex: none;
  width: 72px;
  font-size: 13px;
  color: var(--ink2);
  text-align: right;
}
.doc-status {
  flex: none;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 132px;
  font-size: 13px;
  color: var(--ink2);
}
.tone-warn {
  color: var(--amber);
}
.link {
  font-weight: 600;
  color: var(--ink);
  text-decoration: underline;
  text-underline-offset: 3px;
}
.pick-row {
  display: flex;
  align-items: center;
  gap: 12px;
  width: 100%;
  min-height: 48px;
  padding: 0 8px;
  border-radius: 8px;
  text-align: left;
}
@media (hover: hover) {
  .pick-row:hover {
    background: var(--fill);
  }
}
.pick-title {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.pick-pages {
  font-size: 13px;
  color: var(--ink2);
}
.pick-empty {
  padding: 12px 0;
  color: var(--ink2);
}
@media (max-width: 599px) {
  .doc {
    flex-wrap: wrap;
    gap: 0 12px;
    padding: 8px 0;
  }
  .doc-title {
    flex-basis: calc(100% - 56px);
    white-space: normal;
  }
  .doc > :deep(.icon-btn) {
    order: 2;
  }
  .doc-pages {
    order: 3;
    width: auto;
  }
  .doc-status {
    order: 4;
    min-width: 0;
  }
}
</style>
