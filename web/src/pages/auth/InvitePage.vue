<script setup lang="ts">
// 接受邀请：填名字、邮箱和密码加入。
import { useQuery } from '@tanstack/vue-query'
import { reactive, shallowRef } from 'vue'
import { useRouter } from 'vue-router'

import { errorMessage } from '@/api/client'
import { inviteQuery } from '@/api/queries'
import { useSessionStore } from '@/stores/session'
import Button from '@/ui/Button.vue'
import Field from '@/ui/Field.vue'

import AuthShell from './AuthShell.vue'

const { token } = defineProps<{ token: string }>()

const router = useRouter()
const session = useSessionStore()
const invite = useQuery(() => inviteQuery(token))

const form = reactive({ name: '', email: '', password: '' })
const error = shallowRef('')
const busy = shallowRef(false)

async function submit() {
  error.value = ''
  busy.value = true
  try {
    await session.acceptInvite(token, { ...form })
    await router.replace('/')
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <AuthShell title="加入 WeStudy">
    <template v-if="invite.isError.value">
      <p class="auth-note">{{ errorMessage(invite.error.value) }}</p>
      <Button to="/login" style="margin-top: 16px">去登录</Button>
    </template>
    <form v-else-if="invite.data.value" @submit.prevent="submit">
      <p class="auth-note">{{ invite.data.value.inviter_name }} 邀请你加入</p>
      <Field v-model="form.name" label="名字" autocomplete="name" required :maxlength="80" />
      <Field v-model="form.email" label="邮箱" type="email" autocomplete="username" required />
      <Field v-model="form.password" label="密码" type="password" autocomplete="new-password" hint="至少 8 个字符" required />
      <p v-if="error" class="auth-error" role="alert">{{ error }}</p>
      <Button type="submit" variant="solid" size="lg" block :busy="busy">加入</Button>
    </form>
  </AuthShell>
</template>
