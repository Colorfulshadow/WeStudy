"""FFmpeg：探测格式、转封装 / 转码、截图、抽音频。"""

from __future__ import annotations

import json
import logging
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from .. import children, jobs
from ..config import NO_WINDOW, get_config
from ..db import session_scope
from ..models import Job, Lesson
from .flow import advance

log = logging.getLogger("westudy.media")

# 这些编码放进 MP4 后浏览器能直接播，画面不用重新编码
COPY_VIDEO = frozenset({"h264", "hevc", "av1", "vp9"})
# 只让 FFmpeg 读本地文件：上传的文件里可能藏着播放列表之类指向别处的内容
SAFE_INPUT = ["-protocol_whitelist", "file,pipe"]


class MediaError(Exception):
    """str(错误) 是可以直接给用户看的一句话；detail 是 FFmpeg 的原话，只进日志。"""

    def __init__(self, message: str, detail: str = "") -> None:
        super().__init__(message)
        self.detail = detail


@dataclass(frozen=True)
class Probe:
    duration_ms: int
    video_codec: str | None
    audio_codec: str | None


def run(command: list[str], timeout: float | None = None) -> subprocess.CompletedProcess[bytes]:
    """跑一个命令行子进程（服务退出时它也跟着结束），超时就结束它并抛出 TimeoutExpired。"""
    process = subprocess.Popen(
        command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        creationflags=NO_WINDOW,
    )
    children.adopt(process)
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        process.kill()
        process.communicate()
        raise
    return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)


# 转码时处理进度停住这么久就当卡死（以前遇到过 AAC 编码器在一段声音上死循环，一直占满一个核）
STALL_SECONDS = 180.0


def run_watched(command: list[str], stall: float = STALL_SECONDS) -> tuple[int, str]:
    """跑一次长时间的 FFmpeg（命令里要带 -progress pipe:1）。

    看它报的进度，stall 秒没往前走就结束它。返回（退出码，错误输出的最后几行）；
    卡死时抛出 MediaError。进度报完（progress=end）以后还有把索引挪到文件开头这一步，
    不再报进度，这时不按卡死算。
    """
    process = subprocess.Popen(
        command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        creationflags=NO_WINDOW,
    )
    children.adopt(process)
    moved = time.monotonic()
    finished = False
    errors: list[str] = []

    def read_progress() -> None:
        nonlocal moved, finished
        assert process.stdout is not None
        position = ""
        for raw in process.stdout:
            line = raw.decode("utf-8", "replace").strip()
            # 卡死时 FFmpeg 照样每半秒报一次，只是处理到的位置不变
            if line.startswith("out_time_us=") and line != position:
                position = line
                moved = time.monotonic()
            elif line == "progress=end":
                finished = True

    def read_errors() -> None:
        assert process.stderr is not None
        for raw in process.stderr:
            errors[:] = [*errors[-5:], raw.decode("utf-8", "replace").rstrip()]

    readers = [
        threading.Thread(target=read_progress, daemon=True),
        threading.Thread(target=read_errors, daemon=True),
    ]
    for reader in readers:
        reader.start()
    while process.poll() is None:
        if not finished and time.monotonic() - moved > stall:
            process.kill()
            process.wait()
            raise MediaError("处理视频时 FFmpeg 卡住了", " / ".join(errors[-3:]))
        time.sleep(0.5)
    for reader in readers:
        reader.join(timeout=5)
    return process.returncode, " / ".join(errors[-3:])


def run_ffmpeg(args: list[str | Path], timeout: float | None = None, watch: bool = False) -> None:
    """跑一次 FFmpeg；失败时把它最后几行输出放进异常。watch：按进度判断卡死，不限总时长。"""
    command = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y"]
    if watch:
        command += ["-progress", "pipe:1", "-nostats"]
    command += [str(arg) for arg in args]
    try:
        if watch:
            returncode, tail = run_watched(command)
        else:
            result = run(command, timeout=timeout)
            returncode = result.returncode
            lines = result.stderr.decode("utf-8", "replace").strip().splitlines()
            tail = " / ".join(lines[-3:])
    except FileNotFoundError as exc:
        raise MediaError("没有找到 FFmpeg") from exc
    except subprocess.TimeoutExpired as exc:
        raise MediaError("处理视频超时") from exc
    if returncode != 0:
        raise MediaError("不支持的视频格式", tail)


def probe(path: Path) -> Probe:
    command = ["ffprobe", "-v", "error", *SAFE_INPUT]
    command += ["-print_format", "json", "-show_format", "-show_streams", str(path)]
    try:
        result = run(command, timeout=120)
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        raise MediaError("探测视频格式失败") from exc
    if result.returncode != 0:
        raise MediaError("不支持的视频格式")
    document = json.loads(result.stdout or b"{}")
    streams = document.get("streams") or []
    video = next(
        (
            s
            for s in streams
            if s.get("codec_type") == "video"
            and not (s.get("disposition") or {}).get("attached_pic")
        ),
        None,
    )
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    duration = float((document.get("format") or {}).get("duration") or 0)
    return Probe(
        duration_ms=round(duration * 1000),
        video_codec=str(video["codec_name"]) if video else None,
        audio_codec=str(audio["codec_name"]) if audio else None,
    )


def normalize(source: Path, target: Path, info: Probe) -> None:
    """统一成浏览器能直接播、时间戳规整的 MP4。

    画面能不重新编码就不重新编码；声音一律重新编码成 AAC 并按时间戳对齐，
    这样字幕（从声音识别出来的）和画面的时间从源头上就对得上，播放器里不用再打补丁。
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    args: list[str | Path] = [*SAFE_INPUT, "-fflags", "+genpts", "-i", source]
    args += ["-map", "0:v:0", "-map", "0:a:0?", "-sn", "-dn"]
    if info.video_codec in COPY_VIDEO:
        args += ["-c:v", "copy"]
        if info.video_codec == "hevc":
            args += ["-tag:v", "hvc1"]  # Safari 只认这个标记
    else:
        args += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p"]
    if info.audio_codec:
        # 不用默认的 twoloop 编码方式：它在个别声音（长段静音后的极小声）上会死循环，
        # 第 151 课就这样卡了一整夜。fast 对讲课的人声听不出差别
        args += ["-c:a", "aac", "-aac_coder", "fast", "-b:a", "128k"]
        args += ["-af", "aresample=async=1:first_pts=0"]
    args += ["-avoid_negative_ts", "make_zero", "-movflags", "+faststart", target]
    run_ffmpeg(args, watch=True)


def grab_frame(video: Path, second: int, target: Path, width: int = 640) -> None:
    """取视频某一秒的画面，存成 JPEG。"""
    target.parent.mkdir(parents=True, exist_ok=True)
    args: list[str | Path] = ["-ss", str(second), "-i", video, "-frames:v", "1"]
    args += ["-vf", f"scale={width}:-2", "-q:v", "5", target]
    run_ffmpeg(args, timeout=60)


def keyframe_scores(video: Path, start_ms: int, duration_ms: int) -> list[tuple[int, float]]:
    """这段视频里每个关键帧的（时刻毫秒，和上一个关键帧相比画面变了多少 0–1）。

    只解码关键帧，一个几十分钟的单元几秒钟就能扫完。用来找“换页”的时刻。
    """
    command = ["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error", "-skip_frame", "nokey"]
    command += [
        "-ss",
        f"{start_ms / 1000:.3f}",
        "-t",
        f"{duration_ms / 1000:.3f}",
        "-i",
        str(video),
    ]
    command += ["-an", "-vf", "scale=320:-2,select='gte(scene,0)',metadata=print:file=-"]
    command += ["-f", "null", "-"]
    try:
        result = run(command, timeout=300)
    except (OSError, subprocess.TimeoutExpired):
        return []  # 没装 FFmpeg，或者 Windows 偶尔启动时报“文件被占用”：这次不认换页
    if result.returncode != 0:
        return []
    frames: list[tuple[int, float]] = []
    moment: int | None = None
    for line in result.stdout.decode("utf-8", "replace").splitlines():
        if "pts_time:" in line:
            moment = start_ms + round(float(line.rsplit("pts_time:", 1)[1].split()[0]) * 1000)
        elif "lavfi.scene_score=" in line and moment is not None:
            frames.append((moment, float(line.rsplit("=", 1)[1])))
            moment = None
    return frames


def frame_jpeg(video: Path, ms: int, max_side: int = 1600) -> bytes | None:
    """某一时刻的画面（JPEG，长边不超过 max_side），给模型看。取不到返回 None。"""
    scale = f"scale='min({max_side},iw)':'min({max_side},ih)':force_original_aspect_ratio=decrease"
    command = ["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error"]
    command += ["-ss", f"{ms / 1000:.3f}", "-i", str(video), "-frames:v", "1", "-vf", scale]
    command += ["-q:v", "4", "-f", "image2pipe", "-c:v", "mjpeg", "-"]
    try:
        result = run(command, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None  # 同上：这一张不要了，不让整节课停下
    return result.stdout if result.returncode == 0 and result.stdout else None


def extract_audio(video: Path, target: Path, start_ms: int, duration_ms: int) -> None:
    """抽一段声音给语音识别：16 kHz 单声道 WAV。"""
    target.parent.mkdir(parents=True, exist_ok=True)
    args: list[str | Path] = ["-ss", f"{start_ms / 1000:.3f}", "-i", video]
    args += ["-t", f"{duration_ms / 1000:.3f}", "-vn", "-ac", "1", "-ar", "16000"]
    args += ["-c:a", "pcm_s16le", target]
    run_ffmpeg(args, timeout=600)


def staging_file(folder: Path, job_id: int) -> Path:
    """这次处理用的临时文件。每次一个新名字，并顺手删掉以前留下的。

    以前卡死的 FFmpeg 可能还开着上次的临时文件（Windows 上删不掉、也不能改名），
    用固定的名字会让重新处理在最后一步失败。
    """
    for old in folder.glob("video*.tmp.mp4"):
        try:
            old.unlink()
        except OSError:
            log.info("上次的临时文件还被占用，先留着：%s", old)
    return folder / f"video.{job_id}.tmp.mp4"


def discard(path: Path) -> bool:
    """删掉处理完的原文件；删不掉（被别的进程开着）只记日志，视频已经处理好了，不算失败。"""
    try:
        path.unlink(missing_ok=True)
    except OSError as exc:
        log.warning("原文件删不掉，先留着：%s（%s）", path, exc)
        return False
    return True


@jobs.handler("media")
def process_video(job_id: int) -> None:
    """上传完成后：探测格式 → 转封装（必要时转码）→ 交给语音识别。"""
    config = get_config()
    with session_scope() as db:
        job = db.get(Job, job_id)
        lesson = db.get(Lesson, job.target_id) if job else None
        if lesson is None:
            return
        lesson_id = lesson.id
        lesson.stage = "video"
    folder = config.dir("videos") / str(lesson_id)
    source = next(iter(sorted(folder.glob("source.*"))), None)
    target = folder / "video.mp4"
    failure = ""
    info: Probe | None = None
    try:
        if source is None:
            raise MediaError("上传的文件不见了")
        info = probe(source)
        if info.video_codec is None:
            raise MediaError("这个文件里没有视频画面")
        staging = staging_file(folder, job_id)
        normalize(source, staging, info)
        staging.replace(target)
        info = probe(target)  # 以处理后的文件为准
        discard(source)
    except MediaError as exc:
        failure = str(exc)
        log.warning("课时 %s 的视频处理失败：%s %s", lesson_id, failure, exc.detail)
    except OSError as exc:
        # 处理到一半课时被删了（文件夹没了），或者磁盘出了问题
        failure = "处理视频时读写文件出错"
        log.warning("课时 %s 的视频处理失败：%s", lesson_id, exc)
    with session_scope() as db:
        lesson = db.get(Lesson, lesson_id)
        if lesson is None:
            shutil.rmtree(folder, ignore_errors=True)  # 处理到一半课时被删了
            return
        if failure or info is None:
            lesson.status = "unplayable"
            lesson.stage = ""
            lesson.error = failure
            return
        lesson.video_path = f"videos/{lesson_id}/video.mp4"
        lesson.video_ready = True
        lesson.duration_ms = info.duration_ms
        advance(db, lesson)
