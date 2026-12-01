<script setup lang="ts">
// 设置：模型、用量、本地模型、成员只给管理员；账号所有人都有。
import { computed } from 'vue'
import { useRouter } from 'vue-router'

import { useSessionStore } from '@/stores/session'
import Segmented from '@/ui/Segmented.vue'

import AccountSection from './AccountSection.vue'
import LocalModelsSection from './LocalModelsSection.vue'
import MembersSection from './MembersSection.vue'
import ModelSection from './ModelSection.vue'
import UsageSection from './UsageSection.vue'

type Section = 'model' | 'usage' | 'local-models' | 'members' | 'account'

const { section = '' } = defineProps<{ section?: string }>()

const session = useSessionStore()
const router = useRouter()

const options = computed<{ value: Section; label: string }[]>(() =>
  session.isAdmin
    ? [
        { value: 'model', label: '模型' },
        { value: 'usage', label: '用量' },
        { value: 'local-models', label: '本地模型' },
        { value: 'members', label: '成员' },
        { value: 'account', label: '账号' },
      ]
    : [{ value: 'account', label: '账号' }],
)

// 当前分区写在地址里：/settings/usage
const current = computed<Section>({
  get: () => options.value.find((option) => option.value === section)?.value ?? options.value[0]!.value,
  set: (value) => void router.replace({ name: 'settings', params: { section: value } }),
})
</script>

<template>
  <div class="page">
    <header class="head">
      <h1>设置</h1>
      <Segmented v-if="options.length > 1" v-model="current" :options="options" label="设置分区" />
    </header>
    <ModelSection v-if="current === 'model'" />
    <UsageSection v-else-if="current === 'usage'" />
    <LocalModelsSection v-else-if="current === 'local-models'" />
    <MembersSection v-else-if="current === 'members'" />
    <AccountSection v-else />
  </div>
</template>

<style scoped>
.page {
  max-width: 760px;
  padding: 28px 40px 120px;
}
.head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px 24px;
  margin-bottom: 28px;
}
@media (max-width: 1023px) {
  .page {
    padding: 12px 20px 40px;
  }
}
@media (max-width: 599px) {
  .head {
    margin: 8px 0 20px;
  }
  .head :deep(.seg) {
    width: calc(100vw - 40px);
  }
}
</style>

<!-- 各分区共用的排版：一组设置是一个 section，组内一行一项 -->
<style>
.set-group {
  display: grid;
  gap: 14px;
  margin-bottom: 32px;
}
.set-h {
  font-size: 13px;
  font-weight: 600;
  color: var(--ink2);
}
.set-row {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 44px;
}
.set-row-label {
  flex: none;
  width: 96px;
  font-size: 13px;
  color: var(--ink2);
}
.set-row-value {
  flex: 1;
  min-width: 0;
}
.set-note {
  font-size: 13px;
  color: var(--ink2);
}
.set-rule {
  height: 1px;
  background: var(--line);
}
@media (max-width: 599px) {
  .set-row-label {
    width: 72px;
  }
}
</style>
