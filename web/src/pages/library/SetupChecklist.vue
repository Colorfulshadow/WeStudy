<script setup lang="ts">
// 首次使用的空状态：整页是一块拖放区，下面只列出还没做的准备，做完一项消失一项。
import { useMutation, useQuery } from '@tanstack/vue-query'
import { computed } from 'vue'

import { errorMessage } from '@/api/client'
import { downloadLocalModel, keys, localModelsQuery, modelSettingsQuery, queryClient } from '@/api/queries'
import { pickFiles } from '@/lib/files'
import { useSessionStore } from '@/stores/session'
import { useUploadsStore } from '@/stores/uploads'
import Button from '@/ui/Button.vue'
import ProgressRing from '@/ui/ProgressRing.vue'
import { toast } from '@/ui/toaster'

const session = useSessionStore()
const uploads = useUploadsStore()

const localModels = useQuery(localModelsQuery())
const stt = computed(() => localModels.data.value?.models.find((model) => model.name === 'stt'))
const needStt = computed(() => !!stt.value && stt.value.status !== 'ready')

// 模型设置只有管理员能看；普通成员不显示这一项
const model = useQuery(() => ({ ...modelSettingsQuery(), enabled: session.isAdmin }))
const needModel = computed(() => !!model.data.value && !model.data.value.tested_ok)

function gigabytes(bytes: number): string {
  return `${(bytes / 1e9).toFixed(1)} GB`
}

const sttProgress = computed(() => {
  const model = stt.value
  if (!model || model.status !== 'downloading') return ''
  if (model.step !== '下载模型') return model.step
  return `${gigabytes(model.downloaded_bytes)} / ${gigabytes(model.size_bytes)}`
})

const download = useMutation({
  mutationFn: () => downloadLocalModel('stt'),
  onSuccess: (data) => queryClient.setQueryData(keys.localModels, data),
  onError: (error) => toast(errorMessage(error)),
})

async function choose() {
  await uploads.offer(await pickFiles())
}
</script>

<template>
  <section class="setup">
    <div class="zone">
      <p class="zone-title">把课程视频拖到这里</p>
      <Button variant="solid" size="lg" @click="choose">或 选择文件</Button>
    </div>

    <div v-if="needStt || needModel" class="todo">
      <p class="todo-h">开始前还需要</p>
      <ul>
        <li v-if="stt && needStt">
          <span class="dot" />
          <span class="todo-text num">
            下载语音识别模型（{{ gigabytes(stt.size_bytes) }}）
            <span v-if="stt.status === 'failed'" class="todo-error">{{ stt.error }}</span>
          </span>
          <span v-if="stt.status === 'downloading'" class="todo-progress num"><ProgressRing :size="16" />{{ sttProgress }}</span>
          <Button v-else-if="session.isAdmin" variant="soft" :busy="download.isPending.value" @click="download.mutate()">
            {{ stt.status === 'absent' ? '下载' : '继续下载' }}
          </Button>
          <span v-else class="todo-progress">等管理员下载</span>
        </li>
        <li v-if="needModel">
          <span class="dot" />
          <span class="todo-text">配置大模型</span>
          <Button variant="soft" to="/settings/model">去设置</Button>
        </li>
      </ul>
    </div>
  </section>
</template>

<style scoped>
.setup {
  display: grid;
  gap: 32px;
}
.zone {
  display: grid;
  place-items: center;
  align-content: center;
  gap: 16px;
  min-height: 320px;
  border-radius: 20px;
  border: 1.5px dashed var(--line);
}
.zone-title {
  font-size: 24px;
  font-weight: 600;
}
.todo-h {
  margin-bottom: 8px;
  font-size: 13px;
  color: var(--ink2);
}
.todo li {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 52px;
  border-bottom: 1px solid var(--line);
}
.dot {
  flex: none;
  width: 14px;
  height: 14px;
  border-radius: 50%;
  box-shadow: inset 0 0 0 1.5px var(--ink3);
}
.todo-text {
  flex: 1;
  min-width: 0;
}
.todo-error {
  display: block;
  font-size: 13px;
  color: var(--amber);
}
.todo-progress {
  flex: none;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: var(--ink2);
}
@media (max-width: 599px) {
  .zone {
    min-height: 220px;
  }
  .zone-title {
    font-size: 20px;
  }
}
</style>
