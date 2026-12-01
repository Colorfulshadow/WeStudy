// 一次跑完前后端的检查：类型检查、lint、测试、构建。
// 用法：node scripts/check.mjs [web|server]
import { spawnSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'

const root = fileURLToPath(new URL('..', import.meta.url))
const win = process.platform === 'win32'
const venv = `${root}server/.venv/${win ? 'Scripts' : 'bin'}/`

const steps = {
  web: [
    ['类型检查', 'pnpm', ['typecheck']],
    ['lint', 'pnpm', ['lint', '--max-warnings', '0']],
    ['单元测试', 'pnpm', ['test']],
    ['构建', 'pnpm', ['build']],
  ],
  server: [
    ['lint', `${venv}ruff`, ['check', '.']],
    ['格式', `${venv}ruff`, ['format', '--check', '.']],
    ['类型检查', `${venv}mypy`, ['westudy', 'scripts']],
    ['测试', `${venv}python`, ['-m', 'pytest', '-q']],
  ],
}

const only = process.argv[2]
let failed = 0
for (const [part, list] of Object.entries(steps)) {
  if (only && only !== part) continue
  for (const [name, command, args] of list) {
    const started = Date.now()
    const options = { cwd: `${root}${part}`, encoding: 'utf8' }
    // pnpm 在 Windows 上是个 .cmd，要经过命令行解释器才能运行
    const result =
      win && command === 'pnpm'
        ? spawnSync([command, ...args].join(' '), { ...options, shell: true })
        : spawnSync(command, args, options)
    const seconds = ((Date.now() - started) / 1000).toFixed(1)
    const ok = result.status === 0
    console.log(`${ok ? '✓' : '✗'} ${part} ${name}（${seconds}s）`)
    if (!ok) {
      failed += 1
      const output = `${result.stdout ?? ''}${result.stderr ?? ''}`.trim()
      console.log(output.split('\n').slice(-60).join('\n'))
    }
  }
}
process.exit(failed ? 1 : 0)
