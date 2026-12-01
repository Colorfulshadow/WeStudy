// 当前用户、角色、登录、退出。
import { defineStore } from 'pinia'
import { computed, shallowRef, watch } from 'vue'

import { ApiError, api, online, unwrap } from '@/api/client'
import { type Me, queryClient } from '@/api/queries'

import { useUploadsStore } from './uploads'

interface Credentials {
  email: string
  password: string
}
interface NewAccount extends Credentials {
  name: string
}

function untilOnline(): Promise<void> {
  if (online.value) return Promise.resolve()
  return new Promise((resolve) => {
    const stop = watch(online, (value) => {
      if (value) {
        stop()
        resolve()
      }
    })
  })
}

export const useSessionStore = defineStore('session', () => {
  const user = shallowRef<Me | null>(null)
  const isAdmin = computed(() => user.value?.role === 'admin')

  let loading: Promise<void> | null = null

  /** 应用启动时问一次“我是谁”。连不上就等连上再问，所以它总会给出确定的答案。 */
  function load(): Promise<void> {
    loading ??= (async () => {
      for (;;) {
        try {
          user.value = await unwrap(api.GET('/api/me'))
          return
        } catch (error) {
          if (error instanceof ApiError && error.status === 0) {
            await untilOnline()
            continue
          }
          user.value = null
          return
        }
      }
    })()
    return loading
  }

  function enter(me: Me) {
    queryClient.clear()
    user.value = me
  }

  async function login(body: Credentials) {
    enter(await unwrap(api.POST('/api/login', { body })))
  }

  async function setup(body: NewAccount) {
    enter(await unwrap(api.POST('/api/setup', { body })))
  }

  async function acceptInvite(token: string, body: NewAccount) {
    enter(
      await unwrap(api.POST('/api/invites/{token}/accept', { params: { path: { token } }, body })),
    )
  }

  /** 改名、改密码后用返回的资料替换当前用户。 */
  function replace(me: Me) {
    user.value = me
  }

  /** 登录失效或退出：清掉这个人的一切缓存，之后才到的旧响应直接丢弃。 */
  function clear() {
    user.value = null
    useUploadsStore().reset()
    queryClient.cancelQueries()
    queryClient.clear()
  }

  async function logout() {
    await unwrap(api.POST('/api/logout'))
    clear()
  }

  return { user, isAdmin, load, login, setup, acceptInvite, replace, clear, logout }
})
