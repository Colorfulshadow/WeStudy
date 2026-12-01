<script setup lang="ts">
// 搜索结果：分组显示课程 / 课时 / 单元 / 资料（首版只搜标题和方法名）。
import { useQuery } from '@tanstack/vue-query'
import { computed } from 'vue'
import { RouterLink } from 'vue-router'

import { searchQuery } from '@/api/queries'

const { q } = defineProps<{ q: string }>()

const search = useQuery(() => searchQuery(q))
const results = computed(() => search.data.value)
const empty = computed(() => {
  const r = results.value
  return !!r && !r.courses.length && !r.lessons.length && !r.units.length && !r.documents.length
})
</script>

<template>
  <p v-if="empty" class="none">没有找到“{{ q }}”</p>
  <div v-else-if="results" class="results">
    <section v-if="results.courses.length">
      <h2>课程</h2>
      <RouterLink
        v-for="course in results.courses"
        :key="course.id"
        class="hit"
        :to="{ name: 'course', params: { courseId: course.id } }"
      >
        <span class="hit-title">{{ course.name }}</span>
        <span class="hit-note">{{ course.subject }}</span>
      </RouterLink>
    </section>
    <section v-if="results.lessons.length">
      <h2>课时</h2>
      <RouterLink
        v-for="lesson in results.lessons"
        :key="lesson.id"
        class="hit"
        :to="{ name: 'lesson', params: { lessonId: lesson.id } }"
      >
        <span class="hit-title">{{ lesson.title }}</span>
        <span class="hit-note">{{ lesson.course_name }}</span>
      </RouterLink>
    </section>
    <section v-if="results.units.length">
      <h2>单元</h2>
      <RouterLink
        v-for="unit in results.units"
        :key="unit.id"
        class="hit"
        :to="{ name: 'lesson', params: { lessonId: unit.lesson_id }, query: { unit: unit.idx } }"
      >
        <span class="hit-title">{{ unit.title }}</span>
        <span class="hit-note">{{ unit.course_name }} · {{ unit.lesson_title }} · 第 {{ unit.idx }} 单元</span>
      </RouterLink>
    </section>
    <section v-if="results.documents.length">
      <h2>资料</h2>
      <RouterLink
        v-for="document in results.documents"
        :key="`${document.course_id}-${document.id}`"
        class="hit"
        :to="{ name: 'course', params: { courseId: document.course_id } }"
      >
        <span class="hit-title">{{ document.title }}</span>
        <span class="hit-note">{{ document.course_name }}</span>
      </RouterLink>
    </section>
  </div>
</template>

<style scoped>
.none {
  padding: 40px 0;
  color: var(--ink2);
}
.results {
  display: grid;
  gap: 28px;
}
.results h2 {
  margin-bottom: 6px;
  font-size: 13px;
  line-height: 18px;
  font-weight: 500;
  color: var(--ink2);
}
.hit {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 2px 12px;
  min-height: 52px;
  padding: 14px 0;
  border-bottom: 1px solid var(--line);
}
.hit-title {
  font-weight: 600;
}
.hit-note {
  font-size: 13px;
  color: var(--ink2);
}
</style>
