<script setup lang="ts">
// 用量：按天、按用途、按课程汇总；缓存命中率放在最显眼的位置。
import { useQuery } from '@tanstack/vue-query'
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { errorMessage } from '@/api/client'
import { type UsageOut, usageQuery, type UsageRange } from '@/api/queries'
import Segmented from '@/ui/Segmented.vue'

import UsageChart from './UsageChart.vue'

const route = useRoute()
const router = useRouter()

const ranges: { value: UsageRange; label: string }[] = [
  { value: '7d', label: '近 7 天' },
  { value: '30d', label: '近 30 天' },
  { value: 'month', label: '本月' },
]

// 时间范围写在地址里：/settings/usage?range=30d
const range = computed<UsageRange>({
  get: () => ranges.find((item) => item.value === route.query.range)?.value ?? '7d',
  set: (value) => void router.replace({ query: value === '7d' ? {} : { range: value } }),
})

const query = useQuery(() => usageQuery(range.value))
const usage = computed(() => query.data.value)

const count = (value: number) => value.toLocaleString('zh-CN')
const percent = (share: number) => `${Math.round(share * 100)}%`

const cost = computed(() => {
  const data = usage.value
  if (!data || data.cost === null) return ''
  return `约 ${data.currency === 'USD' ? '$' : '¥'}${data.cost.toFixed(2)}`
})

function shares(list: UsageOut['by_purpose']): string {
  return list.map((item) => `${item.label} ${percent(item.share)}`).join(' · ')
}
</script>

<template>
  <section class="usage">
    <div class="usage-head">
      <Segmented v-model="range" :options="ranges" label="时间范围" size="sm" />
    </div>

    <template v-if="usage && usage.calls">
      <dl class="totals num">
        <div v-if="cost" class="total total-cost">
          <dt>按你填写的价格估算</dt>
          <dd>{{ cost }}</dd>
        </div>
        <div class="total">
          <dt>缓存命中</dt>
          <dd>{{ usage.cache_hit_rate === null ? '—' : percent(usage.cache_hit_rate) }}</dd>
        </div>
        <div class="total">
          <dt>输入 token</dt>
          <dd>{{ count(usage.input_tokens) }}</dd>
        </div>
        <div class="total">
          <dt>输出 token</dt>
          <dd>{{ count(usage.output_tokens) }}</dd>
        </div>
      </dl>

      <UsageChart :days="usage.days" />

      <dl class="split">
        <div>
          <dt>按用途</dt>
          <dd class="num">{{ shares(usage.by_purpose) }}</dd>
        </div>
        <div>
          <dt>按课程</dt>
          <dd class="num">{{ shares(usage.by_course) }}</dd>
        </div>
      </dl>
    </template>
    <p v-else-if="usage" class="set-note">这段时间没有调用过模型</p>
    <p v-else-if="query.isError.value" class="set-note">{{ errorMessage(query.error.value) }}</p>
  </section>
</template>

<style scoped>
.usage {
  display: grid;
  gap: 28px;
}
.usage-head {
  display: flex;
}
.totals {
  display: flex;
  flex-wrap: wrap;
  gap: 16px 40px;
}
.total {
  display: flex;
  flex-direction: column-reverse;
  gap: 2px;
}
.total dt {
  font-size: 13px;
  color: var(--ink2);
}
.total dd {
  font-size: 24px;
  line-height: 32px;
  font-weight: 600;
}
.split {
  display: grid;
  gap: 10px;
}
.split div {
  display: flex;
  gap: 16px;
}
.split dt {
  flex: none;
  width: 56px;
  font-size: 13px;
  line-height: 22px;
  color: var(--ink2);
}
.split dd {
  min-width: 0;
}
@media (max-width: 599px) {
  .totals {
    gap: 14px 28px;
  }
  .total dd {
    font-size: 20px;
    line-height: 28px;
  }
}
</style>
