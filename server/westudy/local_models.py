"""本地模型（语音识别、PDF 识别）：列出、下载（断点续传）、校验（SHA-256）、装运行环境、选运行设备。

每个运行环境是一个独立的 Python 环境，用 uv 按锁文件安装；主程序自己不装 PyTorch。
模型和运行环境是这台电脑自己的（config.default_local_dir）：安装版放在本机硬盘上，不在数据目录里。
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy.orm import Session

from . import jobs
from .auth import AdminUser, CurrentUser, Db
from .config import NO_WINDOW, Config, get_config, reset_config_cache, resource_dir, save_config
from .db import session_scope, utcnow
from .errors import conflict, not_found
from .models import Job, LocalModel
from .pipeline import pdf_ocr
from .pipeline.flow import resume_waiting

log = logging.getLogger("westudy.local_models")
router = APIRouter(tags=["本地模型"])

BLOCK = 1024 * 1024
PYPI_INDEXES = (
    "https://pypi.tuna.tsinghua.edu.cn/simple",
    "https://mirrors.aliyun.com/pypi/simple",
    "https://pypi.org/simple",
)
TORCH_INDEXES = (
    "https://mirrors.nju.edu.cn/pytorch/whl",
    "https://mirror.sjtu.edu.cn/pytorch-wheels",
    "https://download.pytorch.org/whl",
)


@dataclass(frozen=True)
class Spec:
    name: str
    title: str
    note: str


SPECS = {
    "stt": Spec("stt", "语音识别", ""),
    "pdf": Spec("pdf", "PDF 识别", "只有扫描版 PDF 需要"),
}


class Paused(Exception):  # noqa: N818
    """用户点了暂停。"""


# ---------- 硬件 ----------


@lru_cache(maxsize=1)
def nvidia_gpu() -> str:
    """NVIDIA 显卡的名字；没有就是空字符串。"""
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            capture_output=True,
            timeout=10,
            check=False,
            encoding="utf-8",
            creationflags=NO_WINDOW,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return ""
    return result.stdout.strip().splitlines()[0].strip() if result.returncode == 0 else ""


def apple_silicon() -> bool:
    return sys.platform == "darwin" and platform.machine() == "arm64"


def runtime_variant(config: Config) -> str:
    """按硬件选运行环境的锁文件：有 NVIDIA 显卡用 CUDA 版，否则用 CPU 版。"""
    if sys.platform == "darwin":
        return "macos"
    system = "windows" if sys.platform == "win32" else "linux"
    use_gpu = config.device != "cpu" and bool(nvidia_gpu())
    return f"{system}-{'cuda' if use_gpu else 'cpu'}"


def detected_device() -> str:
    if nvidia_gpu():
        return nvidia_gpu()
    return "Apple 芯片" if apple_silicon() else "CPU"


# ---------- 清单与状态 ----------


def manifest(name: str) -> dict[str, Any]:
    path = resource_dir("runtimes") / name / "models.json"
    document: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return document


@dataclass(frozen=True)
class Download:
    urls: tuple[str, ...]  # 按顺序试：前面的连不上就用后面的
    path: Path  # 相对 <数据目录>/models/<名称>/
    size: int
    sha256: str
    archive: bool = False  # 下载完要解压的压缩包（llama.cpp 的程序文件）


def downloads(name: str) -> list[Download]:
    """这个本地模型在这台电脑上要下载哪些文件。"""
    spec = manifest(name)
    if "source" in spec:  # 语音识别：三个模型都在同一个源上
        return [
            Download(
                (spec["source"].format(model_id=model["model_id"], path=file["path"]),),
                Path(model["role"]) / file["path"],
                file["bytes"],
                file["sha256"],
            )
            for model in spec["models"]
            for file in model["files"]
        ]
    variant = runtime_variant(get_config())
    files = [
        Download(tuple(file["urls"]), Path(file["path"]), file["bytes"], file["sha256"])
        for file in spec["files"]
    ]
    files += [
        Download(
            tuple(file["urls"]), Path("llama") / file["path"], file["bytes"], file["sha256"], True
        )
        for file in spec["archives"][variant]
    ]
    return files


def model_bytes(name: str) -> int:
    return sum(item.size for item in downloads(name))


def get_row(db: Session, name: str) -> LocalModel:
    row = db.get(LocalModel, name)
    if row is None:
        row = LocalModel(name=name, total_bytes=model_bytes(name))
        db.add(row)
        db.flush()
    return row


def _update(name: str, **values: Any) -> None:
    with session_scope() as db:
        row = get_row(db, name)
        for key, value in values.items():
            setattr(row, key, value)
        row.updated_at = utcnow()


def _stop_requested(name: str) -> bool:
    with session_scope() as db:
        return get_row(db, name).status != "downloading"


# ---------- 下载 ----------


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(8 * BLOCK):
            digest.update(block)
    return digest.hexdigest()


def fetch(
    urls: tuple[str, ...],
    target: Path,
    size: int,
    sha256: str,
    on_bytes: Callable[[int], None],
    should_stop: Callable[[], bool],
) -> None:
    """下载一个文件：从 .part 的断点接着下，下完校验，校验通过才改成正式的名字。

    给了几个地址时按顺序试（国内的镜像排在前面），前一个连不上就换下一个，断点照常接着用。
    """
    if target.is_file() and target.stat().st_size == size:
        on_bytes(size)
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    have = part.stat().st_size if part.exists() else 0
    if have > size:
        part.unlink()
        have = 0
    reported = 0
    failure: OSError | None = None
    for url in urls:
        if have == size:
            break
        headers = {"Range": f"bytes={have}-"} if have else {}
        request = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                resumed = have > 0 and response.status == 206  # 不支持续传的服务器会从头给
                if not resumed:
                    have = 0
                on_bytes(have - reported)
                reported = have
                with part.open("ab" if resumed else "wb") as output:
                    last_check = time.monotonic()
                    while block := response.read(BLOCK):
                        output.write(block)
                        have += len(block)
                        reported += len(block)
                        on_bytes(len(block))
                        if time.monotonic() - last_check > 1:
                            last_check = time.monotonic()
                            if should_stop():
                                raise Paused
            failure = None
        except OSError as exc:  # 连不上、中途断了：换下一个地址，从断点接着下
            failure = exc
            have = part.stat().st_size if part.exists() else 0
    if failure is not None:
        raise OSError(f"{target.name} 下载失败：{failure}")
    if reported < size:
        on_bytes(size - reported)
    if _sha256(part) != sha256:
        part.unlink()
        raise OSError(f"{target.name} 校验没通过，重新下载就好")
    part.replace(target)


def extract_archives(name: str) -> None:
    """解压下载好的压缩包（llama.cpp 的程序文件），解到压缩包旁边的 bin/ 里。"""
    root = get_config().dir("models") / name
    for item in downloads(name):
        if not item.archive:
            continue
        archive = root / item.path
        target = archive.parent / "bin"
        marker = archive.parent / f".{archive.name}.{item.sha256[:16]}"
        if marker.exists():
            continue
        target.mkdir(parents=True, exist_ok=True)
        base = target.resolve()
        if archive.name.endswith(".zip"):
            with zipfile.ZipFile(archive) as bundle:
                for entry in bundle.infolist():
                    if not (base / entry.filename).resolve().is_relative_to(base):
                        raise OSError("压缩包里有不该有的路径")
                bundle.extractall(target)
        else:
            with tarfile.open(archive) as bundle:
                bundle.extractall(target, filter="data")
        marker.touch()


def download_models(name: str) -> None:
    root = get_config().dir("models") / name
    done = 0
    last_report = 0.0

    def on_bytes(count: int) -> None:
        # 每秒把已下载的字节数写进库，界面轮询时能看到进度
        nonlocal done, last_report
        done += count
        if time.monotonic() - last_report > 1:
            last_report = time.monotonic()
            _update(name, downloaded_bytes=done)

    for item in downloads(name):
        fetch(
            item.urls,
            root / item.path,
            item.size,
            item.sha256,
            on_bytes,
            lambda: _stop_requested(name),
        )
    _update(name, downloaded_bytes=done)
    extract_archives(name)


# ---------- 运行环境 ----------


def find_uv() -> str:
    """uv 随主程序一起发布：开发时装在 server 的虚拟环境里，安装版在 tools/ 里（已放进 PATH）。"""
    beside = Path(sys.executable).parent / ("uv.exe" if sys.platform == "win32" else "uv")
    if beside.is_file():
        return str(beside)
    found = shutil.which("uv")
    if found:
        return found
    raise OSError("没有找到 uv，装不了运行环境")


def fastest(candidates: tuple[str, ...], probe_path: str) -> str:
    """下载源自动选能连上的、最快的。"""
    best, best_time = candidates[-1], float("inf")
    for base in candidates:
        started = time.monotonic()
        try:
            with urllib.request.urlopen(f"{base}{probe_path}", timeout=6) as response:
                response.read(2048)
        except (urllib.error.URLError, OSError):
            continue
        elapsed = time.monotonic() - started
        if elapsed < best_time:
            best, best_time = base, elapsed
    return best


def install_runtime(name: str, variant: str) -> None:
    config = get_config()
    uv = find_uv()
    venv = config.dir("runtimes") / name
    # 语音识别按“系统 + 有没有显卡”分锁文件；PDF 识别只按系统分
    lock_name = variant if name == "stt" else variant.split("-")[0]
    lock = resource_dir("runtimes") / name / "requirements" / f"{lock_name}.txt"
    env = {
        **os.environ,
        "UV_PYTHON_INSTALL_DIR": str(config.dir("runtimes") / "python"),
        "UV_LINK_MODE": "copy",
    }
    env.pop("VIRTUAL_ENV", None)

    def run(args: list[str], **extra_env: str) -> None:
        result = subprocess.run(
            args,
            capture_output=True,
            env={**env, **extra_env},
            encoding="utf-8",
            check=False,
            creationflags=NO_WINDOW,
        )
        if result.returncode != 0:
            tail = " / ".join((result.stderr or "").strip().splitlines()[-4:])
            raise OSError(f"安装运行环境失败：{tail}")

    make_venv = [uv, "venv", str(venv), "--python", "3.12", "--allow-existing", "--quiet"]
    try:
        # 用 uv 自己下载的 Python（放在数据目录里），不依赖这台电脑上碰巧装着的那个
        run(make_venv, UV_PYTHON_PREFERENCE="only-managed")
    except OSError:
        log.warning("下载不了 Python，改用这台电脑上已有的 Python 3.12")
        run(make_venv)
    python = venv / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    command = [uv, "pip", "install", "--python", str(python), "--require-hashes", "-r", str(lock)]
    command += ["--index-url", fastest(PYPI_INDEXES, "/pip/")]
    if variant.endswith(("cuda", "cpu")):
        # PDF 识别的 PyTorch 只跑一个小模型，一律用 CPU 版；语音识别有显卡就用 CUDA 版
        flavor = "cu130" if variant.endswith("cuda") and name == "stt" else "cpu"
        torch_index = fastest(TORCH_INDEXES, f"/{flavor}/torch/")
        command += ["--extra-index-url", f"{torch_index}/{flavor}"]
        command += ["--index-strategy", "unsafe-best-match"]
    run(command)


def check_stt() -> str:
    """加载一次模型，确认能用，返回实际用的设备。"""
    from .pipeline.stt import runtime_command, runtime_env

    result = subprocess.run(
        runtime_command(get_config().device, "--check"),
        capture_output=True,
        env=runtime_env(),
        encoding="utf-8",
        timeout=600,
        check=False,
        creationflags=NO_WINDOW,
    )
    line = (result.stdout or "").strip().splitlines()[-1:] or ["{}"]
    hello = json.loads(line[0])
    if not hello.get("ready"):
        tail = " / ".join((result.stderr or "").strip().splitlines()[-3:])
        raise OSError(str(hello.get("error") or tail or "语音识别模型加载失败"))
    return str(hello.get("device_name") or hello.get("device") or "")


@jobs.handler("download")
def install_local_model(job_id: int) -> None:
    with session_scope() as db:
        job = db.get(Job, job_id)
        name = job.target_key if job else ""
    if name not in SPECS:
        return
    try:
        _update(name, status="downloading", step="下载模型", error="")
        download_models(name)
        if _stop_requested(name):
            raise Paused
        _update(name, step="安装运行环境")
        install_runtime(name, runtime_variant(get_config()))
        _update(name, step="检查")
        device = check_stt() if name == "stt" else pdf_ocr.check_pdf()
    except Paused:
        return
    except Exception as exc:
        log.exception("本地模型 %s 安装失败", name)
        _update(name, status="failed", step="", error=str(exc) or type(exc).__name__)
        return
    with session_scope() as db:
        row = get_row(db, name)
        row.status = "ready"
        row.step = ""
        row.device = device
        row.updated_at = utcnow()
        if name == "stt":
            # 等着语音识别模型的课时自动继续
            resume_waiting(db, "no_stt_model")
        else:
            # 有扫描页还没识别的资料自动开始识别
            pdf_ocr.start_waiting(db)


def forget_missing() -> None:
    """启动时对一下：库里记着“已就绪”、这台电脑上却没有运行环境的，改回没装。

    模型和运行环境不跟着数据目录走，数据目录换到另一台电脑、或者它们被删掉以后就会这样。
    """
    config = get_config()
    python = "Scripts/python.exe" if sys.platform == "win32" else "bin/python"
    with session_scope() as db:
        for name in SPECS:
            row = db.get(LocalModel, name)
            installed = (config.dir("runtimes") / name / python).is_file()
            if row is not None and row.status == "ready" and not installed:
                row.status, row.downloaded_bytes, row.step, row.device = "absent", 0, "", ""
                log.info("本地模型 %s 在这台电脑上没有装，改回未安装", name)


# ---------- 接口 ----------


class LocalModelOut(BaseModel):
    name: str
    title: str
    note: str
    size_bytes: int
    status: Literal["absent", "downloading", "paused", "ready", "failed"]
    downloaded_bytes: int
    step: str
    device: str
    error: str


class LocalModelsOut(BaseModel):
    models: list[LocalModelOut]
    device_mode: Literal["auto", "cpu"]
    device_detected: str
    models_dir: str  # 模型和运行环境放在哪（安装版在这台电脑自己的硬盘上，不在数据目录里）
    free_bytes: int  # 那个盘还剩多少


class DeviceIn(BaseModel):
    mode: Literal["auto", "cpu"]


def _model_out(db: Session, spec: Spec) -> LocalModelOut:
    row = get_row(db, spec.name)
    return LocalModelOut(
        name=spec.name,
        title=spec.title,
        note=spec.note,
        size_bytes=row.total_bytes or model_bytes(spec.name),
        status=row.status,
        downloaded_bytes=row.downloaded_bytes,
        step=row.step,
        device=row.device,
        error=row.error,
    )


def _models_out(db: Session) -> LocalModelsOut:
    config = get_config()
    models = [_model_out(db, spec) for spec in SPECS.values()]
    db.commit()
    local = config.dir("models").parent
    return LocalModelsOut(
        models=models,
        device_mode="cpu" if config.device == "cpu" else "auto",
        device_detected=detected_device(),
        models_dir=str(local),
        free_bytes=shutil.disk_usage(local).free,
    )


@router.get("/local-models", response_model=LocalModelsOut)
def list_local_models(_: CurrentUser, db: Db) -> LocalModelsOut:
    return _models_out(db)


def _spec(name: str) -> Spec:
    spec = SPECS.get(name)
    if spec is None:
        raise not_found("没有这个本地模型")
    return spec


@router.post("/local-models/{name}/download", response_model=LocalModelsOut)
def download_local_model(name: str, _: AdminUser, db: Db) -> LocalModelsOut:
    """开始或继续下载（从断点接着下）。"""
    _spec(name)
    row = get_row(db, name)
    if row.status == "ready":
        raise conflict("already_ready", "这个模型已经就绪")
    row.status = "downloading"
    row.error = ""
    row.step = "下载模型"
    jobs.enqueue(db, "download", target_key=name)
    db.commit()
    return _models_out(db)


@router.post("/local-models/{name}/pause", response_model=LocalModelsOut)
def pause_local_model(name: str, _: AdminUser, db: Db) -> LocalModelsOut:
    _spec(name)
    row = get_row(db, name)
    if row.status == "downloading":
        row.status = "paused"
        row.step = ""
        db.commit()
    return _models_out(db)


@router.delete("/local-models/{name}", response_model=LocalModelsOut)
def delete_local_model(name: str, _: AdminUser, db: Db) -> LocalModelsOut:
    _spec(name)
    row = get_row(db, name)
    if row.status == "downloading":
        raise conflict("downloading", "先暂停下载，再删除")
    config = get_config()
    shutil.rmtree(config.dir("models") / name, ignore_errors=True)
    shutil.rmtree(config.dir("runtimes") / name, ignore_errors=True)
    row.status = "absent"
    row.downloaded_bytes = 0
    row.step = ""
    row.device = ""
    row.error = ""
    db.commit()
    return _models_out(db)


@router.put("/local-models/device", response_model=LocalModelsOut)
def put_device(body: DeviceIn, _: AdminUser, db: Db) -> LocalModelsOut:
    """运行设备：自动（有显卡用显卡），或者手动改成只用 CPU。"""
    config = get_config()
    save_config(replace(config, device=body.mode))
    reset_config_cache()
    return _models_out(db)
