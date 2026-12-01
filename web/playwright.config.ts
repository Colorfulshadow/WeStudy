import { defineConfig } from '@playwright/test'

// 端到端走查：起一个真的 WeStudy 服务（独立的、每次清空的测试数据目录），用本机的 Chrome 走一遍用户流程。
// 运行前先 pnpm build，服务直接提供 web/dist。
const PORT = 9399
// 假的模型服务（server/tests/fake_llm.py）用的端口，见 e2e/serve.mjs
const LLM_PORT = 9398

export default defineConfig({
  testDir: './e2e',
  outputDir: './e2e/.output',
  fullyParallel: false,
  workers: 1,
  timeout: 60_000,
  reporter: [['list']],
  use: {
    baseURL: `http://127.0.0.1:${PORT}`,
    channel: 'chrome',
    locale: 'zh-CN',
    viewport: { width: 1280, height: 800 },
    trace: 'retain-on-failure',
  },
  webServer: {
    command: `node e2e/serve.mjs ${PORT} ${LLM_PORT}`,
    url: `http://127.0.0.1:${PORT}/api/health`,
    reuseExistingServer: false,
    timeout: 60_000,
  },
})
