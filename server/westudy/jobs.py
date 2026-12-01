"""后台任务：取任务、并发上限、重启后续跑、自动重试。

任务循环和网页接口在同一个进程里；重活（FFmpeg、语音识别、PDF 识别）都在子进程里，不会卡住接口。
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from datetime import timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .db import session_scope, utcnow
from .models import Job, ModelConfig

log = logging.getLogger("westudy.jobs")

# 任务类型 → (并发槽, 上限)。语音识别和 PDF 识别共用一个设备槽。
# 整理同时做几节课按设置（设置 → 模型 → 高级 → 同时整理几节课），这里的 1 是没有设置时的默认。
SLOTS: dict[str, tuple[str, int]] = {
    "media": ("media", 1),
    "stt": ("device", 1),
    "ocr": ("device", 1),
    "prepare": ("prepare", 1),
    "document": ("document", 1),
    "match": ("document", 1),
    "grade": ("grade", 3),
    "variant": ("grade", 3),
    "ask": ("ask", 2),  # 提问有人在等着看，不和批改抢槽
    "download": ("download", 1),
}


MAX_PREPARE_PARALLEL = 20


def slot_limits(db: Session) -> dict[str, int]:
    """各个槽现在的并发上限：整理的那个按设置，改了下一轮取任务时就生效，不用重启。"""
    limits = {slot: limit for slot, limit in SLOTS.values()}
    config = db.get(ModelConfig, 1)
    if config is not None:
        limits["prepare"] = max(1, min(MAX_PREPARE_PARALLEL, config.prepare_parallel))
    return limits


class Retry(Exception):  # noqa: N818
    """处理函数抛出它：任务回到队列，过一会儿再跑（断点留在 checkpoint 里）。"""

    def __init__(self, delay_seconds: float, reason: str = "") -> None:
        super().__init__(reason)
        self.delay_seconds = delay_seconds


Handler = Callable[[int], None]
_handlers: dict[str, Handler] = {}


def handler(kind: str) -> Callable[[Handler], Handler]:
    """登记某类任务的处理函数。处理函数拿到任务 id，自己开会话。"""

    def register(func: Handler) -> Handler:
        _handlers[kind] = func
        return func

    return register


def enqueue(
    db: Session,
    kind: str,
    target_id: int = 0,
    *,
    target_key: str = "",
    delay_seconds: float = 0,
    checkpoint: dict[str, Any] | None = None,
) -> Job:
    """加一个任务；同一个对象已有没跑完的同类任务时不重复加。"""
    existing = db.scalar(
        select(Job).where(
            Job.kind == kind,
            Job.target_id == target_id,
            Job.target_key == target_key,
            Job.status.in_(("queued", "running")),
        )
    )
    if existing is not None:
        return existing
    job = Job(
        kind=kind,
        target_id=target_id,
        target_key=target_key,
        checkpoint=checkpoint or {},
        run_after=utcnow() + timedelta(seconds=delay_seconds),
    )
    db.add(job)
    db.flush()
    return job


def cancel(db: Session, kind: str, target_id: int = 0, target_key: str = "") -> None:
    """取消还在排队的任务（正在跑的由处理函数自己发现对象没了而结束）。"""
    db.execute(
        update(Job)
        .where(
            Job.kind == kind,
            Job.target_id == target_id,
            Job.target_key == target_key,
            Job.status == "queued",
        )
        .values(status="done", finished_at=utcnow())
    )


def run_now(db: Session, kind: str, target_id: int = 0, target_key: str = "") -> None:
    """把等着重试的任务提前到现在（用户点了“继续”）。"""
    db.execute(
        update(Job)
        .where(
            Job.kind == kind,
            Job.target_id == target_id,
            Job.target_key == target_key,
            Job.status == "queued",
        )
        .values(run_after=utcnow())
    )


class Runner:
    def __init__(self) -> None:
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._running: dict[str, set[int]] = {slot: set() for slot, _ in SLOTS.values()}
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return  # 服务只是换了监听地址：任务循环一直在跑
        # 上次没跑完就停了的任务回到队列，从断点继续
        with session_scope() as db:
            db.execute(update(Job).where(Job.status == "running").values(status="queued"))
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="westudy-jobs", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self._tick()
            except Exception:
                log.exception("任务循环出错")
            self._stop.wait(0.5)

    def _tick(self) -> None:
        with session_scope() as db:
            jobs = db.scalars(
                select(Job)
                .where(Job.status == "queued", Job.run_after <= utcnow())
                .order_by(Job.id)
                .limit(100)
            ).all()
            limits = slot_limits(db) if jobs else {}
            for job in jobs:
                if job.kind not in _handlers:
                    continue
                slot, _ = SLOTS[job.kind]
                limit = limits[slot]
                with self._lock:
                    if len(self._running[slot]) >= limit:
                        continue
                    self._running[slot].add(job.id)
                job.status = "running"
                job.started_at = utcnow()
                threading.Thread(
                    target=self._run,
                    args=(job.id, job.kind, slot),
                    name=f"westudy-{job.kind}-{job.id}",
                    daemon=True,
                ).start()

    def _run(self, job_id: int, kind: str, slot: str) -> None:
        status, error, delay = "done", "", 0.0
        try:
            _handlers[kind](job_id)
        except Retry as retry:
            status, error, delay = "queued", str(retry), retry.delay_seconds
        except Exception as exc:
            log.exception("任务 %s #%s 失败", kind, job_id)
            status, error = "failed", f"{type(exc).__name__}: {exc}"
        finally:
            with self._lock:
                self._running[slot].discard(job_id)
        try:
            with session_scope() as db:
                job = db.get(Job, job_id)
                if job is not None:
                    job.status = status
                    job.error = error
                    if status == "queued":
                        job.run_after = utcnow() + timedelta(seconds=delay)
                    else:
                        job.finished_at = utcnow()
        except Exception:
            log.exception("记录任务 %s #%s 的结果时出错", kind, job_id)


runner = Runner()
