"""桌面版：服务在后台跑，托盘（macOS 是菜单栏）里一个图标——打开 WeStudy / 开机启动 / 退出。

安装版双击启动的就是这个；从源码试用：`westudy desktop`。Linux 服务器用 Docker，不用它。
"""

from __future__ import annotations

import argparse
import contextlib
import json
import logging
import os
import plistlib
import socket
import subprocess
import sys
import threading
import urllib.request
import webbrowser
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import control
from .config import Config, get_config, use_bundled_tools

if TYPE_CHECKING:
    from PIL.Image import Image as Picture

log = logging.getLogger("westudy.desktop")

APP_NAME = "WeStudy"
MUTEX_NAME = "WeStudyDesktop"  # Windows 安装程序靠它知道 WeStudy 还开着（见 packaging/windows）
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
LAUNCH_AGENT = Path.home() / "Library" / "LaunchAgents" / "app.westudy.desktop.plist"

# 问本机的服务时不走系统代理
_local = urllib.request.build_opener(urllib.request.ProxyHandler({}))


# ---------- 图标 ----------

# 和网页的 favicon 是同一个图形（64 × 64 的格子里）：深色圆角方块上一道红色的勾
_CHECK = (
    ((14, 34), (19, 38), (23, 43), (27, 49)),
    ((27, 49), (35, 34), (44, 22), (56, 12)),
)


def icon_image(size: int = 64) -> Picture:
    from PIL import Image, ImageDraw

    scale = 4 * size / 64  # 放大 4 倍画再缩回去，边缘才平滑
    side = 4 * size
    big = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    draw = ImageDraw.Draw(big)
    draw.rounded_rectangle((0, 0, side - 1, side - 1), radius=14 * scale, fill="#1d1d1f")
    points: list[tuple[float, float]] = []
    for a, b, c, d in _CHECK:
        for step in range(17):
            t, u = step / 16, 1 - step / 16
            weights = (u**3, 3 * u * u * t, 3 * u * t * t, t**3)
            x = sum(w * p[0] for w, p in zip(weights, (a, b, c, d), strict=True))
            y = sum(w * p[1] for w, p in zip(weights, (a, b, c, d), strict=True))
            points.append((x * scale, y * scale))
    draw.line(points, fill="#ff5a4e", width=round(6 * scale), joint="curve")
    for x, y in (points[0], points[-1]):  # 线的两头是圆的
        r = 3 * scale
        draw.ellipse((x - r, y - r, x + r, y + r), fill="#ff5a4e")
    return big.resize((size, size), Image.Resampling.LANCZOS)


# ---------- 开机启动 ----------


def launch_command() -> list[str]:
    """开机时用什么命令启动（不打开浏览器）。"""
    if getattr(sys, "frozen", False):
        command = [sys.executable]
    else:
        python = Path(sys.executable)
        windowless = python.with_name("pythonw.exe")  # 从源码运行：用不带黑窗口的解释器
        python = windowless if windowless.is_file() else python
        command = [str(python), "-m", "westudy.cli", "desktop"]
    command.append("--quiet")
    data = os.environ.get("WESTUDY_DATA")
    if data:
        command += ["--data", data]
    return command


def autostart_supported() -> bool:
    return sys.platform in ("win32", "darwin")


def autostart_enabled(run_key: str = RUN_KEY, agent: Path = LAUNCH_AGENT) -> bool:
    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, run_key) as key:
                winreg.QueryValueEx(key, APP_NAME)
        except OSError:
            return False
        return True
    return agent.is_file()


def set_autostart(enabled: bool, run_key: str = RUN_KEY, agent: Path = LAUNCH_AGENT) -> None:
    """Windows：当前用户的“启动”注册表项；macOS：一个登录时运行的 LaunchAgent。"""
    if sys.platform == "win32":
        import winreg

        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, run_key) as key:
            if enabled:
                command = subprocess.list2cmdline(launch_command())
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, command)
            else:
                with contextlib.suppress(FileNotFoundError):
                    winreg.DeleteValue(key, APP_NAME)
    elif enabled:
        agent.parent.mkdir(parents=True, exist_ok=True)
        entry = {"Label": agent.stem, "ProgramArguments": launch_command(), "RunAtLoad": True}
        with agent.open("wb") as stream:
            plistlib.dump(entry, stream)
    else:
        agent.unlink(missing_ok=True)


# ---------- 启动前的检查 ----------


def running_instance(url: str) -> str | None:
    """这个地址上如果是 WeStudy，返回它数据目录的记号（Config.instance）；不是就返回 None。"""
    try:
        with _local.open(f"{url}/api/health", timeout=3) as response:
            document = json.load(response)
    except (OSError, ValueError):
        return None
    if not isinstance(document, dict) or "needs_setup" not in document:
        return None
    return str(document.get("instance", ""))


def port_state(config: Config) -> str:
    """free：可以监听；westudy：这个数据目录的 WeStudy 已经在运行；
    other：端口上是另一个 WeStudy，用的是别的数据目录；busy：被别的程序占着。"""
    # Windows 上别人占着 127.0.0.1 时照样能绑上 0.0.0.0，所以本机地址总要单独试一次
    for host in dict.fromkeys((config.host, "127.0.0.1")):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            try:
                probe.bind((host, config.port))
            except OSError:
                found = running_instance(f"http://127.0.0.1:{config.port}")
                if found is None:
                    return "busy"
                return "westudy" if found == config.instance else "other"
    return "free"


def alert(message: str) -> None:
    """托盘程序没有窗口：启动不了时弹一个系统对话框。"""
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, message, APP_NAME, 0x10)  # 0x10：错误图标
    elif sys.platform == "darwin":
        script = f'display alert "{APP_NAME}" message {json.dumps(message, ensure_ascii=False)}'
        subprocess.run(["osascript", "-e", script], check=False)
    else:
        print(message, file=sys.stderr, flush=True)


def _keep_output(config: Config) -> None:
    """没有控制台窗口时，把程序的输出（启动信息、报错）写到日志目录的 desktop.log。"""
    if sys.stdout is not None and sys.stderr is not None:
        return
    path = config.dir("logs") / "desktop.log"
    fresh = not path.exists() or path.stat().st_size > 1_000_000  # 太大了就从头写
    stream = path.open("w" if fresh else "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stdout or stream
    sys.stderr = sys.stderr or stream


def _hold_mutex() -> None:
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.kernel32.CreateMutexW(None, False, MUTEX_NAME)  # 进程退出时自动释放


# ---------- 托盘 ----------


def run(quiet: bool = False) -> int:
    import pystray

    try:
        config = get_config()
    except OSError as exc:
        alert(f"数据目录打不开：{exc}\n\n检查放数据的硬盘是否接好。")
        return 1
    _keep_output(config)
    url = f"http://127.0.0.1:{config.port}"
    state = port_state(config)
    if state == "westudy":  # 已经开着：再启动一次等于“打开 WeStudy”
        if not quiet:
            webbrowser.open(url)
        return 0
    if state == "other":
        # 不能把别人的页面当成自己的打开：那里没有这个数据目录里的账号和课程
        alert(
            f"端口 {config.port} 上已经有一个 WeStudy 在运行，但它用的不是这里的数据目录"
            f"（{config.data_dir}）。\n\n"
            "先退出那一个，再打开 WeStudy。托盘里找不到它的图标的话，它是从命令行启动的。"
        )
        return 1
    if state == "busy":
        alert(
            f"端口 {config.port} 被别的程序占用了，WeStudy 启动不了。\n\n"
            f"关掉占用它的程序，或者在数据目录（{config.data_dir}）的 config.toml 里"
            "把 port 改成别的数字。"
        )
        return 1
    _hold_mutex()
    if getattr(sys, "frozen", False) and autostart_enabled():
        set_autostart(True)  # 装到别的位置以后，开机启动项跟着换成现在的位置

    closing = threading.Event()
    crashed = threading.Event()

    def serve(icon: Any) -> None:
        try:
            control.serve_forever(lambda _config: print(f"WeStudy 正在运行：{url}", flush=True))
        except BaseException:  # 监听不了时 uvicorn 直接 sys.exit
            log.exception("服务停了")
            crashed.set()
        finally:
            closing.set()
            icon.stop()

    def open_when_up() -> None:
        while not closing.wait(0.3):
            if running_instance(url) == config.instance:
                webbrowser.open(url)
                return

    def on_ready(icon: Any) -> None:
        icon.visible = True
        threading.Thread(target=serve, args=(icon,), name="westudy-server", daemon=True).start()
        if not quiet:
            threading.Thread(target=open_when_up, name="westudy-open", daemon=True).start()

    def quit_app(icon: Any, _item: Any) -> None:
        icon.visible = False
        closing.set()
        # 正常情况下服务两三秒就停好；万一卡住，也不能让“退出”退不掉
        timer = threading.Timer(control.GRACE_SECONDS + 15, os._exit, args=(0,))
        timer.daemon = True
        timer.start()
        control.stop()

    menu = pystray.Menu(
        pystray.MenuItem("打开 WeStudy", lambda _icon, _item: webbrowser.open(url), default=True),
        pystray.MenuItem(
            "开机启动",
            lambda _icon, item: set_autostart(not item.checked),
            checked=lambda _item: autostart_enabled(),
            visible=autostart_supported(),
        ),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("退出", quit_app),
    )
    pystray.Icon("westudy", icon_image(64), APP_NAME, menu).run(on_ready)
    if crashed.is_set():
        alert(f"WeStudy 的服务意外停了。详细情况在 {config.dir('logs')} 里的日志。")
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    """安装版的入口。"""
    use_bundled_tools()
    parser = argparse.ArgumentParser(prog=APP_NAME, description="WeStudy 桌面版")
    parser.add_argument("--quiet", action="store_true", help="启动时不打开浏览器（开机启动用）")
    parser.add_argument("--data", help="数据目录")
    args = parser.parse_args(argv)
    if args.data:
        os.environ["WESTUDY_DATA"] = str(Path(args.data).resolve())
    return run(quiet=args.quiet)


if __name__ == "__main__":
    raise SystemExit(main())
