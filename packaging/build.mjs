// 做安装包：构建网页 → PyInstaller 打包主程序 → 做这个系统的安装程序。
//   Windows：packaging/out/WeStudy-Setup-x.y.z.exe（要装 Inno Setup 6.3 以上）
//   macOS：  packaging/out/WeStudy-x.y.z-arm64.dmg
// Linux 服务器用 Docker，见 packaging/docker/。
//
// 用法：node packaging/build.mjs [--ffmpeg <文件夹>] [--iscc <ISCC.exe>] [--skip-web] [--skip-installer]
//   --ffmpeg          放 ffmpeg 和 ffprobe 静态版的文件夹（不给就用 PATH 里的）
//   --skip-web        不重新构建网页（用现有的 web/dist）
//   --skip-installer  只要 packaging/out/dist 里那个打包好的文件夹
// 先决条件：web/ 里 pnpm install 过；server/ 里 uv sync 过。
import { spawnSync } from 'node:child_process'
import { existsSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = fileURLToPath(new URL('..', import.meta.url))
const win = process.platform === 'win32'
const mac = process.platform === 'darwin'
if (!win && !mac) {
  console.error('这个脚本只做 Windows 和 macOS 的安装包；Linux 用 packaging/docker/。')
  process.exit(1)
}

const args = process.argv.slice(2)
const flag = (name) => args.includes(name)
const option = (name) => (args.includes(name) ? args[args.indexOf(name) + 1] : undefined)

const out = join(root, 'packaging', 'out')
const source = readFileSync(join(root, 'server', 'westudy', '__init__.py'), 'utf8')
const version = /__version__ = "([^"]+)"/.exec(source)[1]

function run(title, command, commandArgs, options = {}) {
  console.log(`\n== ${title}`)
  const result = spawnSync(command, commandArgs, { stdio: 'inherit', ...options })
  if (result.status !== 0) {
    console.error(`“${title}”没有成功`)
    process.exit(result.status ?? 1)
  }
}

function findIscc() {
  const candidates = [
    option('--iscc'),
    process.env.ISCC,
    join(process.env['ProgramFiles(x86)'] ?? '', 'Inno Setup 6', 'ISCC.exe'),
    join(process.env.ProgramFiles ?? '', 'Inno Setup 6', 'ISCC.exe'),
    join(process.env.LOCALAPPDATA ?? '', 'Programs', 'Inno Setup 6', 'ISCC.exe'),
  ]
  return candidates.find((path) => path && existsSync(path))
}

// 先确认做安装程序的工具在，免得打包了几分钟才发现缺东西
const iscc = win && !flag('--skip-installer') ? findIscc() : undefined
if (win && !flag('--skip-installer') && !iscc) {
  console.error('没有找到 Inno Setup 6（ISCC.exe）。装好后再运行，或者用 --iscc 指出它在哪；')
  console.error('只要打包好的文件夹的话，加 --skip-installer。')
  process.exit(1)
}

if (!flag('--skip-web')) {
  // pnpm 在 Windows 上是个 .cmd，要经过命令行解释器才能运行
  run('构建网页', 'pnpm build', [], { cwd: join(root, 'web'), shell: true })
}

const pyinstaller = join(root, 'server', '.venv', win ? 'Scripts/pyinstaller.exe' : 'bin/pyinstaller')
const ffmpeg = option('--ffmpeg')
run(
  '打包主程序（PyInstaller）',
  pyinstaller,
  [
    join(root, 'packaging', 'westudy.spec'),
    '--noconfirm',
    '--distpath',
    join(out, 'dist'),
    '--workpath',
    join(out, 'work'),
    '--log-level',
    'WARN',
  ],
  {
    cwd: join(root, 'server'),
    env: { ...process.env, ...(ffmpeg ? { WESTUDY_FFMPEG_DIR: ffmpeg } : {}) },
  },
)

if (flag('--skip-installer')) {
  console.log(`\n打包好的程序在 ${join(out, 'dist')}`)
} else if (win) {
  run('做安装程序（Inno Setup）', iscc, [
    `/DAppVersion=${version}`,
    '/Q',
    join(root, 'packaging', 'windows', 'westudy.iss'),
  ])
  console.log(`\n安装程序：${join(out, `WeStudy-Setup-${version}.exe`)}`)
} else {
  run('做 .dmg', 'bash', [join(root, 'packaging', 'macos', 'make-dmg.sh'), version])
}
