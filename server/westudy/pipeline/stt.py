"""调用语音识别子进程、合并窗口、生成字幕。

做法沿用旧系统里验证过的：按 600 秒一窗，每窗前后各多取 2 秒声音；
一条字幕归“中点落在哪一窗”的那一窗；合并时按时间排序，丢掉 1.5 秒内的重复句和已知的幻听句。
"""

from __future__ import annotations

import json
import logging
import math
import os
import re
import shutil
import subprocess
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .. import children, jobs
from ..config import NO_WINDOW, get_config, resource_dir
from ..db import session_scope
from ..models import Course, Job, Lesson, Transcript
from ..subjects import pack_for
from .flow import advance, interrupt, stt_ready
from .media import MediaError, extract_audio

log = logging.getLogger("westudy.stt")

WINDOW_MS = 600_000
OVERLAP_MS = 2_000
DUPLICATE_WINDOW_MS = 1_500
# 语音识别模型在没人说话的地方偶尔会“听”出这些话
HALLUCINATIONS = (
    "请不吝点赞订阅转发打赏支持明镜与点点栏目",
    "字幕由amaraorg社区提供",
    "感谢观看",
    "谢谢观看",
)


@dataclass(frozen=True)
class Window:
    index: int
    start_ms: int  # 这一窗负责的范围
    end_ms: int
    extract_start_ms: int  # 实际取声音的范围（前后各多 2 秒）
    extract_end_ms: int


def plan_windows(duration_ms: int) -> list[Window]:
    count = max(1, math.ceil(duration_ms / WINDOW_MS))
    windows = []
    for index in range(count):
        start = index * WINDOW_MS
        end = min(duration_ms, (index + 1) * WINDOW_MS)
        windows.append(
            Window(
                index, start, end, max(0, start - OVERLAP_MS), min(duration_ms, end + OVERLAP_MS)
            )
        )
    return windows


def own_segments(window: Window, local: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """窗口内的相对时间换成视频时间，只留中点落在这一窗里的字幕。"""
    owned = []
    for item in local:
        start = window.extract_start_ms + int(item["start_ms"])
        end = window.extract_start_ms + int(item["end_ms"])
        middle = (start + end) / 2
        text = re.sub(r"\s+", " ", str(item.get("text") or "")).strip()
        if not text or middle < window.start_ms or middle >= window.end_ms:
            continue
        end = min(window.end_ms, max(start + 80, end))
        start = max(window.start_ms, start)
        owned.append({"s": start, "e": end, "t": text})
    return owned


def is_hallucination(text: str) -> bool:
    compact = re.sub(r"[^\w㐀-鿿]+", "", text).lower()
    return any(phrase in compact for phrase in HALLUCINATIONS)


def merge(sentences: list[dict[str, Any]]) -> list[dict[str, Any]]:
    kept: list[dict[str, Any]] = []
    for item in sorted(sentences, key=lambda s: (s["s"], s["e"])):
        if is_hallucination(item["t"]):
            continue
        if (
            kept
            and item["t"] == kept[-1]["t"]
            and abs(item["s"] - kept[-1]["s"]) < DUPLICATE_WINDOW_MS
        ):
            continue
        kept.append(item)
    return kept


# ---------- 子进程 ----------


class SttError(Exception):
    pass


def runtime_python() -> Path:
    venv = get_config().dir("runtimes") / "stt"
    return venv / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def runtime_command(device: str, *extra: str) -> list[str]:
    models = get_config().dir("models") / "stt"
    return [
        str(runtime_python()),
        "-m",
        "westudy_stt",
        "--models",
        str(models),
        "--device",
        device,
        *extra,
    ]


def runtime_env() -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(resource_dir("runtimes") / "stt")
    env["PYTHONIOENCODING"] = "utf-8"
    return env


class SttProcess:
    """一个常驻的语音识别子进程：加载一次模型，逐窗识别。"""

    def __init__(self, device: str) -> None:
        self._process = subprocess.Popen(
            runtime_command(device),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=runtime_env(),
            encoding="utf-8",
            creationflags=NO_WINDOW,
        )
        children.adopt(self._process)
        self._stderr_tail: list[str] = []
        threading.Thread(target=self._drain_stderr, daemon=True).start()
        hello = self._read()
        if not hello.get("ready"):
            self.close()
            raise SttError(str(hello.get("error") or "语音识别启动失败"))
        self.device = str(hello.get("device", ""))

    def _drain_stderr(self) -> None:
        assert self._process.stderr is not None
        for line in self._process.stderr:
            self._stderr_tail = [*self._stderr_tail[-20:], line.rstrip()]

    def _read(self) -> dict[str, Any]:
        assert self._process.stdout is not None
        line = self._process.stdout.readline()
        if not line:
            tail = " / ".join(self._stderr_tail[-3:])
            raise SttError(f"语音识别进程退出了：{tail}" if tail else "语音识别进程退出了")
        message: dict[str, Any] = json.loads(line)
        return message

    def transcribe(self, audio: Path, hotwords: str) -> list[dict[str, Any]]:
        assert self._process.stdin is not None
        request = json.dumps({"audio": str(audio), "hotwords": hotwords}, ensure_ascii=False)
        self._process.stdin.write(request + "\n")
        self._process.stdin.flush()
        reply = self._read()
        if "error" in reply:
            raise SttError(str(reply["error"]))
        segments: list[dict[str, Any]] = reply.get("segments") or []
        return segments

    def close(self) -> None:
        if self._process.stdin:
            self._process.stdin.close()
        try:
            self._process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self._process.kill()


# ---------- 任务 ----------


@jobs.handler("stt")
def transcribe_lesson(job_id: int) -> None:
    """识别字幕：每窗做完记一次断点，重启后从没做完的那一窗继续。"""
    config = get_config()
    with session_scope() as db:
        job = db.get(Job, job_id)
        lesson = db.get(Lesson, job.target_id) if job else None
        if job is None or lesson is None or not lesson.video_ready:
            return
        if not stt_ready(db):
            interrupt(lesson, "no_stt_model")
            return
        lesson_id = lesson.id
        course = db.get(Course, lesson.course_id)
        hotwords = " ".join(pack_for(course.subject if course else "").hotwords)
        video = config.data_dir / lesson.video_path
        windows = plan_windows(lesson.duration_ms)
        done: dict[str, list[dict[str, Any]]] = dict(job.checkpoint.get("windows") or {})
        lesson.status = "processing"
        lesson.stage = "stt"
        lesson.progress_total = len(windows)
        lesson.progress_done = len(done)

    work = config.dir("uploads") / f"stt-{lesson_id}"
    failure = ""
    process: SttProcess | None = None
    try:
        process = SttProcess(config.device)
        for window in windows:
            if str(window.index) in done:
                continue
            audio = work / f"{window.index}.wav"
            extract_audio(
                video,
                audio,
                window.extract_start_ms,
                window.extract_end_ms - window.extract_start_ms,
            )
            segments = process.transcribe(audio, hotwords)
            audio.unlink(missing_ok=True)
            done[str(window.index)] = own_segments(window, segments)
            with session_scope() as db:
                job = db.get(Job, job_id)
                lesson = db.get(Lesson, lesson_id)
                if job is None or lesson is None:
                    return  # 识别到一半课时被删了
                job.checkpoint = {"windows": done}
                lesson.progress_done = len(done)
    except (SttError, MediaError, OSError) as exc:
        failure = str(exc)
        log.warning("课时 %s 的字幕识别失败：%s", lesson_id, failure)
    finally:
        if process is not None:
            process.close()
        shutil.rmtree(work, ignore_errors=True)

    with session_scope() as db:
        lesson = db.get(Lesson, lesson_id)
        if lesson is None:
            return
        if failure:
            interrupt(lesson, "failed", f"字幕识别失败：{failure}")
            return
        sentences = merge([s for index in sorted(done, key=int) for s in done[index]])
        existing = db.get(Transcript, lesson_id)
        if existing is None:
            db.add(Transcript(lesson_id=lesson_id, sentences=sentences))
        else:
            existing.sentences = sentences
        lesson.has_transcript = True
        advance(db, lesson)
