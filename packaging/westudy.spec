# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 配置：把主程序和 Python 打成一个文件夹（Windows、macOS 共用）。

文件夹里有两个可执行文件，共用一套库：
  WeStudy        托盘程序（没有黑窗口），安装后双击启动的就是它
  westudy-cli    命令行：serve、import、backup、reset-password、migrate-v1 ……

一般不直接运行它，用 `node packaging/build.mjs`（先构建网页，再调用这里，最后做安装程序）。
FFmpeg 的位置由环境变量 WESTUDY_FFMPEG_DIR 指定（文件夹里有 ffmpeg 和 ffprobe 的静态版）。
"""

import os
import shutil
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules
from uv import find_uv_bin

from westudy import __version__
from westudy.desktop import icon_image

root = Path(SPECPATH).parent  # noqa: F821  SPECPATH 由 PyInstaller 提供
server = root / "server"
out = root / "packaging" / "out"
out.mkdir(parents=True, exist_ok=True)
windows, macos = sys.platform == "win32", sys.platform == "darwin"


def tree(source: Path, target: str) -> list[tuple[str, str]]:
    """一个文件夹里的全部文件（不要 __pycache__），放到安装包里的 target 下面。"""
    if not source.is_dir():
        raise SystemExit(f"没有找到 {source}")
    return [
        (str(path), str(Path(target) / path.relative_to(source).parent))
        for path in sorted(source.rglob("*"))
        if path.is_file() and "__pycache__" not in path.parts
    ]


def tool(name: str) -> str:
    """ffmpeg / ffprobe 在哪：先看 WESTUDY_FFMPEG_DIR，再看 PATH。"""
    filename = f"{name}.exe" if windows else name
    folder = os.environ.get("WESTUDY_FFMPEG_DIR")
    found = str(Path(folder) / filename) if folder else shutil.which(name)
    if not found or not Path(found).is_file():
        raise SystemExit(f"没有找到 {filename}：用 WESTUDY_FFMPEG_DIR 指定放 FFmpeg 静态版的文件夹")
    return found


if not (root / "web" / "dist" / "index.html").is_file():
    raise SystemExit("还没有构建网页：先在 web/ 里运行 pnpm build")

# 程序运行时按文件读的东西，都放在包里的 westudy/ 下面（config.resource_dir 先找这里）
datas = [
    *tree(root / "web" / "dist", "westudy/web"),
    *tree(root / "prompts", "westudy/prompts"),
    *tree(root / "subjects", "westudy/subjects"),
    *tree(root / "runtimes", "westudy/runtimes"),
    *tree(server / "westudy" / "migrations", "westudy/migrations"),
]
# 随程序发布的命令行工具（config.use_bundled_tools 把 tools/ 放进 PATH）
binaries = [(find_uv_bin(), "tools"), (tool("ffmpeg"), "tools"), (tool("ffprobe"), "tools")]
# 这些是运行时按名字加载的，分析不出来
hiddenimports = [
    *collect_submodules("westudy"),
    *collect_submodules("psycopg"),
    "_cffi_backend",
    "pystray._win32" if windows else "pystray._darwin" if macos else "pystray._xorg",
]
# psycopg 的二进制实现（只有 migrate-v1 用）：它不让单独导入，PyInstaller 分析不了，整个带上
more_datas, more_binaries, more_imports = collect_all("psycopg_binary")
datas += [item for item in more_datas if not item[0].endswith((".c", ".pyi", "py.typed"))]
binaries += more_binaries
hiddenimports += more_imports

# 图标和网页的 favicon 是同一个图形，现画
icon = out / ("westudy.icns" if macos else "westudy.ico")
if macos:
    icon_image(1024).save(icon)
else:
    icon_image(256).save(icon, sizes=[(side, side) for side in (16, 24, 32, 48, 64, 128, 256)])

analysis = Analysis(  # noqa: F821
    [str(root / "packaging" / "desktop_entry.py"), str(root / "packaging" / "cli_entry.py")],
    pathex=[str(server)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter"],
    noarchive=False,
)
pyz = PYZ(analysis.pure)  # noqa: F821


def scripts_for(entry: str) -> list[tuple[str, str, str]]:
    """两个入口脚本各归各的程序；其余（PyInstaller 自己的启动脚本）两边都要。"""
    entries = {"desktop_entry", "cli_entry"}
    return [item for item in analysis.scripts if item[0] not in entries - {entry}]


desktop = EXE(  # noqa: F821
    pyz,
    scripts_for("desktop_entry"),
    [],
    exclude_binaries=True,
    name="WeStudy",
    console=False,
    icon=str(icon),
    upx=False,
)
cli = EXE(  # noqa: F821
    pyz,
    scripts_for("cli_entry"),
    [],
    exclude_binaries=True,
    name="westudy-cli",
    console=True,
    icon=str(icon),
    upx=False,
)
folder = COLLECT(  # noqa: F821
    desktop,
    cli,
    analysis.binaries,
    analysis.datas,
    name="WeStudy",
    upx=False,
)
if macos:
    BUNDLE(  # noqa: F821
        folder,
        name="WeStudy.app",
        icon=str(icon),
        bundle_identifier="app.westudy.desktop",
        version=__version__,
        info_plist={
            "LSUIElement": True,  # 只在菜单栏出现，不占 Dock
            "NSHighResolutionCapable": True,
            "CFBundleShortVersionString": __version__,
        },
    )
