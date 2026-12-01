// 给端到端走查起服务：先清空测试数据目录，再启动 WeStudy 和一个假的模型服务。
import { spawn } from 'node:child_process'
import { rmSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

const port = process.argv[2] ?? '9399'
const llmPort = process.argv[3] ?? '9398'
const server = fileURLToPath(new URL('../../server', import.meta.url))
const dataDir = fileURLToPath(new URL('../../.data/e2e', import.meta.url))
const python =
  process.platform === 'win32' ? `${server}/.venv/Scripts/python.exe` : `${server}/.venv/bin/python`

rmSync(dataDir, { recursive: true, force: true })

const children = [
  // 假的模型服务（server/tests/fake_llm.py）：不联网、不花钱，回复是按请求内容算出来的
  spawn(python, ['tests/fake_llm.py', '--port', llmPort], { cwd: server, stdio: 'inherit' }),
  spawn(python, ['-m', 'westudy.cli', 'serve', '--data', dataDir, '--port', port], {
    cwd: server,
    stdio: 'inherit',
  }),
]
const stop = () => children.forEach((child) => child.kill())
for (const signal of ['SIGINT', 'SIGTERM']) process.on(signal, stop)
children[1].on('exit', (code) => {
  stop()
  process.exit(code ?? 0)
})
