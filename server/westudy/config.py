"""数据目录、端口、是否允许局域网访问。

设置存在数据目录的 config.toml 里：端口、是否允许局域网访问、运行设备，
再加一项只能手写的 proxies（前面有反向代理时用）。环境变量：WESTUDY_DATA 指定数据目录，
WESTUDY_PORT 临时改端口，WESTUDY_LAN（1 / 0）把访问范围定死（Docker 镜像用），
WESTUDY_LOCAL 指定本地模型和运行环境放哪（一般不用设）。
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tomllib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DEFAULT_PORT = 9378

# 桌面版的托盘程序没有控制台窗口：在 Windows 上启动 FFmpeg 这类命令行子进程时带上这个标志，
# 不然每个子进程都会弹出一个黑窗口
NO_WINDOW: int = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# 数据目录下的子目录（见 DESIGN.md 4.3）
SUBDIRS = (
    "videos",
    "frames",
    "documents",
    "pages",
    "answers",
    "uploads",
    "subjects",
    "logs",
)
# 本地模型和它们的运行环境：是这台电脑自己的东西（显卡不同装的不一样，换电脑要重装），
# 安装版里不跟着数据目录走，见 default_local_dir
LOCAL_SUBDIRS = ("runtimes", "models")


def app_dir() -> Path | None:
    """安装版程序所在的文件夹；从源码运行时没有。"""
    return Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else None


def use_bundled_tools() -> None:
    """安装版：FFmpeg 和 uv 随程序一起发布（tools/），放到 PATH 最前面让子进程找得到。"""
    bundle = getattr(sys, "_MEIPASS", None)
    if not bundle:
        return
    tools = str(Path(bundle) / "tools")
    paths = os.environ.get("PATH", "").split(os.pathsep)
    if tools not in paths:
        os.environ["PATH"] = os.pathsep.join([tools, *paths])


def platform_dir() -> Path:
    """这个系统上放程序数据的标准位置（在这台电脑自己的硬盘上）。"""
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA")
        return (Path(base) if base else Path.home() / "AppData" / "Local") / "WeStudy"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "WeStudy"
    base = os.environ.get("XDG_DATA_HOME")
    return (Path(base) if base else Path.home() / ".local" / "share") / "westudy"


def default_data_dir() -> Path:
    env = os.environ.get("WESTUDY_DATA")
    if env:
        return Path(env)
    # 安装时选的数据目录写在程序旁边的 data-dir.txt 里（视频很占空间，建议放在大硬盘上）
    installed = app_dir()
    chosen = installed / "data-dir.txt" if installed else None
    if chosen is not None and chosen.is_file():
        text = chosen.read_text(encoding="utf-8-sig").strip()
        if text:
            return Path(text)
    return platform_dir()


def default_local_dir(data_dir: Path) -> Path:
    """本地模型和运行环境放哪。

    安装版：放在这台电脑自己的硬盘上，不跟着数据目录走。数据目录常常选在外接的大硬盘上，
    而一个运行环境是三万多个小文件，装到那种盘上要一两个小时（实测），每次启动识别也慢。
    从源码运行和 Docker：和数据放在一起（一个文件夹好管，Docker 里只挂一个卷）。
    """
    env = os.environ.get("WESTUDY_LOCAL")
    if env:
        return Path(env)
    return platform_dir() if app_dir() else data_dir


@dataclass(frozen=True)
class Config:
    data_dir: Path
    port: int
    lan: bool
    device: str  # auto | cpu
    local_dir: Path | None = None  # 不给就是数据目录
    # 前面的 HTTPS 反向代理的地址。只有从这些地址来的请求，才信它带的“真实来源”和“是不是 https”
    # （X-Forwarded-For / X-Forwarded-Proto）。只能在 config.toml 里写：proxies = ["10.0.0.1"]
    proxies: tuple[str, ...] = ()

    @property
    def host(self) -> str:
        return "0.0.0.0" if self.lan else "127.0.0.1"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "westudy.db"

    @property
    def instance(self) -> str:
        """这个数据目录的记号（看不出路径）。桌面版启动时发现端口上已经有 WeStudy，
        靠它分清那是自己（同一个数据目录），还是另一个 WeStudy。"""
        return hashlib.sha256(str(self.data_dir).lower().encode()).hexdigest()[:16]

    def dir(self, name: str) -> Path:
        if name in LOCAL_SUBDIRS:
            return (self.local_dir or self.data_dir) / name
        return self.data_dir / name


def _read_file(data_dir: Path) -> dict[str, object]:
    path = data_dir / "config.toml"
    if not path.exists():
        return {}
    with path.open("rb") as f:
        return tomllib.load(f)


def lan_fixed() -> bool:
    """访问范围是用环境变量 WESTUDY_LAN 定的（Docker 镜像这样做），设置页里的开关不起作用。"""
    return os.environ.get("WESTUDY_LAN") is not None


def load_config(data_dir: Path | None = None) -> Config:
    root = (data_dir or default_data_dir()).resolve()
    local = default_local_dir(root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    for name in SUBDIRS:
        (root / name).mkdir(exist_ok=True)
    for name in LOCAL_SUBDIRS:
        (local / name).mkdir(parents=True, exist_ok=True)
    raw = _read_file(root)
    port_env = os.environ.get("WESTUDY_PORT")
    port = int(port_env) if port_env else int(str(raw.get("port", DEFAULT_PORT)))
    lan_env = os.environ.get("WESTUDY_LAN")
    lan = lan_env == "1" if lan_env is not None else bool(raw.get("lan", False))
    device = str(raw.get("device", "auto"))
    listed = raw.get("proxies", [])
    proxies = tuple(str(item) for item in listed) if isinstance(listed, list) else ()
    return Config(
        data_dir=root,
        port=port,
        lan=lan,
        device=device if device == "cpu" else "auto",
        local_dir=local,
        proxies=proxies,
    )


def save_config(config: Config) -> None:
    text = (
        f"port = {config.port}\n"
        f"lan = {'true' if config.lan else 'false'}\n"
        f'device = "{config.device}"\n'
    )
    # proxies 是手写进文件的，设置页改别的项时照文件里现在的样子留着
    # （服务启动以后才写进去的也算，所以读文件，不用内存里那份）
    listed = _read_file(config.data_dir).get("proxies", list(config.proxies))
    if isinstance(listed, list) and listed:
        text += "proxies = [" + ", ".join(json.dumps(str(item)) for item in listed) + "]\n"
    (config.data_dir / "config.toml").write_text(text, encoding="utf-8")


def resource_dir(name: str) -> Path:
    """随程序发布的只读资源（subjects、prompts、runtimes）。

    安装包里和程序放在一起；开发时在仓库根目录。
    """
    here = Path(__file__).resolve().parent
    for candidate in (here / name, here.parent.parent / name):
        if candidate.is_dir():
            return candidate
    raise FileNotFoundError(f"找不到资源目录 {name}")


@lru_cache(maxsize=1)
def get_config() -> Config:
    return load_config()


def reset_config_cache() -> None:
    get_config.cache_clear()
