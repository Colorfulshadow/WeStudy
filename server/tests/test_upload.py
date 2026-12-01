from __future__ import annotations

import hashlib
import time
from collections.abc import Callable
from pathlib import Path

from fastapi.testclient import TestClient

from westudy.lessons import place_new_lessons
from westudy.models import Lesson
from westudy.pipeline.stt import Window, is_hallucination, merge, own_segments, plan_windows
from westudy.uploads import CHUNK_SIZE


def _course(client: TestClient, name: str = "线性代数·强化") -> int:
    response = client.post(
        "/api/courses", json={"name": name, "subject": "数学", "category": "强化"}
    )
    assert response.status_code == 200, response.text
    return int(response.json()["id"])


def _file(name: str, size: int, mtime: int = 1_700_000_000_000) -> dict[str, object]:
    return {"filename": name, "size": size, "mtime_ms": mtime}


def _item(title: str, name: str, size: int, seq: int | None) -> dict[str, object]:
    return {
        "title": title,
        "title_edited": False,
        "title_weak": False,
        "seq": seq,
        "file": _file(name, size),
    }


def _send(client: TestClient, upload_id: int, index: int, data: bytes) -> int:
    return client.put(
        f"/api/uploads/{upload_id}/chunks/{index}",
        content=data,
        headers={
            "content-type": "application/octet-stream",
            "x-chunk-sha256": hashlib.sha256(data).hexdigest(),
        },
    ).status_code


def test_new_lessons_go_to_their_numbered_places() -> None:
    def lesson(seq: int | None) -> Lesson:
        return Lesson(title=str(seq), seq=seq)

    first, second, fourth = lesson(1), lesson(2), lesson(4)
    third, unnumbered, fifth = lesson(3), lesson(None), lesson(5)
    ordered = place_new_lessons([first, second, fourth], [fifth, unnumbered, third])
    # 已有第 1、2、4 讲：新来的第 3 讲插在 2 和 4 之间，第 5 讲在后面，没有序号的排到最后
    assert ordered == [first, second, third, fourth, fifth, unnumbered]
    # 已有的课时末尾有一个没序号的（答疑）：新来的第 3 讲排在第 2 讲后面、答疑前面
    qa, late = lesson(None), lesson(3)
    assert place_new_lessons([first, second, qa], [late]) == [first, second, late, qa]
    assert place_new_lessons([qa], [late]) == [qa, late]


def test_batch_upload_resume_and_processing(
    admin: TestClient, tiny_video: Path, data_dir: Path
) -> None:
    course_id = _course(admin)
    video = tiny_video.read_bytes()
    created = admin.post(
        f"/api/courses/{course_id}/lessons",
        json={
            "batch_id": "batch-1",
            "items": [
                _item("第1讲：行列式", "01 行列式.mp4", len(video), 1),
                _item("第2讲：矩阵", "02 矩阵.mp4", len(video), 2),
            ],
        },
    )
    assert created.status_code == 200, created.text
    first, second = created.json()

    # 新课程：上传面板里的顺序就是课时的顺序
    rows = admin.get(f"/api/courses/{course_id}").json()["lessons"]
    assert [row["title"] for row in rows] == ["第1讲：行列式", "第2讲：矩阵"]
    assert all(row["status"] == "uploading" for row in rows)

    upload = first["upload"]
    assert upload["chunk_size"] == CHUNK_SIZE and upload["total_chunks"] == 1
    # 校验值不对的分片被拒绝
    bad = admin.put(
        f"/api/uploads/{upload['id']}/chunks/0",
        content=video,
        headers={"content-type": "application/octet-stream", "x-chunk-sha256": "0" * 64},
    )
    assert bad.status_code == 422 and bad.json()["code"] == "chunk_checksum_mismatch"
    assert admin.post(f"/api/uploads/{upload['id']}/complete").status_code == 409

    assert _send(admin, upload["id"], 0, video) == 204
    assert _send(admin, upload["id"], 0, video) == 204  # 同一片重发相同内容：算成功
    assert _send(admin, upload["id"], 0, video[:-1] + b"x") == 409  # 同一片换了内容：拒绝

    # 关掉页面再把同一个文件拖进来：按文件名、大小、修改时间认出没传完的那一个
    matches = admin.post(
        "/api/uploads",
        json={"files": [_file("02 矩阵.mp4", len(video)), _file("别的.mp4", 5)]},
    ).json()
    assert [m["index"] for m in matches] == [0]
    assert matches[0]["lesson_id"] == second["lesson_id"] and matches[0]["upload"]["received"] == []

    assert admin.post(f"/api/uploads/{upload['id']}/complete").status_code == 204
    assert admin.post(f"/api/uploads/{upload['id']}/complete").status_code == 204  # 重复完成无害

    # 上传完成后自动处理视频；语音识别模型还没下载，停在“等待语音识别模型”
    deadline = time.monotonic() + 60
    row = {}
    while time.monotonic() < deadline:
        row = admin.get(f"/api/courses/{course_id}").json()["lessons"][0]
        if row["status"] not in ("uploading", "processing"):
            break
        time.sleep(0.3)
    assert row["status"] == "interrupted" and row["interrupt_reason"] == "no_stt_model"
    assert row["video_ready"] is True and 1500 <= row["duration_ms"] <= 2500
    assert (data_dir / "videos" / str(first["lesson_id"]) / "video.mp4").is_file()
    assert not list((data_dir / "videos" / str(first["lesson_id"])).glob("source.*"))
    assert admin.get(f"/api/lessons/{first['lesson_id']}/video").status_code == 200

    # 撤销：放弃没传完的那一个，课时一起删掉
    assert admin.delete(f"/api/uploads/{second['upload']['id']}").status_code == 204
    assert len(admin.get(f"/api/courses/{course_id}").json()["lessons"]) == 1


def test_unplayable_file(admin: TestClient) -> None:
    course_id = _course(admin)
    garbage = b"this is not a video" * 10
    created = admin.post(
        f"/api/courses/{course_id}/lessons",
        json={"batch_id": "b", "items": [_item("坏文件", "坏文件.mp4", len(garbage), None)]},
    ).json()
    upload_id = created[0]["upload"]["id"]
    assert _send(admin, upload_id, 0, garbage) == 204
    assert admin.post(f"/api/uploads/{upload_id}/complete").status_code == 204
    deadline = time.monotonic() + 30
    row = {}
    while time.monotonic() < deadline:
        row = admin.get(f"/api/courses/{course_id}").json()["lessons"][0]
        if row["status"] == "unplayable":
            break
        time.sleep(0.3)
    assert row["status"] == "unplayable" and row["error"] == "不支持的视频格式"


def test_only_videos_and_only_editors(admin: TestClient, join: Callable[..., TestClient]) -> None:
    course_id = _course(admin)
    pdf = admin.post(
        f"/api/courses/{course_id}/lessons",
        json={"batch_id": "b", "items": [_item("讲义", "讲义.pdf", 10, None)]},
    )
    assert pdf.status_code == 422 and pdf.json()["code"] == "not_video"
    guest = join()
    denied = guest.post(
        f"/api/courses/{course_id}/lessons",
        json={"batch_id": "b", "items": [_item("x", "x.mp4", 10, None)]},
    )
    assert denied.status_code == 404  # 不是课程成员，连课程都看不到


def test_subject_packs(admin: TestClient) -> None:
    subjects = {s["name"]: s for s in admin.get("/api/subjects").json()}
    assert set(subjects) == {"数学", "英语", "政治", "计算机"}
    assert "高数" in subjects["数学"]["keywords"] and subjects["数学"]["review_default_on"] is True


def test_transcript_windows_follow_the_verified_rules() -> None:
    windows = plan_windows(1_500_000)
    assert [(w.start_ms, w.end_ms) for w in windows] == [
        (0, 600_000),
        (600_000, 1_200_000),
        (1_200_000, 1_500_000),
    ]
    assert (windows[1].extract_start_ms, windows[1].extract_end_ms) == (598_000, 1_202_000)
    assert (windows[2].extract_start_ms, windows[2].extract_end_ms) == (1_198_000, 1_500_000)

    window = Window(1, 600_000, 1_200_000, 598_000, 1_202_000)
    owned = own_segments(
        window,
        [
            {"start_ms": 0, "end_ms": 1500, "text": "属于上一窗"},  # 中点在 598.75 秒
            {"start_ms": 1500, "end_ms": 4500, "text": " 属于 这一窗 "},  # 中点在 601 秒
            {"start_ms": 603_000, "end_ms": 603_900, "text": "属于下一窗"},
        ],
    )
    assert owned == [{"s": 600_000, "e": 602_500, "t": "属于 这一窗"}]

    merged = merge(
        [
            {"s": 5000, "e": 6000, "t": "第二句"},
            {"s": 1000, "e": 2000, "t": "第一句"},
            {"s": 1800, "e": 2600, "t": "第一句"},  # 1.5 秒内的重复
            {"s": 9000, "e": 9500, "t": "谢谢观看！"},  # 幻听
        ]
    )
    assert [s["t"] for s in merged] == ["第一句", "第二句"]
    assert is_hallucination("字幕由 Amara.org 社区提供")
