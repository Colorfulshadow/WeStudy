<script setup lang="ts">
// 课时行：序号、标题、时长、状态；调整顺序模式；行内改名；⋯ 菜单。
import { PhDotsSixVertical } from '@phosphor-icons/vue'
import { nextTick, ref, shallowRef, useTemplateRef, watch } from 'vue'
import { RouterLink } from 'vue-router'

import type { LessonRow } from '@/api/queries'
import LessonStatus from '@/components/LessonStatus.vue'
import { useDragSort } from '@/lib/dragSort'
import { clock } from '@/lib/time'
import Button from '@/ui/Button.vue'
import Menu, { type MenuItem } from '@/ui/Menu.vue'

const { lessons, canEdit, reordering } = defineProps<{
  lessons: LessonRow[]
  canEdit: boolean
  /** 调整顺序模式：每行出现拖动把手 */
  reordering: boolean
}>()

const emit = defineEmits<{
  rename: [id: number, title: string]
  remove: [lesson: LessonRow]
  /** 点了“完成”：新的顺序 */
  reorder: [ids: number[]]
  cancelReorder: []
  /** 整理中断的课时：继续 */
  resume: [id: number]
  /** 自己标：已学完 / 没学过 */
  mark: [id: number, finished: boolean]
}>()

// 调整顺序时在本地排，点“完成”才保存
const order = ref<LessonRow[]>([])
watch(
  () => [lessons, reordering] as const,
  () => {
    order.value = [...lessons]
  },
  { immediate: true },
)
const sort = useDragSort(order)

// 行内改名
const editingId = shallowRef<number | null>(null)
const editingTitle = shallowRef('')
const titleInput = useTemplateRef<HTMLInputElement[]>('titleInput')

/** 每一行的 ⋯：学到哪谁都能标（看过的课一下子标完）；改名、删除只有能编辑的人 */
function rowMenu(lesson: LessonRow): MenuItem[] {
  const started = lesson.learned_count > 0 || lesson.watched_percent > 0
  const progress: MenuItem[] = !enterable(lesson)
    ? []
    : lesson.finished
      ? [{ key: 'unfinish', label: '标为没学过' }]
      : [{ key: 'finish', label: '标为已学完' }, ...(started ? [{ key: 'unfinish', label: '标为没学过' }] : [])]
  if (!canEdit) return progress
  return [
    ...progress,
    { key: 'rename', label: '重命名', divided: progress.length > 0 },
    { key: 'delete', label: '删除课时', danger: true, divided: true },
  ]
}

async function onMenu(key: string, lesson: LessonRow) {
  if (key === 'finish' || key === 'unfinish') {
    emit('mark', lesson.id, key === 'finish')
    return
  }
  if (key === 'delete') {
    emit('remove', lesson)
    return
  }
  editingId.value = lesson.id
  editingTitle.value = lesson.title
  await nextTick()
  titleInput.value?.[0]?.select()
}

function commitRename(lesson: LessonRow) {
  if (editingId.value !== lesson.id) return
  const title = editingTitle.value.trim()
  editingId.value = null
  if (title && title !== lesson.title) emit('rename', lesson.id, title)
}

/** 视频处理完就能进去看；整理好的单元就能学 */
function enterable(lesson: LessonRow): boolean {
  return lesson.video_ready || lesson.unit_count > 0
}

function canResume(lesson: LessonRow): boolean {
  return lesson.status === 'interrupted' && ['quota', 'unreachable', 'failed'].includes(lesson.interrupt_reason)
}
</script>

<template>
  <div v-if="reordering" class="reorder-bar">
    <Button variant="text" @click="emit('cancelReorder')">取消</Button>
    <Button variant="solid" @click="emit('reorder', order.map((lesson) => lesson.id))">完成</Button>
  </div>
  <TransitionGroup tag="ol" name="row" class="rows">
    <li
      v-for="(lesson, index) in order"
      :key="lesson.id"
      class="row"
      :class="{ 'row-dragging': sort.dragging.value === index }"
      data-sort-row
    >
      <button
        v-if="reordering"
        type="button"
        class="handle"
        :aria-label="`调整顺序：${lesson.title}（第 ${index + 1} 个）`"
        @pointerdown="sort.start($event, index)"
        @keydown.up.prevent="sort.nudge(index, -1)"
        @keydown.down.prevent="sort.nudge(index, 1)"
      >
        <PhDotsSixVertical :size="20" weight="bold" />
      </button>
      <span class="n num">{{ index + 1 }}</span>

      <input
        v-if="editingId === lesson.id"
        ref="titleInput"
        v-model="editingTitle"
        class="title-input"
        aria-label="课时标题"
        maxlength="200"
        @keydown.enter.prevent="commitRename(lesson)"
        @keydown.esc="editingId = null"
        @blur="commitRename(lesson)"
      />
      <RouterLink
        v-else-if="enterable(lesson) && !reordering"
        class="title title-link"
        :to="{ name: 'lesson', params: { lessonId: lesson.id } }"
      >
        {{ lesson.title }}
      </RouterLink>
      <span v-else class="title">{{ lesson.title }}</span>

      <span v-if="lesson.duration_ms" class="duration num">{{ clock(lesson.duration_ms) }}</span>
      <LessonStatus class="state" :row="lesson" />
      <Button v-if="canEdit && canResume(lesson) && !reordering" class="resume" variant="text" @click="emit('resume', lesson.id)">
        继续
      </Button>
      <span v-if="!reordering && rowMenu(lesson).length" class="more">
        <Menu :items="rowMenu(lesson)" :label="`${lesson.title} 的更多操作`" @select="onMenu($event, lesson)" />
      </span>
    </li>
  </TransitionGroup>
</template>

<style scoped>
.reorder-bar {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-bottom: 8px;
}
.row {
  position: relative;
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 52px;
  padding: 4px 0;
  border-bottom: 1px solid var(--line);
  background: var(--bg);
}
.row-dragging {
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
  margin-left: -8px;
  border-radius: 10px;
  color: var(--ink3);
  cursor: grab;
  touch-action: none;
}
.n {
  flex: none;
  width: 28px;
  text-align: right;
  color: var(--ink3);
}
.title {
  flex: 1;
  min-width: 0;
  font-weight: 500;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
/* 整行都能点 */
.title-link::after {
  content: '';
  position: absolute;
  inset: 0;
}
.title-link:focus-visible {
  outline: none;
}
.title-link:focus-visible::after {
  outline: 2px solid var(--focus);
  border-radius: 8px;
}
.title-input {
  flex: 1;
  min-width: 0;
  min-height: 36px;
  padding: 0 10px;
  border-radius: 8px;
  border: 1px solid var(--line);
  background: var(--bg);
  font-weight: 500;
}
.title-input:focus-visible {
  outline: 2px solid var(--focus);
  border-color: transparent;
}
.duration {
  flex: none;
  font-size: 13px;
  color: var(--ink3);
}
.state {
  flex: none;
  min-width: 96px;
  justify-content: flex-end;
}
.resume,
.more {
  position: relative; /* 盖在整行的链接上面 */
  z-index: 1;
  flex: none;
}
@media (max-width: 599px) {
  .row {
    flex-wrap: wrap;
    gap: 0 10px;
    padding: 8px 0;
  }
  .n {
    width: 22px;
  }
  .title {
    white-space: normal;
    flex-basis: calc(100% - 90px);
  }
  .duration {
    display: none;
  }
  .state {
    order: 5;
    flex-basis: 100%;
    justify-content: flex-start;
    padding-left: 32px;
    min-width: 0;
  }
  .more {
    margin-left: auto;
  }
}
</style>
