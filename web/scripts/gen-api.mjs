// 由后端的接口描述生成 src/api/schema.d.ts。后端接口变了就跑一次：pnpm gen:api
import { execFileSync } from 'node:child_process'
import { writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

import openapiTS, { astToString } from 'openapi-typescript'

const server = fileURLToPath(new URL('../../server', import.meta.url))
const python =
  process.platform === 'win32' ? `${server}/.venv/Scripts/python.exe` : `${server}/.venv/bin/python`

const json = execFileSync(python, ['-m', 'westudy.cli', 'openapi'], {
  cwd: server,
  encoding: 'utf8',
  maxBuffer: 64 * 1024 * 1024,
})
const ast = await openapiTS(JSON.parse(json))
const out = fileURLToPath(new URL('../src/api/schema.d.ts', import.meta.url))
writeFileSync(out, `// 自动生成，不要手改。重新生成：pnpm gen:api\n\n${astToString(ast)}`)
console.log('已生成 src/api/schema.d.ts')
