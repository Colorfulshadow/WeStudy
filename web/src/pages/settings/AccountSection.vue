<script setup lang="ts">
// 账号：改名字、改密码、退出。
import { useMutation } from '@tanstack/vue-query'
import { reactive, shallowRef } from 'vue'
import { useRouter } from 'vue-router'

import { api, ApiError, errorMessage, unwrap } from '@/api/client'
import { useSessionStore } from '@/stores/session'
import Button from '@/ui/Button.vue'
import Field from '@/ui/Field.vue'
import { toast } from '@/ui/toaster'

const session = useSessionStore()
const router = useRouter()

const name = shallowRef(session.user?.name ?? '')
const rename = useMutation({
  mutationFn: () => unwrap(api.PATCH('/api/me', { body: { name: name.value.trim() } })),
  onSuccess: (me) => {
    session.replace(me)
    toast('名字已更新')
  },
  onError: (error) => toast(errorMessage(error)),
})

const password = reactive({ current: '', next: '' })
// 错误写在出错的那一项下面：当前密码不对 / 新密码不合要求
const passwordError = reactive({ current: '', next: '' })
const change = useMutation({
  mutationFn: () =>
    unwrap(api.PATCH('/api/me', { body: { current_password: password.current, new_password: password.next } })),
  onSuccess: () => {
    password.current = ''
    password.next = ''
    passwordError.current = ''
    passwordError.next = ''
    toast('密码已修改，其他设备上的登录已失效')
  },
  onError: (error) => {
    const wrongCurrent = error instanceof ApiError && error.code === 'wrong_password'
    passwordError.current = wrongCurrent ? errorMessage(error) : ''
    passwordError.next = wrongCurrent ? '' : errorMessage(error)
  },
})

async function logout() {
  await session.logout()
  await router.replace({ name: 'login' })
}
</script>

<template>
  <form class="set-group" @submit.prevent="rename.mutate()">
    <Field v-model="name" label="名字" inline required :maxlength="80" autocomplete="name" />
    <div class="set-row">
      <span class="set-row-label">邮箱</span>
      <span class="set-row-value">{{ session.user?.email }}</span>
    </div>
    <div class="actions">
      <Button
        type="submit"
        :busy="rename.isPending.value"
        :disabled="!name.trim() || name.trim() === session.user?.name"
      >
        保存名字
      </Button>
    </div>
  </form>

  <div class="set-rule" />

  <form class="set-group password" @submit.prevent="change.mutate()">
    <h2 class="set-h">修改密码</h2>
    <Field
      v-model="password.current"
      label="当前密码"
      type="password"
      inline
      required
      autocomplete="current-password"
      :error="passwordError.current"
    />
    <Field
      v-model="password.next"
      label="新密码"
      type="password"
      inline
      required
      autocomplete="new-password"
      hint="至少 8 个字符"
      :error="passwordError.next"
    />
    <div class="actions">
      <Button type="submit" :busy="change.isPending.value" :disabled="!password.current || !password.next">
        修改密码
      </Button>
    </div>
  </form>

  <div class="set-rule" />
  <div class="logout">
    <Button variant="text" @click="logout">退出登录</Button>
  </div>
</template>

<style scoped>
.actions {
  padding-left: 108px;
}
.password {
  margin-top: 24px;
}
.logout {
  margin-top: 12px;
}
@media (max-width: 599px) {
  .actions {
    padding-left: 0;
  }
}
</style>
