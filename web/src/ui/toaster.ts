// 底部的一条短提示（已加入错题本、已复制邀请链接、题已批改）。同一时间只显示一条。
import { shallowRef } from 'vue'

export interface ToastMessage {
  id: number
  text: string
  action?: { label: string; run: () => void }
}

export const currentToast = shallowRef<ToastMessage | null>(null)

let timer = 0
let nextId = 0

export function toast(text: string, action?: ToastMessage['action']) {
  window.clearTimeout(timer)
  currentToast.value = { id: ++nextId, text, action }
  timer = window.setTimeout(dismissToast, action ? 6000 : 2400)
}

export function dismissToast() {
  window.clearTimeout(timer)
  currentToast.value = null
}
