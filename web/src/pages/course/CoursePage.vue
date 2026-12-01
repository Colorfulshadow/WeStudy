<script setup lang="ts">
// 课程：看每个课时学到哪、处理到哪。
import { PhCaretLeft, PhUploadSimple } from '@phosphor-icons/vue'
import { useMutation, useQuery } from '@tanstack/vue-query'
import { computed, shallowRef } from 'vue'
import { RouterLink } from 'vue-router'

import { errorMessage } from '@/api/client'
import {
  continueCourse,
  continueLesson,
  courseQuery,
  deleteLesson,
  keys,
  type LessonRow,
  putLessonOrder,
  putProgress,
  queryClient,
  renameLesson,
} from '@/api/queries'
import { pickFiles } from '@/lib/files'
import { useSessionStore } from '@/stores/session'
import { useUploadsStore } from '@/stores/uploads'
import Button from '@/ui/Button.vue'
import Dialog from '@/ui/Dialog.vue'
import Menu, { type MenuItem } from '@/ui/Menu.vue'
import { toast } from '@/ui/toaster'

import CourseSettingsSheet from './CourseSettingsSheet.vue'
import DocumentList from './DocumentList.vue'
import LessonList from './LessonList.vue'
import MembersSheet from './MembersSheet.vue'

const { courseId } = defineProps<{ courseId: number }>()

const query = useQuery(() => courseQuery(courseId))
const course = computed(() => query.data.value)
const canEdit = computed(() => course.value?.role === 'owner' || course.value?.role === 'editor')

const refresh = () => queryClient.invalidateQueries({ queryKey: keys.courses })
const fail = (error: unknown) => toast(errorMessage(error))

// ---------- 上传视频、中断后继续 ----------

const uploads = useUploadsStore()
async function upload() {
  await uploads.offer(await pickFiles(), { courseId })
}

/** 可以点“继续”的中断：额度不足、模型连不上、出错了（没配置模型、没下载语音识别模型的要先去处理原因） */
const interrupted = computed(() =>
  (course.value?.lessons ?? []).filter(
    (lesson) => lesson.status === 'interrupted' && ['quota', 'unreachable', 'failed'].includes(lesson.interrupt_reason),
  ),
)
/** 没下载语音识别模型、没配置大模型：不是点“继续”能解决的，要先去设置里处理 */
const session = useSessionStore()
const blocked = computed(() => {
  const reasons = new Set((course.value?.lessons ?? []).map((lesson) => lesson.status === 'interrupted' && lesson.interrupt_reason))
  if (reasons.has('no_stt_model')) {
    const text = session.isAdmin ? '语音识别模型还没下载，视频暂时出不了字幕' : '语音识别模型还没下载，等管理员下载后会自动继续'
    return { text, action: '去下载', to: '/settings/local-models' }
  }
  if (reasons.has('no_model')) {
    const text = session.isAdmin ? '还没有配置模型，视频只会识别字幕，不会整理成单元' : '还没有配置模型，等管理员配置后会自动整理'
    return { text, action: '去设置', to: '/settings/model' }
  }
  return null
})

const resume = useMutation({ mutationFn: continueLesson, onSuccess: refresh, onError: fail })

/** 自己标：已学完（全部单元都算已学）/ 没学过（已学的、看过的都清掉）。看完的课一下子标完 */
const mark = useMutation({
  mutationFn: ({ id, finished }: { id: number; finished: boolean }) => putProgress(id, { finished }),
  onSuccess: (_, { id, finished }) => {
    toast(finished ? '已标为学完' : '已标为没学过')
    void queryClient.invalidateQueries({ queryKey: keys.lesson(id) })
    void queryClient.invalidateQueries({ queryKey: keys.continue })
    return refresh()
  },
  onError: fail,
})
const resumeAll = useMutation({ mutationFn: () => continueCourse(courseId), onSuccess: refresh, onError: fail })

// ---------- ⋯ 菜单 ----------

const settingsOpen = shallowRef(false)
const reordering = shallowRef(false)

const membersOpen = shallowRef(false)

// 协作者能调整顺序、改课程设置；成员名单每个人都能看（学员的菜单里只有这一项）
const menuItems = computed<MenuItem[]>(() => [
  ...(canEdit.value
    ? [
        { key: 'reorder', label: '调整顺序', disabled: (course.value?.lessons.length ?? 0) < 2 },
        { key: 'settings', label: '课程设置' },
      ]
    : []),
  { key: 'members', label: '成员' },
])

function onMenu(key: string) {
  if (key === 'reorder') reordering.value = true
  else if (key === 'settings') settingsOpen.value = true
  else if (key === 'members') membersOpen.value = true
}

// ---------- 课时：改名、调整顺序、删除 ----------

const rename = useMutation({
  mutationFn: ({ id, title }: { id: number; title: string }) => renameLesson(id, title),
  onSuccess: refresh,
  onError: fail,
})

const reorder = useMutation({
  mutationFn: (ids: number[]) => putLessonOrder(courseId, ids),
  onSuccess: () => (reordering.value = false),
  onError: fail,
  onSettled: refresh,
})

const deleting = shallowRef<LessonRow | null>(null)
const deleteOpen = computed({
  get: () => deleting.value !== null,
  set: (value) => {
    if (!value) deleting.value = null
  },
})
const remove = useMutation({
  mutationFn: (id: number) => deleteLesson(id),
  onSuccess: () => {
    deleting.value = null
    return refresh()
  },
  onError: fail,
})
</script>

<template>
  <div v-if="course" class="page">
    <RouterLink class="back" :to="{ name: 'library', query: course.subject ? { subject: course.subject } : {} }">
      <PhCaretLeft :size="18" />{{ course.subject || '课程' }}
    </RouterLink>

    <header class="head">
      <div class="head-text">
        <h1>{{ course.name }}</h1>
        <p class="meta num">
          <span v-if="course.category">{{ course.category }}</span>
          <span>{{ course.lessons.length }} 课时</span>
          <RouterLink v-if="course.mistake_count" class="mistakes" :to="{ name: 'review', query: { course: course.id } }">
            错题 {{ course.mistake_count }}
          </RouterLink>
        </p>
      </div>
      <Button v-if="canEdit" variant="solid" @click="upload"><PhUploadSimple :size="18" />上传视频</Button>
      <Menu :items="menuItems" label="课程的更多操作" @select="onMenu" />
    </header>

    <!-- 等着一件事才能继续的课时：说明原因，给出那一个动作 -->
    <p v-if="blocked" class="interrupted" role="status">
      {{ blocked.text }}
      <Button v-if="session.isAdmin" variant="soft" :to="blocked.to">{{ blocked.action }}</Button>
    </p>
    <p v-if="canEdit && interrupted.length > 1 && !reordering" class="interrupted" role="status">
      {{ interrupted.length }} 个课时整理中断
      <Button variant="soft" :busy="resumeAll.isPending.value" @click="resumeAll.mutate()">全部继续</Button>
    </p>

    <LessonList
      v-if="course.lessons.length"
      :lessons="course.lessons"
      :can-edit="canEdit"
      :reordering="reordering"
      @rename="(id, title) => rename.mutate({ id, title })"
      @remove="deleting = $event"
      @reorder="reorder.mutate($event)"
      @cancel-reorder="reordering = false"
      @resume="resume.mutate($event)"
      @mark="(id, finished) => mark.mutate({ id, finished })"
    />
    <p v-else class="empty">{{ canEdit ? '把视频拖到这里，或点“上传视频”' : '还没有课时' }}</p>

    <DocumentList v-if="!reordering" :course-id="course.id" :can-edit="canEdit" />

    <CourseSettingsSheet v-model:open="settingsOpen" :course="course" />
    <MembersSheet v-model:open="membersOpen" :course="course" />

    <Dialog v-model:open="deleteOpen" :title="`删除「${deleting?.title ?? ''}」？`" size="sm">
      <p class="confirm-text">视频、字幕、单元和所有人的作答都会删除。</p>
      <template #footer>
        <Button variant="text" @click="deleting = null">取消</Button>
        <Button variant="danger" :busy="remove.isPending.value" @click="deleting && remove.mutate(deleting.id)">
          删除
        </Button>
      </template>
    </Dialog>
  </div>

  <div v-else-if="query.isError.value" class="page">
    <RouterLink class="back" to="/"><PhCaretLeft :size="18" />课程</RouterLink>
    <p class="empty">{{ errorMessage(query.error.value) }}</p>
  </div>
</template>

<style scoped>
.page {
  max-width: 920px;
  padding: 20px 40px 120px;
}
.back {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  min-height: 44px;
  margin-left: -6px;
  padding: 0 6px;
  color: var(--ink2);
}
.head {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  margin: 4px 0 20px;
}
.head-text {
  flex: 1;
  min-width: 0;
}
.meta {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 14px;
  margin-top: 4px;
  font-size: 13px;
  color: var(--ink2);
}
.mistakes {
  color: var(--red);
}
.interrupted {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 8px;
  padding: 8px 8px 8px 16px;
  border-radius: var(--r-card);
  background: var(--side);
  color: var(--amber);
}
.empty {
  padding: 40px 0;
  color: var(--ink2);
}
.confirm-text {
  color: var(--ink2);
}
@media (max-width: 1023px) {
  .page {
    padding: 4px 20px 40px;
  }
}
</style>
