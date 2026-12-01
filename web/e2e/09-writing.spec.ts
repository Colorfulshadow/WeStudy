import { expect, type Page, test } from '@playwright/test'

import { confirmSubmit, loginAsAdmin, shot } from './helpers'

// 手写铺满：题卡盖住整个屏幕，题目留在上面一条，纸占剩下的全部。用“基础”课第 7 单元（前面的走查都没碰过）。

const unitTab = (page: Page, name: string | RegExp) =>
  page.getByRole('tablist', { name: '单元内容' }).getByRole('tab', { name })
const tools = (page: Page) => page.getByRole('toolbar', { name: '手写工具' })

/**
 * 刷新以后翻到「做一题」：课时页取到进度后会回到上次那一页，所以点到真的选中为止。
 * 铺满着的时候标签被盖住了，点不到，直接发 mousedown（Reka 的标签是按下时切换的，不认 click）。
 */
async function toPractice(page: Page) {
  await expect(async () => {
    await unitTab(page, '做一题').dispatchEvent('mousedown')
    await expect(unitTab(page, '做一题')).toHaveAttribute('aria-selected', 'true', { timeout: 500 })
  }).toPass()
}

test('手写铺满：纸铺满屏幕、题目留在上面；例题和方法在面板里；记住选择；铺满时直接提交', async ({ page }) => {
  await page.setViewportSize({ width: 820, height: 1180 }) // 平板竖屏
  await loginAsAdmin(page.request)
  const courses = await (await page.request.get('/api/courses')).json()
  const course = courses.find((c: { name: string }) => c.name === '高等数学·基础（示例）')
  const detail = await (await page.request.get(`/api/courses/${course.id}`)).json()
  await page.goto(`/lessons/${detail.lessons[0].id}?unit=7`)
  await unitTab(page, '做一题').click()
  await page.getByRole('tablist', { name: '作答方式' }).getByRole('tab', { name: '手写' }).click()
  const sheet = page.getByLabel('手写纸')
  const prompt = page.getByRole('heading', { level: 3, name: /^求.*旋转体的体积/ })
  await expect(sheet).toBeVisible()
  await page.waitForTimeout(800) // 等切页和标签栏吸顶的滚动停下来
  const before = (await sheet.boundingBox())!

  // 铺满：纸从题目下面一直到屏幕底；题目在最上面；顶栏、标签栏、底部固定栏都被盖住
  await tools(page).getByRole('button', { name: '铺满' }).click()
  await expect(tools(page).getByRole('button', { name: '收起' })).toBeVisible()
  await page.waitForTimeout(400) // 展开的动画
  const paper = (await sheet.boundingBox())!
  const question = (await prompt.boundingBox())!
  expect(question.y).toBeLessThan(40)
  expect(paper.y).toBeGreaterThan(question.y + question.height)
  expect(paper.height).toBeGreaterThan(before.height + 200)
  expect(paper.y + paper.height).toBeGreaterThan(1180 - 40)
  // 底部固定栏被盖住了，也点不到、读屏读不到：提交用铺满这一层自己的
  await expect(page.locator('.bottombar')).toHaveAttribute('inert', '')
  await expect(tools(page).getByRole('button', { name: '提交' })).toBeVisible()

  // 笔的设置：已经选着笔时再点一下「笔」，弹出粗细和笔压；选「细」，记在这台设备上
  await tools(page).getByRole('button', { name: '笔', exact: true }).click()
  const penMenu = page.getByRole('dialog', { name: '笔', exact: true })
  await penMenu.getByRole('radio', { name: '细' }).click()
  await expect(penMenu.getByRole('radio', { name: '细' })).toHaveAttribute('aria-checked', 'true')
  await expect(penMenu.getByRole('switch', { name: /笔压/ })).toBeChecked()
  await shot(page, '09-writing-pen-menu-tablet')
  await page.keyboard.press('Escape')
  await expect(penMenu).toHaveCount(0)
  await expect(tools(page).getByRole('button', { name: '收起' })).toBeVisible() // Esc 只关弹层，还铺满着
  expect(await page.evaluate(() => localStorage.getItem('westudy.pen'))).toBe('{"width":"fine","pressure":true}')

  // 在铺满的纸上写一笔：这一笔记着自己的粗细（屏幕上 1.8px 换算到纸面：纸宽 1200 放在约 790px 宽的窗口里）
  const saved = page.waitForResponse((r) => r.url().includes('/draft') && r.request().method() === 'PUT')
  await page.mouse.move(paper.x + 60, paper.y + 80)
  await page.mouse.down()
  await page.mouse.move(paper.x + 300, paper.y + 140, { steps: 8 })
  await page.mouse.up()
  await expect(page.getByText('在这里写解答')).toBeHidden()
  const strokes = JSON.parse((await saved).request().postDataJSON().strokes)
  expect(strokes[0][0].w).toBeCloseTo((1.8 * 1200) / paper.width, 1)
  await shot(page, '09-writing-focus-tablet-portrait')
  // 横过来：纸跟着变宽，笔迹按新的宽度重画
  await page.setViewportSize({ width: 1180, height: 820 })
  await page.waitForTimeout(400)
  expect((await sheet.boundingBox())!.width).toBeGreaterThan(1100)
  await shot(page, '09-writing-focus-tablet-landscape')
  await page.setViewportSize({ width: 820, height: 1180 })
  await page.waitForTimeout(400)

  // 例题和方法：从右边滑出的面板
  await tools(page).getByRole('button', { name: '例题和方法' }).click()
  const drawer = page.getByRole('dialog', { name: '例题和方法' })
  await expect(drawer.getByRole('tab', { name: '例题' })).toBeVisible()
  await shot(page, '09-writing-drawer-tablet')
  await drawer.getByRole('button', { name: '关闭' }).click()
  await expect(drawer).toHaveCount(0)

  // Esc 收起，回到页面上原来的样子；不铺满也记住了，下次翻到「做一题」还是不铺满
  await page.keyboard.press('Escape')
  await expect(tools(page).getByRole('button', { name: '铺满' })).toBeVisible()
  await expect(unitTab(page, '做一题')).toBeInViewport()
  await page.reload()
  await toPractice(page)
  await expect(tools(page).getByRole('button', { name: '铺满' })).toBeVisible()

  // 铺满也记住：再翻到「做一题」直接铺满，写的还在
  await tools(page).getByRole('button', { name: '铺满' }).click()
  await page.reload()
  await toPractice(page)
  await expect(tools(page).getByRole('button', { name: '收起' })).toBeVisible()
  await expect(page.getByText('在这里写解答')).toBeHidden()

  // 铺满时直接提交（提交在纸上面那一行，也要确认）；交了以后回到页面上看批改
  await tools(page).getByRole('button', { name: '提交' }).click()
  await confirmSubmit(page)
  await expect(page.getByText('方法对，最后一步算错了（看了 1 张图）。')).toBeVisible({ timeout: 15_000 })
  await expect(tools(page)).toHaveCount(0)
  await expect(unitTab(page, '做一题')).toBeInViewport()
})
