"""随时提问：选中单元里的一段内容问模型。"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from conftest import wait_until
from fake_llm import FakeLlm
from fastapi.testclient import TestClient
from sqlalchemy import select
from test_model import configure

from westudy.asking import _transcript
from westudy.db import session_scope
from westudy.models import Transcript, Unit


def _answered(admin: TestClient, question_id: int) -> dict[str, Any]:
    wait_until(lambda: admin.get(f"/api/questions/{question_id}").json()["status"] != "asking")
    result: dict[str, Any] = admin.get(f"/api/questions/{question_id}").json()
    return result


def test_ask_about_a_selection(
    admin: TestClient, fake_llm: FakeLlm, sample: int, join: Callable[..., TestClient]
) -> None:
    unit_id = admin.get(f"/api/lessons/{sample}").json()["units"][0]["id"]
    refused = admin.post(f"/api/units/{unit_id}/questions", json={"quote": "换元必换限"})
    assert refused.status_code == 422 and refused.json()["code"] == "no_model"  # 还没配置模型
    configure(admin, fake_llm)
    empty = admin.post(f"/api/units/{unit_id}/questions", json={"quote": " ", "question": ""})
    assert empty.status_code == 422 and empty.json()["code"] == "empty"
    assert admin.post("/api/units/999999/questions", json={"quote": "x"}).status_code == 404

    # 只选了一段、没写问题：当作“没看懂，讲一下这段”；单元内容和字幕都发过去，打了缓存标记
    asked = admin.post(f"/api/units/{unit_id}/questions", json={"quote": "换元必换限"}).json()
    assert asked["status"] == "asking" and asked["quote"] == "换元必换限"
    done = _answered(admin, asked["id"])
    assert done["status"] == "answered"
    assert "关于「换元必换限」：没看懂，讲一下这段。" in done["answer"]
    assert "（看过字幕）" in done["answer"]
    call = [c for c in fake_llm.log if c["task"] == "ask"][-1]
    assert call["cache_marks"] == 3  # 公共规则和学科、任务说明、这个单元的内容和字幕

    # 追问：带上这个单元前面的问答
    follow = admin.post(f"/api/units/{unit_id}/questions", json={"question": "举个例子"}).json()
    assert _answered(admin, follow["id"])["answer"].startswith("接着上面说，")
    listed = admin.get(f"/api/units/{unit_id}/questions").json()
    assert [q["id"] for q in listed] == [asked["id"], follow["id"]]  # 从早到晚

    # 只有自己看得到
    other = join()
    assert other.get(f"/api/questions/{asked['id']}").status_code == 404
    assert other.get(f"/api/units/{unit_id}/questions").status_code in (403, 404)

    # 没答上来：显示原因，可以再问一次
    fake_llm.control.update(fail="down")
    failed = _answered(
        admin, admin.post(f"/api/units/{unit_id}/questions", json={"quote": "积分限"}).json()["id"]
    )
    assert failed["status"] == "failed" and "连不上" in failed["error"]
    fake_llm.control.update(fail="")
    assert admin.post(f"/api/questions/{failed['id']}/retry").json()["status"] == "asking"
    assert _answered(admin, failed["id"])["status"] == "answered"

    # 删掉一条
    assert admin.delete(f"/api/questions/{asked['id']}").status_code == 204
    remaining = [q["id"] for q in admin.get(f"/api/units/{unit_id}/questions").json()]
    assert remaining == [follow["id"], failed["id"]]
    purposes = {share["label"] for share in admin.get("/api/usage").json()["by_purpose"]}
    assert "提问" in purposes


def test_transcript_is_cut_to_the_unit(admin: TestClient, sample: int) -> None:
    """只带这个单元时间范围里的字幕，每行带时间。"""
    with session_scope() as db:
        unit = db.scalars(select(Unit).where(Unit.lesson_id == sample).order_by(Unit.idx)).all()[1]
        transcript = db.get(Transcript, sample)
        assert transcript is not None
        inside = [s for s in transcript.sentences if unit.start_ms <= s["s"] <= unit.end_ms]
        text = _transcript(db, unit)
    lines = text.splitlines()
    assert inside and len(lines) == len(inside)
    assert lines[0].endswith(inside[0]["t"]) and lines[0][:1].isdigit()
