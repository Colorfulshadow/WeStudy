# WeStudy

WeStudy 是一套可以在自己电脑上运行的课程学习系统。把课程视频和讲义放进课程库后，可以按单元学习知识点、回看老师讲解的片段、做题并复习错题。网页支持键盘输入、手写和图片作答。

本仓库发布 Windows 安装版 **0.1.0** 对应的应用源码，包括 Vue 前端、FastAPI 后端、SQLite 数据库迁移、语音转写与 PDF 识别运行环境、学科配置、提示词、测试和打包脚本。

## 在本机体验示例课

需要 Python 3.12、uv、Node.js 24 或更高版本、pnpm 11，以及位于 PATH 的 FFmpeg 和 ffprobe。以下命令均从仓库根目录运行。

```sh
git clone https://github.com/Colorfulshadow/WeStudy.git
cd WeStudy
pnpm --dir web install --frozen-lockfile
pnpm --dir web build
uv sync --project server --frozen
uv run --project server westudy serve --data .data/demo
```

在浏览器中打开 [本机 WeStudy](http://127.0.0.1:9378)，按页面提示创建第一个账号。保持服务运行，在仓库根目录另开一个终端：

```sh
uv run --project server westudy sample --data .data/demo
```

刷新课程库，打开「高等数学·基础（示例）」中的「第12讲：定积分的换元法与分部积分法」。示例包含合成占位视频、字幕和已整理好的 8 个单元，首次体验无需配置模型密钥。

## 使用自己的课程

1. 在设置中安装本地语音模型及运行环境。新建课程、上传视频，系统生成带时间戳的字幕。
2. 在课程中添加 PDF 讲义，在模型设置中填写自己使用的服务地址、模型和密钥。准备课时后，进入单元查看知识点、例题、方法和练习，并回看对应视频。
3. 提交作答后查看批改，之后可在错题本中重做。课程视频、数据库和个人学习记录保存在选定的数据目录；本地模型及其独立运行环境存放在本机。

## 代码与开发

| 目录 | 内容 |
| --- | --- |
| [web](web/) | Vue 3、TypeScript、Vite，课程库、播放器、单元学习、手写板与错题本 |
| [server](server/) | FastAPI 服务、SQLite 和 Alembic 迁移、后台任务、模型调用与 CLI |
| [runtimes](runtimes/) | 独立的语音识别和 PDF 识别进程，含模型清单与各平台的依赖锁 |
| [prompts](prompts/) 和 [subjects](subjects/) | 课程准备和批改提示词、各学科的学习与复习设置 |
| [packaging](packaging/) | Windows、macOS 和 Docker 的构建入口 |
| [design](design/) | 界面设计原型，使用示例课展示桌面、手机和平板布局 |

修改网页时可另开一个终端运行 `pnpm --dir web dev`，开发服务器将 API 请求转给本机后端。检查命令如下。

```sh
node scripts/check.mjs
pnpm --dir web build
```

## 打包与部署

- **Windows**：先在 `server` 下同步开发依赖。运行 `node packaging/build.mjs --ffmpeg <ffmpeg和ffprobe所在目录>`。生成安装程序需要 Inno Setup 6.3 或更高版本，只生成程序目录可加 `--skip-installer`。
- **Docker**：从仓库根目录运行 `docker compose -f packaging/docker/compose.yaml up -d --build`。端口、数据卷与时区在 [Compose 配置](packaging/docker/compose.yaml)中设置。
- **macOS**：仓库附有 [DMG 构建脚本](packaging/macos/)。本次发布验证在 Windows 上完成。

批量导入、备份、账号恢复等命令可通过 `uv run --project server westudy --help` 查看。发行安装包时，需保留并核对所选 FFmpeg 构建和其他随包依赖的许可说明。
