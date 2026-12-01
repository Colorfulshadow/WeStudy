<script setup lang="ts">
// 学完一节课：两条长度的对比（原视频 vs 你用的时间）。
import { computed } from 'vue'

import type { LessonDetail } from '@/api/queries'
import { clock } from '@/lib/time'
import Button from '@/ui/Button.vue'

const { lesson } = defineProps<{ lesson: LessonDetail }>()
const emit = defineEmits<{ review: [] }>()

const spentMs = computed(() => lesson.progress.study_seconds * 1000)
/** 你用的时间占原视频的比例（学得比视频还久时两条一样长） */
const spentPercent = computed(() => {
  const total = Math.max(1, lesson.row.duration_ms)
  return `${Math.max(2, Math.min(100, (spentMs.value / total) * 100))}%`
})

const counts = computed(() => {
  const tally = { correct: 0, partial: 0, wrong: 0 }
  for (const unit of lesson.units) if (unit.verdict) tally[unit.verdict] += 1
  return tally
})
const practiced = computed(() => counts.value.correct + counts.value.partial + counts.value.wrong > 0)

/** 标题里“第12讲：……”只取冒号前面那一截 */
const shortTitle = computed(() => lesson.title.split(/[：:]/)[0] ?? lesson.title)
</script>

<template>
  <section class="done">
    <h1>{{ shortTitle }}学完了</h1>
    <dl class="compare num">
      <dt>原视频</dt>
      <dd><span class="bar bar-video" /><span class="value">{{ clock(lesson.row.duration_ms) }}</span></dd>
      <dt>你用了</dt>
      <dd><span class="bar bar-spent" :style="{ width: spentPercent }" /><span class="value">{{ clock(spentMs) }}</span></dd>
      <template v-if="practiced">
        <dt>做题</dt>
        <dd class="tally">对 {{ counts.correct }} · 半对 {{ counts.partial }} · 错 {{ counts.wrong }}</dd>
      </template>
    </dl>
    <div class="actions">
      <Button variant="text" @click="emit('review')">再看看这节课</Button>
      <Button
        v-if="lesson.next_lesson"
        variant="solid"
        :to="{ name: 'lesson', params: { lessonId: lesson.next_lesson.id } }"
      >
        下一课时：{{ lesson.next_lesson.title.split(/[：:]/)[0] }} ›
      </Button>
      <Button v-else variant="solid" :to="{ name: 'course', params: { courseId: lesson.course.id } }">回到课程 ›</Button>
    </div>
  </section>
</template>

<style scoped>
.done {
  max-width: 680px;
  padding: 32px 0;
}
.compare {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: 14px 16px;
  align-items: center;
  margin: 28px 0;
}
.compare dt {
  color: var(--ink2);
}
.compare dd {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}
.bar {
  flex: none;
  height: 14px;
  border-radius: 4px;
  transform-origin: left;
  animation: bar-grow 0.5s var(--ease-out) backwards;
}
.bar-video {
  flex: 1;
  background: var(--todo);
}
.bar-spent {
  background: var(--ink);
  animation-delay: 0.25s;
}
.value {
  flex: none;
  font-weight: 600;
}
.tally {
  font-weight: 600;
}
.actions {
  display: flex;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: 8px;
}
@keyframes bar-grow {
  from {
    transform: scaleX(0);
  }
}
</style>
