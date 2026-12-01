<script setup lang="ts">
// 继续学习：最近学过的 3 门课，各显示“下一步”。点一下回到上次的单元和视图。
import { useQuery } from '@tanstack/vue-query'
import { computed } from 'vue'
import { RouterLink } from 'vue-router'

import { type ContinueCard, continueQuery, frameUrl } from '@/api/queries'
import TimeStrip, { type StripSegment } from '@/components/TimeStrip.vue'
import { minutesLabel } from '@/lib/time'

const continues = useQuery(continueQuery())
const cards = computed(() => continues.data.value ?? [])

function segments(card: ContinueCard): StripSegment[] {
  return card.segments.map((segment, index) => ({
    idx: index + 1,
    title: '',
    startMs: segment.start_ms,
    endMs: segment.end_ms,
    state: segment.state,
  }))
}

function caption(card: ContinueCard): string {
  if (card.kind === 'next') return `下一课时 · 预计 ${minutesLabel(card.minutes_left)}`
  return `第 ${card.unit_idx}/${card.unit_count} 单元 · 预计还要 ${minutesLabel(card.minutes_left)}`
}

function hideBroken(event: Event) {
  ;(event.target as HTMLImageElement).hidden = true
}
</script>

<template>
  <section v-if="cards.length" class="shelf-wrap" aria-labelledby="continue-title">
    <h2 id="continue-title" class="shelf-title">继续学习</h2>
    <div class="shelf">
      <RouterLink
        v-for="card in cards"
        :key="card.lesson_id"
        class="card"
        :to="{ name: 'lesson', params: { lessonId: card.lesson_id } }"
      >
        <div class="frame">
          <img
            v-if="card.video_ready"
            :src="frameUrl(card.lesson_id, card.frame_ms)"
            alt=""
            loading="lazy"
            decoding="async"
            @error="hideBroken"
          />
        </div>
        <TimeStrip class="card-strip" mode="mini" :duration-ms="card.duration_ms" :segments="segments(card)" />
        <p class="card-course">{{ card.course_name }}</p>
        <p class="card-lesson">{{ card.lesson_title }}</p>
        <p class="card-progress num">{{ caption(card) }}</p>
      </RouterLink>
    </div>
  </section>
</template>

<style scoped>
.shelf-title {
  margin-bottom: 14px;
}
.shelf {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 20px;
  margin-bottom: 40px;
}
.card {
  display: block;
  min-width: 0;
}
.frame {
  aspect-ratio: 16 / 9;
  border-radius: var(--r-card);
  background: var(--frame);
  overflow: hidden;
  transition: transform var(--t-fast);
}
.card:active .frame {
  transform: scale(0.98);
}
.frame img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.card-strip {
  margin-top: 10px;
}
.card-course {
  margin-top: 8px;
  font-size: 13px;
  color: var(--ink2);
}
.card-lesson {
  margin-top: 2px;
  font-size: 15px;
  font-weight: 600;
  line-height: 22px;
}
.card-progress {
  margin-top: 4px;
  font-size: 13px;
  color: var(--ink2);
}
@media (max-width: 1023px) {
  /* 一排可以横向滑动的卡片 */
  .shelf {
    display: flex;
    gap: 14px;
    margin: 0 -20px 32px;
    padding: 0 20px;
    overflow-x: auto;
    scrollbar-width: none;
    scroll-snap-type: x proximity;
  }
  .shelf::-webkit-scrollbar {
    display: none;
  }
  .card {
    flex: none;
    width: 260px;
    scroll-snap-align: start;
  }
}
</style>
