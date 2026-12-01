<script setup lang="ts">
// 课时状态（全系统统一，DESIGN.md 2.0）：课程页课时行、课时页、继续学习卡片。
import { computed } from 'vue'

import type { LessonRow } from '@/api/queries'
import ProgressRing from '@/ui/ProgressRing.vue'

const { row } = defineProps<{ row: LessonRow }>()

const REASONS: Record<string, string> = {
  quota: '额度不足或限流',
  unreachable: '模型连不上',
  no_model: '还没配置模型',
  no_stt_model: '等待语音识别模型',
}

function retryLabel(iso: string | null | undefined): string {
  if (!iso) return ''
  const minutes = Math.round((new Date(iso).getTime() - Date.now()) / 60_000)
  if (minutes <= 0) return ' · 马上重试'
  if (minutes < 60) return ` · ${minutes} 分钟后自动重试`
  if (minutes < 12 * 60) return ` · ${Math.round(minutes / 60)} 小时后自动重试`
  return ' · 明天自动重试'
}

const view = computed<{ text: string; tone: 'plain' | 'busy' | 'warn'; ring?: number | null }>(() => {
  const percent = row.progress_total ? row.progress_done / row.progress_total : null
  switch (row.status) {
    case 'uploading':
      return row.upload_active
        ? { text: `上传 ${row.upload_percent ?? 0}%`, tone: 'busy', ring: (row.upload_percent ?? 0) / 100 }
        : { text: '上传未完成', tone: 'warn' }
    case 'processing':
      if (row.stage === 'video') return { text: '处理视频', tone: 'busy', ring: null }
      if (row.stage === 'stt') {
        const text = percent === null ? '识别字幕' : `识别字幕 ${Math.round(percent * 100)}%`
        return { text, tone: 'busy', ring: percent }
      }
      if (row.stage === 'prepare') {
        const text = row.progress_total ? `整理 ${row.progress_done}/${row.progress_total}` : '划分单元'
        return { text, tone: 'busy', ring: percent }
      }
      return { text: '排队中', tone: 'busy', ring: null }
    case 'interrupted': {
      const reason = REASONS[row.interrupt_reason] ?? (row.error || '出错了')
      const prefix = row.interrupt_reason === 'no_stt_model' ? '' : '整理中断：'
      return { text: `${prefix}${reason}${retryLabel(row.retry_at)}`, tone: 'warn' }
    }
    case 'unplayable':
      return { text: `无法播放：${row.error || '不支持的视频格式'}`, tone: 'warn' }
    default:
      if (row.finished) return { text: '已学完', tone: 'plain' }
      if (row.learned_count) return { text: `已学 ${row.learned_count}/${row.unit_count}`, tone: 'plain' }
      // 只看视频、还没有哪个单元看够八成（或者这节课还没整理出单元）：看了多少
      if (row.watched_percent) return { text: `已看 ${row.watched_percent}%`, tone: 'plain' }
      return { text: '未开始', tone: 'plain' }
  }
})
</script>

<template>
  <span class="status num" :class="`status-${view.tone}`">
    <ProgressRing v-if="view.tone === 'busy'" :value="view.ring ?? undefined" :size="16" />
    {{ view.text }}
  </span>
</template>

<style scoped>
.status {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  color: var(--ink2);
}
.status-warn {
  color: var(--amber);
}
</style>
