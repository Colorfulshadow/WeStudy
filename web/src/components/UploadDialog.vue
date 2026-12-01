<script setup lang="ts">
// 上传面板：自动标题、自动顺序，可改可拖；从课程库进来时多一行“放到哪门课”。
// 大多数时候什么都不用改，直接点“开始上传”。
import { PhDotsSixVertical, PhX } from '@phosphor-icons/vue'
import { useQuery } from '@tanstack/vue-query'
import { computed, reactive, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { errorMessage } from '@/api/client'
import { coursesQuery, createCourse, subjectsQuery } from '@/api/queries'
import { useDragSort } from '@/lib/dragSort'
import { autoTitles, commonName, compareForUpload, guessSubject } from '@/lib/naming'
import { useUploadsStore } from '@/stores/uploads'
import Button from '@/ui/Button.vue'
import Dialog from '@/ui/Dialog.vue'
import Field from '@/ui/Field.vue'
import Segmented from '@/ui/Segmented.vue'

const uploads = useUploadsStore()
const route = useRoute()
const router = useRouter()

const open = computed({
  get: () => uploads.pending !== null,
  set: (value) => {
    if (!value) uploads.pending = null
  },
})

interface Row {
  key: number
  file: File
  title: string
  /** 自动得出的标题；和它不一样就说明用户改过 */
  auto: string
  seq: number | null
  weak: boolean
}
const rows = ref<Row[]>([])
const sort = useDragSort(rows)
/** 一起拖进来的 PDF：成为这门课的资料 */
const documents = shallowRef<File[]>([])

// 放到哪门课
const courses = useQuery(coursesQuery())
const subjects = useQuery(subjectsQuery())
const editable = computed(() => (courses.data.value ?? []).filter((course) => course.role !== 'viewer'))
const fixedCourse = computed(() => {
  const id = uploads.pending?.courseId ?? null
  return id === null ? null : ((courses.data.value ?? []).find((course) => course.id === id) ?? null)
})
const target = shallowRef<'new' | 'existing'>('new')
const form = reactive({ name: '', subject: '', category: '' })
const existingId = shallowRef<number | ''>('')
let subjectTouched = false

const subjectNames = computed(() => {
  const existing = (courses.data.value ?? []).map((course) => course.subject).filter(Boolean)
  return [...new Set([...existing, ...(subjects.data.value ?? []).map((subject) => subject.name)])]
})
const categories = computed(() => [
  ...new Set(
    (courses.data.value ?? [])
      .filter((course) => course.subject === form.subject.trim() && course.category)
      .map((course) => course.category),
  ),
])

// 来了一批新文件：起标题、排顺序、猜课程名和科目
watch(
  () => uploads.pending,
  (pending) => {
    if (!pending) return
    const titles = autoTitles(
      pending.files.map((file) => file.name),
      fixedCourse.value?.name,
    )
    rows.value = pending.files
      .map((file, index) => ({
        key: index,
        file,
        title: titles[index]!.title,
        auto: titles[index]!.title,
        seq: titles[index]!.seq,
        weak: titles[index]!.weak,
      }))
      .sort((a, b) =>
        compareForUpload(
          { seq: a.seq, modified: a.file.lastModified, name: a.file.name },
          { seq: b.seq, modified: b.file.lastModified, name: b.file.name },
        ),
      )
    documents.value = pending.documents
    target.value = 'new'
    existingId.value = ''
    subjectTouched = false
    const named = pending.files.length ? pending.files : pending.documents
    form.name = pending.folder || commonName(named.map((file) => file.name))
    form.category = ''
    form.subject = guessSubject(form.name, subjects.data.value ?? [])
    error.value = ''
  },
  { immediate: true },
)

// 课程名变了就重新猜科目，除非用户自己选过
watch(
  () => [form.name, subjects.data.value] as const,
  ([name, list]) => {
    if (!subjectTouched) form.subject = guessSubject(name, list ?? [])
  },
)

function removeRow(key: number) {
  rows.value = rows.value.filter((row) => row.key !== key)
  if (!rows.value.length && !documents.value.length) open.value = false
}
function removeDocument(file: File) {
  documents.value = documents.value.filter((item) => item !== file)
  if (!rows.value.length && !documents.value.length) open.value = false
}

const title = computed(() => {
  if (fixedCourse.value) return `上传到「${fixedCourse.value.name}」`
  return rows.value.length ? '上传视频' : '上传资料'
})
const summary = computed(() =>
  [
    rows.value.length ? `${rows.value.length} 个视频` : '',
    documents.value.length ? `${documents.value.length} 份资料` : '',
  ]
    .filter(Boolean)
    .join('、'),
)
const busy = shallowRef(false)
const error = shallowRef('')
const canStart = computed(() => {
  if (!rows.value.length && !documents.value.length) return false
  if (uploads.pending?.courseId != null) return true
  return target.value === 'new' ? form.name.trim().length > 0 : existingId.value !== ''
})

async function start() {
  const pending = uploads.pending
  if (!pending || !canStart.value || busy.value) return
  busy.value = true
  error.value = ''
  try {
    let courseId = pending.courseId
    if (courseId === null) {
      courseId =
        target.value === 'existing'
          ? Number(existingId.value)
          : (await createCourse({ name: form.name, subject: form.subject, category: form.category })).id
    }
    await uploads.start(
      courseId,
      rows.value.map((row) => ({
        file: row.file,
        title: row.title.trim() || row.auto,
        titleEdited: row.title.trim() !== row.auto && row.title.trim() !== '',
        titleWeak: row.weak,
        seq: row.seq,
      })),
      documents.value,
    )
    // 面板关闭，课时马上出现在课程页的列表里
    if (route.name !== 'course' || Number(route.params.courseId) !== courseId) {
      await router.push({ name: 'course', params: { courseId } })
    }
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    busy.value = false
  }
}

const targetOptions = [
  { value: 'new' as const, label: '新课程' },
  { value: 'existing' as const, label: '已有课程' },
]
</script>

<template>
  <Dialog v-model:open="open" :title="title" size="lg">
    <form id="upload-form" class="form" @submit.prevent="start">
      <fieldset v-if="uploads.pending?.courseId == null" class="target">
        <legend class="sr-only">放到哪门课</legend>
        <Segmented v-if="editable.length" v-model="target" class="target-kind" size="sm" label="放到" :options="targetOptions" />
        <div v-if="target === 'new'" class="target-new">
          <Field v-model="form.name" label="名称" required :maxlength="120" />
          <Field
            v-model="form.subject"
            label="科目"
            :suggestions="subjectNames"
            :maxlength="40"
            @input="subjectTouched = true"
          />
          <Field v-model="form.category" label="分类" :suggestions="categories" :maxlength="40" />
        </div>
        <label v-else class="target-existing">
          <span class="sr-only">已有课程</span>
          <select v-model="existingId" class="select" required>
            <option value="" disabled>选择课程</option>
            <option v-for="course in editable" :key="course.id" :value="course.id">{{ course.name }}</option>
          </select>
        </label>
      </fieldset>

      <TransitionGroup tag="ol" name="row" class="rows">
        <li
          v-for="(row, index) in rows"
          :key="row.key"
          class="row"
          :class="{ 'row-dragging': sort.dragging.value === index }"
          data-sort-row
        >
          <button
            type="button"
            class="handle"
            :aria-label="`调整顺序：${row.title}（第 ${index + 1} 个）`"
            @pointerdown="sort.start($event, index)"
            @keydown.up.prevent="sort.nudge(index, -1)"
            @keydown.down.prevent="sort.nudge(index, 1)"
          >
            <PhDotsSixVertical :size="20" weight="bold" />
          </button>
          <span class="n num">{{ index + 1 }}</span>
          <input v-model="row.title" class="title" :aria-label="`第 ${index + 1} 个视频的标题`" maxlength="200" />
          <span class="filename" :title="row.file.name">{{ row.file.name }}</span>
          <button type="button" class="icon-btn remove" :aria-label="`不传 ${row.file.name}`" @click="removeRow(row.key)">
            <PhX :size="16" />
          </button>
        </li>
      </TransitionGroup>
      <ul v-if="documents.length" class="rows">
        <li v-for="file in documents" :key="file.name + file.size" class="row doc">
          <span class="doc-kind">资料</span>
          <span class="doc-name" :title="file.name">{{ file.name }}</span>
          <button type="button" class="icon-btn remove" :aria-label="`不传 ${file.name}`" @click="removeDocument(file)">
            <PhX :size="16" />
          </button>
        </li>
      </ul>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
    </form>
    <template #footer>
      <span class="count num">共 {{ summary }}</span>
      <Button variant="text" @click="open = false">取消</Button>
      <Button variant="solid" type="submit" form="upload-form" :busy="busy" :disabled="!canStart">开始上传</Button>
    </template>
  </Dialog>
</template>

<style scoped>
.form {
  display: grid;
  gap: 16px;
}
.target {
  display: grid;
  gap: 12px;
  padding: 0 0 16px;
  border: 0;
  border-bottom: 1px solid var(--line);
}
.target-kind {
  width: 200px;
}
.target-new {
  display: grid;
  grid-template-columns: minmax(0, 2fr) minmax(0, 1fr) minmax(0, 1fr);
  gap: 12px;
}
.select {
  width: 100%;
  min-height: 40px;
  padding: 0 12px;
  border-radius: var(--r-ctl);
  border: 1px solid var(--line);
  background: var(--bg);
}
.row {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 52px;
  border-bottom: 1px solid var(--line);
  background: var(--bg);
}
.row-dragging {
  position: relative;
  z-index: 2;
  border-radius: var(--r-ctl);
  border-bottom-color: transparent;
  box-shadow: var(--shadow-pop);
}
.row-move {
  transition: transform 0.18s var(--ease-out);
}
.handle {
  flex: none;
  display: grid;
  place-items: center;
  width: 44px;
  height: 44px;
  margin-left: -10px;
  border-radius: 10px;
  color: var(--ink3);
  cursor: grab;
  touch-action: none;
}
.n {
  flex: none;
  width: 24px;
  text-align: right;
  color: var(--ink3);
}
.title {
  flex: 3;
  min-width: 0;
  min-height: 36px;
  padding: 0 10px;
  border-radius: 8px;
  border: 1px solid transparent;
  background: none;
  font-weight: 500;
}
.title:hover {
  border-color: var(--line);
}
.title:focus-visible {
  outline: 2px solid var(--focus);
  border-color: transparent;
  border-radius: 8px;
}
.filename {
  flex: 2;
  min-width: 0;
  font-size: 13px;
  color: var(--ink3);
  text-align: right;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.remove {
  margin-right: -10px;
}
.doc {
  gap: 12px;
}
.doc-kind {
  flex: none;
  width: 60px;
  padding-left: 34px;
  box-sizing: content-box;
  font-size: 13px;
  color: var(--ink3);
}
.doc-name {
  flex: 1;
  min-width: 0;
  font-weight: 500;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.count {
  margin-right: auto;
  font-size: 13px;
  color: var(--ink2);
}
.error {
  font-size: 14px;
  color: var(--red);
}
@media (max-width: 599px) {
  .target-new {
    grid-template-columns: minmax(0, 1fr);
  }
  .row {
    flex-wrap: wrap;
    padding: 4px 0;
  }
  .title {
    flex: 1;
    font-size: 16px;
  }
  .filename {
    order: 5;
    flex: none;
    width: 100%;
    padding: 0 0 6px 66px;
    text-align: left;
  }
}
</style>
