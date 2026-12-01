import { execFileSync } from 'node:child_process'
import { existsSync, mkdirSync, writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

import { expect, test } from '@playwright/test'

import { loginAsAdmin, shot, shotAll } from './helpers'

test.describe.configure({ mode: 'serial' })

const cache = fileURLToPath(new URL('../../.data/cache/upload', import.meta.url))

/** 12 个命名规范的小视频（各 3 秒），做一次以后重复用。 */
const NAMES = [
  '线代强化 01 行列式的定义 1080P.mp4',
  '线代强化 02 行列式的性质.mp4',
  '线代强化 03 行列式的展开.mp4',
  '线代强化 04 矩阵的运算.mp4',
  '线代强化 05 逆矩阵.mp4',
  '线代强化 06 初等变换.mp4',
  '线代强化 07 矩阵的秩.mp4',
  '线代强化 08 向量组.mp4',
  '线代强化 09 线性方程组.mp4',
  '线代强化 10 特征值.mp4',
  '线代强化 11 相似对角化.mp4',
  '线代强化 12 二次型.mp4',
]

function videos(): string[] {
  mkdirSync(cache, { recursive: true })
  return NAMES.map((name, index) => {
    const path = `${cache}/${name}`
    if (!existsSync(path)) {
      execFileSync('ffmpeg', [
        '-hide_banner', '-loglevel', 'error', '-y',
        '-f', 'lavfi', '-i', `testsrc=s=320x180:r=5`,
        '-f', 'lavfi', '-i', `sine=f=${300 + index * 40}:r=16000`,
        '-t', '3', '-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p', '-c:a', 'aac', path,
      ])
    }
    return path
  })
}

test('课程库：选 12 个视频 → 上传面板自动起标题、排顺序、猜课程名和科目 → 开始上传', async ({ page }) => {
  await loginAsAdmin(page.request)
  await page.goto('/')

  // 第 1 次点击：上传视频（选文件）
  const chooser = page.waitForEvent('filechooser')
  await page.getByRole('button', { name: '上传视频' }).click()
  // 故意打乱顺序选进来
  await (await chooser).setFiles([...videos()].reverse())

  const dialog = page.getByRole('dialog', { name: '上传视频' })
  await expect(dialog).toBeVisible()
  // 标题和顺序自动得出，不用改
  const titles = dialog.getByRole('textbox', { name: /个视频的标题/ })
  await expect(titles).toHaveCount(12)
  await expect(titles.nth(0)).toHaveValue('第1讲：行列式的定义')
  await expect(titles.nth(1)).toHaveValue('第2讲：行列式的性质')
  await expect(titles.nth(9)).toHaveValue('第10讲：特征值')
  await expect(titles.nth(11)).toHaveValue('第12讲：二次型')
  // 新课程：名称取公共前缀，科目按关键词猜
  await expect(dialog.getByLabel('名称')).toHaveValue('线代强化')
  await expect(dialog.getByLabel('科目')).toHaveValue('数学')
  await expect(dialog.getByText('共 12 个视频')).toBeVisible()
  await shot(page, '03-upload-dialog-desktop')

  // 第 2 次点击：开始上传
  await dialog.getByRole('button', { name: '开始上传' }).click()

  // 面板关闭，来到课程页，课时已经按顺序列出来
  await expect(page.getByRole('heading', { name: '线代强化', level: 1 })).toBeVisible()
  await expect(page.locator('ol.rows > li')).toHaveCount(12)
  await expect(page.locator('ol.rows > li').first()).toContainText('第1讲：行列式的定义')
  await expect(page.locator('ol.rows > li').last()).toContainText('第12讲：二次型')

  // 托盘显示本批进度；传完后课时自动处理，停在“等待语音识别模型”（测试环境没装语音识别）
  const tray = page.getByRole('region', { name: '上传' })
  await expect(tray).toBeVisible()
  await expect(tray).toContainText(/已上传 12 个视频/, { timeout: 60_000 })
  await expect(page.getByText('等待语音识别模型')).toHaveCount(12, { timeout: 90_000 })
  expect(await shotAll(page, '03-course-uploaded')).toEqual([])

  // 视频处理完就能进去看
  await page.getByRole('link', { name: '第3讲：行列式的展开' }).click()
  await expect(page.getByRole('heading', { name: '整理中断' })).toBeVisible()
  await expect(page.getByText('语音识别模型还没下载')).toBeVisible()
  await page.getByRole('button', { name: '可以先看视频 ›' }).click()
  await expect(page.locator('video')).toBeVisible()
  await expect(page.getByText('/ 0:03')).toBeVisible()
})

test('加到已有课程：有序号的插到对应位置；撤销本批', async ({ page }) => {
  await loginAsAdmin(page.request)
  const courses = await (await page.request.get('/api/courses')).json()
  const course = courses.find((c: { name: string }) => c.name === '线代强化')
  await page.goto(`/courses/${course.id}`)
  await expect(page.locator('ol.rows > li')).toHaveCount(12)

  // 删掉第 3 讲，再把它传回来：应该回到第 2 讲和第 4 讲之间
  await page.getByRole('button', { name: '第3讲：行列式的展开 的更多操作' }).click()
  await page.getByRole('menuitem', { name: '删除课时' }).click()
  await page.getByRole('dialog').getByRole('button', { name: '删除' }).click()
  await expect(page.locator('ol.rows > li')).toHaveCount(11)

  const chooser = page.waitForEvent('filechooser')
  await page.getByRole('button', { name: '上传视频' }).click()
  await (await chooser).setFiles([videos()[2]!])
  const dialog = page.getByRole('dialog', { name: '上传到「线代强化」' })
  await expect(dialog.getByRole('textbox', { name: /个视频的标题/ })).toHaveValue('第3讲：行列式的展开')
  await dialog.getByRole('button', { name: '开始上传' }).click()
  await expect(page.locator('ol.rows > li')).toHaveCount(12)
  await expect(page.locator('ol.rows > li').nth(2)).toContainText('第3讲：行列式的展开')

  // 再传一个没有序号的：排到最后；然后撤销这一批
  const again = page.waitForEvent('filechooser')
  await page.getByRole('button', { name: '上传视频' }).click()
  await (await again).setFiles({
    name: '期末答疑.mp4',
    mimeType: 'video/mp4',
    buffer: Buffer.alloc(40 * 1024 * 1024, 7), // 40 MB：分成 5 片，足够在传完之前点“撤销本批”
  })
  await page.getByRole('dialog').getByRole('button', { name: '开始上传' }).click()
  await expect(page.locator('ol.rows > li')).toHaveCount(13)
  await expect(page.locator('ol.rows > li').last()).toContainText('期末答疑')
  await page.getByRole('region', { name: '上传' }).getByRole('button', { name: '撤销本批' }).click()
  await expect(page.getByText(/已撤销，删除了 1 个课时/)).toBeVisible()
  await expect(page.locator('ol.rows > li')).toHaveCount(12)
})

test('关掉页面再把同一个文件拖回来：从断点继续', async ({ page }) => {
  await loginAsAdmin(page.request)
  const courses = await (await page.request.get('/api/courses')).json()
  const course = courses.find((c: { name: string }) => c.name === '线代强化')
  await page.goto(`/courses/${course.id}`)

  // 要用磁盘上的真文件：续传靠文件名、大小、修改时间认出同一个文件
  const big = `${cache}/13 复习课.mp4`
  if (!existsSync(big)) writeFileSync(big, Buffer.alloc(40 * 1024 * 1024, 3)) // 40 MB，分成 5 片
  // 只放行前 2 片，后面的拦住，模拟传到一半
  let sent = 0
  await page.route('**/api/uploads/*/chunks/*', async (route) => {
    sent += 1
    if (sent <= 2) await route.continue()
    else await route.abort('connectionfailed')
  })
  const chooser = page.waitForEvent('filechooser')
  await page.getByRole('button', { name: '上传视频' }).click()
  await (await chooser).setFiles(big)
  await page.getByRole('dialog').getByRole('button', { name: '开始上传' }).click()
  await expect(page.locator('ol.rows > li').last()).toContainText('第13讲：复习课')
  await expect(page.getByRole('region', { name: '上传' })).toContainText('等待网络', { timeout: 60_000 })

  // 关掉页面（刷新）：队列没了，课时停在“上传未完成”
  await page.unroute('**/api/uploads/*/chunks/*')
  await page.reload()
  await expect(page.getByRole('region', { name: '上传' })).toHaveCount(0)
  await expect(page.locator('ol.rows > li').last()).toContainText(/上传未完成|上传 \d+%/, { timeout: 40_000 })

  // 把同一个文件再选进来：认出它，不再弹上传面板，直接续传
  const requests: string[] = []
  page.on('request', (request) => {
    if (request.method() === 'PUT' && request.url().includes('/chunks/')) requests.push(request.url())
  })
  const again = page.waitForEvent('filechooser')
  await page.getByRole('button', { name: '上传视频' }).click()
  await (await again).setFiles(big)
  await expect(page.getByText('继续上传 1 个没传完的视频')).toBeVisible()
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(page.getByRole('region', { name: '上传' })).toContainText(/已上传 1 个视频/, { timeout: 60_000 })
  // 只传了剩下的 3 片，没有从头再来
  expect(requests.length).toBe(3)
  await expect(page.locator('ol.rows > li')).toHaveCount(13)
})

test('手机上的上传面板', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await loginAsAdmin(page.request)
  await page.goto('/')
  const chooser = page.waitForEvent('filechooser')
  await page.getByRole('button', { name: '上传视频' }).click()
  await (await chooser).setFiles(videos().slice(0, 3))
  await expect(page.getByRole('dialog', { name: '上传视频' })).toBeVisible()
  await page.waitForTimeout(400)
  await shot(page, '03-upload-dialog-phone')
  await page.getByRole('dialog').getByRole('button', { name: '取消' }).click()
  await expect(page.getByRole('dialog')).toHaveCount(0)
})
