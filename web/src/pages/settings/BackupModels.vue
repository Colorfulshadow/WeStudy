<script setup lang="ts">
// 备用模型：主模型出错（额度、连不上、密钥、没有这个模型、请求被拒、一直不按格式写）时按顺序换用。
// 每个备用模型和主模型一样填地址、模型、密钥，「测试并保存」通过了才保存；可以调先后、删掉。
import { PhArrowDown, PhArrowUp } from '@phosphor-icons/vue'
import { useMutation } from '@tanstack/vue-query'
import { computed, reactive, shallowRef, watch } from 'vue'

import { errorMessage } from '@/api/client'
import {
  deleteBackupModel,
  keys,
  type ModelSettings,
  orderBackupModels,
  queryClient,
  testBackupModel,
} from '@/api/queries'
import Button from '@/ui/Button.vue'
import Field from '@/ui/Field.vue'
import Segmented from '@/ui/Segmented.vue'
import { toast } from '@/ui/toaster'

type Backup = ModelSettings['backups'][number]

const { settings } = defineProps<{ settings: ModelSettings }>()

const MAX_BACKUPS = 5

/** 正在填的那一个：null 是没在填；id 为 null 是新加的 */
const editing = shallowRef<{ id: number | null } | null>(null)
const form = reactive({
  base_url: '',
  model: '',
  api_key: '',
  protocol_pref: 'auto' as Backup['protocol_pref'],
})
const failure = shallowRef('')
watch(form, () => (failure.value = ''))

function startAdd() {
  // 新加的默认和主模型同一个地址（中转常常一个地址多个模型），密钥要再填
  Object.assign(form, { base_url: settings.base_url, model: '', api_key: '', protocol_pref: 'auto' })
  failure.value = ''
  editing.value = { id: null }
}

function startEdit(backup: Backup) {
  Object.assign(form, {
    base_url: backup.base_url,
    model: backup.model,
    api_key: '',
    protocol_pref: backup.protocol_pref,
  })
  failure.value = ''
  editing.value = { id: backup.id }
}

const editingBackup = computed(() => settings.backups.find((b) => b.id === editing.value?.id))
const keyPlaceholder = computed(() => {
  const tail = editingBackup.value?.key_tail
  return tail ? `••••••••${tail}（不改就留空）` : '本机模型可以不填'
})

function applied(next: ModelSettings) {
  queryClient.setQueryData(keys.modelSettings, next)
}

const test = useMutation({
  mutationFn: () =>
    testBackupModel({
      id: editing.value?.id ?? null,
      base_url: form.base_url.trim(),
      model: form.model.trim(),
      api_key: form.api_key ? form.api_key.trim() : null,
      protocol_pref: form.protocol_pref,
    }),
  onSuccess: (result) => {
    applied(result.settings)
    if (!result.ok) {
      failure.value = result.error
      return
    }
    editing.value = null
    toast('备用模型已保存')
  },
  onError: (error) => (failure.value = errorMessage(error)),
})

const remove = useMutation({
  mutationFn: (id: number) => deleteBackupModel(id),
  onSuccess: (next) => {
    applied(next)
    toast('已删除备用模型')
  },
  onError: (error) => toast(errorMessage(error)),
})

const reorder = useMutation({
  mutationFn: (ids: number[]) => orderBackupModels(ids),
  onSuccess: applied,
  onError: (error) => {
    toast(errorMessage(error))
    void queryClient.invalidateQueries({ queryKey: keys.modelSettings })
  },
})

function move(index: number, by: -1 | 1) {
  const ids = settings.backups.map((b) => b.id)
  const [id] = ids.splice(index, 1)
  ids.splice(index + by, 0, id!)
  reorder.mutate(ids)
}

function describe(backup: Backup) {
  const parts = [backup.protocol === 'anthropic' ? 'Anthropic 协议' : 'OpenAI 兼容协议']
  parts.push(backup.supports_images ? '支持图片' : '不支持图片')
  return parts.join(' · ')
}

const protocols: { value: Backup['protocol_pref']; label: string }[] = [
  { value: 'auto', label: '自动' },
  { value: 'openai', label: 'OpenAI 兼容' },
  { value: 'anthropic', label: 'Anthropic' },
]
</script>

<template>
  <section class="set-group backups" aria-labelledby="backups-h">
    <div class="head">
      <h2 id="backups-h" class="set-h">备用模型</h2>
      <Button
        v-if="!editing && settings.backups.length < MAX_BACKUPS"
        variant="text"
        :disabled="!settings.tested_ok"
        @click="startAdd"
      >
        添加
      </Button>
    </div>
    <p class="set-note">
      主模型额度不足、连不上、密钥失效、拒绝请求或一直不按格式写时，按顺序换下面的模型，不用等。可以是另一种协议（比如主模型用 Claude，备用一个 GPT）。<template v-if="!settings.tested_ok">先配好主模型。</template>
    </p>

    <ol v-if="settings.backups.length" class="list">
      <li v-for="(backup, index) in settings.backups" :key="backup.id" class="item">
        <span class="n num">{{ index + 1 }}</span>
        <div class="what">
          <p class="name">{{ backup.model }}</p>
          <p class="meta">{{ describe(backup) }} · {{ backup.base_url }}</p>
        </div>
        <div class="actions">
          <button
            type="button"
            class="icon"
            :disabled="index === 0 || reorder.isPending.value"
            :aria-label="`把 ${backup.model} 往前移`"
            @click="move(index, -1)"
          >
            <PhArrowUp :size="16" />
          </button>
          <button
            type="button"
            class="icon"
            :disabled="index === settings.backups.length - 1 || reorder.isPending.value"
            :aria-label="`把 ${backup.model} 往后移`"
            @click="move(index, 1)"
          >
            <PhArrowDown :size="16" />
          </button>
          <Button variant="text" :disabled="!!editing" @click="startEdit(backup)">修改</Button>
          <Button variant="text" :busy="remove.isPending.value && remove.variables.value === backup.id" @click="remove.mutate(backup.id)">
            删除
          </Button>
        </div>
      </li>
    </ol>

    <form v-if="editing" class="edit" @submit.prevent="test.mutate()">
      <p class="set-h">{{ editing.id === null ? '添加备用模型' : `修改 ${editingBackup?.model ?? ''}` }}</p>
      <Field v-model="form.base_url" label="地址" type="url" inline required placeholder="https://api.example.com/v1" />
      <Field v-model="form.model" label="模型" inline required placeholder="gpt-6.1" />
      <Field
        v-model="form.api_key"
        label="密钥"
        type="password"
        inline
        autocomplete="new-password"
        :placeholder="keyPlaceholder"
      />
      <div class="set-row">
        <span class="set-row-label">协议</span>
        <Segmented v-model="form.protocol_pref" :options="protocols" label="备用模型的协议" size="sm" />
      </div>
      <div class="buttons">
        <Button type="submit" variant="soft" :busy="test.isPending.value" :disabled="!form.base_url || !form.model">
          测试并保存
        </Button>
        <Button variant="text" :disabled="test.isPending.value" @click="editing = null">取消</Button>
        <p v-if="test.isPending.value" class="status" role="status">正在测试，通常几秒钟</p>
        <p v-else-if="failure" class="status failed" role="alert">{{ failure }}</p>
      </div>
    </form>
  </section>
</template>

<style scoped>
.head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  min-height: 44px;
}
.list {
  display: grid;
  gap: 4px;
}
.item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 8px 4px 8px 12px;
  border-radius: 10px;
  background: var(--side);
}
.n {
  flex: none;
  width: 16px;
  color: var(--ink3);
}
.what {
  flex: 1;
  min-width: 0;
}
.name {
  font-weight: 600;
}
.meta {
  overflow: hidden;
  font-size: 13px;
  color: var(--ink2);
  text-overflow: ellipsis;
  white-space: nowrap;
}
.actions {
  display: flex;
  flex: none;
  align-items: center;
}
.icon {
  display: grid;
  place-items: center;
  width: 44px;
  height: 44px;
  border-radius: 10px;
  color: var(--ink2);
}
.icon:disabled {
  opacity: 0.35;
}
@media (hover: hover) {
  .icon:hover:not(:disabled) {
    background: var(--fill);
  }
}
.edit {
  display: grid;
  gap: 14px;
  padding: 16px;
  border: 1px solid var(--line);
  border-radius: var(--r-card);
}
.buttons {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 12px;
  padding-left: 108px;
}
.status {
  font-size: 14px;
  color: var(--ink2);
}
.failed {
  color: var(--red);
}
@media (max-width: 599px) {
  .item {
    flex-wrap: wrap;
  }
  .actions {
    width: 100%;
    justify-content: flex-end;
  }
  .buttons {
    padding-left: 0;
  }
}
</style>
