import { expect, type Page, test } from '@playwright/test'

import { admin, member, newcomer } from './account'
import { loginAsAdmin, shot, shotAll } from './helpers'

test.describe.configure({ mode: 'serial' })

async function courseId(page: Page, name: string): Promise<number> {
  const courses = await (await page.request.get('/api/courses')).json()
  return courses.find((c: { name: string }) => c.name === name).id
}

async function loginAs(page: Page, account: { email: string; password: string }) {
  const response = await page.request.post('/api/login', {
    data: { email: account.email, password: account.password },
  })
  expect(response.ok()).toBeTruthy()
}

const members = (page: Page) => page.getByRole('tablist', { name: '设置分区' }).getByRole('tab', { name: '成员' })

/** 打开着的 ⋯ 菜单看起来是不是一块浮层：有底色、有阴影、有内边距。 */
async function menuLook(page: Page) {
  const menu = page.getByRole('menu')
  await expect(menu).toBeVisible()
  return menu.evaluate((element) => {
    const style = getComputedStyle(element)
    const alpha = /rgba\([^)]*,\s*0\)$/.test(style.backgroundColor) || style.backgroundColor === 'transparent'
    return { opaque: !alpha, shadow: style.boxShadow !== 'none', padding: style.paddingTop }
  })
}

test('邀请别人加入 WeStudy：生成链接 → 对方打开链接注册 → 链接只能用一次', async ({ page, browser }) => {
  await loginAsAdmin(page.request)
  await page.goto('/settings')
  await members(page).click()
  await expect(page).toHaveURL(/\/settings\/members$/)
  // 桌面版默认只有本机能访问：生成链接前先提醒
  await expect(page.getByText('现在只有这台电脑能打开 WeStudy')).toBeVisible()
  await page.getByRole('button', { name: '生成邀请链接' }).click()
  const link = page.getByRole('textbox', { name: '邀请链接' })
  await expect(link).toHaveValue(/\/invite\/[\w-]{20,}$/)
  await expect(page.getByText('还没使用')).toBeVisible()
  expect(await shotAll(page, '07-settings-members')).toEqual([])
  const url = await link.inputValue()

  // 对方：打开链接，填名字、邮箱、密码，进入课程库
  const context = await browser.newContext()
  const guest = await context.newPage()
  await guest.goto(url)
  await expect(guest.getByText(`${admin.name} 邀请你加入`)).toBeVisible()
  await guest.getByLabel('名字').fill(newcomer.name)
  await guest.getByLabel('邮箱').fill(newcomer.email)
  await guest.getByLabel('密码').fill(newcomer.password)
  await guest.getByRole('button', { name: /加入|注册|创建/ }).click()
  await expect(guest.getByRole('heading', { name: '课程', level: 1 })).toBeVisible()
  // 同一个链接再打开：已经用过了
  await guest.goto(url)
  await expect(guest.getByText('邀请链接无效、已使用或已过期')).toBeVisible()
  await context.close()

  // 管理员这边：账号列表里多了这个人；那条链接不再是“还没使用”
  await page.reload()
  await expect(page.getByRole('listitem').filter({ hasText: newcomer.email })).toContainText('成员')
  await expect(page.getByText('还没使用')).toHaveCount(0)
})

test('撤销邀请链接；停用和恢复账号', async ({ page, browser }) => {
  await loginAsAdmin(page.request)
  await page.goto('/settings/members')
  await page.getByRole('button', { name: '生成邀请链接' }).click()
  const url = await page.getByRole('textbox', { name: '邀请链接' }).inputValue()
  await page.getByRole('button', { name: '撤销' }).click()
  await expect(page.getByText('还没使用')).toHaveCount(0)
  const context = await browser.newContext()
  const guest = await context.newPage()
  await guest.goto(url)
  await expect(guest.getByText('邀请链接无效、已使用或已过期')).toBeVisible()

  // 停用账号：对方马上被退出登录，也登录不进来
  await loginAs(guest, newcomer)
  await guest.goto('/')
  await expect(guest.getByRole('heading', { name: '课程', level: 1 })).toBeVisible()
  const row = page.getByRole('listitem').filter({ hasText: newcomer.email })
  await row.getByRole('button', { name: `${newcomer.name}的更多操作` }).click()
  await page.getByRole('menuitem', { name: '停用账号' }).click()
  await expect(row).toContainText('已停用')
  await guest.goto('/')
  await expect(guest).toHaveURL(/\/login/)
  const refused = await guest.request.post('/api/login', {
    data: { email: newcomer.email, password: newcomer.password },
  })
  expect(refused.ok()).toBeFalsy()
  await row.getByRole('button', { name: `${newcomer.name}的更多操作` }).click()
  await page.getByRole('menuitem', { name: '恢复账号' }).click()
  await expect(row).toContainText('成员')
  await context.close()
})

test('允许局域网访问：打开后服务自己重启，显示别人能用的地址', async ({ page }) => {
  await loginAsAdmin(page.request)
  await page.goto('/settings/members')
  const lan = page.getByRole('switch', { name: /允许局域网访问/ })
  await expect(lan).not.toBeChecked()
  await lan.click()
  await expect(page.getByText('正在重新启动服务')).toBeVisible()
  await expect(page.getByText('正在重新启动服务')).toHaveCount(0, { timeout: 30_000 })
  await expect(lan).toBeChecked()
  // 重启以后还登录着；显示局域网里的地址；“只有这台电脑能打开”的提醒没有了
  await expect(page.getByText(/^http:\/\/\d+\.\d+\.\d+\.\d+:9399$/).first()).toBeVisible()
  await expect(page.getByText('现在只有这台电脑能打开 WeStudy')).toHaveCount(0)
  // 这时生成的邀请链接用局域网里的地址（自己是用 127.0.0.1 打开的，别人用不了那个地址）
  await page.getByRole('button', { name: '生成邀请链接' }).click()
  await expect(page.getByRole('textbox', { name: '邀请链接' })).toHaveValue(/^http:\/\/(?!127\.)\d+\.\d+\.\d+\.\d+:9399\/invite\//)
  await page.getByRole('button', { name: '撤销' }).click()
  await shot(page, '07-settings-members-lan-desktop')
  await page.reload()
  await expect(page.getByRole('switch', { name: /允许局域网访问/ })).toBeChecked()

  // 关回去
  await page.getByRole('switch', { name: /允许局域网访问/ }).click()
  await expect(page.getByText('正在重新启动服务')).toHaveCount(0, { timeout: 30_000 })
  await expect(page.getByRole('switch', { name: /允许局域网访问/ })).not.toBeChecked()
  await expect(page.getByText('现在只有这台电脑能打开 WeStudy')).toBeVisible({ timeout: 15_000 })
})

test('共享一门课：搜人 → 选角色邀请 → 对方接受；学员只学习，协作者能上传', async ({ page, browser }) => {
  await loginAsAdmin(page.request)
  const id = await courseId(page, '高等数学·基础（示例）')
  await page.goto(`/courses/${id}`)
  await page.getByRole('button', { name: '课程的更多操作' }).click()
  // ⋯ 菜单是一块不透明的浮层（有底色、阴影、内边距），不是直接叠在页面上的几行字
  expect(await menuLook(page)).toEqual({ opaque: true, shadow: true, padding: '6px' })
  await shot(page, '07-course-menu-desktop')
  await page.getByRole('menuitem', { name: '成员' }).click()
  const sheet = page.getByRole('dialog', { name: /的成员/ })
  await expect(sheet.getByText(`${admin.name}（我）`)).toBeVisible()
  await sheet.getByLabel('邀请已注册的人').fill('周')
  const candidate = sheet.getByRole('listitem').filter({ hasText: member.email })
  await expect(candidate).toBeVisible()
  await shot(page, '07-members-sheet-search-desktop')
  await candidate.getByRole('button', { name: '邀请' }).click()
  await expect(sheet.getByText('已邀请 · 学员')).toBeVisible()
  expect(await shotAll(page, '07-members-sheet')).toEqual([])

  // 对方：课程库顶部出现邀请，接受后课程出现
  const context = await browser.newContext()
  const guest = await context.newPage()
  await loginAs(guest, member)
  await guest.goto('/')
  await expect(guest.getByText(`${admin.name}邀请你加入「高等数学·基础（示例）」`)).toBeVisible()
  await shot(guest, '07-course-invite-desktop')
  await guest.getByRole('button', { name: '接受' }).click()
  await expect(guest.getByText(`${admin.name}邀请你加入`)).toHaveCount(0)
  await guest.getByRole('link').filter({ hasText: /课时 ·/ }).first().click()
  await expect(guest.getByRole('heading', { name: '高等数学·基础（示例）' })).toBeVisible()
  // 学员：没有“上传视频”和“添加资料”，课时是从头开始的（进度不共享）
  await expect(guest.getByRole('button', { name: '上传视频' })).toHaveCount(0)
  await expect(guest.getByRole('button', { name: '添加资料' })).toHaveCount(0)
  await expect(guest.getByText('未开始')).toBeVisible()
  // ⋯ 里只有“成员”，能看到名单，可以自己退出
  await guest.getByRole('button', { name: '课程的更多操作' }).click()
  await expect(guest.getByRole('menuitem')).toHaveCount(1)
  await guest.getByRole('menuitem', { name: '成员' }).click()
  const guestSheet = guest.getByRole('dialog', { name: /的成员/ })
  await expect(guestSheet.getByText(`${member.name}（我）`)).toBeVisible()
  await expect(guestSheet.getByRole('button', { name: '退出这门课' })).toBeVisible()
  await expect(guestSheet.getByLabel('邀请已注册的人')).toHaveCount(0)
  await guestSheet.getByRole('button', { name: '关闭' }).click()

  // 所有者把他改成协作者：对方能上传了
  await page.reload()
  await page.getByRole('button', { name: '课程的更多操作' }).click()
  await page.getByRole('menuitem', { name: '成员' }).click()
  await sheet.getByRole('button', { name: `${member.name}的更多操作` }).click()
  expect(await menuLook(page)).toEqual({ opaque: true, shadow: true, padding: '6px' }) // 面板里的菜单也一样
  await page.getByRole('menuitem', { name: '改为协作者' }).click()
  await expect(sheet.getByRole('listitem').filter({ hasText: member.email })).toContainText('协作者')
  await guest.reload()
  await expect(guest.getByRole('button', { name: '上传视频' })).toBeVisible()

  // 移出课程：对方的课程库里没有这门课了
  await sheet.getByRole('button', { name: `${member.name}的更多操作` }).click()
  await page.getByRole('menuitem', { name: '移出课程' }).click()
  await expect(sheet.getByRole('listitem').filter({ hasText: member.email })).toHaveCount(0)
  await guest.goto('/')
  await expect(guest.getByText('高等数学·基础（示例）')).toHaveCount(0)
  await context.close()
})
