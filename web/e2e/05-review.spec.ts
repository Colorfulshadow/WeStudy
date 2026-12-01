import { execFileSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'

import { expect, type Locator, type Page, test } from '@playwright/test'

import { confirmSubmit, loginAsAdmin, shot, shotAll } from './helpers'

test.describe.configure({ mode: 'serial' })

const server = fileURLToPath(new URL('../../server', import.meta.url))
const dataDir = fileURLToPath(new URL('../../.data/e2e', import.meta.url))
const python =
  process.platform === 'win32' ? `${server}/.venv/Scripts/python.exe` : `${server}/.venv/bin/python`

/** 相当于时间过去了：把错题的到期日都改成今天。 */
function makeEverythingDue() {
  const script = [
    'from datetime import date',
    'from sqlalchemy import update',
    'from westudy.db import session_scope',
    'from westudy.models import Mistake',
    'with session_scope() as db:',
    '    db.execute(update(Mistake).values(due_on=date.today()))',
  ].join('\n')
  execFileSync(python, ['-c', script], { cwd: server, env: { ...process.env, WESTUDY_DATA: dataDir } })
}

const group = (page: Page, method: string) => page.locator('section', { has: page.getByRole('heading', { name: method }) })

/** 在做题卡片里打字作答并提交（确认框叠在错题面板、到期重做的面板上面）。 */
async function answer(scope: Locator, text: string) {
  await scope.getByRole('textbox', { name: '解答' }).fill(text)
  await scope.getByRole('button', { name: '提交' }).click()
  await confirmSubmit(scope.page())
}

test('错题本：按方法分组；从课程页进来只看这门课', async ({ page }) => {
  await loginAsAdmin(page.request)
  await page.goto('/')
  await page.getByRole('complementary').getByRole('link', { name: '错题本' }).click()
  await expect(page).toHaveURL(/\/review$/)
  await expect(page.getByRole('heading', { name: '错题本', level: 1 })).toBeVisible()
  // 之前答错、半对的三道题：按方法分成三组
  for (const method of ['三角代换', '方法甲', '方法乙']) {
    await expect(group(page, method).getByText('1 题')).toBeVisible()
  }
  await expect(group(page, '三角代换').getByText('第12讲 · 第 2 单元')).toBeVisible()
  expect(await shotAll(page, '05-review')).toEqual([])

  // 课程页头部的“错题 1”：打开错题本并筛到这门课
  const courses = await (await page.request.get('/api/courses')).json()
  const basic = courses.find((c: { name: string }) => c.name === '高等数学·基础（示例）')
  await page.goto(`/courses/${basic.id}`)
  await page.getByRole('link', { name: '错题 1' }).click()
  await expect(page).toHaveURL(new RegExp(`/review\\?course=${basic.id}`))
  await expect(page.getByRole('heading', { name: '三角代换' })).toBeVisible()
  await expect(page.getByRole('heading', { name: '方法甲' })).toHaveCount(0)
  // 改回“全部课程”
  await page.getByRole('button', { name: /高等数学·基础/ }).click()
  await page.getByRole('menuitem', { name: '全部课程' }).click()
  await expect(page.getByRole('heading', { name: '方法甲' })).toBeVisible()
  await expect(page).toHaveURL(/\/review$/)
})

test('重做一道错题（点题 → 写 → 提交）：答对算已掌握', async ({ page }) => {
  await loginAsAdmin(page.request)
  await page.goto('/review')
  await group(page, '三角代换').getByRole('button').click()
  const sheet = page.getByRole('dialog')
  await expect(sheet.getByRole('heading', { name: /三角代换 · 高等数学·基础（示例） 第12讲/ })).toBeVisible()
  // 之前的作答和评价展开着；要点；能回到单元
  await expect(sheet.getByText('手写 2 页')).toBeVisible()
  await expect(sheet.getByText('方法对，最后一步算错了（看了 2 张图）。')).toBeVisible()
  await expect(sheet.getByRole('heading', { name: '要点', exact: true })).toBeVisible()
  await expect(sheet.getByRole('link', { name: '回到单元 ›' })).toHaveAttribute('href', /\/lessons\/\d+\?unit=2/)
  expect(await shotAll(page, '05-mistake-sheet')).toEqual([])

  await sheet.getByRole('tablist', { name: '作答方式' }).getByRole('tab', { name: '打字' }).click()
  await answer(sheet, '令 x = a sin t，结果 πa²/4')
  await expect(sheet.getByText('已掌握')).toBeVisible({ timeout: 15_000 })
  await shot(page, '05-mastered-desktop')
  await sheet.getByRole('button', { name: '关闭' }).click()

  // 已掌握的默认不再显示；打开“显示已掌握”能看到
  await expect(page.getByRole('heading', { name: '三角代换' })).toHaveCount(0)
  await page.getByRole('switch', { name: '显示已掌握' }).click()
  await expect(page).toHaveURL(/mastered=1/)
  await expect(group(page, '三角代换').getByText('已掌握')).toBeVisible()
  await page.getByRole('switch', { name: '显示已掌握' }).click()
  await expect(page.getByRole('heading', { name: '三角代换' })).toHaveCount(0)
})

test('换一道同类题：新题归在同一个方法下', async ({ page }) => {
  await loginAsAdmin(page.request)
  await page.goto('/review')
  await group(page, '方法甲').getByRole('button').click()
  const sheet = page.getByRole('dialog')
  await expect(sheet.getByText('我觉得这里应该是错的')).toBeVisible() // 上次的作答
  await sheet.getByRole('button', { name: '换一道同类题' }).click()
  await expect(sheet.getByText('换一道：计算')).toBeVisible({ timeout: 15_000 })
  await expect(sheet.getByRole('button', { name: '回到原题' })).toBeVisible()
  await sheet.getByRole('button', { name: '提示', exact: true }).click()
  await expect(sheet.getByText('还是找原函数。')).toBeVisible()
  await shot(page, '05-variant-desktop')
  await answer(sheet, '这道我还是做错了')
  // 换出来的题本来不在错题本里：批改完自己决定加不加
  await expect(sheet.getByRole('button', { name: '加入错题本' })).toBeVisible({ timeout: 15_000 })
  await sheet.getByRole('button', { name: '加入错题本' }).click()
  await expect(sheet.getByText('留在错题本里 · 方法甲')).toBeVisible()
  await sheet.getByRole('button', { name: '关闭' }).click()
  await expect(group(page, '方法甲').getByText('2 题')).toBeVisible()
})

test('到期重做：一次一题，做完有小结；侧栏有到期的数字', async ({ page }) => {
  await loginAsAdmin(page.request)
  makeEverythingDue()
  await page.goto('/review')
  await expect(page.getByText(/今天到期 4 题/)).toBeVisible()
  await expect(page.getByRole('complementary').getByLabel('今天到期 4 题')).toBeVisible()
  expect(await shotAll(page, '05-review-due')).toEqual([])

  await page.getByRole('button', { name: '开始重做' }).click()
  const session = page.getByRole('dialog')
  // 先错的先做：方法甲的原题、方法乙、三角代换（已掌握的到期了也要再做）、方法甲的同类题
  for (const [number, text, result] of [
    [1, '这次做对了', '已掌握'],
    [2, '还是算错了', '留在错题本里'],
    [3, '令 x = a sin t', '已掌握'],
    [4, '原函数 x^2，结果 8', '已掌握'],
  ] as const) {
    await expect(session.getByRole('heading', { name: `到期重做 ${number} / 4` })).toBeVisible()
    if (number === 1) {
      await session.getByRole('tablist', { name: '作答方式' }).getByRole('tab', { name: '打字' }).click()
      await shot(page, '05-due-session-desktop')
    }
    await answer(session, text)
    await expect(session.getByText(result).first()).toBeVisible({ timeout: 15_000 })
    await session.getByRole('button', { name: number < 4 ? '下一题 ›' : '完成' }).click()
  }
  await expect(session.getByText('今天的 4 题做完了 · 对 3 题 · 明天到期 1 题')).toBeVisible()
  await shot(page, '05-due-summary-desktop')
  await session.getByRole('button', { name: '好', exact: true }).click()
  await expect(page.getByText(/今天到期/)).toHaveCount(0)
  await expect(page.getByRole('complementary').getByLabel(/今天到期/)).toHaveCount(0)
})

test('移出错题本', async ({ page }) => {
  await loginAsAdmin(page.request)
  await page.goto('/review')
  await group(page, '方法乙').getByRole('button').click()
  const sheet = page.getByRole('dialog')
  await expect(sheet.getByRole('heading', { name: /方法乙/ })).toBeVisible()
  await sheet.getByRole('button', { name: '移出错题本' }).click()
  await expect(page.getByText('已移出错题本')).toBeVisible()
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(page.getByRole('heading', { name: '方法乙' })).toHaveCount(0)
})

test('手机上的错题本和到期重做', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await loginAsAdmin(page.request)
  makeEverythingDue()
  await page.goto('/review')
  await expect(page.getByRole('navigation', { name: '主导航' }).getByLabel(/今天到期/)).toBeVisible()
  await page.getByRole('button', { name: '开始重做' }).click()
  await expect(page.getByRole('dialog').getByRole('heading', { name: /到期重做 1 \// })).toBeVisible()
  await page.waitForTimeout(400)
  await shot(page, '05-due-session-phone')
})
