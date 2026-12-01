<script setup lang="ts">
// 上传托盘：右下角。有正在上传的批次时出现，换页不消失。
import { PhCaretDown, PhX } from '@phosphor-icons/vue'
import { computed, shallowRef, watch } from 'vue'

import { minutesLabel } from '@/lib/time'
import { useUploadsStore } from '@/stores/uploads'
import ProgressRing from '@/ui/ProgressRing.vue'

const uploads = useUploadsStore()
const expanded = shallowRef(false)

const failed = computed(() => uploads.items.filter((item) => item.status === 'failed'))
const percent = computed(() => (uploads.totalBytes ? uploads.sentBytes / uploads.totalBytes : 0))

/** “3 个视频、1 份资料” */
const kinds = computed(() => {
  const videos = uploads.items.filter((item) => item.documentId === null).length
  const documents = uploads.total - videos
  return [videos ? `${videos} 个视频` : '', documents ? `${documents} 份资料` : ''].filter(Boolean).join('、')
})

const headline = computed(() => {
  const progress = `${uploads.doneCount}/${uploads.total}`
  if (!uploads.active) {
    return failed.value.length ? `${failed.value.length} 个没传完` : `已上传 ${kinds.value}，正在处理`
  }
  if (uploads.paused) return `已暂停 ${progress}`
  if (uploads.waitingNetwork) return `等待网络 ${progress}`
  const seconds = uploads.remainingSeconds
  const remaining =
    seconds === null ? '' : seconds < 60 ? ' · 剩余不到 1 分钟' : ` · 剩余约 ${minutesLabel(seconds / 60)}`
  return `上传中 ${progress}${remaining}`
})

// 全部传完、没有失败的：过一会儿自己收起
let dismissTimer = 0
watch(
  () => uploads.active || failed.value.length > 0,
  (busy) => {
    window.clearTimeout(dismissTimer)
    if (!busy && uploads.total) dismissTimer = window.setTimeout(uploads.dismiss, 8000)
  },
)

function itemPercent(sent: number, size: number): number {
  return size ? Math.min(1, sent / size) : 0
}
</script>

<template>
  <Transition name="tray">
    <section v-if="uploads.total" class="tray" aria-label="上传">
      <div class="head">
        <p class="headline num" role="status">{{ headline }}</p>
        <template v-if="uploads.active">
          <button v-if="uploads.paused" type="button" class="action" @click="uploads.resume()">继续</button>
          <button v-else type="button" class="action" @click="uploads.pause()">暂停</button>
        </template>
        <!-- 传完以后才发现传错了，也还能撤销 -->
        <button type="button" class="action" @click="uploads.undoBatch(uploads.currentBatch)">撤销本批</button>
        <button v-if="!uploads.active" type="button" class="icon-btn" aria-label="关闭" @click="uploads.dismiss()">
          <PhX :size="18" />
        </button>
        <button
          type="button"
          class="icon-btn"
          :aria-label="expanded ? '收起文件列表' : '展开文件列表'"
          :aria-expanded="expanded"
          @click="expanded = !expanded"
        >
          <PhCaretDown :size="18" class="caret" />
        </button>
      </div>
      <div class="bar" role="progressbar" aria-label="本批上传进度" :aria-valuenow="Math.round(percent * 100)" aria-valuemin="0" aria-valuemax="100">
        <span :style="{ width: `${percent * 100}%` }" />
      </div>
      <ul v-if="expanded" class="files">
        <li v-for="item in uploads.items" :key="item.uploadId">
          <span class="file-title">{{ item.title }}</span>
          <span v-if="item.status === 'done'" class="file-state">完成</span>
          <template v-else-if="item.status === 'failed'">
            <span class="file-state file-failed">{{ item.error }}</span>
            <button type="button" class="action" @click="uploads.retry(item)">重试</button>
          </template>
          <span v-else-if="item.status === 'uploading'" class="file-state num">
            <ProgressRing :value="itemPercent(item.sentBytes, item.file.size)" :size="14" />
            {{ Math.round(itemPercent(item.sentBytes, item.file.size) * 100) }}%
          </span>
          <span v-else class="file-state">等待</span>
        </li>
      </ul>
    </section>
  </Transition>
</template>

<style scoped>
.tray {
  position: fixed;
  right: 20px;
  bottom: calc(20px + var(--bottom));
  z-index: 40;
  width: min(420px, calc(100vw - 32px));
  border-radius: var(--r-card);
  background: var(--glass);
  -webkit-backdrop-filter: saturate(180%) blur(20px);
  backdrop-filter: saturate(180%) blur(20px);
  box-shadow: var(--shadow-pop);
  overflow: hidden;
}
.head {
  display: flex;
  align-items: center;
  gap: 2px;
  padding: 4px 4px 4px 16px;
}
.headline {
  flex: 1;
  min-width: 0;
  font-size: 14px;
  font-weight: 600;
}
.action {
  flex: none;
  min-height: 44px;
  padding: 0 10px;
  border-radius: 10px;
  font-size: 14px;
  color: var(--ink2);
}
.caret {
  transition: transform 0.2s;
}
[aria-expanded='false'] .caret {
  transform: rotate(180deg);
}
.bar {
  height: 3px;
  background: var(--todo);
}
.bar span {
  display: block;
  height: 100%;
  background: var(--ink);
  transition: width 0.3s linear;
}
.files {
  max-height: 240px;
  overflow-y: auto;
  padding: 6px 16px 10px;
}
.files li {
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: 36px;
  font-size: 14px;
}
.file-title {
  flex: 1;
  min-width: 0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.file-state {
  flex: none;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  color: var(--ink2);
}
.file-failed {
  color: var(--amber);
}
.tray-enter-active,
.tray-leave-active {
  transition:
    opacity 0.25s ease-out,
    transform 0.25s ease-out;
}
.tray-enter-from,
.tray-leave-to {
  opacity: 0;
  transform: translateY(12px);
}
@media (max-width: 1023px) {
  /* 手机和平板：让开底部的标签栏 / 固定栏 */
  .tray {
    right: 16px;
    bottom: calc(76px + var(--bottom));
  }
}
</style>
