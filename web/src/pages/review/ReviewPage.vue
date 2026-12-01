<script setup lang="ts">
// 错题本：按方法看错题；重做；今天到期的题一次做完。
import { PhCaretDown } from '@phosphor-icons/vue'
import { useQuery } from '@tanstack/vue-query'
import { computed, shallowRef } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { errorMessage } from '@/api/client'
import { type MistakeFilter, type MistakeOut, mistakesQuery } from '@/api/queries'
import Button from '@/ui/Button.vue'
import Menu, { type MenuItem } from '@/ui/Menu.vue'
import Toggle from '@/ui/Toggle.vue'

import DueSession from './DueSession.vue'
import MethodGroup from './MethodGroup.vue'
import MistakeSheet from './MistakeSheet.vue'

const route = useRoute()
const router = useRouter()

// 筛选写在地址里：/review?course=5&subject=数学&mastered=1
const filter = computed<MistakeFilter>(() => {
  const course = Number(route.query.course)
  const subject = route.query.subject
  return {
    course: Number.isInteger(course) && course > 0 ? course : undefined,
    subject: typeof subject === 'string' && subject ? subject : undefined,
    mastered: route.query.mastered === '1' || undefined,
  }
})

function setFilter(change: Partial<Record<'course' | 'subject' | 'mastered', string | undefined>>) {
  void router.replace({ query: { ...route.query, ...change } })
}

const query = useQuery(() => mistakesQuery(filter.value))
const book = computed(() => query.data.value)

// ---------- 筛选：科目、课程、显示已掌握 ----------

const ALL = '__all__'
const subjects = computed(() => [...new Set((book.value?.courses ?? []).map((course) => course.subject).filter(Boolean))])
const subjectItems = computed<MenuItem[]>(() => [
  { key: ALL, label: '全部科目' },
  ...subjects.value.map((subject) => ({ key: subject, label: subject })),
])
const courseOptions = computed(() =>
  (book.value?.courses ?? []).filter((course) => !filter.value.subject || course.subject === filter.value.subject),
)
const courseItems = computed<MenuItem[]>(() => [
  { key: ALL, label: '全部课程' },
  ...courseOptions.value.map((course) => ({ key: String(course.id), label: course.name })),
])
const courseLabel = computed(
  () => book.value?.courses.find((course) => course.id === filter.value.course)?.name ?? '全部课程',
)

function pickSubject(key: string) {
  // 换了科目：原来选的课程不一定还在这个科目下
  setFilter({ subject: key === ALL ? undefined : key, course: undefined })
}
function pickCourse(key: string) {
  setFilter({ course: key === ALL ? undefined : key })
}
const showMastered = computed({
  get: () => !!filter.value.mastered,
  set: (value) => setFilter({ mastered: value ? '1' : undefined }),
})

const filtered = computed(() => !!(filter.value.course || filter.value.subject))

// ---------- 错题面板、到期重做 ----------

const opened = shallowRef<MistakeOut | null>(null)
const sheetOpen = shallowRef(false)
function openMistake(mistake: MistakeOut) {
  opened.value = mistake
  sheetOpen.value = true
}
const dueOpen = shallowRef(false)
</script>

<template>
  <div class="page">
    <header class="head">
      <h1>错题本</h1>
      <div v-if="book && (book.courses.length || filtered)" class="filters">
        <Menu v-if="subjects.length > 1" :items="subjectItems" label="科目" @select="pickSubject">
          <button type="button" class="pick">{{ filter.subject ?? '全部科目' }}<PhCaretDown :size="14" /></button>
        </Menu>
        <Menu v-if="courseOptions.length > 1 || filter.course" :items="courseItems" label="课程" @select="pickCourse">
          <button type="button" class="pick">
            <span>{{ courseLabel }}</span><PhCaretDown :size="14" />
          </button>
        </Menu>
        <Toggle v-model="showMastered" class="mastered" label="显示已掌握" />
      </div>
    </header>

    <template v-if="book">
      <p v-if="book.due_count" class="due">
        <span class="due-text num">
          今天到期 <b>{{ book.due_count }}</b> 题<span class="due-courses"> · {{ book.due_courses.join('、') }}</span>
        </span>
        <Button variant="solid" @click="dueOpen = true">开始重做</Button>
      </p>

      <MethodGroup v-for="group in book.groups" :key="group.method" :group="group" @open="openMistake" />
      <p v-if="!book.groups.length" class="empty">
        {{ filtered || book.courses.length ? '这里没有还没掌握的错题' : '还没有错题：做题时答错或半对的题会自动收到这里' }}
      </p>
    </template>
    <p v-else-if="query.isError.value" class="empty">{{ errorMessage(query.error.value) }}</p>

    <MistakeSheet v-model:open="sheetOpen" :mistake="opened" />
    <DueSession v-model:open="dueOpen" :filter="{ course: filter.course, subject: filter.subject }" />
  </div>
</template>

<style scoped>
.page {
  max-width: 920px;
  padding: 28px 40px 120px;
}
.head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px 24px;
  margin-bottom: 24px;
}
.filters {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 8px;
}
.pick {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 36px;
  max-width: 220px;
  padding: 0 14px;
  border-radius: var(--r-pill);
  background: var(--fill);
  font-size: 14px;
  font-weight: 500;
}
.pick span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.mastered {
  margin-left: 8px;
}
.mastered :deep(.toggle-label) {
  font-size: 14px;
  color: var(--ink2);
}
.due {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 28px;
  padding: 10px 10px 10px 16px;
  border-radius: var(--r-card);
  background: var(--side);
}
.due-text b {
  color: var(--red);
  font-weight: 600;
}
.due-courses {
  color: var(--ink2);
}
.empty {
  padding: 40px 0;
  color: var(--ink2);
}
@media (max-width: 1023px) {
  .page {
    padding: 12px 20px 40px;
  }
}
@media (max-width: 599px) {
  .head {
    margin: 8px 0 16px;
  }
  .pick {
    min-height: 44px;
  }
  .due-courses {
    display: none;
  }
}
</style>
