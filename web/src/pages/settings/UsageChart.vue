<script setup lang="ts">
// 按天的堆叠柱：没命中缓存的输入 / 缓存读取 / 输出。手写 SVG，不引图表库。
import { computed, shallowRef } from 'vue'

import type { UsageOut } from '@/api/queries'

type Day = UsageOut['days'][number]

const { days } = defineProps<{ days: Day[] }>()

const WIDTH = 680
const HEIGHT = 180
const GAP = 0.3 // 柱子之间的空隙占一格的比例

const total = (day: Day) => day.input_tokens + day.cache_read_tokens + day.output_tokens
const peak = computed(() => Math.max(1, ...days.map(total)))

const bars = computed(() => {
  const slot = WIDTH / Math.max(1, days.length)
  const width = slot * (1 - GAP)
  return days.map((day, index) => {
    const scale = HEIGHT / peak.value
    const input = day.input_tokens * scale
    const read = day.cache_read_tokens * scale
    const output = day.output_tokens * scale
    return {
      day,
      x: index * slot + (slot - width) / 2,
      width,
      // 从下往上：没命中缓存的输入、缓存读取、输出
      input: { y: HEIGHT - input, height: input },
      read: { y: HEIGHT - input - read, height: read },
      output: { y: HEIGHT - input - read - output, height: output },
    }
  })
})

function label(day: Day): string {
  const [, month, date] = day.date.split('-')
  return `${Number(month)}月${Number(date)}日`
}

const count = (value: number) => value.toLocaleString('zh-CN')

function describe(day: Day): string {
  return `${label(day)}：没命中缓存的输入 ${count(day.input_tokens)}，缓存读取 ${count(day.cache_read_tokens)}，输出 ${count(day.output_tokens)}`
}

// 点一下或把鼠标放在某一天上，下面那行显示这一天的数字；没选时显示最后一天
const picked = shallowRef<Day | null>(null)
const shown = computed(() => picked.value ?? days.at(-1) ?? null)

// 横轴只标第一天、中间一天、最后一天
const ticks = computed(() => {
  if (!days.length) return []
  const middle = Math.floor((days.length - 1) / 2)
  return [...new Set([0, middle, days.length - 1])].map((index) => label(days[index]!))
})
</script>

<template>
  <figure class="chart">
    <svg :viewBox="`0 0 ${WIDTH} ${HEIGHT + 1}`" role="img" aria-label="每天的 token 用量">
      <line class="axis" x1="0" :x2="WIDTH" :y1="HEIGHT + 0.5" :y2="HEIGHT + 0.5" />
      <g
        v-for="bar in bars"
        :key="bar.day.date"
        class="bar"
        :class="{ on: shown?.date === bar.day.date }"
        tabindex="0"
        @pointerenter="picked = bar.day"
        @focus="picked = bar.day"
        @click="picked = bar.day"
      >
        <title>{{ describe(bar.day) }}</title>
        <rect class="hit" :x="bar.x - 2" y="0" :width="bar.width + 4" :height="HEIGHT" />
        <rect class="s-input" :x="bar.x" :y="bar.input.y" :width="bar.width" :height="bar.input.height" />
        <rect class="s-read" :x="bar.x" :y="bar.read.y" :width="bar.width" :height="bar.read.height" />
        <rect class="s-output" :x="bar.x" :y="bar.output.y" :width="bar.width" :height="bar.output.height" />
      </g>
    </svg>
    <p class="ticks num" aria-hidden="true">
      <span v-for="tick in ticks" :key="tick">{{ tick }}</span>
    </p>
    <figcaption class="legend num">
      <span v-if="shown" class="legend-day">{{ label(shown) }}</span>
      <span><i class="k k-input" />没命中缓存的输入 {{ shown ? count(shown.input_tokens) : '' }}</span>
      <span><i class="k k-read" />缓存读取 {{ shown ? count(shown.cache_read_tokens) : '' }}</span>
      <span><i class="k k-output" />输出 {{ shown ? count(shown.output_tokens) : '' }}</span>
    </figcaption>
  </figure>
</template>

<style scoped>
.chart {
  display: grid;
  gap: 10px;
}
svg {
  width: 100%;
  height: auto;
  overflow: visible;
}
.axis {
  stroke: var(--line);
}
.hit {
  fill: transparent;
}
.bar {
  outline: none;
  cursor: default;
}
.bar.on .hit,
.bar:focus-visible .hit {
  fill: var(--side);
}
/* 只用墨色的深浅区分三段（红色留给判题） */
.s-input {
  fill: var(--ink);
}
.s-read {
  fill: var(--todo);
}
.s-output {
  fill: var(--ink3);
}
.ticks {
  display: flex;
  justify-content: space-between;
  margin-top: -4px;
  font-size: 12px;
  color: var(--ink3);
}
.legend {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 18px;
  font-size: 13px;
  color: var(--ink2);
}
.legend-day {
  color: var(--ink);
  font-weight: 500;
}
.k {
  display: inline-block;
  width: 10px;
  height: 10px;
  margin-right: 6px;
  border-radius: 2px;
}
.k-input {
  background: var(--ink);
}
.k-read {
  background: var(--todo);
}
.k-output {
  background: var(--ink3);
}
</style>
