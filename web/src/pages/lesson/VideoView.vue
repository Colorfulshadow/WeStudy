<script setup lang="ts">
// 视频视图：左边播放器，右边字幕；手机和平板上视频固定在顶部，字幕在下面。
// 并排视图（docked）：同一个播放器放在左边一栏，视频在上、字幕在下，单元内容在右边；
// 竖屏和手机上只留视频（字幕叠在画面上），钉在顶栏下面，单元内容在下面滚。
import { PhCaretLeft } from '@phosphor-icons/vue'
import { shallowRef, useTemplateRef } from 'vue'

import type { LessonDetail } from '@/api/queries'
import LessonStatus from '@/components/LessonStatus.vue'
import type { StripSegment } from '@/components/TimeStrip.vue'
import Button from '@/ui/Button.vue'

import TranscriptPanel from './TranscriptPanel.vue'
import VideoPlayer from './VideoPlayer.vue'

const {
  lesson,
  segments,
  active,
  startAtMs,
  returnIdx,
  docked = false,
} = defineProps<{
  lesson: LessonDetail
  segments: StripSegment[]
  active: boolean
  startAtMs: number | null
  /** 从哪个单元跳过来看老师原话的 */
  returnIdx: number | null
  /** 和单元并排放着（并排视图） */
  docked?: boolean
}>()

const emit = defineEmits<{
  back: []
  /** 值得记下来的播放位置，连同这期间实际播放过的几段 */
  time: [ms: number, watched: [number, number][]]
  /** 播放位置（每次 timeupdate；并排时课时页用它跟着换单元） */
  position: [ms: number]
}>()

const player = useTemplateRef('player')
// 没有指定从哪开始时，接着上次的播放位置
const initialMs = startAtMs ?? lesson.progress.video_ms
const positionMs = shallowRef(initialMs)

function onPosition(ms: number) {
  positionMs.value = ms
  emit('position', ms)
}

/** 跳到某一刻（并排时：点页边的时间戳、自己换了单元） */
function seek(ms: number, play = false) {
  player.value?.seek(ms, play)
}

defineExpose({ seek })
</script>

<template>
  <div class="video-view" :class="{ docked }" data-keys="video">
    <template v-if="lesson.row.video_ready">
      <div class="stage">
        <VideoPlayer
          ref="player"
          :lesson-id="lesson.id"
          :duration-ms="lesson.row.duration_ms"
          :segments="segments"
          :has-captions="lesson.has_transcript"
          :active="active"
          :start-at-ms="startAtMs ?? initialMs"
          :docked="docked"
          @position="onPosition"
          @checkpoint="(ms, watched) => emit('time', ms, watched)"
        />
        <Button v-if="returnIdx !== null && !docked" class="return" variant="soft" @click="emit('back')">
          <PhCaretLeft :size="16" />回到第 {{ returnIdx }} 单元
        </Button>
      </div>
      <TranscriptPanel
        class="transcript"
        :lesson-id="lesson.id"
        :segments="segments"
        :position-ms="positionMs"
        @seek="player?.seek($event, true)"
      />
    </template>
    <p v-else class="pending"><LessonStatus :row="lesson.row" /></p>
  </div>
</template>

<style scoped>
.video-view {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 380px;
  gap: 24px;
  max-width: 1440px;
  height: calc(100dvh - var(--top) - var(--topbar-h));
  margin: 0 auto;
  padding: 20px 24px;
}
.stage {
  min-width: 0;
  overflow-y: auto;
}
.return {
  margin-top: 12px;
}
.transcript {
  min-height: 0;
}
.pending {
  grid-column: 1 / -1;
  padding: 40px 0;
}
/* 来源回看的过渡：时间戳胶囊放大成播放器 */
.video-view.jumping .stage {
  view-transition-name: source-jump;
}

/* 并排：左边一栏吸在顶栏下面、占满屏幕高度，视频在上，字幕列表占剩下的地方 */
.video-view.docked {
  position: sticky;
  top: calc(var(--top) + var(--topbar-h));
  display: flex;
  flex-direction: column;
  gap: 12px;
  max-width: none;
  margin: 0;
  padding: 16px 0 16px 24px;
}
.docked .stage {
  flex: none;
  overflow: visible;
}
.docked .transcript {
  flex: 1;
}

@media (max-width: 1023px) {
  .video-view {
    display: block;
    height: auto;
    padding: 0 0 40px;
  }
  .stage {
    position: sticky;
    top: calc(var(--top) + var(--topbar-h));
    z-index: 5;
    overflow: visible;
    background: var(--bg);
  }
  .return {
    margin: 8px 16px;
  }
  .transcript {
    padding: 12px 16px 0;
  }
  /* 并排、竖屏：整块（只有视频）钉在顶栏下面，字幕叠在画面上，下面是单元 */
  .video-view.docked {
    z-index: 15;
    padding: 0;
    background: var(--bg);
    border-bottom: 1px solid var(--line);
  }
  .docked .stage {
    position: static;
  }
  .docked .transcript {
    display: none;
  }
}
</style>
