"""识别扫描页：Marker + Surya。识别模型跑在本机的 llama.cpp 服务里，这个任务自己启动、自己关掉。

一份资料一次任务：启动 llama.cpp 服务（随机端口、临时密钥，只听本机）→ 启动识别子进程 →
一页一页识别，识别好一页存一页（断点）→ 全部关掉。和语音识别共用一个设备槽，不会同时抢显卡。
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import children, jobs
from ..config import NO_WINDOW, get_config, resource_dir
from ..db import session_scope
from ..models import Document, DocumentPage, Job
from .pdf import enqueue_matching, normalize, pdf_ready

log = logging.getLogger("westudy.pdf_ocr")

START_TIMEOUT = 240  # 等 llama.cpp 服务和识别子进程各自就绪的秒数
PAGE_TIMEOUT = 600  # 一页最多识别这么久
CONTEXT_SIZE = "16384"
GPU_LAYERS = "99"


class OcrError(Exception):
    pass


def models_dir() -> Path:
    return get_config().dir("models") / "pdf"


def runtime_python() -> Path:
    venv = get_config().dir("runtimes") / "pdf"
    return venv / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def llama_server() -> Path:
    name = "llama-server.exe" if sys.platform == "win32" else "llama-server"
    found = next(iter(sorted((models_dir() / "llama").rglob(name))), None)
    if found is None:
        raise OcrError("没有找到 llama.cpp 的程序文件，请重新下载 PDF 识别模型")
    return found


def uses_gpu() -> bool:
    """有 NVIDIA 显卡（并且没有手动改成只用 CPU），或者是 Apple 芯片的 Mac（Metal）。"""
    from ..local_models import apple_silicon, runtime_variant

    return runtime_variant(get_config()).endswith("cuda") or apple_silicon()


class OcrProcess:
    """llama.cpp 服务 + 识别子进程，一起启动、一起关掉。"""

    def __init__(self) -> None:
        self._server: subprocess.Popen[bytes] | None = None
        self._worker: subprocess.Popen[str] | None = None
        self._stderr_tail: list[str] = []
        try:
            url, key = self._start_server()
            self._start_worker(url, key)
        except BaseException:
            self.close()
            raise

    def _start_server(self) -> tuple[str, str]:
        models = models_dir()
        binary = llama_server()
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        key = secrets.token_urlsafe(32)
        gpu = uses_gpu()
        command = [str(binary), "-m", str(models / "surya-2.gguf")]
        command += ["--mmproj", str(models / "surya-2-mmproj.gguf")]
        command += ["-ngl", GPU_LAYERS if gpu else "0"]
        command += ["--host", "127.0.0.1", "--port", str(port), "--parallel", "1"]
        command += ["--ctx-size", CONTEXT_SIZE, "--alias", "datalab-to/surya-ocr-2", "--jinja"]
        if not gpu:
            command.append("--no-mmproj-offload")
        if sys.platform != "win32":
            binary.chmod(0o755)
        env = {**os.environ, "LLAMA_API_KEY": key}
        # 程序旁边的动态库要找得到
        library_key = "DYLD_LIBRARY_PATH" if sys.platform == "darwin" else "LD_LIBRARY_PATH"
        if sys.platform != "win32":
            env[library_key] = f"{binary.parent}{os.pathsep}{env.get(library_key, '')}"
        self._server = subprocess.Popen(
            command,
            env=env,
            cwd=binary.parent,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=NO_WINDOW,
        )
        children.adopt(self._server)
        url = f"http://127.0.0.1:{port}"
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # 本机服务不走代理
        deadline = time.monotonic() + START_TIMEOUT
        while time.monotonic() < deadline:
            if self._server.poll() is not None:
                raise OcrError("识别模型没有启动起来（显存或内存不够？）")
            try:
                request = urllib.request.Request(
                    f"{url}/health", headers={"Authorization": f"Bearer {key}"}
                )
                with opener.open(request, timeout=2) as response:
                    if response.status == 200:
                        return f"{url}/v1", key
            except (OSError, urllib.error.URLError):
                time.sleep(0.5)
        raise OcrError("识别模型启动超时")

    def _start_worker(self, url: str, key: str) -> None:
        models = models_dir()
        env = {
            **os.environ,
            "PYTHONPATH": str(resource_dir("runtimes") / "pdf"),
            "PYTHONUTF8": "1",
            "PYTHONIOENCODING": "utf-8",
            "SURYA_INFERENCE_BACKEND": "llamacpp",
            "SURYA_INFERENCE_KEEP_ALIVE": "false",
            "SURYA_INFERENCE_PARALLEL": "1",
            "SURYA_INFERENCE_CTX_SIZE": CONTEXT_SIZE,
            "SURYA_INFERENCE_URL": url,
            "WESTUDY_OCR_API_KEY": key,
            "OCR_ERROR_MODEL_CHECKPOINT": str(models / "ocr_error"),
            # 模型只从本地加载，不联网；缓存放在数据目录里
            "HF_HUB_OFFLINE": "1",
            "HF_HOME": str(models / "huggingface"),
            "MODEL_CACHE_DIR": str(models / "cache"),
            "TORCH_DEVICE": "cpu",  # PyTorch 只跑那个小的分类模型
            "NO_PROXY": "127.0.0.1,localhost",
        }
        self._worker = subprocess.Popen(
            [str(runtime_python()), "-m", "westudy_pdf"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            encoding="utf-8",
            creationflags=NO_WINDOW,
        )
        children.adopt(self._worker)
        threading.Thread(target=self._drain_stderr, daemon=True).start()
        hello = self._read(START_TIMEOUT)
        if not hello.get("ready"):
            raise OcrError(str(hello.get("error") or "PDF 识别启动失败"))

    def _drain_stderr(self) -> None:
        assert self._worker is not None and self._worker.stderr is not None
        for line in self._worker.stderr:
            self._stderr_tail = [*self._stderr_tail[-20:], line.rstrip()]

    def _read(self, timeout: float) -> dict[str, Any]:
        """等子进程回一行。超时或者它退出了就报错。"""
        assert self._worker is not None and self._worker.stdout is not None
        stdout = self._worker.stdout
        result: list[str] = []
        reader = threading.Thread(target=lambda: result.append(stdout.readline()), daemon=True)
        reader.start()
        reader.join(timeout)
        if reader.is_alive():
            raise OcrError("识别超时")
        if not result or not result[0]:
            tail = " / ".join(self._stderr_tail[-3:])
            raise OcrError(f"识别进程退出了：{tail}" if tail else "识别进程退出了")
        message: dict[str, Any] = json.loads(result[0])
        return message

    def page(self, path: Path, page_no: int) -> str:
        assert self._worker is not None and self._worker.stdin is not None
        if self._server is not None and self._server.poll() is not None:
            raise OcrError("识别模型中途退出了")
        self._worker.stdin.write(json.dumps({"path": str(path), "page": page_no}) + "\n")
        self._worker.stdin.flush()
        reply = self._read(PAGE_TIMEOUT)
        if "error" in reply:
            raise OcrError(str(reply["error"]))
        return str(reply.get("text", ""))

    def close(self) -> None:
        for process in (self._worker, self._server):
            if process is None:
                continue
            if process.stdin:
                with contextlib.suppress(OSError):
                    process.stdin.close()
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
        self._worker = None
        self._server = None


def check_pdf() -> str:
    """装好以后启动一次，确认能用；返回实际用的设备。"""
    from ..local_models import detected_device

    process = OcrProcess()
    process.close()
    return detected_device() if uses_gpu() else "CPU"


def start_waiting(db: Session) -> int:
    """PDF 识别模型装好了：有扫描页还没识别的资料自动开始。"""
    documents = db.scalars(
        select(Document).where(
            Document.status == "ready", Document.scanned_pages > Document.ocr_done
        )
    ).all()
    for document in documents:
        document.status = "ocr"
        document.error = ""
        jobs.enqueue(db, "ocr", document.id)
    return len(documents)


@jobs.handler("ocr")
def recognize_document(job_id: int) -> None:
    """识别一份资料里的扫描页：识别好一页存一页，中断后从没识别的那一页继续。"""
    config = get_config()
    with session_scope() as db:
        job = db.get(Job, job_id)
        document = db.get(Document, job.target_id) if job else None
        if document is None or not document.path:
            return
        if not pdf_ready(db):
            document.status = "ready"
            return
        document_id = document.id
        path = config.data_dir / document.path
        document.status = "ocr"
        document.error = ""
        pending = list(
            db.scalars(
                select(DocumentPage.page_no)
                .where(
                    DocumentPage.document_id == document_id,
                    DocumentPage.scanned.is_(True),
                    DocumentPage.ocr_done.is_(False),
                )
                .order_by(DocumentPage.page_no)
            )
        )

    failure = ""
    process: OcrProcess | None = None
    try:
        if pending:
            process = OcrProcess()
        for page_no in pending:
            assert process is not None
            text = process.page(path, page_no)
            with session_scope() as db:
                page = db.get(DocumentPage, (document_id, page_no))
                document = db.get(Document, document_id)
                if page is None or document is None:
                    return  # 识别到一半，资料被删了
                page.text = text
                page.norm = normalize(text)
                page.ocr_done = True
                document.ocr_done += 1
    except (OcrError, OSError) as exc:
        failure = str(exc)
        log.warning("资料 %s 的扫描页识别中断：%s", document_id, failure)
    finally:
        if process is not None:
            process.close()

    with session_scope() as db:
        document = db.get(Document, document_id)
        if document is None:
            return
        # 中断了也回到“可检索”：已经识别的页和有文字层的页照常能用，没识别的可以再点“开始识别”
        document.status = "ready"
        document.error = f"扫描页识别中断：{failure}" if failure else ""
        enqueue_matching(db, document_id)
