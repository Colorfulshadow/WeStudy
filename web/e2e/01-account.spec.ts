import { expect, test } from '@playwright/test'

import { admin, member } from './account'
import { shotAll } from './helpers'

test.describe.configure({ mode: 'serial' })

test('首次打开：创建管理员 → 进入课程库', async ({ page }) => {
  await page.goto('/')
  await expect(page).toHaveURL(/\/login$/)
  await expect(page.getByRole('heading', { name: '创建管理员账号' })).toBeVisible()
  expect(await shotAll(page, '01-setup')).toEqual([])

  await page.getByLabel('名字').fill(admin.name)
  await page.getByLabel('邮箱').fill(admin.email)
  await page.getByLabel('密码').fill('short')
  await page.getByRole('button', { name: '创建并进入' }).click()
  await expect(page.getByRole('alert')).toHaveText('密码至少 8 个字符')

  await page.getByLabel('密码').fill(admin.password)
  await page.getByRole('button', { name: '创建并进入' }).click()
  await expect(page).toHaveURL(/\/$/)
  await expect(page.getByRole('heading', { name: '课程', level: 1 })).toBeVisible()
})

test('退出 → 密码错误有提示 → 登录后回到原来的地址', async ({ page }) => {
  await page.goto('/login')
  await expect(page.getByRole('heading', { name: '登录' })).toBeVisible()
  await page.getByLabel('邮箱').fill(admin.email)
  await page.getByLabel('密码').fill('wrong-password')
  await page.getByRole('button', { name: '登录' }).click()
  await expect(page.getByRole('alert')).toHaveText('邮箱或密码不对')

  await page.getByLabel('密码').fill(admin.password)
  await page.getByRole('button', { name: '登录' }).click()
  await expect(page.getByRole('heading', { name: '课程', level: 1 })).toBeVisible()

  // 侧栏底部的账号菜单：退出
  await page.getByRole('button', { name: admin.name }).click()
  await page.getByRole('menuitem', { name: '退出' }).click()
  await expect(page).toHaveURL(/\/login$/)

  // 没登录时打开受保护的地址：先去登录，登录后回到那个地址
  await page.goto('/?subject=数学')
  await expect(page).toHaveURL(/\/login\?next=/)
  await page.getByLabel('邮箱').fill(admin.email)
  await page.getByLabel('密码').fill(admin.password)
  await page.getByRole('button', { name: '登录' }).click()
  await expect(page).toHaveURL(/\/\?subject=/)
})

test('未知地址回到课程库', async ({ page }) => {
  await page.goto('/login')
  await page.getByLabel('邮箱').fill(admin.email)
  await page.getByLabel('密码').fill(admin.password)
  await page.getByRole('button', { name: '登录' }).click()
  await expect(page.getByRole('heading', { name: '课程', level: 1 })).toBeVisible()
  await page.goto('/no/such/page')
  await expect(page).toHaveURL(/\/$/)
})

test('接受邀请：填名字、邮箱和密码加入；链接只能用一次', async ({ page, browser }) => {
  await page.goto('/login')
  await page.getByLabel('邮箱').fill(admin.email)
  await page.getByLabel('密码').fill(admin.password)
  await page.getByRole('button', { name: '登录' }).click()
  await expect(page.getByRole('heading', { name: '课程', level: 1 })).toBeVisible()
  const created = await page.request.post('/api/admin/invites', {
    headers: { origin: new URL(page.url()).origin },
  })
  const { token } = await created.json()

  const guest = await (await browser.newContext()).newPage()
  await guest.goto(`/invite/${token}`)
  await expect(guest.getByText(`${admin.name} 邀请你加入`)).toBeVisible()
  await guest.getByLabel('名字').fill(member.name)
  await guest.getByLabel('邮箱').fill(member.email)
  await guest.getByLabel('密码').fill(member.password)
  await guest.getByRole('button', { name: '加入' }).click()
  await expect(guest.getByRole('heading', { name: '课程', level: 1 })).toBeVisible()
  await expect(guest.getByRole('button', { name: member.name })).toBeVisible()

  const again = await (await browser.newContext()).newPage()
  await again.goto(`/invite/${token}`)
  await expect(again.getByText('邀请链接无效、已使用或已过期')).toBeVisible()
})
