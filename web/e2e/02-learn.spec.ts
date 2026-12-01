import { execFileSync } from 'node:child_process'
import { existsSync, mkdirSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

import { expect, type Locator, type Page, test, webkit } from '@playwright/test'

import { admin } from './account'
import { confirmSubmit, loginAsAdmin, shot, shotAll } from './helpers'

test.describe.configure({ mode: 'serial' })

const server = fileURLToPath(new URL('../../server', import.meta.url))
const dataDir = fileURLToPath(new URL('../../.data/e2e', import.meta.url))
const cache = fileURLToPath(new URL('../../.data/cache', import.meta.url))
const python =
  process.platform === 'win32' ? `${server}/.venv/Scripts/python.exe` : `${server}/.venv/bin/python`

/** 示例课的占位视频要合成十几秒，合成一次以后放在 .data/cache 里重复用。 */
function sampleVideo(): string {
  const path = `${cache}/sample.mp4`
  if (!existsSync(path)) {
    mkdirSync(cache, { recursive: true })
    execFileSync(
      python,
      ['-c', `from pathlib import Path; from westudy.sample import make_video; make_video(Path(r"${path}"))`],
      { cwd: server },
    )
  }
  return path
}

// 分段控件：一排标签，选中的那个 aria-selected="true"
const unitTab = (page: Page, name: string | RegExp) =>
  page.getByRole('tablist', { name: '单元内容' }).getByRole('tab', { name })
const viewTab = (page: Page, name: string) => page.getByRole('tablist', { name: '视图' }).getByRole('tab', { name })
const modeTab = (page: Page, name: string) =>
  page.getByRole('tablist', { name: '作答方式' }).getByRole('tab', { name })
const expectOn = (locator: Locator) => expect(locator).toHaveAttribute('aria-selected', 'true')

/** 课程库 → 课程 → 课时 这条路在第一个走查里走过了；其余的直接打开课时的地址。 */
async function openLesson(page: Page) {
  await loginAsAdmin(page.request)
  const [course] = await (await page.request.get('/api/courses')).json()
  const detail = await (await page.request.get(`/api/courses/${course.id}`)).json()
  await page.goto(`/lessons/${detail.lessons[0].id}`)
  await expect(page.getByRole('tablist', { name: '单元内容' })).toBeVisible()
}

/** 课程库里这门课的封面（“继续学习”卡片上也有课程名，所以按“n 课时”来认） */
const courseCover = (page: Page) => page.getByRole('link').filter({ hasText: /课时 ·/ })

async function gotoUnit(page: Page, idx: number, title: string) {
  await page.getByRole('navigation', { name: '单元' }).getByRole('button', { name: new RegExp(title) }).click()
  await expect(page.getByRole('heading', { name: title, level: 1 })).toBeVisible()
  await expect(page).toHaveURL(new RegExp(`unit=${idx}`))
}

test('导入示例课（命令行）', async ({ page }) => {
  await loginAsAdmin(page.request)
  const output = execFileSync(
    python,
    ['-m', 'westudy.cli', 'sample', '--data', dataDir, '--email', admin.email, '--video', sampleVideo()],
    { cwd: server, encoding: 'utf8' },
  )
  expect(output).toContain('已把示例课导入')
})

test('课程库：按科目找到课 → 课程页 → 课时页', async ({ page }) => {
  await loginAsAdmin(page.request)
  await page.goto('/')
  // 侧栏里的科目是从已有课程自动生成的
  await expect(page.getByRole('complementary').getByRole('link', { name: /数学/ })).toBeVisible()
  await expect(page.getByRole('heading', { name: '数学', level: 2 })).toBeVisible()
  await expect(page.getByText('1 课时 · 未开始')).toBeVisible()
  expect(await shotAll(page, '02-library-new')).toEqual([])

  await courseCover(page).click()
  await expect(page.getByRole('heading', { name: '高等数学·基础（示例）' })).toBeVisible()
  await expect(page.getByText('3:42:10')).toBeVisible()
  await expect(page.getByText('未开始')).toBeVisible()
  expect(await shotAll(page, '02-course')).toEqual([])

  await page.getByRole('link', { name: /第12讲/ }).click()
  await expect(page).toHaveURL(/\/lessons\/\d+/)
  await expect(page.getByRole('heading', { name: '换元的前提', level: 1 })).toBeVisible()
  // 首屏：时间条、单元标题、四页标签、第一块讲解
  await expect(page.getByText('原视频')).toBeVisible()
  await expectOn(unitTab(page, /^讲解/))
  await expect(page.getByText('换元必换限')).toBeInViewport()
  expect(await shotAll(page, '02-lesson-knowledge')).toEqual([])
})

test('单元内四页：点标签、键盘、页内“下一步”', async ({ page }) => {
  await openLesson(page)
  await expect(page.getByText('换元必换限')).toBeVisible()

  // 示例课时是以前的讲义：方法的三条在“老师的重点”这一页
  await unitTab(page, '老师的重点').click()
  await expectOn(unitTab(page, '老师的重点'))
  await expect(page.getByRole('region', { name: '老师的重点' }).getByText('什么时候用')).toBeInViewport()

  await page.keyboard.press('ArrowRight')
  await expectOn(unitTab(page, /^例题/))
  await expect(page.getByRole('region', { name: '例题' }).getByText('换限')).toBeInViewport()

  await page.keyboard.press('1')
  await expectOn(unitTab(page, /^讲解/))
  await page.keyboard.press('4')
  await expectOn(unitTab(page, '做一题'))
  await expect(page.getByRole('region', { name: '做一题' }).getByRole('heading', { level: 3 })).toBeInViewport()

  await page.keyboard.press('ArrowLeft')
  await expectOn(unitTab(page, /^例题/))
  await page.getByRole('region', { name: '例题' }).getByRole('button', { name: '做一题 ›' }).click()
  await expectOn(unitTab(page, '做一题'))
})

// iPad 横屏（1180 宽）切到“做一题”时左边的单元列表收起；Safari 里曾经滚到一半弹回第一页，再也切不过去。
// 只有 WebKit 能复现，所以单独开一个 WebKit 浏览器（没装就跳过：pnpm exec playwright install webkit）。
test('iPad 横屏（WebKit）：从讲解点“做一题”能到，到了以后才锁住左右滑', async ({ baseURL }) => {
  test.skip(!existsSync(webkit.executablePath()), '没有装 Playwright 的 WebKit')
  const browser = await webkit.launch({ channel: undefined }) // 配置里的 channel: 'chrome' 会带过来
  try {
    const context = await browser.newContext({ baseURL, viewport: { width: 1180, height: 820 }, hasTouch: true, locale: 'zh-CN' })
    await loginAsAdmin(context.request)
    const [course] = await (await context.request.get('/api/courses')).json()
    const detail = await (await context.request.get(`/api/courses/${course.id}`)).json()
    const page = await context.newPage()
    await page.goto(`/lessons/${detail.lessons[0].id}?unit=1`)
    // 冷启动的 WebKit 第一次渲染课时页有时要五六秒（2026-11-03 超时过一次，快照里页面其实已经好了）
    await expect(unitTab(page, /^讲解/)).toHaveAttribute('aria-selected', 'true', { timeout: 15_000 })
    await expect(page.getByRole('navigation', { name: '单元' })).toBeVisible()

    await unitTab(page, '做一题').tap()
    // iPad 上手写默认铺满：题目在最上面，纸铺满屏幕；「收起」回到页面上
    const tools = page.getByRole('toolbar', { name: '手写工具' })
    await expect(tools.getByRole('button', { name: '收起' })).toBeVisible()
    await expect(page.getByRole('heading', { level: 3, name: /^令|^计算|^求/ })).toBeInViewport()
    await tools.getByRole('button', { name: '收起' }).tap()
    await expect(page.getByRole('navigation', { name: '单元' })).toBeHidden()
    await expect(page.locator('.pager')).toHaveClass(/locked/)
    await page.waitForTimeout(800) // 以前是滚动停下时被切回去的
    await expectOn(unitTab(page, '做一题'))
    await expect(page.getByRole('region', { name: '做一题' }).getByRole('heading', { level: 3 })).toBeInViewport()

    await unitTab(page, '老师的重点').tap()
    await expect(page.getByRole('region', { name: '老师的重点' }).getByText('什么时候用')).toBeInViewport()
    await expect(page.locator('.pager')).not.toHaveClass(/locked/)
    await unitTab(page, '做一题').tap()
    await expect(page.locator('.pager')).toHaveClass(/locked/)
    await expectOn(unitTab(page, '做一题'))
  } finally {
    await browser.close()
  }
})

test('做一题：打字草稿自动保存 → 提示 → 提交 → 下一单元（算已学）', async ({ page }) => {
  await openLesson(page)
  await unitTab(page, '做一题').click()

  await modeTab(page, '打字').click()
  const answer = page.getByRole('textbox', { name: '解答' })
  const saved = page.waitForResponse((r) => r.url().includes('/draft') && r.request().method() === 'PUT')
  await answer.fill('令 u = 1 − x²，原式 = 1/3')
  expect((await saved).status()).toBe(204)

  // 刷新后回到“做一题”这一页，草稿还在
  await page.reload()
  await expectOn(unitTab(page, '做一题'))
  await expect(page.getByRole('textbox', { name: '解答' })).toHaveValue('令 u = 1 − x²，原式 = 1/3')

  await page.getByRole('button', { name: '提示', exact: true }).click()
  await expect(page.getByText('提示 1：')).toBeVisible()
  await page.getByRole('button', { name: '提示', exact: true }).click()
  await expect(page.getByText('提示 2：')).toBeVisible()
  await expect(page.getByRole('button', { name: '提示', exact: true })).toHaveCount(0) // 最多两条

  // 提交要再确认一次（平板上提交按钮在右下角，手掌容易碰到）：「再看看」回去接着写
  await page.getByRole('button', { name: '提交' }).click()
  const confirm = page.getByRole('dialog', { name: '提交这次解答？' })
  await expect(confirm.getByText('提交后开始批改。')).toBeVisible()
  await confirm.getByRole('button', { name: '再看看' }).click()
  await expect(confirm).toHaveCount(0)
  await expect(page.getByRole('textbox', { name: '解答' })).toHaveValue('令 u = 1 − x²，原式 = 1/3')
  await page.getByRole('button', { name: '提交' }).click()
  await confirmSubmit(page)
  // 还没有配置模型：答案保存下来，等配置后自动批改
  await expect(page.getByText('答案已保存。还没有配置模型，配置后会自动批改。')).toBeVisible()
  await expect(page.getByText('令 u = 1 − x²，原式 = 1/3')).toBeVisible()
  await expect(page.getByText('已学1/8')).toBeVisible()
  await shot(page, '02-practice-submitted-desktop')

  await page.getByRole('button', { name: /下一单元：三角代换/ }).click()
  await expect(page.getByRole('heading', { name: '三角代换', level: 1 })).toBeVisible()
  await expect(page).toHaveURL(/unit=2/)
  await expectOn(unitTab(page, /^讲解/))
})

test('手写作答：落笔出线、撤销重做、橡皮、长纸往下接着写、提交白底图片', async ({ page }) => {
  await openLesson(page)
  await gotoUnit(page, 2, '三角代换')
  await unitTab(page, '做一题').click()
  await modeTab(page, '手写').click()

  const sheet = page.getByLabel('手写纸')
  await expect(sheet).toBeVisible()
  await sheet.scrollIntoViewIfNeeded()
  await page.waitForTimeout(600) // 等切页的滚动停下来再落笔
  const draw = async (points: [number, number][]) => {
    const box = (await sheet.boundingBox())!
    await page.mouse.move(box.x + points[0]![0], box.y + points[0]![1])
    await page.mouse.down()
    for (const [x, y] of points.slice(1)) await page.mouse.move(box.x + x, box.y + y, { steps: 4 })
    await page.mouse.up()
  }
  const blank = page.getByText('在这里写解答')
  await expect(blank).toBeVisible()
  await draw([[60, 60], [120, 110], [180, 60]])
  await draw([[60, 160], [200, 160]])
  await expect(blank).toBeHidden()
  await expect(page.getByRole('button', { name: '撤销' })).toBeEnabled()

  // 撤销两次回到空白；重做（按钮一次、键盘一次）回来两笔
  await page.getByRole('button', { name: '撤销' }).click()
  await page.getByRole('button', { name: '撤销' }).click()
  await expect(blank).toBeVisible()
  await page.getByRole('button', { name: '重做' }).click()
  await expect(blank).toBeHidden()
  await page.keyboard.press('Control+Shift+z')
  await expect(page.getByRole('button', { name: '重做' })).toBeDisabled()

  // 橡皮擦掉第二笔；Ctrl+Z 撤销回来
  await page.getByRole('button', { name: '橡皮' }).click()
  await draw([[130, 150], [130, 170]])
  await page.getByRole('button', { name: '笔', exact: true }).click()
  await page.keyboard.press('Control+z')

  // 长纸：滚轮把纸往上推，在下面接着写；写到哪里纸就往下长到哪里
  const scrollPaper = async () => {
    const box = (await sheet.boundingBox())!
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2)
    const before = await page.evaluate(() => window.scrollY)
    await page.mouse.wheel(0, 3000)
    await page.waitForTimeout(100)
    expect(await page.evaluate(() => window.scrollY)).toBe(before) // 滚的是纸，不是页面
  }
  await sheet.evaluate((element) => element.scrollIntoView({ block: 'center' })) // 整张纸都在屏幕里，才落得了笔
  for (let i = 0; i < 3; i++) {
    await scrollPaper()
    const box = (await sheet.boundingBox())!
    await draw([[80, box.height - 40], [240, box.height - 30]])
  }

  // 清空可以撤销
  await page.getByRole('button', { name: '清空纸面' }).click()
  await expect(page.getByText('已清空，可以撤销')).toBeVisible()
  await expect(blank).toBeVisible()
  const savedDraft = page.waitForResponse((r) => r.url().includes('/draft') && r.request().method() === 'PUT')
  await page.getByRole('button', { name: '撤销' }).click()
  await expect(blank).toBeHidden()
  await shot(page, '02-ink-desktop')
  await savedDraft

  // 改变窗口大小后笔迹还在（按比例重画）
  await page.setViewportSize({ width: 820, height: 1180 })
  await expect(sheet).toBeVisible()
  await shot(page, '02-ink-tablet-portrait')
  await page.setViewportSize({ width: 1280, height: 800 })

  // 离开再回来，草稿还在
  await page.reload()
  await expect(sheet).toBeVisible()
  await expect(blank).toBeHidden()

  const submitted = page.waitForResponse((r) => r.url().endsWith('/attempts') && r.request().method() === 'POST')
  await page.getByRole('button', { name: '提交' }).click()
  await confirmSubmit(page)
  const attempt = await (await submitted).json()
  expect(attempt.mode).toBe('hand')
  expect(attempt.image_count).toBe(2) // 写得长，在两行字之间切成两张
  await expect(page.getByAltText('我的解答 第 1 页')).toBeVisible()

  // 交给模型的图片是白底
  const corner = await page.evaluate(async (url) => {
    const bitmap = await createImageBitmap(await (await fetch(url)).blob())
    const canvas = new OffscreenCanvas(bitmap.width, bitmap.height)
    const context = canvas.getContext('2d')!
    context.drawImage(bitmap, 0, 0)
    return { size: [bitmap.width, bitmap.height], pixel: [...context.getImageData(5, 5, 1, 1).data] }
  }, `/api/attempts/${attempt.id}/images/1`)
  expect(corner.size[0]).toBe(1200)
  expect(corner.size[1]).toBeLessThanOrEqual(1600)
  expect(corner.pixel).toEqual([255, 255, 255, 255])
})

test('做一题时题目一直看得到：题目钉在上面，纸放满剩下的一屏，谁也不挡谁', async ({ page }) => {
  await page.setViewportSize({ width: 820, height: 1180 }) // 平板竖屏
  await openLesson(page)
  await page.goto(`${new URL(page.url()).pathname}?unit=4`)
  await unitTab(page, '做一题').click()
  await modeTab(page, '手写').click()
  const prompt = page.getByRole('region', { name: '做一题' }).getByRole('heading', { level: 3 })
  const sheet = page.getByLabel('手写纸')
  await expect(sheet).toBeVisible()
  await page.waitForTimeout(800) // 等切页和标签栏吸顶的滚动停下来

  const tabs = (await page.getByRole('tablist', { name: '单元内容' }).boundingBox())!
  const question = (await prompt.boundingBox())!
  const paper = (await sheet.boundingBox())!
  const bar = (await page.locator('.bottombar').boundingBox())!
  expect(question.y).toBeGreaterThanOrEqual(tabs.y + tabs.height) // 题目在标签栏下面，没被盖住
  expect(paper.y).toBeGreaterThanOrEqual(question.y + question.height) // 纸在题目下面，不重叠
  expect(paper.y + paper.height).toBeLessThanOrEqual(bar.y) // 纸的底边在底部固定栏上面
  expect(paper.height).toBeGreaterThan(600) // 以前是 4:3，这个宽度下只有 520 左右

  // 在题目上滚轮：页面已经到底了，题目不会被推到标签栏下面去
  await page.mouse.move(question.x + 20, question.y + 10)
  await page.mouse.wheel(0, 600)
  await page.waitForTimeout(300)
  expect(Math.round((await prompt.boundingBox())!.y)).toBe(Math.round(question.y))
  expect(await shotAll(page, '02-practice-fit')).toEqual([])
})

test('时间条：悬停看一段的详情，点一下去学那个单元', async ({ page }) => {
  await openLesson(page)
  const segment = page.getByRole('button', { name: /^第 4 单元 区间再现/ })
  await segment.hover()
  await expect(page.getByRole('status').filter({ hasText: '视频 1:55:30–2:21:40 · 26 分钟' })).toBeVisible()
  await segment.click()
  await expect(page.getByRole('heading', { name: '区间再现', level: 1 })).toBeVisible()
  await expect(page).toHaveURL(/unit=4/)
})

test('看老师原话：点页边时间戳 → 视频从那一刻播放 → 回到原来的单元', async ({ page }) => {
  await openLesson(page)
  await gotoUnit(page, 3, '分部积分法')

  await page.getByRole('button', { name: /从 1:12:04 开始播放/ }).click()
  await expect(page).toHaveURL(/view=video&t=4324/)
  await expect(page.getByText(/1:12:0\d \/ 3:42:10/)).toBeVisible()
  // 字幕按单元分组，当前这一句跟随高亮
  await expect(page.locator('.line.on')).toContainText('分部积分公式')
  await shot(page, '02-video-desktop')

  // 搜索字幕并跳到命中的句子
  await page.getByRole('searchbox', { name: '搜索字幕' }).fill('华里士')
  await expect(page.getByText(/^1\/\d+$/)).toBeVisible()
  await page.getByRole('button', { name: '下一处' }).click()
  await expect(page.getByText(/2:5\d:\d\d \/ 3:42:10/)).toBeVisible()

  await page.getByRole('button', { name: '回到第 3 单元' }).click()
  await expect(page.getByRole('heading', { name: '分部积分法', level: 1 })).toBeVisible()
  await expect(page).not.toHaveURL(/view=video/)
})

test('视频视图：键盘和倍速', async ({ page }) => {
  await openLesson(page)
  await viewTab(page, '视频').click()
  await expect(page.getByText(/\/ 3:42:10/)).toBeVisible()
  const video = page.locator('video')
  await video.evaluate(
    (v: HTMLVideoElement) =>
      new Promise((resolve) => (v.readyState >= 1 ? resolve(0) : v.addEventListener('loadedmetadata', () => resolve(0)))),
  )

  const time = () => video.evaluate((v: HTMLVideoElement) => Math.round(v.currentTime))
  // 点了“视频”以后，焦点到了播放器上，方向键是快进快退而不是把视图切回去
  await expect(page.locator('.player')).toBeFocused()
  const before = await time()
  await page.keyboard.press('ArrowRight')
  expect(await time()).toBe(before + 10)
  await page.keyboard.press('ArrowLeft')
  expect(await time()).toBe(before)

  await page.keyboard.press('>')
  await expect(page.getByRole('button', { name: '倍速 1.25×' })).toBeVisible()
  await page.getByRole('button', { name: /倍速/ }).click()
  await page.getByRole('menuitem', { name: '4×' }).click()
  expect(await video.evaluate((v: HTMLVideoElement) => v.playbackRate)).toBe(4)

  await page.keyboard.press('c')
  await expect(page.getByRole('button', { name: '字幕' })).toHaveAttribute('aria-pressed', 'false')
  expect(await shotAll(page, '02-video')).toEqual([])

  await viewTab(page, '学习').click()
  await expect(page.getByRole('tablist', { name: '单元内容' })).toBeVisible()
})

test('并排：视频和字幕、单元同时在屏幕上；单元跟着视频走，自己换单元视频也跟过去', async ({ page }) => {
  await openLesson(page)
  await gotoUnit(page, 3, '分部积分法')
  await viewTab(page, '并排').click()
  await expect(page).toHaveURL(/view=split/)
  const clock = page.locator('.player .time')
  /** 播放器上显示的当前时间（秒） */
  const playing = async () =>
    (await clock.innerText()).split(' / ')[0]!.split(':').reduce((total, part) => total * 60 + Number(part), 0)
  const UNIT3 = [1 * 3600 + 11 * 60 + 50, 1 * 3600 + 52 * 60 + 15] // 第 3 单元 1:11:50–1:52:15
  // 视频停在这个单元里（上次停在别处就从这个单元开头放）；视频、字幕、单元内容同时在屏幕上
  await expect.poll(playing).toBeGreaterThanOrEqual(UNIT3[0]!)
  expect(await playing()).toBeLessThan(UNIT3[1]!)
  await expect(page.locator('video')).toBeInViewport()
  await expect(page.getByRole('region', { name: '字幕' })).toBeInViewport()
  await expect(page.getByRole('heading', { name: '分部积分法', level: 1 })).toBeInViewport()
  await expect(page.getByRole('region', { name: '讲解' }).getByText('分部积分公式')).toBeInViewport()

  // 点页边的时间戳：留在并排，视频跳到那一刻
  await page.getByRole('button', { name: /从 1:12:04 开始播放/ }).click()
  await expect(clock).toHaveText(/^1:12:0\d \/ 3:42:10$/)
  await expect(page).toHaveURL(/view=split/)

  // 焦点不在视频那一栏时，← → 是单元的翻页，不是快进快退
  await page.locator('h1').click()
  await page.keyboard.press('ArrowRight')
  await expectOn(unitTab(page, '老师的重点'))
  await expect(clock).toHaveText(/^1:12:\d\d \/ 3:42:10$/)

  // 视频播进别的单元（这里点字幕里的单元标题跳过去）：单元跟着换
  await page.getByRole('region', { name: '字幕' }).getByRole('button', { name: /^4\s*区间再现/ }).click()
  await expect(page.getByRole('heading', { name: '区间再现', level: 1 })).toBeVisible()
  await expect(page).toHaveURL(/unit=4/)
  await expect(page).toHaveURL(/view=split/)

  // 自己换单元：视频跳到那个单元的开头
  await page.locator('video').evaluate((v: HTMLVideoElement) => v.pause())
  await page.getByRole('button', { name: /第 4\/8 单元/ }).click()
  await page.getByRole('dialog').getByRole('button', { name: /三角代换/ }).click()
  await expect(page.getByRole('heading', { name: '三角代换', level: 1 })).toBeVisible()
  await expect(clock).toHaveText(/^33:4\d \/ 3:42:10$/)
  expect(await shotAll(page, '02-split')).toEqual([])

  // 下次打开这节课还是并排，地址里的单元说了算
  await page.goto(`${new URL(page.url()).pathname}?unit=3`)
  await expect(page).toHaveURL(/view=split/)
  await expect(page.getByRole('heading', { name: '分部积分法', level: 1 })).toBeVisible()
  await expect.poll(playing).toBeGreaterThanOrEqual(UNIT3[0]!) // 视频上次停在第 2 单元：从第 3 单元开头放
  expect(await playing()).toBeLessThan(UNIT3[1]!)

  await viewTab(page, '学习').click()
  await expect(page).not.toHaveURL(/view=/)
  await expect(page.locator('video')).toBeHidden()
})

test('并排：字幕跟着播放滚，单元不被带着滚；讲到哪块讲解，那一块标“正在讲”并滚过去', async ({ page }) => {
  await openLesson(page)
  await page.goto(`${new URL(page.url()).pathname}?unit=3&view=split&t=4310`) // 第 3 单元开头 1:11:50
  const knowledge = page.getByRole('region', { name: '讲解' })
  await expect(knowledge.getByText('分部积分公式')).toBeVisible()
  // 示例单元很短，页面几乎滚不动；接一段空白当作内容很长的单元（真实的 408 单元就是这样）
  await page.evaluate(() => {
    const filler = document.createElement('div')
    filler.style.height = '2000px'
    document.querySelector('main.main')!.append(filler)
    window.scrollTo({ top: 0 })
  })
  const video = page.locator('video')
  await video.evaluate(
    (v: HTMLVideoElement) =>
      new Promise((resolve) => (v.readyState >= 1 ? resolve(0) : v.addEventListener('loadedmetadata', () => resolve(0)))),
  )
  const playTo = async (seconds: number) => {
    await video.evaluate((v: HTMLVideoElement, at) => {
      v.pause()
      v.currentTime = at
    }, seconds)
    await page.waitForTimeout(400)
  }
  const scrollY = () => page.evaluate(() => Math.round(window.scrollY))

  // 字幕换了几句，还在讲第一块讲解：字幕列表自己滚，页面一点没动（以前每换一句页面就往下滚一截）
  for (const seconds of [4318, 4330, 4400]) await playTo(seconds)
  await expect(page.locator('.line.on')).toContainText('分部积分公式')
  expect(await scrollY()).toBe(0)
  await expect(knowledge.locator('.block').first().getByText('正在讲')).toBeVisible()

  // 竖屏（视频钉在顶上，下面地方少）讲到第二条：它标上“正在讲”，页面滚到它在标签栏下面
  await page.setViewportSize({ width: 820, height: 1180 })
  await page.waitForTimeout(400)
  await playTo(4545) // 1:15:45，第二块讲解从 1:15:40 讲起
  const second = knowledge.locator('.block').nth(1)
  await expect(second.getByText('正在讲')).toBeVisible()
  await expect(knowledge.getByText('正在讲')).toHaveCount(1)
  await expect.poll(scrollY).toBeGreaterThan(0)
  /** 第二条的上沿离吸顶的标签栏下沿有多远 */
  const gap = async () => {
    const tabs = (await page.getByRole('tablist', { name: '单元内容' }).boundingBox())!
    return Math.round((await second.boundingBox())!.y - (tabs.y + tabs.height))
  }
  await expect.poll(gap).toBeLessThan(80)
  expect(await gap()).toBeGreaterThanOrEqual(0) // 没被标签栏盖住
  await shot(page, '02-split-speaking-tablet-portrait')

  await viewTab(page, '学习').click()
})

test('课程库“继续学习”：1 次点击回到上次的单元', async ({ page }) => {
  await loginAsAdmin(page.request)
  await page.goto('/')
  await expect(page.getByRole('heading', { name: '继续学习' })).toBeVisible()
  const card = page.getByRole('link', { name: /第12讲：定积分的换元法与分部积分法/ })
  await expect(card).toContainText(/第 \d\/8 单元 · 预计还要/)
  expect(await shotAll(page, '02-library')).toEqual([])
  await card.click()
  await expect(page).toHaveURL(/\/lessons\/\d+/)
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
})

test('搜索：标题和方法名', async ({ page }) => {
  await loginAsAdmin(page.request)
  await page.goto('/')
  await page.getByRole('searchbox', { name: /搜索课程/ }).fill('华里士')
  await expect(page).toHaveURL(/q=/)
  const hit = page.getByRole('link', { name: /华里士公式/ })
  await expect(hit).toBeVisible()
  await hit.click()
  await expect(page.getByRole('heading', { name: '华里士公式', level: 1 })).toBeVisible()
})

test('课时改名、手机上的课时页', async ({ page }) => {
  await loginAsAdmin(page.request)
  await page.goto('/')
  await courseCover(page).click()
  await page.getByRole('button', { name: /第12讲.*的更多操作/ }).click()
  await page.getByRole('menuitem', { name: '重命名' }).click()
  const input = page.getByRole('textbox', { name: '课时标题' })
  await input.fill('第12讲：换元法与分部积分法')
  await input.press('Enter')
  await expect(page.getByRole('link', { name: '第12讲：换元法与分部积分法' })).toBeVisible()

  await page.getByRole('link', { name: /第12讲/ }).click()
  await gotoUnit(page, 3, '分部积分法')
  expect(await shotAll(page, '02-lesson-unit3')).toEqual([])

  // 手机：单元列表收进“第 3/8 单元 ▾”，底部固定栏给出下一步
  await page.setViewportSize({ width: 390, height: 844 })
  await page.getByRole('button', { name: /第 3\/8 单元/ }).click()
  const picker = page.getByRole('dialog', { name: '8 个单元' })
  await expect(picker).toBeVisible()
  await picker.getByRole('button', { name: /区间再现/ }).click()
  await expect(page.getByRole('heading', { name: '区间再现', level: 1 })).toBeVisible()
  await page.getByRole('button', { name: '老师的重点 ›' }).click()
  await expectOn(unitTab(page, '老师的重点'))
  await page.getByRole('button', { name: '‹ 讲解' }).click()
  await expectOn(unitTab(page, /^讲解/))
  await unitTab(page, '做一题').click()
  await page.getByRole('button', { name: '看例题和重点' }).click()
  await expect(page.getByRole('region', { name: '做一题' }).getByText('相加', { exact: true })).toBeVisible()
  await shot(page, '02-practice-phone')
})
