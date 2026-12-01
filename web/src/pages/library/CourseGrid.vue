<script setup lang="ts">
// 按科目分组的排版封面。
import type { SubjectGroup } from '@/lib/subjects'

import CourseCover from './CourseCover.vue'

defineProps<{ groups: SubjectGroup[] }>()
</script>

<template>
  <section v-for="group in groups" :key="group.subject" class="group">
    <header class="group-head">
      <h2>{{ group.subject }}</h2>
      <span class="num">{{ group.courses.length }} 门课程</span>
    </header>
    <div class="covers">
      <CourseCover v-for="course in group.courses" :key="course.id" :course="course" />
    </div>
  </section>
</template>

<style scoped>
.group {
  margin-bottom: 36px;
}
.group-head {
  display: flex;
  align-items: baseline;
  gap: 10px;
  margin-bottom: 14px;
}
.group-head span {
  font-size: 13px;
  color: var(--ink3);
}
.covers {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 20px;
}
@media (max-width: 1023px) {
  .covers {
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 14px;
  }
}
@media (max-width: 599px) {
  .covers {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
