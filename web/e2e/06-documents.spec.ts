import { execFileSync } from 'node:child_process'
import { existsSync, mkdirSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

import { expect, type Page, test } from '@playwright/test'

import { loginAsAdmin, shot, shotAll } from './helpers'

test.describe.configure({ mode: 'serial' })

const server = fileURLToPath(new URL('../../server', import.meta.url))
const cache = fileURLToPath(new URL('../../.data/cache/documents', import.meta.url))
const uploadCache = fileURLToPath(new URL('../../.data/cache/upload', import.meta.url))
const python =
  process.platform === 'win32' ? `${server}/.venv/Scripts/python.exe` : `${server}/.venv/bin/python`

/** 用 server/tests/pdf_fixture.py 做测试用的 PDF：一本带中文文字层的“教材”，一份扫描件。 */
function fixture(name: string, kind: 'chinese' | 'scanned', ...content: string[]): string {
  mkdirSync(cache, { recursive: true })
  const path = `${cache}/${name}`
  if (!existsSync(path)) execFileSync(python, ['tests/pdf_fixture.py', kind, path, ...content], { cwd: server })
  return path
}

const book = () =>
  fixture(
    '高等数学教材.pdf',
    'chinese',
    '目录\n第一章 换元\n第二章 三角代换',
    '定积分换元法\n换元必换限，上下限跟着变\n定积分换元法的例题',
    '三角代换\n三角代换 根式 sin tan\n三角代换的例题',
    '习题',
  )
const scan = () => fixture('手写讲义.pdf', 'scanned', '2')

async function courseOf(page: Page, name: string): Promise<{ courseId: number; lessonId: number }> {
  const courses = await (await page.request.get('/api/courses')).json()
  const course = courses.find((c: { name: string }) => c.name === name)
  const detail = await (await page.request.get(`/api/courses/${course.id}`)).json()
  return { courseId: course.id, lessonId: detail.lessons[0].id }
}

const documents = (page: Page) => page.locator('section', { has: page.getByRole('heading', { name: '资料', level: 2 }) })

test('添加资料（1 步）：选好 PDF 后自动上传、挂到这门课、解析', async ({ page }) => {
  await loginAsAdmin(page.request)
  const { courseId } = await courseOf(page, '高等数学·基础（示例）')
  await page.goto(`/courses/${courseId}`)
  await expect(documents(page).getByRole('button', { name: '添加资料' })).toBeVisible()

  const chooser = page.waitForEvent('filechooser')
  await documents(page).getByRole('button', { name: '添加资料' }).click()
  await page.getByRole('menuitem', { name: '上传 PDF' }).click()
  await (await chooser).setFiles(book())
  // 不弹面板：资料行马上出现，书名取文件名
  const row = documents(page).getByRole('listitem').filter({ hasText: '高等数学教材' })
  await expect(row).toBeVisible()
  await expect(row.getByText('4 页')).toBeVisible({ timeout: 20_000 })
  await expect(row.getByText('可检索')).toBeVisible()
  await expect(row.getByRole('link', { name: '高等数学教材' })).toHaveAttribute('href', /\/api\/documents\/\d+\/file/)
  expect(await shotAll(page, '06-course-documents')).toEqual([])
})

test('扫描件：提示有几页是扫描件，要下载 PDF 识别模型', async ({ page }) => {
  await loginAsAdmin(page.request)
  const { courseId } = await courseOf(page, '高等数学·基础（示例）')
  await page.goto(`/courses/${courseId}`)
  const chooser = page.waitForEvent('filechooser')
  await documents(page).getByRole('button', { name: '添加资料' }).click()
  await page.getByRole('menuitem', { name: '上传 PDF' }).click()
  await (await chooser).setFiles(scan())
  const row = documents(page).getByRole('listitem').filter({ hasText: '手写讲义' })
  await expect(row.getByText('有 2 页是扫描件')).toBeVisible({ timeout: 20_000 })
  await expect(row.getByRole('link', { name: '下载 PDF 识别模型' })).toHaveAttribute('href', '/settings/local-models')
  await shot(page, '06-course-documents-scanned-desktop')
})

test('课时页：页边的“资料 P.2”、资料面板里看页面图、搜索、打开整本', async ({ page }) => {
  await loginAsAdmin(page.request)
  const { lessonId } = await courseOf(page, '高等数学·基础（示例）')
  await page.goto(`/lessons/${lessonId}?unit=1`)
  // 第 1 单元（定积分换元法）匹配到教材第 2 页
  const chip = page.getByRole('button', { name: '资料 P.2' }).first()
  await expect(chip).toBeVisible()
  await shot(page, '06-lesson-page-chip-desktop')
  await chip.click()
  const panel = page.getByRole('dialog', { name: '资料' })
  await expect(panel.getByText('高等数学教材 · 第 2 页')).toBeVisible()
  const image = panel.getByRole('img', { name: '高等数学教材 第 2 页' })
  await expect(image).toBeVisible()
  await expect.poll(() => image.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBe(1400)
  expect(await shotAll(page, '06-materials-panel')).toEqual([])

  // 翻页
  await panel.getByRole('button', { name: '下一页' }).click()
  await expect(panel.getByText('高等数学教材 · 第 3 页')).toBeVisible()
  // 搜本课程的资料，点结果看那一页
  await panel.getByRole('searchbox', { name: '搜本课程的资料' }).fill('根式')
  const hit = panel.getByRole('button', { name: /高等数学教材 · P\.3/ })
  await expect(hit).toBeVisible()
  await expect(hit).toContainText('三角代换根式sintan')
  await panel.getByRole('button', { name: '上一页' }).click()
  await hit.click()
  await expect(panel.getByText('高等数学教材 · 第 3 页')).toBeVisible()
  await expect(panel.getByRole('link', { name: '在新标签页打开整本' })).toHaveAttribute('href', /\/file#page=3$/)
  await shot(page, '06-materials-search-desktop')
  await panel.getByRole('button', { name: '关闭' }).click()

  // 顶栏的「资料」：打开面板，先看本单元匹配到的页
  await page.getByRole('button', { name: '资料', exact: true }).click()
  await expect(page.getByRole('dialog', { name: '资料' }).getByRole('button', { name: 'P.2' })).toBeVisible()
})

test('同一本书给另一门课用：从已上传的资料中选；移除时别的课还在用就不删', async ({ page }) => {
  await loginAsAdmin(page.request)
  const basic = await courseOf(page, '高等数学·基础（示例）')
  const strong = await courseOf(page, '高等数学·强化（示例）')
  await page.goto(`/courses/${strong.courseId}`)
  await documents(page).getByRole('button', { name: '添加资料' }).click()
  await page.getByRole('menuitem', { name: '从已上传的资料中选' }).click()
  const picker = page.getByRole('dialog', { name: '从已上传的资料中选' })
  await picker.getByRole('button', { name: /高等数学教材/ }).click()
  const row = documents(page).getByRole('listitem').filter({ hasText: '高等数学教材' })
  await expect(row.getByText('可检索')).toBeVisible()

  // 从这门课移除
  await row.getByRole('button', { name: '高等数学教材的更多操作' }).click()
  await page.getByRole('menuitem', { name: '从本课程移除' }).click()
  await expect(row).toHaveCount(0)
  // 另一门课里还在，文件没有被删
  await page.goto(`/courses/${basic.courseId}`)
  const kept = documents(page).getByRole('listitem').filter({ hasText: '高等数学教材' })
  await expect(kept.getByText('可检索')).toBeVisible()
  const href = await kept.getByRole('link', { name: '高等数学教材' }).getAttribute('href')
  expect((await page.request.get(href!)).headers()['content-type']).toBe('application/pdf')
})

test('视频和 PDF 一起选：上传面板里视频成为课时，PDF 成为资料', async ({ page }) => {
  await loginAsAdmin(page.request)
  const { courseId } = await courseOf(page, '线代强化')
  await page.goto(`/courses/${courseId}`)
  const chooser = page.waitForEvent('filechooser')
  await page.getByRole('button', { name: '上传视频' }).click()
  await (await chooser).setFiles([`${uploadCache}/线代强化 02 行列式的性质.mp4`, scan()])
  const dialog = page.getByRole('dialog', { name: '上传到「线代强化」' })
  await expect(dialog.getByRole('textbox', { name: /个视频的标题/ })).toHaveCount(1)
  await expect(dialog.getByText('手写讲义.pdf')).toBeVisible()
  await expect(dialog.getByText('共 1 个视频、1 份资料')).toBeVisible()
  await shot(page, '06-upload-mixed-desktop')
  await dialog.getByRole('button', { name: '开始上传' }).click()
  await expect(documents(page).getByRole('listitem').filter({ hasText: '手写讲义' })).toBeVisible({ timeout: 20_000 })
  await expect(page.getByText('已上传 1 个视频、1 份资料，正在处理')).toBeVisible({ timeout: 20_000 })
  // 撤销本批：课时和资料一起删掉
  await page.getByRole('button', { name: '撤销本批' }).click()
  await expect(page.getByText('已撤销，删除了 1 个课时、1 份资料')).toBeVisible()
  await expect(documents(page).getByRole('listitem').filter({ hasText: '手写讲义' })).toHaveCount(0)
})
