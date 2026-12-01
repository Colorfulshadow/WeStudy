"""备用模型；GPT 一类模型不按标记写时的处理（模型是 fake_llm.py 里的假服务）。"""

from __future__ import annotations

from typing import Any

from conftest import wait_until
from fake_llm import FakeLlm
from fastapi.testclient import TestClient
from test_model import KEY, configure, practice_id, submit

from westudy.llm import service
from westudy.llm.base import Image, Request, Text
from westudy.llm.service import Target, _fit


def add_backup(admin: TestClient, fake: FakeLlm, model: str, **extra: Any) -> dict[str, Any]:
    body = {"base_url": fake.url, "model": model, "api_key": KEY, "protocol_pref": "auto", **extra}
    response = admin.post("/api/settings/model/backups", json=body)
    assert response.status_code == 200, response.text
    result: dict[str, Any] = response.json()
    return result


def first_item(admin: TestClient, lesson_id: int) -> int:
    unit_id = admin.get(f"/api/lessons/{lesson_id}").json()["units"][0]["id"]
    return practice_id(admin, unit_id)


def answered(admin: TestClient, url: str) -> dict[str, Any]:
    wait_until(lambda: admin.get(url).json()["status"] != "asking")
    result: dict[str, Any] = admin.get(url).json()
    return result


def grade_calls(fake: FakeLlm) -> list[dict[str, Any]]:
    return [c for c in fake.log if c["task"] == "grade"]


def test_backup_models_are_managed(admin: TestClient, fake_llm: FakeLlm) -> None:
    configure(admin, fake_llm)
    first = add_backup(admin, fake_llm, "gpt-fake")
    assert first["ok"] is True
    (backup,) = first["settings"]["backups"]
    assert (backup["model"], backup["protocol"]) == ("gpt-fake", "openai") and backup["tested_ok"]
    assert backup["key_tail"] == KEY[-4:]

    # 没通过测试的不保存
    bad = add_backup(admin, fake_llm, "missing-model")
    assert bad["ok"] is False and len(bad["settings"]["backups"]) == 1

    second = add_backup(admin, fake_llm, "claude-fake")["settings"]["backups"]
    ids = [b["id"] for b in second]
    assert [b["model"] for b in second] == ["gpt-fake", "claude-fake"]
    # 调整先后；改一个已有的（密钥留空沿用）
    ordered = admin.put("/api/settings/model/backups/order", json={"ids": ids[::-1]}).json()
    assert [b["model"] for b in ordered["backups"]] == ["claude-fake", "gpt-fake"]
    assert admin.put("/api/settings/model/backups/order", json={"ids": ids[:1]}).status_code == 422
    changed = add_backup(admin, fake_llm, "gpt-other", id=ids[0], api_key=None)
    assert [b["model"] for b in changed["settings"]["backups"]] == ["claude-fake", "gpt-other"]
    # 删掉
    left = admin.delete(f"/api/settings/model/backups/{ids[1]}").json()["backups"]
    assert [b["model"] for b in left] == ["gpt-other"]
    assert admin.delete("/api/settings/model/backups/1").status_code == 404  # 主模型不能这样删


def test_backup_takes_over_when_the_main_model_fails(
    admin: TestClient, fake_llm: FakeLlm, sample: int
) -> None:
    configure(admin, fake_llm, "claude-flaky")  # 测试连接能过，干活时 503
    add_backup(admin, fake_llm, "gpt-fake")
    item_id = first_item(admin, sample)

    assert submit(admin, item_id, "u = 1 - x^2，结果 1/3")["verdict"] == "correct"
    assert [c["model"] for c in grade_calls(fake_llm)] == ["claude-flaky", "gpt-fake"]
    # 出过错的主模型这几分钟先跳过：直接用备用模型
    assert submit(admin, item_id, "做了一半")["verdict"] == "partial"
    assert [c["model"] for c in grade_calls(fake_llm)][2:] == ["gpt-fake"]
    models = {m["label"] for m in admin.get("/api/usage").json()["by_purpose"]}
    assert "批改" in models


def test_model_that_never_follows_the_format_hands_over(
    admin: TestClient, fake_llm: FakeLlm, sample: int
) -> None:
    """格式不对：带着问题再问一次，还不对就换下一个模型。"""
    configure(admin, fake_llm, "claude-badformat")
    add_backup(admin, fake_llm, "gpt-fake")
    attempt = submit(admin, first_item(admin, sample), "u = 1 - x^2，结果 1/3")
    assert attempt["verdict"] == "correct"
    calls = grade_calls(fake_llm)
    assert [c["model"] for c in calls] == ["claude-badformat", "claude-badformat", "gpt-fake"]
    assert [c["corrected"] for c in calls] == [False, True, False]
    assert all(c["reminded"] or c["corrected"] for c in calls)  # 每次请求最后都再说一遍格式


def test_second_try_says_what_was_wrong(admin: TestClient, fake_llm: FakeLlm, sample: int) -> None:
    configure(admin, fake_llm, "gpt-forgetful")
    attempt = submit(admin, first_item(admin, sample), "u = 1 - x^2，结果 1/3")
    assert attempt["verdict"] == "correct"
    assert [c["corrected"] for c in grade_calls(fake_llm)] == [False, True]


def test_plain_answers_without_the_tag_are_kept(
    admin: TestClient, fake_llm: FakeLlm, sample: int
) -> None:
    """GPT 一类模型追问时照着之前问答的样子写“答：……”：整段就是回答，不丢掉。"""
    configure(admin, fake_llm, "gpt-plain")
    unit_id = admin.get(f"/api/lessons/{sample}").json()["units"][0]["id"]
    for question in ("为什么", "举个例子"):
        asked = admin.post(f"/api/units/{unit_id}/questions", json={"question": question})
        done = answered(admin, f"/api/questions/{asked.json()['id']}")
        assert done["status"] == "answered", done
        assert not done["answer"].startswith("答") and question in done["answer"]


def test_images_follow_what_each_model_can_see() -> None:
    blind = Target(endpoint=None, supports_images=False)  # type: ignore[arg-type]
    seeing = Target(endpoint=None, supports_images=True)  # type: ignore[arg-type]
    parts = (Text("字幕"), Image(b"jpeg"))
    frames = Request(system=(), user=parts, max_output_tokens=10, images_optional=True)
    answer = Request(system=(), user=parts, max_output_tokens=10)
    assert _fit(seeing, answer) is answer
    assert _fit(blind, answer) is None  # 作答的图片必须看：这个模型不用
    stripped = _fit(blind, frames)
    assert stripped is not None and stripped.user == (Text("字幕"),)  # 截图去掉照样问


def test_main_model_cooling_down_keeps_the_failure_temporary(
    admin: TestClient, fake_llm: FakeLlm, sample: int
) -> None:
    """主模型刚出过错（先跳过），备用模型又报密钥无效：算暂时用不了（会自动重试），不算密钥坏了。"""
    configure(admin, fake_llm, "claude-flaky")
    add_backup(admin, fake_llm, "gpt-lockedout")
    item_id = first_item(admin, sample)
    first = submit(admin, item_id, "u = 1 - x^2，结果 1/3")
    assert first["status"] == "failed" and "连不上" in first["error"]
    # 线上的情形：主模型还在冷却，备用模型的冷却已经过了（并行的课时各自撞上的时间不同）
    for key in [k for k in service._cooling if k[1] == "gpt-lockedout"]:
        del service._cooling[key]
    second = submit(admin, item_id, "u = 1 - x^2，结果 1/3")  # 跳过主模型，只试了备用模型
    assert [c["model"] for c in grade_calls(fake_llm)][-1] == "gpt-lockedout"
    assert second["status"] == "failed" and "连不上" in second["error"], second["error"]
