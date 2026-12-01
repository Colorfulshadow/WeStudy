import { expect, type Page, test } from '@playwright/test'

import { confirmSubmit, loginAsAdmin, shot, shotAll } from './helpers'

// 接着改：在上一次的作答上改，批改时对照着上一次说改得怎样。
// 放在最后跑，用“基础”课第 5、6 单元（前面的走查都没碰过），不影响错题本那些走查的数据。

test.describe.configure({ mode: 'serial' })

const unitTab = (page: Page, name: string | RegExp) =>
  page.getByRole('tablist', { name: '单元内容' }).getByRole('tab', { name })
const modeTab = (page: Page, name: string) =>
  page.getByRole('tablist', { name: '作答方式' }).getByRole('tab', { name })

async function openUnit(page: Page, idx: number, title: string) {
  await loginAsAdmin(page.request)
  const courses = await (await page.request.get('/api/courses')).json()
  const course = courses.find((c: { name: string }) => c.name === '高等数学·基础（示例）')
  const detail = await (await page.request.get(`/api/courses/${course.id}`)).json()
  await page.goto(`/lessons/${detail.lessons[0].id}?unit=${idx}`)
  await expect(page.getByRole('heading', { name: title, level: 1 })).toBeVisible()
  await unitTab(page, '做一题').click()
}

async function submit(page: Page) {
  await page.getByRole('button', { name: '提交' }).click()
  await confirmSubmit(page)
}

test('打字作答接着改：原来写的还在，改完批改说“修改正确”；取消、刷新、再做一次', async ({ page }) => {
  await openUnit(page, 5, '奇偶性与周期性')
  await modeTab(page, '打字').click()
  const answer = page.getByRole('textbox', { name: '解答' })
  await answer.fill('奇函数在对称区间上积分为 0，这里算错了')
  await submit(page)
  await expect(page.getByText('方法不对：你把上下限代反了。')).toBeVisible({ timeout: 15_000 })

  // 接着改：原来写的放回打字框，上面是当时的评价
  await page.getByRole('button', { name: '接着改' }).click()
  await expect(answer).toHaveValue('奇函数在对称区间上积分为 0，这里算错了')
  await expect(page.getByText(/的解答上接着改/)).toBeVisible()
  await expect(page.locator('.line').filter({ hasText: '方法不对：你把上下限代反了。' })).toBeVisible()
  expect(await shotAll(page, '08-revise-typing')).toEqual([])

  // 假模型：作答里有“错”判错、有“半”判半对，其余判对
  await answer.fill('奇函数在对称区间上积分为 0，偶函数部分取 0 到 π/2 再乘 2，结果 2')
  await page.getByRole('button', { name: '提交' }).click()
  await expect(page.getByRole('dialog').getByText('批改时会对照上一次')).toBeVisible()
  await shot(page, '08-revise-confirm-desktop')
  await confirmSubmit(page)
  // 批改对照上一次：“修改”一行说改得怎样（假模型把上一次的判定说回来，证明上一次也发过去了）
  await expect(page.getByText('修改正确（上一次判定：错，看过当时的评价）')).toBeVisible({ timeout: 15_000 })
  await expect(page.getByText('方法和结果都对。')).toBeVisible()
  expect(await shotAll(page, '08-revise-graded')).toEqual([])
  // 作答记录里标着是接着改的
  await page.getByText('之前的 1 次作答').click()
  await expect(page.getByText(/^奇函数在对称区间上积分为 0，这里算错了$/)).toBeVisible()

  // 改到一半取消：写的留着；刷新后回到接着改，再取消、点「再做一次」才是新的一张
  await page.getByRole('button', { name: '接着改' }).click()
  const saved = page.waitForResponse((r) => r.url().includes('/draft') && r.request().method() === 'PUT')
  await answer.fill('改到一半')
  await saved
  await page.getByRole('button', { name: '取消' }).click()
  await expect(page.getByText('修改正确（上一次判定：错，看过当时的评价）')).toBeVisible()
  await page.reload()
  await expect(page.getByRole('textbox', { name: '解答' })).toHaveValue('改到一半')
  await expect(page.getByText(/的解答上接着改/)).toBeVisible()
  await page.getByRole('button', { name: '取消' }).click()
  const discarded = page.waitForResponse((r) => r.url().includes('/draft') && r.request().method() === 'DELETE')
  await page.getByRole('button', { name: '再做一次' }).click()
  expect((await discarded).status()).toBe(204)
  await expect(page.getByRole('textbox', { name: '解答' })).toHaveValue('')
  await expect(page.getByText(/的解答上接着改/)).toHaveCount(0)
  await page.reload()
  await expect(page.getByRole('button', { name: '再做一次' })).toBeVisible() // 草稿清掉了：回来看到的是批改结果
})

test('手写作答接着改：笔迹放回纸上接着写，两次的图片都给模型对照', async ({ page }) => {
  await openUnit(page, 6, '华里士公式')
  await modeTab(page, '手写').click()
  const sheet = page.getByLabel('手写纸')
  const blank = page.getByText('在这里写解答')
  await expect(sheet).toBeVisible()
  await page.waitForTimeout(600) // 等切页的滚动停下来再落笔
  await sheet.evaluate((element) => element.scrollIntoView({ block: 'center' }))
  const draw = async (points: [number, number][]) => {
    const box = (await sheet.boundingBox())!
    await page.mouse.move(box.x + points[0]![0], box.y + points[0]![1])
    await page.mouse.down()
    for (const [x, y] of points.slice(1)) await page.mouse.move(box.x + x, box.y + y, { steps: 4 })
    await page.mouse.up()
  }
  await draw([[60, 60], [160, 120], [260, 60]])
  await expect(blank).toBeHidden()
  const first = page.waitForResponse((r) => r.url().endsWith('/attempts') && r.request().method() === 'POST')
  await submit(page)
  const firstId = (await (await first).json()).id
  await expect(page.getByText('方法对，最后一步算错了（看了 1 张图）。')).toBeVisible({ timeout: 15_000 })

  // 接着改：纸上就是上次写的（不是空白），可以接着写
  await page.getByRole('button', { name: '接着改' }).click()
  await expect(sheet).toBeVisible()
  await expect(blank).toBeHidden()
  await sheet.evaluate((element) => element.scrollIntoView({ block: 'center' }))
  await draw([[60, 200], [300, 200]])
  await shot(page, '08-revise-ink-desktop')
  const second = page.waitForResponse((r) => r.url().endsWith('/attempts') && r.request().method() === 'POST')
  await submit(page)
  const attempt = await (await second).json()
  expect(attempt.previous_id).toBe(firstId)
  // 两次的图片都发给了模型（上一次 1 张 + 这一次 1 张）
  await expect(page.getByText('修改有误（上一次判定：半对，看过当时的评价）')).toBeVisible({ timeout: 15_000 })
  await expect(page.getByText('方法对，最后一步算错了（看了 2 张图）。')).toBeVisible()
})
