import { execFileSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'

import { expect, type Page, test } from '@playwright/test'

import { admin, member } from './account'
import { confirmSubmit, loginAsAdmin, shot, shotAll } from './helpers'

test.describe.configure({ mode: 'serial' })

// 假的模型服务（server/tests/fake_llm.py），由 e2e/serve.mjs 一起启动
const LLM = 'http://127.0.0.1:9398'
const server = fileURLToPath(new URL('../../server', import.meta.url))
const dataDir = fileURLToPath(new URL('../../.data/e2e', import.meta.url))
const cache = fileURLToPath(new URL('../../.data/cache', import.meta.url))
const python =
  process.platform === 'win32' ? `${server}/.venv/Scripts/python.exe` : `${server}/.venv/bin/python`

/** 改假模型的行为：每次调用拖多久、要不要报限流…… */
async function control(page: Page, body: Record<string, unknown>) {
  const response = await page.request.post(`${LLM}/__control`, { data: body })
  expect(response.ok()).toBeTruthy()
}

async function courseOf(page: Page, courseName: string): Promise<{ courseId: number; lessonId: number }> {
  const courses = await (await page.request.get('/api/courses')).json()
  const course = courses.find((c: { name: string }) => c.name === courseName)
  const detail = await (await page.request.get(`/api/courses/${course.id}`)).json()
  return { courseId: course.id, lessonId: detail.lessons[0].id }
}
const lessonOf = async (page: Page, courseName: string) => (await courseOf(page, courseName)).lessonId

const unitTab = (page: Page, name: string | RegExp) =>
  page.getByRole('tablist', { name: '单元内容' }).getByRole('tab', { name })
const number = (page: Page, name: string) => page.getByRole('spinbutton', { name, exact: true })

test('课程库提醒管理员 → 设置：填三项，测试并保存', async ({ page }) => {
  await loginAsAdmin(page.request)
  await page.goto('/')
  await expect(page.getByText('还没有配置模型，视频只会识别字幕，不会整理成单元')).toBeVisible()
  await page.getByRole('link', { name: '去设置' }).click()
  await expect(page).toHaveURL(/\/settings\/model$/)
  await expect(page.getByRole('heading', { name: '设置', level: 1 })).toBeVisible()
  expect(await shotAll(page, '04-settings-model-empty')).toEqual([])

  // 密钥不对：直接说原因，什么都不保存
  await page.getByLabel('地址').fill(LLM)
  await page.getByLabel('模型', { exact: true }).fill('claude-fake')
  await page.getByLabel('密钥').fill('bad-key')
  await page.getByRole('button', { name: '测试并保存' }).click()
  await expect(page.getByText('密钥无效')).toBeVisible()

  await page.getByLabel('密钥').fill('sk-e2e-0123456789')
  await page.getByRole('button', { name: '测试并保存' }).click()
  await expect(page.getByText('已连接 · Anthropic 协议 · 支持图片 · 支持提示缓存')).toBeVisible()
  // 密钥只显示后 4 位
  await expect(page.getByLabel('密钥')).toHaveValue('')
  await expect(page.getByLabel('密钥')).toHaveAttribute('placeholder', /6789/)
  await shot(page, '04-settings-model-connected-desktop')

  // 课程库的提醒消失了
  await page.goto('/')
  await expect(page.getByRole('heading', { name: '课程', level: 1 })).toBeVisible()
  await expect(page.getByText('还没有配置模型')).toHaveCount(0)
})

test('自动重试和高级参数：改了就存', async ({ page }) => {
  await loginAsAdmin(page.request)
  await page.goto('/settings/model')
  const retry = page.getByRole('switch', { name: '中断后自动重试' })
  await expect(retry).toBeChecked()
  await retry.click()
  await expect(retry).not.toBeChecked()
  await retry.click()

  await page.getByText('高级', { exact: true }).click()
  const gradeEffort = page.getByRole('tablist', { name: '批改的推理强度' })
  await gradeEffort.getByRole('tab', { name: '中' }).click()
  for (const [name, field, value] of [
    ['输入', 'price_input', '15'],
    ['输出', 'price_output', '75'],
    ['缓存写入', 'price_cache_write', '18.75'],
    ['缓存读取', 'price_cache_read', '1.5'],
  ] as const) {
    const saved = page.waitForResponse(
      (r) => r.request().method() === 'PUT' && (r.request().postData() ?? '').includes(field),
    )
    await number(page, name).fill(value)
    await number(page, name).press('Enter')
    expect((await saved).status()).toBe(200)
  }
  // 填得不对（超出范围）：恢复原值，不保存
  await number(page, '单次最大输出').fill('5')
  await number(page, '单次最大输出').press('Enter')
  await expect(number(page, '单次最大输出')).toHaveValue('8000')
  // 同时整理几节课：最多 20
  await number(page, '同时整理几节课').fill('3')
  await number(page, '同时整理几节课').press('Enter')
  await expect(number(page, '同时整理几节课')).toHaveValue('3')

  await page.reload()
  await expect(page.getByText('已连接 · Anthropic 协议')).toBeVisible()
  await page.getByText('高级', { exact: true }).click()
  await expect(gradeEffort.getByRole('tab', { name: '中' })).toHaveAttribute('aria-selected', 'true')
  await expect(number(page, '输入')).toHaveValue('15')
  await expect(number(page, '缓存读取')).toHaveValue('1.5')
  await expect(number(page, '同时整理几节课')).toHaveValue('3')
  expect(await shotAll(page, '04-settings-model-advanced')).toEqual([])

  // 把批改的推理强度、同时整理几节课改回默认
  await gradeEffort.getByRole('tab', { name: '低' }).click()
  const back = page.waitForResponse((r) => r.request().method() === 'PUT' && (r.request().postData() ?? '').includes('prepare_parallel'))
  await number(page, '同时整理几节课').fill('1')
  await number(page, '同时整理几节课').press('Enter')
  expect((await back).status()).toBe(200)
})

test('备用模型：添加（另一种协议）、调先后、修改、删除', async ({ page }) => {
  await loginAsAdmin(page.request)
  await page.goto('/settings/model')
  const section = page.getByRole('region', { name: '备用模型' })
  await expect(section.getByText('按顺序换下面的模型')).toBeVisible()

  // 地址默认和主模型一样；没通过测试不保存
  await section.getByRole('button', { name: '添加' }).click()
  const form = section.locator('form')
  await expect(form.getByLabel('地址')).toHaveValue(LLM)
  await form.getByLabel('模型', { exact: true }).fill('missing-model')
  await form.getByLabel('密钥').fill('sk-e2e-0123456789')
  await form.getByRole('button', { name: '测试并保存' }).click()
  await expect(form.getByText('没有这个模型')).toBeVisible()
  await form.getByLabel('模型', { exact: true }).fill('gpt-fake')
  await form.getByRole('button', { name: '测试并保存' }).click()
  await expect(section.getByRole('listitem').filter({ hasText: 'gpt-fake' })).toContainText('OpenAI 兼容协议')

  await section.getByRole('button', { name: '添加' }).click()
  await form.getByLabel('模型', { exact: true }).fill('claude-fake')
  await form.getByLabel('密钥').fill('sk-e2e-0123456789')
  await form.getByRole('button', { name: '测试并保存' }).click()
  const items = section.getByRole('listitem')
  await expect(items).toHaveCount(2)
  expect(await shotAll(page, '04-settings-backups')).toEqual([])

  // 调先后：刷新以后还是这个顺序
  await section.getByRole('button', { name: '把 claude-fake 往前移' }).click()
  await expect(items.first()).toContainText('claude-fake')
  await page.reload()
  await expect(items.first()).toContainText('claude-fake')

  // 修改：密钥留空沿用
  await items.first().getByRole('button', { name: '修改' }).click()
  await expect(form.getByLabel('密钥')).toHaveAttribute('placeholder', /6789/)
  await form.getByLabel('模型', { exact: true }).fill('claude-fake-2')
  await form.getByRole('button', { name: '测试并保存' }).click()
  await expect(items.first()).toContainText('claude-fake-2')

  // 删掉（后面的走查要主模型自己出错，不能有人接手）
  for (const name of ['claude-fake-2', 'gpt-fake']) {
    await items.filter({ hasText: name }).getByRole('button', { name: '删除' }).click()
    await expect(items.filter({ hasText: name })).toHaveCount(0)
  }
})

test('没配置模型时提交的作答，配置后自动批改', async ({ page }) => {
  await loginAsAdmin(page.request)
  const lessonId = await lessonOf(page, '高等数学·基础（示例）')
  // 第 1 单元：打字作答，判对
  await page.goto(`/lessons/${lessonId}?unit=1`)
  await unitTab(page, '做一题').click()
  await expect(page.getByText('方法和结果都对。')).toBeVisible()
  await expect(page.getByRole('button', { name: '参考解答' })).toBeVisible()
  await shot(page, '04-graded-correct-desktop')
  // 第 2 单元：手写两页，判半对；不自动进错题本，自己决定加进去
  await page.goto(`/lessons/${lessonId}?unit=2`)
  await unitTab(page, '做一题').click()
  await expect(page.getByText('方法对，最后一步算错了（看了 2 张图）。')).toBeVisible()
  await expect(page.getByText('已加入错题本')).toHaveCount(0)
  await page.getByRole('button', { name: '加入错题本' }).click()
  await expect(page.getByText('已加入错题本 · 三角代换').first()).toBeVisible()
  await expect(page.getByRole('button', { name: '移出错题本' })).toBeVisible()
  await expect(page.getByText('把最后一步重算一遍。')).toBeVisible()
  expect(await shotAll(page, '04-graded-partial')).toEqual([])
  // 参考解答：提交过才给
  await page.getByRole('button', { name: '参考解答' }).click()
  await expect(page.locator('.solution')).toBeVisible()
})

test('新课时：划分单元 → 一个个单元整理出来，好一个能学一个', async ({ page }) => {
  await loginAsAdmin(page.request)
  await control(page, { delay: 4 })
  const output = execFileSync(
    python,
    ['-m', 'westudy.cli', 'sample', '--data', dataDir, '--email', admin.email, '--unprepared', '--video', `${cache}/sample.mp4`],
    { cwd: server, encoding: 'utf8' },
  )
  const lessonId = Number(/\/lessons\/(\d+)/.exec(output)![1])
  await page.goto(`/lessons/${lessonId}`)
  // 还没有任何单元：显示走到了哪一步
  await expect(page.getByRole('heading', { name: '正在整理这节课' })).toBeVisible()
  await expect(page.getByText('视频处理完成')).toBeVisible()
  await expect(page.getByText('字幕识别完成')).toBeVisible()
  await expect(page.getByText('划分单元……')).toBeVisible()
  await shot(page, '04-preparing-split-desktop')
  // 单元划分出来了，还没有一个整理好
  await expect(page.getByText('整理单元 0/3')).toBeVisible({ timeout: 20_000 })
  // 第 1 单元好了就能开始学；其余的还在整理
  await expect(page.getByRole('heading', { name: '第甲部分', level: 1 })).toBeVisible({ timeout: 20_000 })
  await expect(page.getByText(/整理 [12]\/3/).first()).toBeVisible()
  await expect(page.getByText('第甲部分的要点')).toBeVisible()
  await shot(page, '04-preparing-units-desktop')
  // 全部整理完
  await expect(page.getByText(/整理 \d\/3/)).toHaveCount(0, { timeout: 40_000 })
  await expect(page.getByRole('navigation', { name: '单元' }).getByRole('button')).toHaveCount(3)
  await control(page, { delay: 0 })

  // 新版讲义：课时概要、单元的重点 / 了解；先讲解（先弄清楚的词、讲细一点、记住），再老师的重点
  await page.reload()
  await expect(page.getByText('这节课讲三部分，第甲部分是重点，第乙部分了解即可。')).toBeVisible()
  const rail = page.getByRole('navigation', { name: '单元' })
  await expect(rail.getByRole('button', { name: /第甲部分重点/ })).toBeVisible()
  await expect(rail.getByRole('button', { name: /第乙部分了解/ })).toBeVisible()
  const explain = page.getByRole('region', { name: '讲解' })
  await expect(explain.getByText('先弄清楚几个词')).toBeVisible()
  await expect(explain.getByText('原函数', { exact: true })).toBeVisible()
  await expect(explain.getByText('推导：对')).toBeHidden()
  await explain.getByText('讲细一点').click()
  await expect(explain.getByText('推导：对')).toBeVisible()
  await expect(explain.getByRole('region', { name: '记住' }).getByText('先找原函数，再代上下限。')).toBeVisible()
  expect(await shotAll(page, '04-new-format-explain')).toEqual([])
  await unitTab(page, '老师的重点').click()
  const points = page.getByRole('region', { name: '老师的重点' })
  await expect(points.getByText('考点')).toBeVisible()
  await expect(points.getByText('第甲部分这类题每年都考。')).toBeVisible()
  await expect(points.getByText('反常积分的部分了解即可。')).toBeVisible()
  expect(await shotAll(page, '04-new-format-points')).toEqual([])

  // 课程页上这个课时是“未开始”
  const { courseId } = await courseOf(page, '高等数学·强化（示例）')
  await page.goto(`/courses/${courseId}`)
  await expect(page.getByText('未开始')).toBeVisible()
})

test('做题：提交 → 批改中 → 判定、评价、下一步；人在别的单元时有提醒', async ({ page }) => {
  await loginAsAdmin(page.request)
  const lessonId = await lessonOf(page, '高等数学·强化（示例）')
  await control(page, { delay: 2 })
  await page.goto(`/lessons/${lessonId}?unit=1`)
  await unitTab(page, '做一题').click()
  await page.getByRole('tablist', { name: '作答方式' }).getByRole('tab', { name: '打字' }).click()
  await page.getByRole('textbox', { name: '解答' }).fill('我觉得这里应该是错的')
  await page.getByRole('button', { name: '提交' }).click()
  await confirmSubmit(page)
  await expect(page.getByText('批改中，可以先去下一单元')).toBeVisible()
  await shot(page, '04-grading-desktop')
  // 留在这一页：结果直接出现
  await expect(page.getByText('方法不对：你把上下限代反了。')).toBeVisible({ timeout: 15_000 })
  await expect(page.getByText('回看知识点，再算一遍。')).toBeVisible()
  await page.getByRole('button', { name: '加入错题本' }).click()
  await expect(page.getByText('已加入错题本 · 方法甲').first()).toBeVisible()
  expect(await shotAll(page, '04-graded-wrong')).toEqual([])

  // 第 2 单元提交后马上去第 3 单元：批改完弹出提醒
  await page.goto(`/lessons/${lessonId}?unit=2`)
  await unitTab(page, '做一题').click()
  await page.getByRole('textbox', { name: '解答' }).fill('做对了一半')
  await page.getByRole('button', { name: '提交' }).click()
  await confirmSubmit(page)
  await expect(page.getByText('批改中，可以先去下一单元')).toBeVisible()
  await page.getByRole('button', { name: /下一单元：第丙部分/ }).click()
  await expect(page.getByRole('heading', { name: '第丙部分', level: 1 })).toBeVisible()
  await expect(page.getByText('第 2 单元的题已批改：半对')).toBeVisible({ timeout: 15_000 })
  await shot(page, '04-graded-toast-desktop')
  await page.getByRole('button', { name: '去看看' }).click()
  await expect(page).toHaveURL(/unit=2/)
  await expect(page.getByText('方法对，最后一步算错了')).toBeVisible()
  await page.getByRole('button', { name: '加入错题本' }).click()
  await expect(page.getByText('已加入错题本 · 方法乙').first()).toBeVisible()
  await control(page, { delay: 0 })
})

test('没有练习题的单元（从旧系统搬来的）：翻到“做一题”时现出一道', async ({ page }) => {
  await loginAsAdmin(page.request)
  const lessonId = await lessonOf(page, '高等数学·强化（示例）')
  // 把第 3 单元变成“没有题”的样子
  const script = [
    'import sys',
    'from sqlalchemy import delete, select',
    'from westudy.db import session_scope',
    'from westudy.models import PracticeItem, Unit',
    'with session_scope() as db:',
    '    units = db.scalars(select(Unit).where(Unit.lesson_id == int(sys.argv[1])).order_by(Unit.idx)).all()',
    '    db.execute(delete(PracticeItem).where(PracticeItem.unit_id == units[2].id))',
  ].join('\n')
  execFileSync(python, ['-c', script, String(lessonId)], { cwd: server, env: { ...process.env, WESTUDY_DATA: dataDir } })

  await control(page, { delay: 2 })
  await page.goto(`/lessons/${lessonId}?unit=3`)
  await expect(page.getByRole('heading', { name: '第丙部分', level: 1 })).toBeVisible()
  await unitTab(page, '做一题').click()
  await expect(page.getByText('正在给这个单元出题')).toBeVisible()
  await shot(page, '04-unit-practice-generating-desktop')
  // 出好了：和整理时出的题一样做
  await expect(page.getByText(/做一题：计算/)).toBeVisible({ timeout: 20_000 })
  await expect(page.getByRole('textbox', { name: '解答' })).toBeVisible()
  await expect(page.getByText('正在给这个单元出题')).toHaveCount(0)
  expect(await shotAll(page, '04-unit-practice-ready')).toEqual([])
  // 再进来还是这道，不会重新出
  await page.reload()
  await expect(page.getByText(/做一题：计算/)).toBeVisible()
  await control(page, { delay: 0 })
})

test('从头重新整理：旧单元照常能学 → 内容已更新 · 切换', async ({ page }) => {
  await loginAsAdmin(page.request)
  const lessonId = await lessonOf(page, '高等数学·强化（示例）')
  await control(page, { delay: 1, units: 2 })
  await page.goto(`/lessons/${lessonId}?unit=1`)
  await page.getByRole('button', { name: '课时的更多操作' }).click()
  await page.getByRole('menuitem', { name: '从头重新整理' }).click()
  await expect(page.getByText('正在重新整理，整理好之前照常能学')).toBeVisible()
  // 新内容出来之前：旧的 3 个单元都在，顶部一行显示进度
  await expect(page.getByRole('navigation', { name: '单元' }).getByRole('button')).toHaveCount(3)
  await expect(page.getByText(/划分单元|整理 \d\/2/).first()).toBeVisible()
  await shot(page, '04-reprepare-running-desktop')
  await expect(page.getByText('内容已更新')).toBeVisible({ timeout: 30_000 })
  await expect(page.getByRole('navigation', { name: '单元' }).getByRole('button')).toHaveCount(3)
  await shot(page, '04-reprepare-done-desktop')
  await page.getByRole('button', { name: '切换' }).click()
  await expect(page.getByRole('navigation', { name: '单元' }).getByRole('button')).toHaveCount(2)
  await expect(page.getByText('内容已更新')).toHaveCount(0)
  await control(page, { delay: 0, units: 3 })
})

test('限流时整理中断：说明原因，点「继续」接着做', async ({ page }) => {
  await loginAsAdmin(page.request)
  const lessonId = await lessonOf(page, '高等数学·强化（示例）')
  // 划分单元和第 1 个单元成功，之后一直限流
  await control(page, { fail: 'quota', fail_after: 2 })
  await page.goto(`/lessons/${lessonId}`)
  await page.getByRole('button', { name: '课时的更多操作' }).click()
  await page.getByRole('menuitem', { name: '从头重新整理' }).click()
  await expect(page.getByText('整理中断：额度不足或限流 · 10 分钟后自动重试')).toBeVisible({ timeout: 30_000 })
  await shot(page, '04-interrupted-lesson-desktop')
  // 课程页的课时行上也是同一句话
  await page.getByRole('link', { name: /高等数学·强化/ }).click()
  await expect(page.getByText('整理中断：额度不足或限流 · 10 分钟后自动重试')).toBeVisible()
  expect(await shotAll(page, '04-interrupted-course')).toEqual([])

  await control(page, { fail: '' })
  await page.getByRole('button', { name: '继续', exact: true }).click()
  await expect(page.getByText('整理中断')).toHaveCount(0, { timeout: 30_000 })
  await expect(page.getByText(/已学 \d\/\d|未开始|已学完/).first()).toBeVisible({ timeout: 30_000 })
})

test('随时提问：选中一段 → 「问」→ 回答，可以追问；问过的单元有“问过 n 次”', async ({ page }) => {
  await loginAsAdmin(page.request)
  const lessonId = await lessonOf(page, '高等数学·基础（示例）')
  const lesson = await (await page.request.get(`/api/lessons/${lessonId}`)).json()
  const unitId: number = lesson.units[0].id
  await page.goto(`/lessons/${lessonId}?unit=1`)
  await unitTab(page, /讲解/).click()
  const chip = page.getByRole('button', { name: '问', exact: true })
  await expect(chip).toHaveCount(0) // 平时什么都不显示

  // 选中一段带公式的讲解
  const paragraph = page.locator('.rich:visible').filter({ has: page.locator('.katex') }).first()
  await paragraph.evaluate((element) => {
    const range = document.createRange()
    range.selectNodeContents(element)
    document.getSelection()!.removeAllRanges()
    document.getSelection()!.addRange(range)
  })
  await expect(chip).toBeVisible()
  await shot(page, '04-ask-chip-desktop')
  await chip.click()
  const sheet = page.getByRole('dialog', { name: '提问' })
  await expect(sheet.getByRole('button', { name: '不带这段' })).toBeVisible()
  // 选中的内容很长、问题打得很长，输入框也不超出面板，字在框里换行（iPad 上曾经打到屏幕外面去）
  const input = sheet.getByRole('textbox', { name: '问题' })
  await input.fill('这一步为什么可以这样换元'.repeat(12))
  const panel = (await sheet.boundingBox())!
  const field = (await input.boundingBox())!
  expect(field.x + field.width).toBeLessThanOrEqual(panel.x + panel.width + 1)
  expect(await input.evaluate((element) => element.scrollWidth - element.clientWidth)).toBeLessThanOrEqual(1)
  await sheet.getByRole('button', { name: '举个例子' }).click()
  await expect(sheet.getByText(/：举个例子——举个例子/)).toBeVisible({ timeout: 15_000 })
  // 公式按 LaTeX 发出去
  const asked = await (await page.request.get(`/api/units/${unitId}/questions`)).json()
  expect(asked[0].quote).toContain('$')

  // 追问：回车发出去，带上前面的问答
  await sheet.getByRole('textbox', { name: '问题' }).fill('为什么')
  await sheet.getByRole('textbox', { name: '问题' }).press('Enter')
  await expect(sheet.getByText(/接着上面说/)).toBeVisible({ timeout: 15_000 })
  expect(await shotAll(page, '04-ask-sheet')).toEqual([])
  await sheet.getByRole('button', { name: '关闭' }).click()

  // 问过的单元：标题下面“问过 2 次”，点开还是这些问答
  await page.getByRole('button', { name: '问过 2 次' }).click()
  await expect(page.getByRole('dialog', { name: '提问' }).getByText(/接着上面说/)).toBeVisible()
})

test('用量：缓存命中率、按天的柱子、按用途和按课程', async ({ page }) => {
  await loginAsAdmin(page.request)
  await page.goto('/settings')
  await page.getByRole('tablist', { name: '设置分区' }).getByRole('tab', { name: '用量' }).click()
  await expect(page).toHaveURL(/\/settings\/usage$/)
  await expect(page.getByText('缓存命中')).toBeVisible()
  // 用 Anthropic 协议整理完一节课：缓存命中率大于 0
  const hit = await page.locator('.total', { hasText: '缓存命中' }).locator('dd').innerText()
  expect(Number.parseInt(hit)).toBeGreaterThan(0)
  await expect(page.getByText('按你填写的价格估算')).toBeVisible()
  await expect(page.getByText(/约 ¥\d/)).toBeVisible()
  await expect(page.getByText(/整理 \d+%/)).toBeVisible()
  await expect(page.getByText(/批改 \d+%/)).toBeVisible()
  await expect(page.getByText(/高等数学·强化（示例） \d+%/)).toBeVisible()
  await expect(page.getByRole('img', { name: '每天的 token 用量' })).toBeVisible()
  expect(await shotAll(page, '04-settings-usage')).toEqual([])

  await page.getByRole('tablist', { name: '时间范围' }).getByRole('tab', { name: '近 30 天' }).click()
  await expect(page).toHaveURL(/range=30d/)
  await expect(page.getByText('缓存命中')).toBeVisible()
  await page.reload()
  await expect(page.getByRole('tablist', { name: '时间范围' }).getByRole('tab', { name: '近 30 天' })).toHaveAttribute(
    'aria-selected',
    'true',
  )
})

test('本地模型和账号分区；普通成员只看得到账号', async ({ page, browser }) => {
  await loginAsAdmin(page.request)
  await page.goto('/settings/local-models')
  await expect(page.getByText('语音识别', { exact: false }).first()).toBeVisible()
  await expect(page.getByText('模型放在')).toBeVisible()
  await expect(page.getByText(/剩余 [\d.]+ GB/)).toBeVisible()
  expect(await shotAll(page, '04-settings-local-models')).toEqual([])

  await page.goto('/settings/account')
  await expect(page.getByLabel('名字')).toHaveValue(admin.name)
  await expect(page.getByText(admin.email)).toBeVisible()
  await page.getByLabel('名字').fill(`${admin.name}（改）`)
  await page.getByRole('button', { name: '保存名字' }).click()
  await expect(page.getByText('名字已更新')).toBeVisible()
  await expect(page.getByRole('complementary').getByText(`${admin.name}（改）`)).toBeVisible()
  await page.getByLabel('名字').fill(admin.name)
  await page.getByRole('button', { name: '保存名字' }).click()
  await expect(page.getByRole('complementary').getByText(admin.name, { exact: true })).toBeVisible()
  // 当前密码不对：改不了
  await page.getByLabel('当前密码').fill('not-my-password')
  await page.getByLabel('新密码').fill('another-long-password')
  await page.getByRole('button', { name: '修改密码' }).click()
  await expect(page.getByText('当前密码不对')).toBeVisible()
  expect(await shotAll(page, '04-settings-account')).toEqual([])

  // 普通成员：没有分区切换，只有账号；直接打开管理分区的地址也只看到账号
  const context = await browser.newContext()
  const guest = await context.newPage()
  const login = await guest.request.post('/api/login', { data: { email: member.email, password: member.password } })
  expect(login.ok()).toBeTruthy()
  await guest.goto('/settings/model')
  await expect(guest.getByLabel('名字')).toHaveValue(member.name)
  await expect(guest.getByRole('tablist', { name: '设置分区' })).toHaveCount(0)
  await expect(guest.getByLabel('地址')).toHaveCount(0)
  await context.close()
})
