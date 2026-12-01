"""桌面版（托盘程序）里不需要屏幕的部分：图标、开机启动、启动前的端口检查、安装版的路径。

托盘本身（图标、菜单、退出）是照着 docs/walkthrough.md 走查的。
"""

from __future__ import annotations

import contextlib
import json
import os
import socketserver
import subprocess
import sys
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from westudy import config, desktop
from westudy.config import Config

TEST_RUN_KEY = r"Software\WeStudyTest\Run"  # 不碰真正的“启动”项


def test_icon_matches_the_favicon() -> None:
    image = desktop.icon_image(64)
    assert image.size == (64, 64)
    assert image.getpixel((0, 0))[3] == 0  # type: ignore[index]  圆角外面是透明的
    assert image.getpixel((32, 6))[:3] == (0x1D, 0x1D, 0x1F)  # type: ignore[index]  深色底
    red, green, blue, alpha = image.getpixel((27, 48))  # type: ignore[misc]  勾的拐点
    assert (red, alpha) == (0xFF, 255) and green < 0x70 and blue < 0x60
    assert desktop.icon_image(256).size == (256, 256)


def test_launch_command(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("WESTUDY_DATA", raising=False)
    command = desktop.launch_command()
    assert command[1:] == ["-m", "westudy.cli", "desktop", "--quiet"]
    monkeypatch.setenv("WESTUDY_DATA", str(tmp_path))
    assert desktop.launch_command()[-2:] == ["--data", str(tmp_path)]
    # 安装版：就是程序自己
    monkeypatch.delenv("WESTUDY_DATA")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "WeStudy.exe"))
    assert desktop.launch_command() == [str(tmp_path / "WeStudy.exe"), "--quiet"]


@pytest.fixture
def run_key() -> Iterator[str]:
    yield TEST_RUN_KEY
    if sys.platform == "win32":
        import winreg

        for key in (TEST_RUN_KEY, TEST_RUN_KEY.rsplit("\\", 1)[0]):
            with contextlib.suppress(OSError):
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key)


def test_autostart_on_and_off(
    run_key: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("WESTUDY_DATA", raising=False)
    agent = tmp_path / "LaunchAgents" / "app.westudy.desktop.plist"
    assert not desktop.autostart_enabled(run_key, agent)
    desktop.set_autostart(True, run_key, agent)
    assert desktop.autostart_enabled(run_key, agent)
    if sys.platform == "win32":
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, run_key) as key:
            value, kind = winreg.QueryValueEx(key, desktop.APP_NAME)
        assert kind == winreg.REG_SZ
        assert value == subprocess.list2cmdline(desktop.launch_command())
        assert value.endswith("-m westudy.cli desktop --quiet")
    else:
        import plistlib

        entry = plistlib.loads(agent.read_bytes())
        assert entry["RunAtLoad"] is True
        assert entry["ProgramArguments"] == desktop.launch_command()
    desktop.set_autostart(True, run_key, agent)  # 再开一次：不出错
    desktop.set_autostart(False, run_key, agent)
    assert not desktop.autostart_enabled(run_key, agent)
    desktop.set_autostart(False, run_key, agent)  # 本来就没开：不出错


class _Health(BaseHTTPRequestHandler):
    instance = ""  # 这个“WeStudy”用的数据目录的记号

    def do_GET(self) -> None:
        document = {"status": "ok", "version": "0", "needs_setup": False, "instance": self.instance}
        body = json.dumps(document).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        pass


class _HangUp(socketserver.BaseRequestHandler):
    """别的程序：接起来就挂断，不说 HTTP。"""

    def handle(self) -> None:
        pass


def test_port_state(tmp_path: Path) -> None:
    here, elsewhere = tmp_path / "这里", tmp_path / "别处"
    westudy = ThreadingHTTPServer(("127.0.0.1", 0), _Health)
    other = socketserver.TCPServer(("127.0.0.1", 0), _HangUp)
    for server in (westudy, other):
        threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        port = westudy.server_address[1]
        ours = Config(here, port, False, "auto")
        _Health.instance = ours.instance
        assert desktop.port_state(ours) == "westudy"  # 已经开着：再启动一次只是打开浏览器
        assert desktop.port_state(Config(here, port, True, "auto")) == "westudy"
        # 端口上是另一个 WeStudy（用的是别的数据目录，比如开发时起的服务）：不能当成自己，
        # 不然打开的是别人的页面，自己的账号在那里登录不了
        assert desktop.port_state(Config(elsewhere, port, False, "auto")) == "other"
        _Health.instance = ""  # 很旧的版本不报记号：也不当成自己
        assert desktop.port_state(ours) == "other"
        assert desktop.port_state(Config(here, other.server_address[1], False, "auto")) == "busy"
    finally:
        for server in (westudy, other):
            server.shutdown()
            server.server_close()
    assert desktop.port_state(ours) == "free"


def test_instance_marks_the_data_dir(client: TestClient, data_dir: Path) -> None:
    mine = Config(data_dir.resolve(), 9378, False, "auto").instance
    assert len(mine) == 16
    assert Config(Path(str(data_dir.resolve()).upper()), 1, True, "cpu").instance == mine
    assert Config(data_dir.resolve() / "别处", 9378, False, "auto").instance != mine
    assert client.get("/api/health").json()["instance"] == mine  # 不登录也能问


def test_installed_app_finds_its_data_dir_and_tools(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = tmp_path / "WeStudy"
    (app / "_internal").mkdir(parents=True)
    monkeypatch.delenv("WESTUDY_DATA", raising=False)
    assert config.app_dir() is None  # 从源码运行
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(app / "WeStudy.exe"))
    assert config.app_dir() == app

    # 安装时选的数据目录（安装程序写的是带 BOM 的 UTF-8）
    chosen = tmp_path / "大硬盘" / "WeStudy 数据"
    (app / "data-dir.txt").write_text(f"{chosen}\n", encoding="utf-8-sig")
    assert config.default_data_dir() == chosen
    monkeypatch.setenv("WESTUDY_DATA", str(tmp_path / "临时"))
    assert config.default_data_dir() == tmp_path / "临时"  # 环境变量优先

    # 模型和运行环境：安装版放在这台电脑自己的硬盘上，不跟着数据目录走（数据目录可能在外接硬盘上）
    monkeypatch.delenv("WESTUDY_LOCAL", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "本机"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "本机"))
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "本机")
    installed = config.load_config(chosen)
    local = config.platform_dir().resolve()
    assert str(local).startswith(str((tmp_path / "本机").resolve()))
    assert installed.dir("videos") == chosen.resolve() / "videos"
    assert installed.dir("models") == local / "models" and (local / "runtimes").is_dir()
    assert not (chosen / "models").exists()
    monkeypatch.setenv("WESTUDY_LOCAL", str(tmp_path / "另一处"))
    assert (
        config.load_config(chosen).dir("runtimes") == (tmp_path / "另一处").resolve() / "runtimes"
    )
    # 从源码运行（测试、开发、Docker）：和数据放在一起
    monkeypatch.delenv("WESTUDY_LOCAL")
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    plain = config.load_config(tmp_path / "数据")
    assert plain.dir("models") == (tmp_path / "数据").resolve() / "models"
    monkeypatch.setattr(sys, "frozen", True, raising=False)

    # FFmpeg 和 uv 在安装包的 tools/ 里
    monkeypatch.setenv("PATH", "C:\\原来的")
    monkeypatch.setattr(sys, "_MEIPASS", str(app / "_internal"), raising=False)
    config.use_bundled_tools()
    config.use_bundled_tools()  # 调两次也只加一次
    assert os.environ["PATH"].split(os.pathsep) == [str(app / "_internal" / "tools"), "C:\\原来的"]


def test_models_installed_elsewhere_are_forgotten(admin: TestClient, data_dir: Path) -> None:
    """模型和运行环境是这台电脑自己的：数据目录搬到另一台电脑，库里记的“已就绪”不能当真。"""
    from westudy import local_models
    from westudy.db import session_scope
    from westudy.models import LocalModel

    with session_scope() as db:
        local_models.get_row(db, "stt").status = "ready"
        local_models.get_row(db, "pdf").status = "ready"
    python = "Scripts/python.exe" if sys.platform == "win32" else "bin/python"
    here = data_dir / "runtimes" / "stt" / python
    here.parent.mkdir(parents=True)
    here.write_bytes(b"")  # 语音识别的运行环境在这台电脑上，PDF 识别的不在
    local_models.forget_missing()
    with session_scope() as db:
        assert db.get(LocalModel, "stt").status == "ready"  # type: ignore[union-attr]
        assert db.get(LocalModel, "pdf").status == "absent"  # type: ignore[union-attr]
    listed = admin.get("/api/local-models").json()
    assert listed["models_dir"] == str(data_dir.resolve())  # 从源码运行：就在数据目录里
