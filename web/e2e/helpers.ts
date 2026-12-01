import { mkdirSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

import { type APIRequestContext, expect, type Page } from '@playwright/test'

import { admin } from './account'

const shotsDir = fileURLToPath(new URL('./shots', import.meta.url))

/** DESIGN.md 2.8 的四个检查视口。 */
export const viewports = {
  phone: { width: 390, height: 844 },
  'tablet-portrait': { width: 820, height: 1180 },
  'tablet-landscape': { width: 1180, height: 820 },
  desktop: { width: 1280, height: 800 },
} as const

export async function shot(page: Page, name: string) {
  mkdirSync(shotsDir, { recursive: true })
  await page.screenshot({ path: `${shotsDir}/${name}.png` })
}

/** 在四个视口下各截一张，并确认没有横向滚动。 */
export async function shotAll(page: Page, name: string) {
  const original = page.viewportSize()
  const overflowing: string[] = []
  for (const [label, size] of Object.entries(viewports)) {
    await page.setViewportSize(size)
    await page.waitForTimeout(350)
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    )
    if (overflow > 1) overflowing.push(`${label}（多出 ${overflow}px）`)
    await shot(page, `${name}-${label}`)
  }
  if (original) await page.setViewportSize(original)
  return overflowing
}

/** 点了「提交」以后还要再确认一次：在确认框里点「提交」，等它关上。 */
export async function confirmSubmit(page: Page) {
  const dialog = page.getByRole('dialog', { name: '提交这次解答？' })
  await dialog.getByRole('button', { name: '提交' }).click()
  await expect(dialog).toHaveCount(0)
}

/** 确保管理员存在并且这个上下文已登录（走接口，不走界面）。 */
export async function loginAsAdmin(request: APIRequestContext) {
  const health = await (await request.get('/api/health')).json()
  const response = health.needs_setup
    ? await request.post('/api/setup', { data: admin })
    : await request.post('/api/login', { data: { email: admin.email, password: admin.password } })
  if (!response.ok()) throw new Error(`登录失败：${response.status()} ${await response.text()}`)
}
