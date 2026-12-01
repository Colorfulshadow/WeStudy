from __future__ import annotations

from collections.abc import Callable

from fastapi.testclient import TestClient


def test_library_course_and_lesson(admin: TestClient, sample: int) -> None:
    courses = admin.get("/api/courses").json()
    assert len(courses) == 1
    card = courses[0]
    assert card["subject"] == "数学" and card["lesson_count"] == 1 and card["started"] is False

    course = admin.get(f"/api/courses/{card['id']}").json()
    assert course["role"] == "owner"
    row = course["lessons"][0]
    assert row["status"] == "ready" and row["unit_count"] == 8 and row["learned_count"] == 0

    lesson = admin.get(f"/api/lessons/{sample}").json()
    assert [u["idx"] for u in lesson["units"]] == list(range(1, 9))
    assert all(u["ready"] and not u["learned"] for u in lesson["units"])
    assert lesson["progress"] == {
        "unit_idx": 1,
        "tab": 0,
        "view": "study",
        "video_ms": 0,
        "study_seconds": 0,
        "finished": False,
        "learned": [],
        "watched_percent": 0,
    }
    assert lesson["estimated_minutes"] > 0
    assert lesson["update_available"] is False


def test_unit_content_hides_solution(admin: TestClient, sample: int) -> None:
    unit_id = admin.get(f"/api/lessons/{sample}").json()["units"][2]["id"]
    unit = admin.get(f"/api/units/{unit_id}").json()
    assert unit["title"] == "分部积分法"
    # 示例课时是以前的讲义：知识点当讲解，方法的三条当老师的重点，例题不变
    assert unit["body"]["explain"][0]["source_ms"] == (1 * 3600 + 12 * 60 + 4) * 1000
    assert unit["body"]["explain"][1]["tag"] == "standard"
    assert unit["body"]["examples"][1]["tag"] == "ai"
    assert [p["label"] for p in unit["body"]["points"]] == ["什么时候用", "怎么选 u", "常见错误"]
    assert unit["body"]["terms"] == [] and unit["body"]["remember"] == []
    assert "solution" not in str(unit) and "rubric" not in str(unit)

    state = admin.get(f"/api/practice/{unit['practice_id']}").json()
    assert state["item"]["prompt"].startswith("计算")
    assert state["item"]["hint_total"] == 2
    assert state["hints"] == [] and state["attempts"] == [] and state["draft"] is None
    assert "solution" not in state["item"] and "rubric" not in state["item"]


def test_practice_draft_hints_submit(admin: TestClient, sample: int) -> None:
    lesson = admin.get(f"/api/lessons/{sample}").json()
    unit = admin.get(f"/api/units/{lesson['units'][2]['id']}").json()
    item = unit["practice_id"]

    # 开始学习：记下位置，之后提交练习才会算已学
    assert (
        admin.put(f"/api/lessons/{sample}/progress", json={"unit_idx": 3, "tab": 3}).json()[
            "unit_idx"
        ]
        == 3
    )

    draft = {"mode": "type", "text": "设 u = ln x", "strokes": ""}
    assert admin.put(f"/api/practice/{item}/draft", json=draft).status_code == 204
    assert admin.get(f"/api/practice/{item}").json()["draft"] == {**draft, "base_attempt_id": None}

    assert len(admin.post(f"/api/practice/{item}/hints").json()["hints"]) == 1
    assert len(admin.post(f"/api/practice/{item}/hints").json()["hints"]) == 2
    assert len(admin.post(f"/api/practice/{item}/hints").json()["hints"]) == 2  # 最多两条

    # 没提交过不能看参考解答
    assert admin.get(f"/api/practice/{item}/solution").status_code == 403
    empty = admin.post(f"/api/practice/{item}/attempts", data={"mode": "type", "text": "  "})
    assert empty.status_code == 422 and empty.json()["code"] == "empty_answer"

    attempt = admin.post(
        f"/api/practice/{item}/attempts", data={"mode": "type", "text": "x²/2·ln x − x²/4"}
    ).json()
    assert attempt["status"] == "grading"
    assert attempt["blocked"] == "no_model"  # 还没配置模型：答案已保存，配置后自动批改
    assert attempt["hints_used"] == 2
    assert attempt["previous_id"] is None and attempt["can_revise"] is True
    # 还在批改的不能接着改
    still = admin.post(f"/api/attempts/{attempt['id']}/revise")
    assert still.status_code == 422 and still.json()["code"] == "still_grading"

    state = admin.get(f"/api/practice/{item}").json()
    assert state["draft"] is None and state["hints"] == []
    assert len(state["attempts"]) == 1
    assert "+C" in admin.get(f"/api/practice/{item}/solution").json()["solution"]

    after = admin.get(f"/api/lessons/{sample}").json()
    assert after["units"][2]["learned"] is True and after["units"][2]["grading"] is True
    assert admin.get(f"/api/attempts/{attempt['id']}").json()["id"] == attempt["id"]


def test_handwriting_images_are_stored_on_white(admin: TestClient, sample: int) -> None:
    import io

    from PIL import Image

    lesson = admin.get(f"/api/lessons/{sample}").json()
    item = admin.get(f"/api/units/{lesson['units'][0]['id']}").json()["practice_id"]
    buffer = io.BytesIO()
    Image.new("RGBA", (2400, 1800), (0, 0, 0, 0)).save(buffer, "PNG")
    files = [("images", ("page1.png", buffer.getvalue(), "image/png"))]
    attempt = admin.post(f"/api/practice/{item}/attempts", data={"mode": "hand"}, files=files)
    assert attempt.status_code == 200, attempt.text
    assert attempt.json()["image_count"] == 1

    image = admin.get(f"/api/attempts/{attempt.json()['id']}/images/1")
    stored = Image.open(io.BytesIO(image.content))
    assert max(stored.size) == 1600  # 长边缩到 1600
    assert stored.convert("RGB").getpixel((10, 10)) == (255, 255, 255)  # 透明处铺成白底

    bad = admin.post(
        f"/api/practice/{item}/attempts",
        data={"mode": "photo"},
        files=[("images", ("x.png", b"not an image", "image/png"))],
    )
    assert bad.status_code == 422 and bad.json()["code"] == "bad_image"


def test_progress_and_continue(admin: TestClient, sample: int) -> None:
    assert admin.get("/api/me/continue").json() == []
    progress = admin.put(
        f"/api/lessons/{sample}/progress",
        json={"unit_idx": 3, "tab": 1, "learned_idx": 1, "add_seconds": 90},
    ).json()
    assert progress["study_seconds"] == 90 and progress["finished"] is False
    admin.put(f"/api/lessons/{sample}/progress", json={"learned_idx": 2})
    # 用时也记在当前单元上（版本:序号）；只看视频时不算某个单元
    admin.put(f"/api/lessons/{sample}/progress", json={"add_seconds": 30})
    admin.put(f"/api/lessons/{sample}/progress", json={"view": "video", "add_seconds": 40})
    admin.put(f"/api/lessons/{sample}/progress", json={"view": "study"})
    from sqlalchemy import select

    from westudy.db import session_scope
    from westudy.models import Progress

    with session_scope() as db:
        row = db.scalars(select(Progress).where(Progress.lesson_id == sample)).one()
        assert row.unit_seconds == {"1:3": 120} and row.study_seconds == 160

    cards = admin.get("/api/me/continue").json()
    assert len(cards) == 1
    card = cards[0]
    assert card["kind"] == "resume" and card["unit_idx"] == 3 and card["unit_count"] == 8
    assert [s["state"] for s in card["segments"]][:4] == ["done", "done", "current", "todo"]
    assert card["frame_ms"] == (1 * 3600 + 11 * 60 + 50) * 1000

    # 视频和单元并排看：记住这个视图，封面用视频停下的那一帧
    split = admin.put(
        f"/api/lessons/{sample}/progress", json={"view": "split", "video_ms": 4_400_000}
    ).json()
    assert split["view"] == "split"
    assert admin.get("/api/me/continue").json()[0]["frame_ms"] == 4_400_000

    course_id = admin.get("/api/courses").json()[0]["id"]
    row = admin.get(f"/api/courses/{course_id}").json()["lessons"][0]
    assert row["learned_count"] == 2 and row["finished"] is False

    for idx in range(3, 9):
        last = admin.put(f"/api/lessons/{sample}/progress", json={"learned_idx": idx}).json()
    assert last["finished"] is True
    assert admin.get("/api/courses").json()[0]["finished_count"] == 1
    # 这门课没有下一个课时了，不再出现在“继续学习”里
    assert admin.get("/api/me/continue").json() == []


def test_watching_the_video_counts_as_learning(admin: TestClient, sample: int) -> None:
    """只看视频的人：单元那一段实际播放过八成算已学，单元都学了这节课就学完；自己也能标。"""
    lesson = admin.get(f"/api/lessons/{sample}").json()
    units = lesson["units"]
    first, second = units[0], units[1]
    url = f"/api/lessons/{sample}/progress"

    def play(*ranges: tuple[int, int]) -> dict:
        response = admin.put(url, json={"watched": [list(r) for r in ranges]})
        assert response.status_code == 200, response.text
        result: dict = response.json()
        return result

    # 第 1 单元看了八成五：已学；第 2 单元只看了一半：还不算
    length = first["end_ms"] - first["start_ms"]
    progress = play((first["start_ms"], first["start_ms"] + int(length * 0.85)))
    assert progress["learned"] == [1]
    half = (second["end_ms"] - second["start_ms"]) // 2
    assert play((second["start_ms"], second["start_ms"] + half))["learned"] == [1]
    # 分两次看完另一半（中间隔了几百毫秒也接得上）：第 2 单元也算已学
    progress = play((second["start_ms"] + half + 400, second["end_ms"]))
    assert progress["learned"] == [1, 2]
    assert 0 < progress["watched_percent"] < 100

    # 课程页：只看视频也有进度
    course_id = lesson["course"]["id"]
    row = admin.get(f"/api/courses/{course_id}").json()["lessons"][0]
    assert row["learned_count"] == 2 and row["watched_percent"] == progress["watched_percent"]

    # 看到结尾：所有单元都已学，这节课学完了；拖过去的（没报告的）不算
    progress = play((second["end_ms"], lesson["row"]["duration_ms"] + 60_000))  # 超出的截掉
    assert progress["learned"] == list(range(1, 9)) and progress["finished"] is True
    assert progress["watched_percent"] >= 90  # 开头、单元之间的闲话没看

    # 标为没学过：已学的、看过的都清掉；用时保留
    admin.put(url, json={"add_seconds": 30})
    cleared = admin.put(url, json={"finished": False}).json()
    assert (cleared["learned"], cleared["finished"], cleared["watched_percent"]) == ([], False, 0)
    assert cleared["study_seconds"] == 30
    # 标为已学完：全部单元都算已学
    marked = admin.put(url, json={"finished": True}).json()
    assert marked["learned"] == list(range(1, 9)) and marked["finished"] is True

    # 坏的片段不要
    assert admin.put(url, json={"watched": [[5, 1, 2]]}).status_code == 422
    # 播放器给的位置带小数：取整，不整个拒掉（以前带小数的那次播放位置就丢了）
    floats = admin.put(url, json={"video_ms": 1234.6, "watched": [[1000.4, 2000.7]]})
    assert floats.status_code == 200 and floats.json()["video_ms"] == 1235


def test_watching_a_lesson_without_units(admin: TestClient, sample: int) -> None:
    """还没整理出单元的课（只有视频）：整节播放过九成算学完；单元后来整理出来了，看过的照样算。"""
    from sqlalchemy import update

    from westudy.db import session_scope
    from westudy.models import Unit

    duration = admin.get(f"/api/lessons/{sample}").json()["row"]["duration_ms"]
    with session_scope() as db:
        db.execute(update(Unit).where(Unit.lesson_id == sample).values(version=99))
    url = f"/api/lessons/{sample}/progress"
    assert admin.put(url, json={"watched": [[0, int(duration * 0.5)]]}).json()["finished"] is False
    course_id = admin.get(f"/api/lessons/{sample}").json()["course"]["id"]
    row = admin.get(f"/api/courses/{course_id}").json()["lessons"][0]
    assert row["watched_percent"] == 50 and row["unit_count"] == 0
    done = admin.put(url, json={"watched": [[int(duration * 0.5), int(duration * 0.95)]]}).json()
    assert done["finished"] is True and done["watched_percent"] == 95

    # 单元回来了（整理好了）：下一次记进度时按看过的部分把单元记为已学
    with session_scope() as db:
        db.execute(update(Unit).where(Unit.lesson_id == sample).values(version=1))
    learned = admin.put(url, json={"tab": 0}).json()["learned"]
    assert learned and learned == sorted(learned) and 8 not in learned  # 最后 5% 没看


def test_video_captions_transcript_frame(admin: TestClient, sample: int) -> None:
    video = admin.get(f"/api/lessons/{sample}/video", headers={"range": "bytes=0-99"})
    assert video.status_code == 206 and len(video.content) == 100
    captions = admin.get(f"/api/lessons/{sample}/captions.vtt")
    assert captions.text.startswith("WEBVTT") and "-->" in captions.text
    sentences = admin.get(f"/api/lessons/{sample}/transcript").json()["sentences"]
    assert len(sentences) > 30 and sentences == sorted(sentences, key=lambda s: s["s"])
    frame = admin.get(f"/api/lessons/{sample}/frame?ms=1000")
    assert frame.status_code == 200 and frame.headers["content-type"] == "image/jpeg"


def test_rename_reorder_search_delete(admin: TestClient, sample: int) -> None:
    renamed = admin.patch(f"/api/lessons/{sample}", json={"title": "第12讲：分部积分"}).json()
    assert renamed["title"] == "第12讲：分部积分"

    hits = admin.get("/api/search", params={"q": "分部积分"}).json()
    assert [le["id"] for le in hits["lessons"]] == [sample]
    assert hits["units"][0]["title"] == "分部积分法"
    assert admin.get("/api/search", params={"q": "100%"}).json()["units"] == []

    course_id = admin.get("/api/courses").json()[0]["id"]
    assert (
        admin.put(
            f"/api/courses/{course_id}/lesson-order", json={"lesson_ids": [sample]}
        ).status_code
        == 204
    )
    assert (
        admin.put(f"/api/courses/{course_id}/lesson-order", json={"lesson_ids": []}).status_code
        == 422
    )
    assert admin.delete(f"/api/lessons/{sample}").status_code == 204
    assert admin.get(f"/api/lessons/{sample}").status_code == 404
    assert admin.delete(f"/api/courses/{course_id}").status_code == 204
    assert admin.get("/api/courses").json() == []


def test_other_people_cannot_see_my_course(
    admin: TestClient, sample: int, join: Callable[..., TestClient]
) -> None:
    guest = join()
    assert guest.get("/api/courses").json() == []
    assert guest.get(f"/api/lessons/{sample}").status_code == 404
    unit_id = admin.get(f"/api/lessons/{sample}").json()["units"][0]["id"]
    assert guest.get(f"/api/units/{unit_id}").status_code == 404
    item = admin.get(f"/api/units/{unit_id}").json()["practice_id"]
    assert guest.get(f"/api/practice/{item}").status_code == 404
    assert guest.get("/api/search", params={"q": "积分"}).json()["lessons"] == []
