// 请求封装：同源、带 cookie、错误统一成 {code, message}。
import createClient from 'openapi-fetch'
import { shallowRef } from 'vue'

import type { paths } from './schema'

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

/** 后端连不连得上。断开后每 3 秒探一次，恢复后变回 true。 */
export const online = shallowRef(true)

let probeTimer = 0
function markOffline() {
  if (!online.value) return
  online.value = false
  probeTimer = window.setInterval(async () => {
    try {
      const response = await fetch('/api/health', { cache: 'no-store' })
      if (response.ok) markOnline()
    } catch {
      // 还没恢复，继续等
    }
  }, 3000)
}
function markOnline() {
  window.clearInterval(probeTimer)
  online.value = true
}

let onUnauthorized: (() => void) | null = null
/** 登录过期时怎么办（由 main.ts 接到路由上）。 */
export function setUnauthorizedHandler(handler: () => void) {
  onUnauthorized = handler
}

export const api = createClient<paths>({ baseUrl: '', credentials: 'same-origin' })

api.use({
  onResponse({ response }) {
    // 502/503/504 是前面的代理在说“后端没开”
    if (response.status >= 502 && response.status <= 504) markOffline()
    else if (!online.value) markOnline()
  },
  onError() {
    markOffline()
    return new ApiError(0, 'network', '连不上 WeStudy 服务')
  },
})

interface FetchResult<T> {
  data?: T
  error?: unknown
  response: Response
}

/** 把 openapi-fetch 的 {data, error} 变成“成功返回数据，失败抛 ApiError”。 */
export async function unwrap<T>(pending: Promise<FetchResult<T>>): Promise<T> {
  const { data, error, response } = await pending
  if (response.ok) return data as T
  const body = (error ?? {}) as { code?: string; message?: string }
  const failure = new ApiError(response.status, body.code ?? 'error', body.message ?? '出错了，请重试')
  if (failure.code === 'not_logged_in') onUnauthorized?.()
  throw failure
}

/** 给界面显示的一句话。 */
export function errorMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : '出错了，请重试'
}
