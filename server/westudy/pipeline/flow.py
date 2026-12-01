"""课时的处理顺序：处理视频 → 识别字幕 → 整理。

每一步结束、用户点“继续”、模型配置好、语音识别模型下载完，都从这里决定下一步；
条件不具备时停在“中断”，写明四种原因之一（DESIGN.md 2.0）。
"""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import jobs
from ..db import utcnow
from ..models import Lesson, LocalModel, ModelConfig

# 可以重试的错误（限流、额度、网络）：过 10 分钟、30 分钟、2 小时、第二天再试
RETRY_DELAYS = (
    timedelta(minutes=10),
    timedelta(minutes=30),
    timedelta(hours=2),
    timedelta(days=1),
)


def stt_ready(db: Session) -> bool:
    model = db.get(LocalModel, "stt")
    return model is not None and model.status == "ready"


def model_ready(db: Session) -> bool:
    config = db.get(ModelConfig, 1)
    return config is not None and config.tested_ok


def interrupt(
    lesson: Lesson, reason: str, error: str = "", retry_at: datetime | None = None
) -> None:
    lesson.status = "interrupted"
    lesson.interrupt_reason = reason
    lesson.error = error
    lesson.retry_at = retry_at


def advance(db: Session, lesson: Lesson) -> None:
    """让课时走到下一步。"""
    lesson.interrupt_reason = ""
    lesson.error = ""
    lesson.retry_at = None
    lesson.progress_done = 0
    lesson.progress_total = 0
    if not lesson.video_ready:
        kind = "media"
    elif not lesson.has_transcript:
        if not stt_ready(db):
            interrupt(lesson, "no_stt_model")
            return
        kind = "stt"
    elif lesson.building_version or not lesson.content_version:
        if not model_ready(db):
            interrupt(lesson, "no_model")
            return
        kind = "prepare"
    else:
        lesson.status = "ready"
        lesson.stage = ""
        return
    lesson.status = "processing"
    lesson.stage = "queued"
    jobs.enqueue(db, kind, lesson.id)
    jobs.run_now(db, kind, lesson.id)


def schedule_retry(db: Session, lesson: Lesson, reason: str, error: str) -> float | None:
    """可以重试的错误：开了自动重试就定下一次的时间，没开（或试够了）就停在“整理中断”等手动继续。

    返回多少秒后重试（任务处理函数据此抛 jobs.Retry，让同一个任务到时候再跑）；不重试时返回 None。
    """
    config = db.get(ModelConfig, 1)
    auto = config is None or config.auto_retry
    if auto and lesson.retry_count < len(RETRY_DELAYS):
        delay = RETRY_DELAYS[lesson.retry_count]
        lesson.retry_count += 1
        interrupt(lesson, reason, error, utcnow() + delay)
        return delay.total_seconds()
    interrupt(lesson, reason, error)
    return None


def resume_waiting(db: Session, reason: str) -> int:
    """原因消失了（模型配好了、语音识别模型下载完了）：等着它的课时自动继续。"""
    lessons = db.scalars(
        select(Lesson).where(Lesson.status == "interrupted", Lesson.interrupt_reason == reason)
    ).all()
    for lesson in lessons:
        advance(db, lesson)
    return len(lessons)
