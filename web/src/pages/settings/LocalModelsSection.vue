<script setup lang="ts">
// 本地模型：语音识别、PDF 识别的下载、暂停、删除；运行设备；模型放在哪。
import { useMutation, useQuery } from '@tanstack/vue-query'
import { computed } from 'vue'

import { errorMessage } from '@/api/client'
import {
  deleteLocalModel,
  downloadLocalModel,
  keys,
  type LocalModelOut,
  type LocalModelsOut,
  localModelsQuery,
  pauseLocalModel,
  putDevice,
  queryClient,
} from '@/api/queries'
import Button from '@/ui/Button.vue'
import Menu, { type MenuItem } from '@/ui/Menu.vue'
import Segmented from '@/ui/Segmented.vue'
import { toast } from '@/ui/toaster'

const query = useQuery(localModelsQuery())
const data = computed(() => query.data.value)

const gigabytes = (bytes: number) => `${(bytes / 1e9).toFixed(1)} GB`

function statusText(model: LocalModelOut): string {
  switch (model.status) {
    case 'ready':
      return model.device ? `已就绪 · 使用 ${model.device}` : '已就绪'
    case 'downloading':
      return model.step === '下载模型'
        ? `下载中 ${gigabytes(model.downloaded_bytes)} / ${gigabytes(model.size_bytes)}`
        : model.step || '准备中'
    case 'paused':
      return `已暂停 ${gigabytes(model.downloaded_bytes)} / ${gigabytes(model.size_bytes)}`
    case 'failed':
      return model.error || '没有装好'
    default:
      return '未下载'
  }
}

function percent(model: LocalModelOut): number {
  return model.size_bytes ? Math.min(100, (model.downloaded_bytes / model.size_bytes) * 100) : 0
}

const store = (result: LocalModelsOut) => queryClient.setQueryData(keys.localModels, result)
const fail = (error: unknown) => toast(errorMessage(error))

const download = useMutation({ mutationFn: downloadLocalModel, onSuccess: store, onError: fail })
const pause = useMutation({ mutationFn: pauseLocalModel, onSuccess: store, onError: fail })
const remove = useMutation({ mutationFn: deleteLocalModel, onSuccess: store, onError: fail })
const device = useMutation({ mutationFn: putDevice, onSuccess: store, onError: fail })

const removeItems: MenuItem[] = [{ key: 'delete', label: '删除', danger: true }]

const modes: { value: LocalModelsOut['device_mode']; label: string }[] = [
  { value: 'auto', label: '自动' },
  { value: 'cpu', label: '只用 CPU' },
]
const mode = computed<LocalModelsOut['device_mode']>({
  get: () => data.value?.device_mode ?? 'auto',
  set: (value) => device.mutate(value),
})
</script>

<template>
  <section v-if="data" class="set-group">
    <ul class="models">
      <li v-for="model in data.models" :key="model.name" class="model">
        <div class="model-main">
          <p class="model-title">
            {{ model.title }}<span class="model-size num">{{ gigabytes(model.size_bytes) }}</span>
          </p>
          <p class="model-status num" :class="{ failed: model.status === 'failed' }">{{ statusText(model) }}</p>
          <div
            v-if="model.status === 'downloading' || model.status === 'paused'"
            class="bar"
            role="progressbar"
            :aria-label="`${model.title}下载进度`"
            :aria-valuenow="Math.round(percent(model))"
            aria-valuemin="0"
            aria-valuemax="100"
          >
            <span :style="{ width: `${percent(model)}%` }" />
          </div>
          <p v-if="model.note && model.status !== 'ready'" class="set-note">{{ model.note }}</p>
        </div>
        <Button v-if="model.status === 'downloading'" :busy="pause.isPending.value" @click="pause.mutate(model.name)">
          暂停
        </Button>
        <Menu
          v-else-if="model.status === 'ready'"
          :items="removeItems"
          :label="`${model.title}的更多操作`"
          @select="remove.mutate(model.name)"
        />
        <Button v-else :busy="download.isPending.value" @click="download.mutate(model.name)">
          {{ model.status === 'absent' ? '下载' : model.status === 'paused' ? '继续' : '重试' }}
        </Button>
      </li>
    </ul>

    <div class="set-rule" />
    <div class="set-row">
      <span class="set-row-label">运行设备</span>
      <span class="set-row-value">{{ data.device_detected }}</span>
      <Segmented v-model="mode" :options="modes" label="运行设备" size="sm" />
    </div>
    <div class="set-row">
      <span class="set-row-label">模型放在</span>
      <span class="set-row-value dir num">{{ data.models_dir }} · 剩余 {{ gigabytes(data.free_bytes) }}</span>
    </div>
  </section>
  <p v-else-if="query.isError.value" class="set-note">{{ errorMessage(query.error.value) }}</p>
</template>

<style scoped>
.model {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 64px;
  padding: 10px 0;
  border-bottom: 1px solid var(--line);
}
.model:last-child {
  border-bottom: 0;
}
.model-main {
  flex: 1;
  min-width: 0;
  display: grid;
  gap: 4px;
}
.model-title {
  font-weight: 500;
}
.model-size {
  margin-left: 12px;
  font-size: 13px;
  font-weight: 400;
  color: var(--ink2);
}
.model-status {
  font-size: 13px;
  color: var(--ink2);
}
.model-status.failed {
  color: var(--amber);
}
.bar {
  height: 4px;
  max-width: 320px;
  border-radius: 2px;
  background: var(--todo);
  overflow: hidden;
}
.bar span {
  display: block;
  height: 100%;
  border-radius: 2px;
  background: var(--ink);
  transition: width 0.4s linear;
}
.dir {
  overflow-wrap: anywhere;
}
@media (max-width: 599px) {
  .set-row {
    flex-wrap: wrap;
  }
}
</style>
