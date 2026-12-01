<script setup lang="ts">
// 排版封面：课程名大字 + 科目小字，科目只用极浅的底色区分。
import { computed } from 'vue'
import { RouterLink } from 'vue-router'

import type { CourseCard } from '@/api/queries'
import { subjectTint } from '@/lib/subjects'

const { course } = defineProps<{ course: CourseCard }>()

/** “高等数学·基础”分成两行 */
const lines = computed(() => course.name.split(/[·・]/).filter(Boolean))

const meta = computed(() => {
  if (course.busy_count) return `${course.busy_count} 个课时整理中`
  if (!course.lesson_count) return '还没有课时'
  const state = course.finished_count ? `已学 ${course.finished_count}` : course.started ? '学习中' : '未开始'
  return `${course.lesson_count} 课时 · ${state}`
})

const caption = computed(() => [course.subject, course.category].filter(Boolean).join(' · '))
</script>

<template>
  <RouterLink class="cover-link" :to="{ name: 'course', params: { courseId: course.id } }">
    <div class="cover" :style="{ background: subjectTint(course.subject) }">
      <span class="cover-title">
        <template v-for="(line, index) in lines" :key="index"><br v-if="index" />{{ line }}</template>
      </span>
      <span class="cover-caption">{{ caption }}</span>
    </div>
    <p class="cover-meta num">{{ meta }}</p>
  </RouterLink>
</template>

<style scoped>
.cover-link {
  display: block;
  min-width: 0;
}
.cover {
  aspect-ratio: 1 / 1;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  padding: 16px;
  border-radius: var(--r-card);
  transition: transform var(--t-fast);
}
.cover-link:active .cover {
  transform: scale(0.98);
}
.cover-title {
  font-size: 22px;
  line-height: 28px;
  font-weight: 600;
  overflow-wrap: anywhere;
}
.cover-caption {
  font-size: 13px;
  color: var(--ink2);
}
.cover-meta {
  margin-top: 8px;
  font-size: 13px;
  color: var(--ink2);
}
@media (max-width: 599px) {
  .cover-title {
    font-size: 20px;
    line-height: 26px;
  }
}
</style>
