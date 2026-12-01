<script setup lang="ts">
// 模型：填三项 →「测试并保存」。通过了才保存；自动重试和高级参数改了就存。
import { useMutation, useQuery } from '@tanstack/vue-query'
import { computed, reactive, shallowRef, watch } from 'vue'

import { errorMessage } from '@/api/client'
import {
  keys,
  type ModelSettings,
  modelSettingsQuery,
  putModelSettings,
  queryClient,
  testModel,
} from '@/api/queries'
import type { components } from '@/api/schema'
import Button from '@/ui/Button.vue'
import Field from '@/ui/Field.vue'
import Segmented from '@/ui/Segmented.vue'
import { toast } from '@/ui/toaster'
import Toggle from '@/ui/Toggle.vue'

import BackupModels from './BackupModels.vue'
import NumberSetting from './NumberSetting.vue'

type Patch = components['schemas']['ModelPatch']
type Effort = ModelSettings['effort_prepare']

const query = useQuery(modelSettingsQuery())
const saved = computed(() => query.data.value)

// 正在填的三项（加上高级里的协议）；密钥只在这里停留，保存后清空
const form = reactive({
  base_url: '',
  model: '',
  api_key: '',
  protocol_pref: 'auto' as ModelSettings['protocol_pref'],
})

function fill(settings: ModelSettings) {
  form.base_url = settings.base_url
  form.model = settings.model
  form.api_key = ''
  form.protocol_pref = settings.protocol_pref
}

// 第一次拿到已保存的配置时填进表单；之后不拿服务器的值盖掉正在输入的内容
const filled = shallowRef(false)
watch(
  saved,
  (settings) => {
    if (settings && !filled.value) {
      fill(settings)
      filled.value = true
    }
  },
  { immediate: true },
)

const failure = shallowRef('')
watch(form, () => (failure.value = ''))

const test = useMutation({
  mutationFn: () =>
    testModel({
      base_url: form.base_url.trim(),
      model: form.model.trim(),
      api_key: form.api_key ? form.api_key.trim() : null,
      protocol_pref: form.protocol_pref,
    }),
  onSuccess: (result) => {
    queryClient.setQueryData(keys.modelSettings, result.settings)
    if (!result.ok) {
      failure.value = result.error
      return
    }
    fill(result.settings)
    failure.value = ''
    // 等着模型的课时和作答会自动继续：让相关页面重新取数
    void queryClient.invalidateQueries({ queryKey: keys.courses })
    void queryClient.invalidateQueries({ queryKey: ['lessons'] })
    void queryClient.invalidateQueries({ queryKey: ['practice'] })
  },
  onError: (error) => (failure.value = errorMessage(error)),
})

const unchanged = computed(
  () =>
    !!saved.value &&
    form.base_url.trim() === saved.value.base_url &&
    form.model.trim() === saved.value.model &&
    form.protocol_pref === saved.value.protocol_pref &&
    !form.api_key,
)

/** 「测试并保存」旁边那一行：已连接 · 协议 · 能力 */
const status = computed(() => {
  const settings = saved.value
  if (!settings?.tested_ok || !unchanged.value) return ''
  const parts = ['已连接', settings.protocol === 'anthropic' ? 'Anthropic 协议' : 'OpenAI 兼容协议']
  parts.push(settings.supports_images ? '支持图片' : '不支持图片')
  if (settings.supports_cache) parts.push('支持提示缓存')
  return parts.join(' · ')
})

const keyPlaceholder = computed(() => {
  const tail = saved.value?.key_tail
  return tail ? `••••••••${tail}（不改就留空）` : '本机模型可以不填'
})

// ---------- 改了就存的设置 ----------

const save = useMutation({
  mutationFn: (patch: Patch) => putModelSettings(patch),
  onMutate: (patch) => {
    // 先在界面上生效，失败了再取回服务器上的值
    const current = queryClient.getQueryData<ModelSettings>(keys.modelSettings)
    if (current) queryClient.setQueryData(keys.modelSettings, { ...current, ...patch })
  },
  onSuccess: (settings) => queryClient.setQueryData(keys.modelSettings, settings),
  onError: (error) => {
    toast(errorMessage(error))
    void queryClient.invalidateQueries({ queryKey: keys.modelSettings })
  },
})

const autoRetry = computed({
  get: () => saved.value?.auto_retry ?? true,
  set: (value) => save.mutate({ auto_retry: value }),
})
const effortPrepare = computed<Effort>({
  get: () => saved.value?.effort_prepare ?? 'medium',
  set: (value) => save.mutate({ effort_prepare: value }),
})
const effortGrade = computed<Effort>({
  get: () => saved.value?.effort_grade ?? 'low',
  set: (value) => save.mutate({ effort_grade: value }),
})
const currency = computed<ModelSettings['price_currency']>({
  get: () => saved.value?.price_currency ?? 'CNY',
  set: (value) => save.mutate({ price_currency: value }),
})

const protocols: { value: ModelSettings['protocol_pref']; label: string }[] = [
  { value: 'auto', label: '自动' },
  { value: 'openai', label: 'OpenAI 兼容' },
  { value: 'anthropic', label: 'Anthropic' },
]
const efforts: { value: Effort; label: string }[] = [
  { value: 'low', label: '低' },
  { value: 'medium', label: '中' },
  { value: 'high', label: '高' },
]
const currencies: { value: ModelSettings['price_currency']; label: string }[] = [
  { value: 'CNY', label: '¥ 人民币' },
  { value: 'USD', label: '$ 美元' },
]
</script>

<template>
  <form v-if="saved" class="set-group" @submit.prevent="test.mutate()">
    <Field
      v-model="form.base_url"
      label="地址"
      type="url"
      inline
      required
      placeholder="https://api.example.com/v1"
      hint="本机模型：Ollama 填 http://localhost:11434/v1，LM Studio 填 http://localhost:1234/v1"
    />
    <Field v-model="form.model" label="模型" inline required placeholder="claude-opus-5-5" />
    <Field
      v-model="form.api_key"
      label="密钥"
      type="password"
      inline
      autocomplete="new-password"
      :placeholder="keyPlaceholder"
    />
    <div class="test">
      <Button type="submit" variant="solid" :busy="test.isPending.value" :disabled="!form.base_url || !form.model">
        测试并保存
      </Button>
      <p v-if="test.isPending.value" class="test-status" role="status">正在测试，通常几秒钟</p>
      <p v-else-if="failure" class="test-status test-failed" role="alert">{{ failure }}</p>
      <p v-else-if="status" class="test-status test-ok" role="status">{{ status }}</p>
    </div>
  </form>

  <template v-if="saved">
    <div class="set-rule" />
    <section class="set-group retry">
      <Toggle
        v-model="autoRetry"
        label="中断后自动重试"
        hint="主模型和备用模型都用不了时，过 10 分钟、30 分钟、2 小时、第二天再试"
      />
    </section>
    <div class="set-rule" />
    <BackupModels :settings="saved" />
    <div class="set-rule" />

    <details class="adv">
      <summary>高级</summary>
      <section class="set-group">
        <div class="set-row">
          <span class="set-row-label">协议</span>
          <Segmented v-model="form.protocol_pref" :options="protocols" label="协议" size="sm" />
        </div>
        <p v-if="form.protocol_pref !== saved.protocol_pref" class="set-note adv-note">
          改了协议，要再点一次“测试并保存”
        </p>
        <div class="set-row">
          <span class="set-row-label">整理的推理强度</span>
          <Segmented v-model="effortPrepare" :options="efforts" label="整理的推理强度" size="sm" />
        </div>
        <div class="set-row">
          <span class="set-row-label">批改的推理强度</span>
          <Segmented v-model="effortGrade" :options="efforts" label="批改的推理强度" size="sm" />
        </div>
        <NumberSetting
          label="单次最大输出"
          :value="saved.max_output_tokens"
          :min="1000"
          :max="128000"
          :step="1000"
          hint="token"
          @commit="save.mutate({ max_output_tokens: $event })"
        />
        <NumberSetting
          label="上下文长度"
          :value="saved.context_tokens"
          :min="4000"
          :max="4000000"
          :step="1000"
          hint="token；字幕比它长时分段划分单元"
          @commit="save.mutate({ context_tokens: $event })"
        />
        <NumberSetting
          label="每日调用上限"
          :value="saved.daily_call_limit"
          :max="1000000"
          hint="次；0 表示不限"
          @commit="save.mutate({ daily_call_limit: $event })"
        />
        <NumberSetting
          label="同时整理几节课"
          :value="saved.prepare_parallel"
          :min="1"
          :max="20"
          hint="节，最多 20；每节课里还会同时整理 3 个单元。中转常限流时调小"
          @commit="save.mutate({ prepare_parallel: $event })"
        />
      </section>

      <section class="set-group">
        <h2 class="set-h">价格（每百万 token，填了才在用量里显示金额）</h2>
        <div class="set-row">
          <span class="set-row-label">币种</span>
          <Segmented v-model="currency" :options="currencies" label="币种" size="sm" />
        </div>
        <NumberSetting
          label="输入"
          :value="saved.price_input"
          :max="100000"
          :step="0.01"
          @commit="save.mutate({ price_input: $event })"
        />
        <NumberSetting
          label="输出"
          :value="saved.price_output"
          :max="100000"
          :step="0.01"
          @commit="save.mutate({ price_output: $event })"
        />
        <NumberSetting
          label="缓存写入"
          :value="saved.price_cache_write"
          :max="100000"
          :step="0.01"
          hint="不填按输入价算"
          @commit="save.mutate({ price_cache_write: $event })"
        />
        <NumberSetting
          label="缓存读取"
          :value="saved.price_cache_read"
          :max="100000"
          :step="0.01"
          hint="不填按输入价算"
          @commit="save.mutate({ price_cache_read: $event })"
        />
      </section>
    </details>
  </template>

  <p v-else-if="query.isError.value" class="set-note">{{ errorMessage(query.error.value) }}</p>
</template>

<style scoped>
.test {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 16px;
  padding-left: 108px;
}
.test-status {
  font-size: 14px;
  color: var(--ink2);
}
.test-ok::before {
  content: '';
  display: inline-block;
  width: 8px;
  height: 8px;
  margin-right: 8px;
  border-radius: 50%;
  background: var(--ink);
  vertical-align: 1px;
}
.test-failed {
  color: var(--red);
}
.retry {
  margin: 8px 0;
}
.adv {
  margin-top: 16px;
}
.adv summary {
  display: inline-flex;
  align-items: center;
  min-height: 44px;
  margin-bottom: 8px;
  padding-right: 12px;
  font-weight: 500;
  color: var(--ink2);
  cursor: pointer;
  list-style: none;
}
.adv summary::-webkit-details-marker {
  display: none;
}
.adv summary::before {
  content: '▸';
  width: 18px;
  transition: transform var(--t-fast);
}
.adv[open] summary::before {
  transform: rotate(90deg);
}
.adv-note {
  padding-left: 108px;
  color: var(--amber);
}
@media (max-width: 599px) {
  .test {
    padding-left: 0;
  }
  .adv-note {
    padding-left: 0;
  }
}
</style>
