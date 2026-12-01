<script setup lang="ts">
// 一次问答：选中的内容、问题、回答；还在想、没答上来时显示状态。
import type { QuestionOut } from '@/api/queries'
import RichText from '@/components/RichText.vue'
import Button from '@/ui/Button.vue'
import ProgressRing from '@/ui/ProgressRing.vue'

const { question } = defineProps<{ question: QuestionOut }>()
const emit = defineEmits<{ retry: []; remove: [] }>()
</script>

<template>
  <article class="item">
    <blockquote v-if="question.quote" class="quote"><RichText :source="question.quote" inline /></blockquote>
    <p class="ask">{{ question.question || '没看懂，讲一下这段' }}</p>
    <div v-if="question.status === 'answered'" class="answer"><RichText :source="question.answer" /></div>
    <p v-else-if="question.status === 'asking'" class="state" role="status"><ProgressRing :size="16" />正在想</p>
    <p v-else class="state" role="alert">没答上来：{{ question.error || '出错了' }}</p>
    <div v-if="question.status !== 'asking'" class="actions">
      <Button v-if="question.status === 'failed'" variant="text" @click="emit('retry')">再问一次</Button>
      <Button variant="text" @click="emit('remove')">删除</Button>
    </div>
  </article>
</template>

<style scoped>
.item + .item {
  margin-top: 20px;
  padding-top: 16px;
  border-top: 1px solid var(--line);
}
.quote {
  padding: 6px 12px;
  border-left: 3px solid var(--fill);
  color: var(--ink2);
  font-size: 14px;
  line-height: 22px;
  display: -webkit-box;
  -webkit-line-clamp: 4;
  line-clamp: 4;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.ask {
  margin-top: 8px;
  font-weight: 600;
}
.answer {
  margin-top: 8px;
  font-size: 16px;
  line-height: 28px;
}
.state {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 8px;
  color: var(--ink2);
}
.actions {
  display: flex;
  justify-content: flex-end;
  gap: 4px;
  margin-top: 4px;
}
</style>
