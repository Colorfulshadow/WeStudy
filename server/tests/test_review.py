"""错题本、到期重做。"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

from fake_llm import FakeLlm
from fastapi.testclient import TestClient
from sqlalchemy import select
from test_model import configure, practice_id, submit, wait_ready

from westudy.db import session_scope
from westudy.models import Mistake
from westudy.review import due_date


def _mistake(item_id: int) -> dict[str, Any]:
    with session_scope() as db:
        row = db.scalars(select(Mistake).where(Mistake.item_id == item_id)).one()
        return {"stage": row.stage, "due_on": row.due_on, "mastered": row.mastered}


def _make_due(item_id: int) -> None:
    """把这道错题的到期日改成今天（相当于时间过去了）。"""
    with session_scope() as db:
        db.scalars(select(Mistake).where(Mistake.item_id == item_id)).one().due_on = date.today()


def test_due_dates_follow_the_intervals() -> None:
    today = date(2026, 10, 5)
    intervals = (1, 3, 7, 14, 30)
    assert due_date(intervals, 0, today) == date(2026, 10, 6)
    assert due_date(intervals, 4, today) == date(2026, 11, 4)
    assert due_date(intervals, 5, today) is None  # 五档都过了：不再到期


def test_mistakes_grouped_by_method_and_mastered_by_redo(
    admin: TestClient, fake_llm: FakeLlm, sample: int, join: Callable[..., TestClient]
) -> None:
    configure(admin, fake_llm)
    lesson = admin.get(f"/api/lessons/{sample}").json()
    course_id = lesson["course"]["id"]
    first = practice_id(admin, lesson["units"][0]["id"])
    second = practice_id(admin, lesson["units"][1]["id"])
    third = practice_id(admin, lesson["units"][2]["id"])
    assert admin.get("/api/mistakes").json()["groups"] == []

    assert submit(admin, first, "错了")["verdict"] == "wrong"
    assert submit(admin, second, "做了一半")["verdict"] == "partial"
    assert submit(admin, third, "错了")["verdict"] == "wrong"
    # 批改完不自动进错题本，由自己决定加不加
    assert admin.get("/api/mistakes").json()["groups"] == []
    assert admin.get(f"/api/practice/{first}").json()["in_mistakes"] is False
    for item in (first, second, third):
        assert admin.put(f"/api/practice/{item}/mistake").json() == {"in_mistakes": True}
    assert admin.get(f"/api/practice/{first}").json()["in_mistakes"] is True
    assert submit(admin, third, "这次对了")["verdict"] == "correct"  # 重做答对：已掌握

    book = admin.get("/api/mistakes").json()
    assert [(g["method"], g["open_count"]) for g in book["groups"]] == [
        ("三角代换", 1),
        ("定积分换元法", 1),
    ]
    entry = book["groups"][1]["mistakes"][0]
    assert entry["item_id"] == first and entry["last_verdict"] == "wrong" and not entry["mastered"]
    assert entry["unit_idx"] == 1 and entry["lesson_id"] == sample
    assert entry["prompt"].startswith("计算") and entry["course_id"] == course_id
    assert book["due_count"] == 0  # 第 1 天才到期
    assert [c["id"] for c in book["courses"]] == [course_id]

    # 显示已掌握：第 3 单元那道题出现，标着已掌握
    everything = admin.get("/api/mistakes?mastered=true").json()
    mastered = [m for g in everything["groups"] for m in g["mistakes"] if m["mastered"]]
    assert [m["item_id"] for m in mastered] == [third]

    # 筛选
    assert len(admin.get(f"/api/mistakes?course={course_id}").json()["groups"]) == 2
    assert admin.get("/api/mistakes?course=9999").json()["groups"] == []
    assert len(admin.get("/api/mistakes?subject=数学").json()["groups"]) == 2
    assert admin.get("/api/mistakes?subject=英语").json()["groups"] == []
    # 错题只属于自己；别人加不了自己看不到的题
    other = join()
    assert other.get("/api/mistakes").json() == {
        "groups": [],
        "due_count": 0,
        "due_courses": [],
        "courses": [],
    }
    assert other.put(f"/api/practice/{first}/mistake").status_code in (403, 404)

    # 移出错题本；本来就不在里面再移一次也算成功
    assert admin.delete(f"/api/practice/{second}/mistake").json() == {"in_mistakes": False}
    assert admin.delete(f"/api/practice/{second}/mistake").json() == {"in_mistakes": False}
    remaining = admin.get("/api/mistakes").json()["groups"]
    assert [(g["method"], g["open_count"]) for g in remaining] == [("定积分换元法", 1)]
    # 答错一道不在错题本里的题：不会自己回来
    assert submit(admin, second, "又错了")["verdict"] == "wrong"
    assert admin.get(f"/api/practice/{second}").json()["in_mistakes"] is False


def test_due_redo_moves_through_the_stages(
    admin: TestClient, fake_llm: FakeLlm, sample: int
) -> None:
    configure(admin, fake_llm)
    lesson = admin.get(f"/api/lessons/{sample}").json()
    course_id = lesson["course"]["id"]
    item_id = practice_id(admin, lesson["units"][0]["id"])
    today = date.today()

    submit(admin, item_id, "错了")
    admin.put(f"/api/practice/{item_id}/mistake")
    assert _mistake(item_id) == {
        "stage": 0,
        "due_on": today + timedelta(days=1),
        "mastered": False,
    }
    assert admin.get("/api/mistakes/due").json() == []

    _make_due(item_id)
    book = admin.get("/api/mistakes").json()
    assert book["due_count"] == 1 and book["due_courses"] == ["高等数学·基础（示例）"]
    due = admin.get("/api/mistakes/due").json()
    assert [m["item_id"] for m in due] == [item_id] and due[0]["due"] is True

    # 答对进下一档（3 天后），并且算已掌握；到期的题不再出现
    submit(admin, item_id, "对了")
    assert _mistake(item_id) == {
        "stage": 1,
        "due_on": today + timedelta(days=3),
        "mastered": True,
    }
    assert admin.get("/api/mistakes/due").json() == []
    # 已掌握的题到期了照样要重做（间隔重复）
    _make_due(item_id)
    assert admin.get("/api/mistakes").json()["due_count"] == 1
    # 答错回到第一档
    submit(admin, item_id, "又错了")
    assert _mistake(item_id) == {
        "stage": 0,
        "due_on": today + timedelta(days=1),
        "mastered": False,
    }

    # 课程关掉“到期重做”：不再有到期的题；再打开：按当前的档重新排上
    _make_due(item_id)
    admin.patch(f"/api/courses/{course_id}", json={"review_enabled": False})
    assert _mistake(item_id)["due_on"] is None
    assert admin.get("/api/mistakes").json()["due_count"] == 0
    admin.patch(f"/api/courses/{course_id}", json={"review_enabled": True})
    assert _mistake(item_id)["due_on"] == today + timedelta(days=1)


def test_mistakes_survive_reprepare(admin: TestClient, fake_llm: FakeLlm, sample: int) -> None:
    configure(admin, fake_llm)
    lesson = admin.get(f"/api/lessons/{sample}").json()
    item_id = practice_id(admin, lesson["units"][0]["id"])
    admin.put(f"/api/lessons/{sample}/progress", json={"unit_idx": 1})
    submit(admin, item_id, "错了")
    admin.put(f"/api/practice/{item_id}/mistake")

    admin.post(f"/api/lessons/{sample}/reprepare")
    wait_ready(admin, sample)
    admin.put(f"/api/lessons/{sample}/progress", json={"switch_version": True})
    assert len(admin.get(f"/api/lessons/{sample}").json()["units"]) == 3  # 已经换成新内容

    # 旧内容里的错题还在错题本里，还能重做；只是不再有“回到单元”
    [group] = admin.get("/api/mistakes").json()["groups"]
    [entry] = group["mistakes"]
    assert entry["item_id"] == item_id and entry["unit_idx"] is None
    assert admin.get(f"/api/units/{entry['unit_id']}").status_code == 200
    assert submit(admin, item_id, "这次对了")["verdict"] == "correct"
    assert admin.get("/api/mistakes").json()["groups"] == []
