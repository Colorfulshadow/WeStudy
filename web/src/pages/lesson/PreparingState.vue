<script setup lang="ts">
// 还在整理时（还没有任何单元）：显示走到了哪一步；中断时给出原因和一个动作。
import { PhCheck } from '@phosphor-icons/vue'
import { computed } from 'vue'

import type { LessonDetail } from '@/api/queries'
import { clock } from '@/lib/time'
import Button from '@/ui/Button.vue'
import ProgressRing from '@/ui/ProgressRing.vue'

const {
  lesson,
  isAdmin,
  canEdit,
  resuming = false,
} = defineProps<{
  lesson: LessonDetail
  isAdmin: boolean
  /** 协作者才能点「继续」 */
  canEdit: boolean
  resuming?: boolean
}>()

const emit = defineEmits<{
  /** 整理中断后继续 */
  resume: []
  /** 可以先看视频 */
  watch: []
}>()

type StepState = 'done' | 'doing' | 'todo'
interface Step {
  state: StepState
  label: string
  note?: string
}

const steps = computed<Step[]>(() => {
  const row = lesson.row
  const stage = row.stage
  const percent = row.progress_total ? `${Math.round((row.progress_done / row.progress_total) * 100)}%` : ''
  const video: Step = row.video_ready
    ? { state: 'done', label: '视频处理完成', note: clock(row.duration_ms) }
    : { state: stage === 'video' ? 'doing' : 'todo', label: stage === 'video' ? '处理视频……' : '处理视频' }
  const transcript: Step = lesson.has_transcript
    ? { state: 'done', label: '字幕识别完成', note: `${lesson.sentence_count.toLocaleString('zh-CN')} 句` }
    : { state: stage === 'stt' ? 'doing' : 'todo', label: stage === 'stt' ? `识别字幕 ${percent}` : '识别字幕' }
  const units: Step =
    stage === 'prepare'
      ? {
          state: 'doing',
          label: row.progress_total ? `整理单元 ${row.progress_done}/${row.progress_total}` : '划分单元……',
        }
      : { state: 'todo', label: '划分单元' }
  return [video, transcript, units]
})

const REASONS: Record<string, string> = {
  quota: '额度不足或限流',
  unreachable: '模型连不上',
  no_model: '还没有配置模型',
  no_stt_model: '语音识别模型还没下载',
}
const interrupted = computed(() => lesson.row.status === 'interrupted')
const reason = computed(() => REASONS[lesson.row.interrupt_reason] ?? (lesson.row.error || '出错了'))
const action = computed<'resume' | 'model' | 'stt' | 'wait'>(() => {
  const why = lesson.row.interrupt_reason
  if (why === 'no_model') return isAdmin ? 'model' : 'wait'
  if (why === 'no_stt_model') return isAdmin ? 'stt' : 'wait'
  return canEdit ? 'resume' : 'wait'
})
const waitText = computed(() => {
  const why = lesson.row.interrupt_reason
  if (why === 'no_model' || why === 'no_stt_model') return '等管理员配置好以后会自动继续'
  return lesson.row.retry_at ? '稍后会自动重试' : '等这门课的协作者点“继续”'
})
</script>

<template>
  <section class="preparing" aria-live="polite">
    <template v-if="lesson.row.status === 'unplayable'">
      <h1>无法播放</h1>
      <p class="why">{{ lesson.row.error || '不支持的视频格式' }}</p>
    </template>
    <template v-else>
      <h1>{{ interrupted ? '整理中断' : '正在整理这节课' }}</h1>
      <ul class="steps">
        <li v-for="step in steps" :key="step.label" :class="step.state">
          <PhCheck v-if="step.state === 'done'" :size="16" weight="bold" />
          <ProgressRing v-else-if="step.state === 'doing' && !interrupted" :size="16" />
          <span v-else class="dot" />
          <span class="label">{{ step.label }}</span>
          <span v-if="step.note" class="step-note num">{{ step.note }}</span>
        </li>
      </ul>
      <div v-if="interrupted" class="interrupt">
        <p class="why">{{ reason }}</p>
        <Button v-if="action === 'resume'" variant="solid" :busy="resuming" @click="emit('resume')">继续</Button>
        <Button v-else-if="action === 'model'" variant="solid" to="/settings/model">去设置</Button>
        <Button v-else-if="action === 'stt'" variant="solid" to="/settings/local-models">去下载</Button>
        <p v-else class="wait">{{ waitText }}</p>
      </div>
      <Button v-if="lesson.row.video_ready" class="watch" variant="soft" @click="emit('watch')">可以先看视频 ›</Button>
    </template>
  </section>
</template>

<style scoped>
.preparing {
  max-width: 480px;
  padding: 32px 0;
}
.steps {
  margin: 20px 0;
  display: grid;
  gap: 10px;
}
.steps li {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 17px;
  color: var(--ink2);
}
.steps li.done,
.steps li.doing {
  color: var(--ink);
}
.dot {
  width: 16px;
  height: 16px;
  display: grid;
  place-items: center;
}
.dot::before {
  content: '';
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--todo);
}
.label {
  flex: 1;
}
.step-note {
  font-size: 15px;
  color: var(--ink2);
}
.interrupt {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
  margin-bottom: 16px;
}
.why {
  color: var(--amber);
}
.wait {
  font-size: 13px;
  color: var(--ink2);
}
</style>
