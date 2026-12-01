<script setup lang="ts">
// 登录；系统里还没有任何账号时变成“创建管理员账号”。
import { useQuery } from '@tanstack/vue-query'
import { computed, reactive, shallowRef } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { errorMessage } from '@/api/client'
import { healthQuery } from '@/api/queries'
import { useSessionStore } from '@/stores/session'
import Button from '@/ui/Button.vue'
import Field from '@/ui/Field.vue'

import AuthShell from './AuthShell.vue'

const route = useRoute()
const router = useRouter()
const session = useSessionStore()

const health = useQuery(healthQuery())
const needsSetup = computed(() => health.data.value?.needs_setup === true)

const form = reactive({ name: '', email: '', password: '' })
const error = shallowRef('')
const busy = shallowRef(false)

/** 登录后回到原来想去的地址；只接受站内地址。 */
const next = computed(() => {
  const value = route.query.next
  return typeof value === 'string' && value.startsWith('/') && !value.startsWith('//') ? value : '/'
})

async function submit() {
  error.value = ''
  busy.value = true
  try {
    if (needsSetup.value) await session.setup({ ...form })
    else await session.login({ email: form.email, password: form.password })
    await router.replace(next.value)
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <AuthShell :title="needsSetup ? '创建管理员账号' : '登录'">
    <form v-if="health.isSuccess.value" @submit.prevent="submit">
      <Field v-if="needsSetup" v-model="form.name" label="名字" autocomplete="name" required :maxlength="80" />
      <Field v-model="form.email" label="邮箱" type="email" autocomplete="username" required />
      <Field
        v-model="form.password"
        label="密码"
        type="password"
        :autocomplete="needsSetup ? 'new-password' : 'current-password'"
        :hint="needsSetup ? '至少 8 个字符' : undefined"
        required
      />
      <p v-if="error" class="auth-error" role="alert">{{ error }}</p>
      <Button type="submit" variant="solid" size="lg" block :busy="busy">
        {{ needsSetup ? '创建并进入' : '登录' }}
      </Button>
    </form>
  </AuthShell>
</template>
