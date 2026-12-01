import { execFileSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'

import { expect, type Page, test } from '@playwright/test'

import { member } from './account'
import { shot } from './helpers'

// 只看视频、不做题的人：看过的单元也算已学，看完一节课也算学完；还可以自己标。
// 用 07 里注册过的成员账号，给他导入一节自己的示例课（进度是新的）。

test.describe.configure({ mode: 'serial' })

const server = fileURLToPath(new URL('../../server', import.meta.url))
const dataDir = fileURLToPath(new URL('../../.data/e2e', import.meta.url))
const cache = fileURLToPath(new URL('../../.data/cache', import.meta.url))
const python =
  process.platform === 'win32' ? `${server}/.venv/Scripts/python.exe` : `${server}/.venv/bin/python`

const state = { lessonId: 0, courseId: 0 }
const ms = (clock: string) => clock.split(':').reduce((sum, part) => sum * 60 + Number(part), 0) * 1000

async function login(page: Page) {
  const response = await page.request.post('/api/login', { data: { email: member.email, password: member.password } })
  expect(response.ok()).toBeTruthy()
}
const row = (page: Page) => page.getByRole('listitem').filter({ hasText: '第12讲' })
const watch = (page: Page, ranges: [number, number][]) =>
  page.request.put(`/api/lessons/${state.lessonId}/progress`, { data: { watched: ranges } })

test('只看视频：看过的单元算已学，看完最后一段这节课就学完了', async ({ page }) => {
  const output = execFileSync(
    python,
    ['-m', 'westudy.cli', 'sample', '--data', dataDir, '--email', member.email, '--video', `${cache}/sample.mp4`],
    { cwd: server, encoding: 'utf8' },
  )
  state.lessonId = Number(/\/lessons\/(\d+)/.exec(output)![1])
  await login(page)
  state.courseId = (await (await page.request.get(`/api/lessons/${state.lessonId}`)).json()).course.id
  await page.goto(`/courses/${state.courseId}`)
  await expect(row(page).getByText('未开始')).toBeVisible()

  // 前 7 个单元看过了，最后一个单元（3:28:10–3:39:30）还差几秒到八成
  const lastStart = ms('3:28:10')
  const needed = Math.ceil((ms('3:39:30') - lastStart) * 0.8)
  await watch(page, [[ms('0:04:20'), lastStart + needed - 4_000]])
  await page.reload()
  await expect(row(page).getByText('已学 7/8')).toBeVisible()
  await shot(page, '10-course-watched-7-desktop')

  // 打开视频，从差的那几秒前面开始放 6 秒：暂停时把这一段报上去，最后一个单元也算已学，这节课学完了
  await page.goto(`/lessons/${state.lessonId}?view=video&t=${Math.floor((lastStart + needed - 5_000) / 1000)}`)
  const video = page.locator('video')
  await video.evaluate(
    (v: HTMLVideoElement) =>
      new Promise((resolve) => (v.readyState >= 1 ? resolve(0) : v.addEventListener('loadedmetadata', () => resolve(0)))),
  )
  await expect(page.locator('.player')).toBeFocused()
  const reported = page.waitForRequest(
    (r) => r.url().endsWith('/progress') && r.method() === 'PUT' && !!r.postDataJSON()?.watched,
  )
  await page.keyboard.press(' ')
  await page.waitForTimeout(6_500)
  await page.keyboard.press(' ')
  const [[start, end]] = (await reported).postDataJSON().watched as [number, number][]
  expect(end - start).toBeGreaterThan(4_000)
  await expect(page.getByText('第12讲学完了')).toBeVisible({ timeout: 10_000 })
  await shot(page, '10-finished-toast-desktop')

  await page.goto(`/courses/${state.courseId}`)
  await expect(row(page).getByText('已学完')).toBeVisible()
})

test('课时行的 ⋯：标为没学过、标为已学完；只看了一点是“已看 n%”', async ({ page }) => {
  await login(page)
  await page.goto(`/courses/${state.courseId}`)
  const menu = row(page).getByRole('button', { name: /更多操作/ })

  await menu.click()
  await page.getByRole('menuitem', { name: '标为没学过' }).click()
  await expect(page.getByText('已标为没学过')).toBeVisible()
  await expect(row(page).getByText('未开始')).toBeVisible()

  // 只看了开头 10 分钟（第 1 单元还不到八成）：已看 4%
  await watch(page, [[0, ms('0:10:00')]])
  await page.reload()
  await expect(row(page).getByText('已看 4%')).toBeVisible()

  await menu.click()
  await page.getByRole('menuitem', { name: '标为已学完' }).click()
  await expect(row(page).getByText('已学完')).toBeVisible()
  await shot(page, '10-course-marked-desktop')

  // 课时页的 ⋯ 里也能标
  await page.goto(`/lessons/${state.lessonId}`)
  await page.getByRole('button', { name: '课时的更多操作' }).click()
  await page.getByRole('menuitem', { name: '标为没学过' }).click()
  await expect(page.getByText('已标为没学过')).toBeVisible()
  await expect(page.getByText('已学0/8')).toBeVisible()
})
