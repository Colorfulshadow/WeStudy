"""转码卡死的处理、子进程跟着服务退出。"""

from __future__ import annotations

import os
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

from westudy.pipeline.media import MediaError, discard, run_watched, staging_file

SERVER = Path(__file__).resolve().parents[1]


def fake_ffmpeg(tmp_path: Path, body: str) -> list[str]:
    script = tmp_path / "fake_ffmpeg.py"
    script.write_text(textwrap.dedent(body), encoding="utf-8")
    return [sys.executable, str(script)]


def test_stalled_transcode_is_stopped(tmp_path: Path) -> None:
    # 和第 151 课一样：一直在报进度，但处理到的位置不再往前走
    command = fake_ffmpeg(
        tmp_path,
        """
        import sys, time
        for i in range(10_000):
            position = min(i, 3) * 1_000_000
            print(f"out_time_us={position}\\nprogress=continue", flush=True)
            time.sleep(0.1)
        """,
    )
    started = time.monotonic()
    with pytest.raises(MediaError, match="卡住"):
        run_watched(command, stall=1.5)
    assert time.monotonic() - started < 15


def test_progressing_transcode_finishes(tmp_path: Path) -> None:
    command = fake_ffmpeg(
        tmp_path,
        """
        import sys, time
        for i in range(8):
            print(f"out_time_us={i * 1_000_000}\\nprogress=continue", flush=True)
            time.sleep(0.2)
        print("progress=end", flush=True)
        time.sleep(2)  # 把索引挪到文件开头：不再报进度，也不算卡死
        print("last warning line", file=sys.stderr)
        sys.exit(3)
        """,
    )
    returncode, tail = run_watched(command, stall=1.0)
    assert returncode == 3
    assert "last warning line" in tail


@pytest.mark.skipif(sys.platform != "win32", reason="只在 Windows 上用作业对象")
def test_children_end_with_the_server(tmp_path: Path) -> None:
    beat = tmp_path / "beat.txt"
    child = (
        f"import time\nwhile True:\n    open({str(beat)!r}, 'w').write(str(time.time()))\n"
        "    time.sleep(0.1)\n"
    )
    # “服务”启动一个子进程后被直接结束（不走任何清理代码）
    server = textwrap.dedent(
        f"""
        import os, subprocess, sys, time
        from westudy import children
        process = subprocess.Popen([sys.executable, "-c", {child!r}])
        children.adopt(process)
        time.sleep(1.5)
        os._exit(0)
        """
    )
    env = {**os.environ, "PYTHONPATH": str(SERVER)}
    subprocess.run([sys.executable, "-c", server], env=env, check=True, timeout=30)
    assert beat.exists()
    time.sleep(1)
    last = beat.read_text()
    time.sleep(1)
    assert beat.read_text() == last, "服务退出以后子进程还在运行"


@pytest.mark.skipif(sys.platform != "win32", reason="只有 Windows 上打开着的文件不能删、不能改名")
def test_held_staging_file_does_not_block_a_retry(tmp_path: Path) -> None:
    # 第 151 课：卡死的 FFmpeg 还开着上次的临时文件，重新处理在最后改名时失败
    old = tmp_path / "video.tmp.mp4"
    old.write_bytes(b"old")
    leftover = tmp_path / "video.7.tmp.mp4"
    leftover.write_bytes(b"leftover")
    with old.open("rb"):
        staging = staging_file(tmp_path, 8)
        assert staging.name == "video.8.tmp.mp4"
        assert old.exists()  # 被占用的先留着
        assert not leftover.exists()  # 没被占用的删掉
        staging.write_bytes(b"new")
        staging.replace(tmp_path / "video.mp4")
    assert (tmp_path / "video.mp4").read_bytes() == b"new"


@pytest.mark.skipif(sys.platform != "win32", reason="只有 Windows 上打开着的文件不能删")
def test_held_source_does_not_fail_the_lesson(tmp_path: Path) -> None:
    # 第 151 课重新处理时：视频已经做好，只是原文件被卡死的 FFmpeg 开着，删不掉
    source = tmp_path / "source.mp4"
    source.write_bytes(b"source")
    with source.open("rb"):
        assert discard(source) is False
    assert source.exists()
    assert discard(source) is True
    assert not source.exists()
