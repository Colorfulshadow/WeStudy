"""配置模型、整理、批改、换题、用量（模型是 fake_llm.py 里的假服务）。"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from conftest import wait_until
from fake_llm import FakeLlm
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from westudy.db import session_scope
from westudy.llm import parse_reply
from westudy.llm.base import normalize_base_url
from westudy.models import Attempt, LlmCall, PracticeItem
from westudy.pipeline.prepare import (
    MAX_FRAMES,
    Line,
    SplitUnit,
    frame_budget,
    parse_clock,
    pick_frame_times,
    split_spans,
    transcript_lines,
)

KEY = "sk-fake-0123456789"


def configure(
    admin: TestClient, fake: FakeLlm, model: str = "claude-fake", **extra: Any
) -> dict[str, Any]:
    body = {"base_url": fake.url, "model": model, "api_key": KEY, "protocol_pref": "auto", **extra}
    response = admin.post("/api/settings/model/test", json=body)
    assert response.status_code == 200, response.text
    result: dict[str, Any] = response.json()
    return result


def lesson_row(admin: TestClient, lesson_id: int) -> dict[str, Any]:
    row: dict[str, Any] = admin.get(f"/api/lessons/{lesson_id}").json()["row"]
    return row


def wait_ready(admin: TestClient, lesson_id: int) -> dict[str, Any]:
    wait_until(lambda: lesson_row(admin, lesson_id)["status"] in ("ready", "interrupted"))
    detail: dict[str, Any] = admin.get(f"/api/lessons/{lesson_id}").json()
    return detail


def submit(admin: TestClient, item_id: int, text: str) -> dict[str, Any]:
    response = admin.post(f"/api/practice/{item_id}/attempts", data={"mode": "type", "text": text})
    assert response.status_code == 200, response.text
    attempt_id = response.json()["id"]
    wait_until(lambda: admin.get(f"/api/attempts/{attempt_id}").json()["status"] != "grading")
    attempt: dict[str, Any] = admin.get(f"/api/attempts/{attempt_id}").json()
    return attempt


def practice_id(admin: TestClient, unit_id: int) -> int:
    return int(admin.get(f"/api/units/{unit_id}").json()["practice_id"])


# ---------- 不调用模型的部分 ----------


GRAMMAR = {
    "": frozenset({"knowledge", "method"}),
    "knowledge": frozenset({"heading"}),
}


def test_reply_tags_are_read_as_raw_markdown() -> None:
    """标记里面原样写：反斜杠、换行、< > 都不转义；不是约定的标记就是正文。"""
    raw = (
        "<think>先想想 <knowledge> 怎么写</think>\n好的：\n```xml\n"
        '<knowledge source="0:05:10" tag="ai">\n'
        "<heading>邻接矩阵</heading>\n"
        "空间 $O(|V|^2)$，$\\frac{1}{2}$ 和 $a\\neq b$。\n\n"
        "| 结构 | 空间 |\n|---|---|\n| 邻接表 | $O(|V|+|E|)$ |\n\n"
        '```c\n#include <stdio.h>\nprintf("%d\\n", x); // <title>a<b</title>\n```\n'
        "</knowledge>\n"
        '<method label="怎么做">先 → 后</method>\n'
        "```\n以上。"
    )
    root = parse_reply(raw, GRAMMAR)
    (point,) = root.all("knowledge")
    assert point.attrs == {"source": "0:05:10", "tag": "ai"}
    assert point.get("heading") == "邻接矩阵"
    assert point.text == (
        "空间 $O(|V|^2)$，$\\frac{1}{2}$ 和 $a\\neq b$。\n\n"
        "| 结构 | 空间 |\n|---|---|\n| 邻接表 | $O(|V|+|E|)$ |\n\n"
        '```c\n#include <stdio.h>\nprintf("%d\\n", x); // <title>a<b</title>\n```'
    )
    (method,) = root.all("method")
    assert method.attrs == {"label": "怎么做"} and method.text == "先 → 后"
    assert root.get("missing") == ""


def test_reply_with_an_unclosed_tag_is_a_format_error() -> None:
    for raw in ("<knowledge>\n<heading>标题</heading>\n正文", "<method>没有结束"):
        with pytest.raises(ValueError, match="没有结束标记"):
            parse_reply(raw, GRAMMAR)
    assert parse_reply("好的，我来回答这个问题。", GRAMMAR).children == []


def test_base_url_forms() -> None:
    assert (
        normalize_base_url("https://api.example.com/v1/", "anthropic") == "https://api.example.com"
    )
    assert normalize_base_url("https://api.example.com", "openai") == "https://api.example.com/v1"
    assert normalize_base_url("http://localhost:11434/v1", "openai") == "http://localhost:11434/v1"
    custom = "https://open.example.cn/api/paas/v4"
    assert normalize_base_url(custom + "/chat/completions", "openai") == custom
    assert (
        normalize_base_url("https://x.example/anthropic", "anthropic")
        == "https://x.example/anthropic"
    )


def test_transcript_lines_and_spans() -> None:
    sentences = [
        {"s": i * 4000, "e": i * 4000 + 3500, "t": f"第{i}句话讲了一些内容"} for i in range(30)
    ]
    lines = transcript_lines(sentences)
    assert 5 < len(lines) < 30  # 并成了行，但没有并成一大段
    assert lines[0].start_ms == 0 and lines[-1].end_ms == 29 * 4000 + 3500
    assert parse_clock("[1:12:04]") == 4_324_000 and parse_clock("12:04") == 724_000
    assert parse_clock("没有时间") is None

    rows = [Line(i * 60_000, i * 60_000 + 50_000, "x") for i in range(10)]
    units = [
        SplitUnit(title="后", start="0:05:00", end="0:09:00"),
        SplitUnit(title="前", start="0:00:00", end="0:05:00"),  # 和后一个重叠一行
        SplitUnit(title="坏", start="不知道", end="0:03:00"),
    ]
    spans = split_spans(rows, units)
    assert [(first, last, unit.title) for first, last, unit in spans] == [
        (0, 5, "前"),
        (6, 9, "后"),
    ]


def test_frames_prefer_the_moment_before_a_page_turn() -> None:
    scores = [(0, 0.0), (60_000, 0.01), (120_000, 0.5), (180_000, 0.02), (240_000, 0.4)]
    # 两次换页：取换页前的画面（60 秒、180 秒），加上单元结尾
    assert pick_frame_times(scores, 0, 300_000) == [60_000, 180_000, 240_000]
    # 没有换页：按时间均匀取
    still = [(i * 30_000, 0.01) for i in range(11)]
    assert len(pick_frame_times(still, 0, 300_000)) == frame_budget(0, 300_000) == 5  # 5 分钟 5 张
    assert len(pick_frame_times([], 0, 300_000)) == 5


def test_frames_catch_slide_turns_in_a_screen_recording() -> None:
    """录屏的幻灯片：平时画面几乎不变（0.0002），换一页只变 0.01 上下。

    数据结构第 9-10 讲第 2 单元：例题在 1:05:45 换上来，1:06:20 换成下一单元的第 12 页，
    单元在 1:06:26 结束。题目那一页（换页前 1:06:15 的画面）必须给模型看。
    """
    start, end = 1_969_346, 3_985_957
    turns = {2_634_933: 0.058, 3_189_933: 0.034, 3_944_933: 0.012, 3_979_933: 0.018}
    scores = [
        (ms, turns.get(ms, 0.0002)) for ms in range(1_969_933, end, 5_000)
    ]  # 关键帧每 5 秒一个
    picks = pick_frame_times(scores, start, end)
    assert {ms - 5_000 for ms in turns} <= set(picks)  # 每次换页前的那一页都在，包括 1:06:15 的例题
    assert picks[-1] == scores[-1][0]  # 单元结尾也在

    # 换页太多：留变化最大的那些（真换页 0.05，在页上写几笔 0.01），连同结尾不超过预算
    many = [(i * 5_000, 0.05 if i % 20 == 0 else 0.01 if i % 2 else 0.0001) for i in range(1, 121)]
    picks = pick_frame_times(many, 0, 600_000)  # 10 分钟：10 张
    assert len(picks) == frame_budget(0, 600_000) == 10
    assert {ms - 5_000 for ms, score in many if score == 0.05} <= set(picks)
    assert frame_budget(0, 60 * 60_000) == MAX_FRAMES


def test_frames_are_skipped_when_ffmpeg_cannot_start(monkeypatch: pytest.MonkeyPatch) -> None:
    """Windows 偶尔在启动 FFmpeg 时报“另一个程序正在使用此文件”（WinError 32）。

    2026-10-16 批量重新整理时两节课因为一张截图停在了“整理中断”：截图取不到就不要这张。
    """
    from westudy.pipeline import media

    def busy(*_args: Any, **_kwargs: Any) -> Any:
        raise PermissionError(32, "另一个程序正在使用此文件，进程无法访问。")

    monkeypatch.setattr(media, "run", busy)
    assert media.frame_jpeg(Path("video.mp4"), 1_000) is None
    assert media.keyframe_scores(Path("video.mp4"), 0, 60_000) == []


# ---------- 测试连接 ----------


def test_connection_test_finds_protocol_and_abilities(
    admin: TestClient, fake_llm: FakeLlm, join: Callable[..., TestClient]
) -> None:
    assert admin.get("/api/settings/model").json()["tested_ok"] is False

    result = configure(admin, fake_llm, "claude-fake")
    settings = result["settings"]
    assert result["ok"] and settings["protocol"] == "anthropic"
    assert settings["supports_images"] and settings["supports_cache"]
    assert settings["key_tail"] == "6789" and "sk-fake" not in str(result)

    # 不是 claude 开头：先试 OpenAI 兼容协议
    settings = configure(admin, fake_llm, "gpt-fake")["settings"]
    assert settings["protocol"] == "openai" and not settings["supports_cache"]
    # 名字像 Claude，但这个地址只有 OpenAI 兼容接口（中转）
    assert configure(admin, fake_llm, "claude-openai-only")["settings"]["protocol"] == "openai"
    # 不改密钥（传 null）时沿用已保存的
    kept = configure(admin, fake_llm, "claude-fake", api_key=None)
    assert kept["ok"] and kept["settings"]["key_tail"] == "6789"
    # 不支持图片
    assert configure(admin, fake_llm, "gpt-noimage")["settings"]["supports_images"] is False

    # 各种失败：说出原因，原来的配置不动
    for change, reason in (
        ({"api_key": "bad-key"}, "密钥无效"),
        ({"model": "missing-model"}, "没有这个模型"),
        ({"model": "gpt-noformat"}, "没有按要求的格式输出"),
        ({"base_url": "http://127.0.0.1:9"}, "地址打不开"),
        ({"api_key": "no-quota"}, "额度不足"),
    ):
        failed = configure(admin, fake_llm, **{"model": "claude-fake", **change})
        assert failed["ok"] is False and reason in failed["error"], failed
        assert failed["settings"]["model"] == "gpt-noimage" and failed["settings"]["tested_ok"]

    wrong = admin.post(
        "/api/settings/model/test",
        json={"base_url": "ftp://x", "model": "m", "api_key": "", "protocol_pref": "auto"},
    )
    assert wrong.status_code == 422
    # 普通成员看不了、改不了模型设置
    member = join()
    assert member.get("/api/settings/model").status_code == 403
    assert member.get("/api/usage").status_code == 403


def test_connection_test_adapts_to_picky_endpoints(admin: TestClient, fake_llm: FakeLlm) -> None:
    from westudy.db import session_scope
    from westudy.models import ModelConfig

    assert configure(admin, fake_llm, "gpt-picky-noeffort")["ok"]
    with session_scope() as db:
        config = db.get(ModelConfig, 1)
        assert config is not None
        assert config.quirks == {
            "effort": False,
            "token_param": "max_completion_tokens",
            "stream_usage": False,
        }
        assert config.api_key_enc and KEY not in config.api_key_enc  # 密钥是加密保存的
    assert configure(admin, fake_llm, "claude-noeffort")["ok"]
    with session_scope() as db:
        config = db.get(ModelConfig, 1)
        assert config is not None and config.quirks == {"effort": False}


def test_advanced_settings(admin: TestClient) -> None:
    saved = admin.put(
        "/api/settings/model",
        json={"auto_retry": False, "effort_grade": "medium", "price_input": 15, "price_output": 75},
    ).json()
    assert saved["auto_retry"] is False and saved["effort_grade"] == "medium"
    assert saved["effort_prepare"] == "medium" and saved["max_output_tokens"] == 8000
    assert admin.put("/api/settings/model", json={"max_output_tokens": 10}).status_code == 422


# ---------- 整理 ----------


def test_lesson_waits_for_model_then_prepares(
    admin: TestClient, fake_llm: FakeLlm, raw_sample: int
) -> None:
    row = lesson_row(admin, raw_sample)
    assert (row["status"], row["interrupt_reason"]) == ("interrupted", "no_model")

    configure(admin, fake_llm, "claude-fake")  # 配好模型：等着它的课时自动继续
    detail = wait_ready(admin, raw_sample)
    assert detail["row"]["status"] == "ready"
    units = detail["units"]
    assert [unit["title"] for unit in units] == ["第甲部分", "第乙部分", "第丙部分"]
    assert all(unit["ready"] for unit in units)
    assert units[0]["end_ms"] <= units[1]["start_ms"] <= units[2]["start_ms"]
    assert detail["title"].startswith("第12讲")  # 标题不是“只有数字或日期”：模型给的标题不会覆盖它

    unit = admin.get(f"/api/units/{units[1]['id']}").json()
    assert unit["method"] == "方法乙"
    body = unit["body"]
    assert body["terms"] == [
        {"term": "原函数", "body": "导数等于被积函数的那个函数，例如 $x^2$ 是 $2x$ 的原函数。"}
    ]
    first, second = body["explain"]
    assert first["body"].endswith("$\\frac{1}{2}\\theta^2$。")
    assert first["detail"] == "推导：对 $\\theta^2$ 求导再除以 2。"
    assert units[1]["start_ms"] <= first["source_ms"] <= units[1]["end_ms"]
    assert second["source_ms"] is None and second["detail"] == ""  # 编造的时间被丢掉
    assert body["remember"] == ["先找原函数，再代上下限。", "上限减下限。"]
    assert [(p["label"], p["source_ms"] is not None) for p in body["points"]] == [
        ("考点", True),
        ("口诀", False),
    ]
    assert body["skip"] == "反常积分的部分了解即可。"
    # 划分单元时给的重要程度和课时概要
    assert [u["importance"] for u in units] == ["key", "skim", ""]
    assert detail["summary"].startswith("这节课讲三部分")
    assert all(u["minutes"] >= 3 for u in units)
    assert detail["estimated_minutes"] == sum(u["minutes"] for u in units)
    state = admin.get(f"/api/practice/{unit['practice_id']}").json()
    assert "\\int_0^2" in state["item"]["prompt"] and state["item"]["hint_total"] == 2

    # 一节课：1 次划分单元 + 每个单元 1 次；先单独跑第 1 个单元，再并发跑其余的
    calls = [c for c in fake_llm.log if c["task"] in ("split", "unit")]
    assert [c["task"] for c in calls] == ["split", "unit", "unit", "unit"]
    assert calls[1]["parallel"] == 1 and calls[1]["write"] > 0
    assert all(c["read"] > 0 for c in calls[2:])  # 后面的单元读到了缓存
    assert all(c["cache_marks"] == 3 for c in calls[1:])

    usage = admin.get("/api/usage").json()
    assert usage["cache_hit_rate"] > 0 and usage["cost"] is None
    labels = {share["label"] for share in usage["by_purpose"]}
    assert labels == {"整理", "测试"}
    assert usage["by_course"][0]["label"].startswith("高等数学")
    assert len(usage["days"]) == 7 and usage["days"][-1]["output_tokens"] > 0
    admin.put("/api/settings/model", json={"price_input": 15, "price_output": 75})
    assert admin.get("/api/usage?range=month").json()["cost"] > 0


def test_split_that_stops_early_is_asked_again(
    admin: TestClient, fake_llm: FakeLlm, raw_sample: int
) -> None:
    """划分出的单元只盖住了一小截字幕（模型写到一半就停了）：带着这个情况再划分一次。"""
    configure(admin, fake_llm, "claude-shortsplit")
    detail = wait_ready(admin, raw_sample)
    splits = [c for c in fake_llm.log if c["task"] == "split"]
    assert len(splits) == 2
    assert [u["title"] for u in detail["units"]] == ["第甲部分", "第乙部分", "第丙部分"]


def test_model_markdown_is_stored_as_written(
    admin: TestClient, fake_llm: FakeLlm, raw_sample: int
) -> None:
    """标记外面的话、思考过程、包在外面的代码块都不要；正文里的代码、公式、表格原样存下。"""
    configure(admin, fake_llm, "claude-chatty")
    detail = wait_ready(admin, raw_sample)
    unit = admin.get(f"/api/units/{detail['units'][0]['id']}").json()
    first = unit["body"]["explain"][0]["body"]
    assert "$\\frac{1}{2}\\theta^2$。" in first
    assert '#include <stdio.h>\nif (a<b && $PATH) printf("%d\\n", x);' in first
    assert first.endswith("| 邻接矩阵 | $O(|V|^2)$ |")
    assert unit["body"]["explain"][1]["body"] == "$$\\int_a^b f(x)\\,dx = F(b) - F(a)$$"


def test_openai_protocol_prepares_too(
    admin: TestClient, fake_llm: FakeLlm, raw_sample: int
) -> None:
    configure(admin, fake_llm, "gpt-fake")
    detail = wait_ready(admin, raw_sample)
    assert detail["row"]["status"] == "ready" and len(detail["units"]) == 3
    assert admin.get("/api/usage").json()["cache_hit_rate"] > 0  # 相同的开头由服务商自动缓存


def test_quota_interrupts_then_continue_finishes(
    admin: TestClient, fake_llm: FakeLlm, raw_sample: int
) -> None:
    fake_llm.control.update(fail="quota", fail_after=2)  # 划分单元和第 1 个单元成功，之后限流
    configure(admin, fake_llm, "claude-fake")
    detail = wait_ready(admin, raw_sample)
    row = detail["row"]
    assert (row["status"], row["interrupt_reason"]) == ("interrupted", "quota")
    assert row["retry_at"] is not None and "额度" in row["error"]  # 开着自动重试：10 分钟后再试
    assert (row["progress_done"], row["progress_total"]) == (1, 3)
    assert [unit["ready"] for unit in detail["units"]] == [True, False, False]  # 好了的单元已经能学

    fake_llm.control.update(fail="")
    assert admin.post(f"/api/lessons/{raw_sample}/continue").status_code == 200
    detail = wait_ready(admin, raw_sample)
    assert detail["row"]["status"] == "ready" and all(u["ready"] for u in detail["units"])
    # 继续时只做没做完的两个单元，不重新划分
    tasks = [c["task"] for c in fake_llm.log if c["status"] == 200 and c["task"] != "probe"]
    assert tasks == ["split", "unit", "unit", "unit"]


def test_truncated_unit_is_asked_again_with_more_room(
    admin: TestClient, fake_llm: FakeLlm, raw_sample: int
) -> None:
    """内容多的单元写到输出上限被截断：上限翻倍再问，整理照常完成，不停在“整理中断”。"""
    fake_llm.control.update(need_tokens=20_000)  # 单元的回答要 2 万 token 才写得完
    configure(admin, fake_llm, "claude-fake")  # 单次最大输出默认 8000，加思考余量 6000
    detail = wait_ready(admin, raw_sample)
    assert detail["row"]["status"] == "ready" and all(u["ready"] for u in detail["units"])
    units = [c for c in fake_llm.log if c["task"] == "unit"]
    assert sorted({c["max_tokens"] for c in units}) == [14_000, 22_000]
    assert sum(c["cut"] for c in units) == 3  # 每个单元先被截断一次
    with session_scope() as db:
        errors = db.scalars(select(LlmCall.error).where(LlmCall.purpose == "prepare")).all()
    assert errors.count("truncated") == 3  # 截断的那次也记了用量


def test_unit_too_long_even_at_the_ceiling_interrupts(
    admin: TestClient, fake_llm: FakeLlm, raw_sample: int
) -> None:
    fake_llm.control.update(need_tokens=1_000_000)
    configure(admin, fake_llm, "claude-fake")
    row = wait_ready(admin, raw_sample)["row"]
    assert (row["status"], row["interrupt_reason"]) == ("interrupted", "failed")
    assert "写不完" in row["error"]
    caps = [c["max_tokens"] for c in fake_llm.log if c["task"] == "unit"]
    assert caps[:4] == [
        14_000,
        22_000,
        38_000,
        54_000,
    ]  # 8000 → 16000 → 32000 → 48000（上限），各加思考余量


def test_no_auto_retry_and_daily_limit(
    admin: TestClient, fake_llm: FakeLlm, raw_sample: int
) -> None:
    admin.put("/api/settings/model", json={"auto_retry": False, "daily_call_limit": 2})
    configure(admin, fake_llm, "claude-fake")
    row = wait_ready(admin, raw_sample)["row"]
    # 每日上限 2 次：划分单元 + 第 1 个单元之后停下；关了自动重试就不排下一次
    assert (row["status"], row["interrupt_reason"]) == ("interrupted", "quota")
    assert row["retry_at"] is None and "上限" in row["error"]
    assert row["progress_done"] == 1


def test_weak_title_is_replaced_by_the_model(
    admin: TestClient, fake_llm: FakeLlm, raw_sample: int
) -> None:
    from westudy.db import session_scope
    from westudy.models import Lesson

    with session_scope() as db:
        lesson = db.get(Lesson, raw_sample)
        assert lesson is not None
        lesson.title = "VID_20250312_1430"
        lesson.title_weak = True
    configure(admin, fake_llm, "claude-fake")
    assert wait_ready(admin, raw_sample)["title"] == "模型起的课时标题"


def test_reprepare_keeps_old_units_until_switch(
    admin: TestClient, fake_llm: FakeLlm, sample: int
) -> None:
    assert admin.post(f"/api/lessons/{sample}/reprepare").status_code == 422  # 还没配置模型
    old_units = admin.get(f"/api/lessons/{sample}").json()["units"]
    admin.put(f"/api/lessons/{sample}/progress", json={"unit_idx": 2, "learned_idx": 1})
    configure(admin, fake_llm, "claude-fake")
    fake_llm.control.update(delay=0.3)
    assert admin.post(f"/api/lessons/{sample}/reprepare").status_code == 200
    busy = admin.get(f"/api/lessons/{sample}").json()
    assert busy["row"]["status"] == "processing" and len(busy["units"]) == 8  # 旧单元照常能学
    assert admin.post(f"/api/lessons/{sample}/reprepare").status_code == 409

    detail = wait_ready(admin, sample)
    assert detail["row"]["status"] == "ready"
    assert detail["update_available"] and len(detail["units"]) == 8
    assert detail["units"][0]["learned"] is True

    switched = admin.put(f"/api/lessons/{sample}/progress", json={"switch_version": True})
    assert switched.json()["unit_idx"] == 1
    detail = admin.get(f"/api/lessons/{sample}").json()
    assert not detail["update_available"] and len(detail["units"]) == 3
    assert not any(unit["learned"] for unit in detail["units"])
    # 没人在学的旧单元已经删掉
    assert admin.get(f"/api/units/{old_units[0]['id']}").status_code == 404


# ---------- 批改、错题、换题 ----------


def test_answers_wait_for_model_then_get_graded(
    admin: TestClient, fake_llm: FakeLlm, sample: int
) -> None:
    units = admin.get(f"/api/lessons/{sample}").json()["units"]
    item_id = practice_id(admin, units[0]["id"])
    waiting = admin.post(
        f"/api/practice/{item_id}/attempts", data={"mode": "type", "text": "这样做是错的"}
    ).json()
    assert (waiting["status"], waiting["blocked"]) == ("grading", "no_model")

    configure(admin, fake_llm, "claude-fake")  # 配好模型：存着的作答自动批改
    wait_until(lambda: admin.get(f"/api/attempts/{waiting['id']}").json()["status"] == "graded")
    graded = admin.get(f"/api/attempts/{waiting['id']}").json()
    assert graded["verdict"] == "wrong" and "上下限" in graded["comment"]
    assert graded["next_step"]
    course_id = admin.get(f"/api/lessons/{sample}").json()["course"]["id"]
    assert admin.get(f"/api/courses/{course_id}").json()["mistake_count"] == 0  # 不自动进错题本
    assert admin.get(f"/api/lessons/{sample}").json()["units"][0]["verdict"] == "wrong"
    admin.put(f"/api/practice/{item_id}/mistake")  # 自己加进去
    assert admin.get(f"/api/courses/{course_id}").json()["mistake_count"] == 1

    # 半对还留在错题本里；重做答对一次就算已掌握
    assert submit(admin, item_id, "做了一半")["verdict"] == "partial"
    assert admin.get(f"/api/courses/{course_id}").json()["mistake_count"] == 1
    assert submit(admin, item_id, "u = 1 - x^2，结果 1/3")["verdict"] == "correct"
    assert admin.get(f"/api/courses/{course_id}").json()["mistake_count"] == 0

    # 看不清：不算错，让用户重新提交
    unclear = submit(admin, item_id, "（看不清）")
    assert unclear["status"] == "failed" and "看不清" in unclear["error"] and not unclear["verdict"]
    # 模型出错：这次作答标成失败，可以点“重新批改”
    fake_llm.control.update(fail="down")
    failed = submit(admin, item_id, "再来一次")
    assert failed["status"] == "failed" and "连不上" in failed["error"]
    fake_llm.control.update(fail="")
    assert admin.post(f"/api/attempts/{failed['id']}/regrade").json()["status"] == "grading"
    wait_until(lambda: admin.get(f"/api/attempts/{failed['id']}").json()["status"] == "graded")

    purposes = {share["label"] for share in admin.get("/api/usage").json()["by_purpose"]}
    assert "批改" in purposes


def test_handwriting_goes_to_the_model_as_images(
    admin: TestClient, fake_llm: FakeLlm, sample: int, data_dir: Path
) -> None:
    import io

    from PIL import Image

    configure(admin, fake_llm, "claude-fake")
    item_id = practice_id(admin, admin.get(f"/api/lessons/{sample}").json()["units"][0]["id"])
    buffer = io.BytesIO()
    Image.new("RGBA", (1200, 900), (0, 0, 0, 0)).save(buffer, "PNG")
    files = [("images", (f"page{n}.png", buffer.getvalue(), "image/png")) for n in (1, 2)]
    attempt = admin.post(f"/api/practice/{item_id}/attempts", data={"mode": "hand"}, files=files)
    attempt_id = attempt.json()["id"]
    wait_until(lambda: admin.get(f"/api/attempts/{attempt_id}").json()["status"] == "graded")
    graded = admin.get(f"/api/attempts/{attempt_id}").json()
    assert graded["verdict"] == "partial" and "2 张图" in graded["comment"]
    assert [c["images"] for c in fake_llm.log if c["task"] == "grade"] == [2]

    # 换成不支持图片的模型：手写和拍照在提交时就被拒绝
    configure(admin, fake_llm, "gpt-noimage")
    refused = admin.post(f"/api/practice/{item_id}/attempts", data={"mode": "hand"}, files=files)
    assert refused.status_code == 422 and refused.json()["code"] == "images_unsupported"
    assert admin.get(f"/api/practice/{item_id}").json()["images_supported"] is False


def test_revise_on_the_last_answer(admin: TestClient, fake_llm: FakeLlm, sample: int) -> None:
    """接着改：上一次的作答放回草稿，改完再交；批改时上一次也发给模型，对照着说改得怎样。"""
    import io

    from PIL import Image

    configure(admin, fake_llm, "claude-fake")
    units = admin.get(f"/api/lessons/{sample}").json()["units"]

    # 打字：错 → 接着改 → 草稿就是上一次写的，记着在哪次上改
    item_id = practice_id(admin, units[0]["id"])
    first = submit(admin, item_id, "上下限代错了")
    assert first["verdict"] == "wrong" and first["change"] == "" and first["can_revise"]
    draft = admin.post(f"/api/attempts/{first['id']}/revise").json()
    assert draft == {
        "mode": "type",
        "text": "上下限代错了",
        "strokes": "",
        "base_attempt_id": first["id"],
    }
    assert admin.get(f"/api/practice/{item_id}").json()["draft"] == draft  # 刷新后还在接着改
    second = submit(admin, item_id, "上下限换成 t 的取值，结果 1/3")
    assert second["previous_id"] == first["id"] and second["verdict"] == "correct"
    # 上一次的作答、判定和当时的评价都发给了模型
    assert second["change"] == "修改正确（上一次判定：错，看过当时的评价）"
    assert admin.get(f"/api/practice/{item_id}").json()["draft"] is None  # 交了草稿就用掉了
    # 从空白开始的作答不对照
    assert submit(admin, item_id, "从头写一遍")["change"] == ""

    # 再做一次：草稿清掉，不再记着上一次
    admin.post(f"/api/attempts/{second['id']}/revise")
    assert admin.delete(f"/api/practice/{item_id}/draft").status_code == 204
    assert admin.get(f"/api/practice/{item_id}").json()["draft"] is None
    assert submit(admin, item_id, "又写了一遍")["previous_id"] is None

    # 手写：笔迹跟着作答存下来，接着改时放回纸上；两次的图片都发给模型
    item_id = practice_id(admin, units[1]["id"])
    buffer = io.BytesIO()
    Image.new("RGB", (1200, 900), "white").save(buffer, "PNG")
    page = ("images", ("page1.png", buffer.getvalue(), "image/png"))
    strokes = '{"v":2,"strokes":[{"pts":[[10,10,0.5],[20,20,0.5]]}]}'
    hand = admin.post(
        f"/api/practice/{item_id}/attempts",
        data={"mode": "hand", "strokes": strokes},
        files=[page, page],
    ).json()
    wait_until(lambda: admin.get(f"/api/attempts/{hand['id']}").json()["status"] == "graded")
    draft = admin.post(f"/api/attempts/{hand['id']}/revise").json()
    assert (draft["mode"], draft["strokes"]) == ("hand", strokes)
    revised = admin.post(
        f"/api/practice/{item_id}/attempts", data={"mode": "hand", "strokes": strokes}, files=[page]
    ).json()
    wait_until(lambda: admin.get(f"/api/attempts/{revised['id']}").json()["status"] == "graded")
    revised = admin.get(f"/api/attempts/{revised['id']}").json()
    assert revised["previous_id"] == hand["id"] and revised["change"].startswith(
        "修改有误（上一次判定：半对"
    )
    assert [c["images"] for c in fake_llm.log if c["task"] == "grade"][-1] == 3

    # 这个功能上线以前交的手写没有笔迹：不能接着改
    with session_scope() as db:
        old = db.get(Attempt, hand["id"])
        assert old is not None
        old.strokes = ""
    assert admin.get(f"/api/attempts/{hand['id']}").json()["can_revise"] is False
    legacy = admin.post(f"/api/attempts/{hand['id']}/revise")
    assert legacy.status_code == 422 and legacy.json()["code"] == "no_strokes"


def test_variant_question(
    admin: TestClient, fake_llm: FakeLlm, sample: int, join: Callable[..., TestClient]
) -> None:
    item_id = practice_id(admin, admin.get(f"/api/lessons/{sample}").json()["units"][0]["id"])
    assert admin.post(f"/api/practice/{item_id}/variants").status_code == 422  # 还没配置模型
    configure(admin, fake_llm, "claude-fake")
    assert submit(admin, item_id, "错了")["verdict"] == "wrong"
    admin.put(f"/api/practice/{item_id}/mistake")

    variant = admin.post(f"/api/practice/{item_id}/variants").json()
    assert variant["origin"] == "variant" and variant["status"] == "generating"
    wait_until(
        lambda: admin.get(f"/api/practice/{variant['id']}").json()["item"]["status"] == "ready"
    )
    state = admin.get(f"/api/practice/{variant['id']}").json()
    assert (
        state["item"]["prompt"].startswith("换一道") and state["item"]["method"] == "定积分换元法"
    )
    assert state["item"]["hint_total"] == 2

    # 新题只有点它的人能看到
    course_id = admin.get(f"/api/lessons/{sample}").json()["course"]["id"]
    assert course_id
    assert join().get(f"/api/practice/{variant['id']}").status_code == 404

    # 同类题答对：原题在错题本里算已掌握
    assert admin.get(f"/api/courses/{course_id}").json()["mistake_count"] == 1
    assert submit(admin, variant["id"], "原函数 x^2，结果 8")["verdict"] == "correct"
    assert admin.get(f"/api/courses/{course_id}").json()["mistake_count"] == 0


def test_unit_without_practice_gets_one_on_demand(
    admin: TestClient, fake_llm: FakeLlm, sample: int
) -> None:
    """从旧系统搬来的单元没有现成的题：第一次做题时照着单元的内容出一道，这门课的人都做这一道。"""
    lesson = admin.get(f"/api/lessons/{sample}").json()
    unit_id = lesson["units"][0]["id"]
    with session_scope() as db:
        db.execute(delete(PracticeItem).where(PracticeItem.unit_id == unit_id))
    assert admin.get(f"/api/units/{unit_id}").json()["practice_id"] is None
    refused = admin.post(f"/api/units/{unit_id}/practice")
    assert refused.status_code == 422 and refused.json()["code"] == "no_model"
    assert admin.post("/api/units/999999/practice").status_code == 404

    configure(admin, fake_llm, "claude-fake")
    item = admin.post(f"/api/units/{unit_id}/practice").json()
    assert item["origin"] == "unit" and item["status"] == "generating"
    assert admin.post(f"/api/units/{unit_id}/practice").json()["id"] == item["id"]  # 不会出两道
    assert admin.get(f"/api/units/{unit_id}").json()["practice_id"] == item["id"]
    wait_until(lambda: admin.get(f"/api/practice/{item['id']}").json()["item"]["status"] == "ready")
    state = admin.get(f"/api/practice/{item['id']}").json()
    # 假模型看到发来的是单元内容（没有原题）才会这样开头
    assert state["item"]["prompt"].startswith("做一题")
    assert state["item"]["method"] == "定积分换元法" and state["item"]["hint_total"] == 2
    assert [c["task"] for c in fake_llm.log if c["task"] == "variant"] == ["variant"]

    # 和整理时出的题一样用：课时页上看得到判定，可以加进错题本
    assert submit(admin, item["id"], "错了")["verdict"] == "wrong"
    assert admin.get(f"/api/lessons/{sample}").json()["units"][0]["verdict"] == "wrong"
    admin.put(f"/api/practice/{item['id']}/mistake")
    assert admin.get(f"/api/courses/{lesson['course']['id']}").json()["mistake_count"] == 1

    # 已经有题的单元：返回原来那道，不再出
    other = lesson["units"][1]["id"]
    assert admin.post(f"/api/units/{other}/practice").json()["id"] == practice_id(admin, other)

    # 上次没出成：再要一次就重新出
    with session_scope() as db:
        row = db.scalars(select(PracticeItem).where(PracticeItem.id == item["id"])).one()
        row.status, row.error = "failed", "模型没有按格式回复"
    again = admin.post(f"/api/units/{unit_id}/practice").json()
    assert again["id"] == item["id"] and again["status"] == "generating"
    wait_until(lambda: admin.get(f"/api/practice/{item['id']}").json()["item"]["status"] == "ready")


def test_several_lessons_are_prepared_at_once(
    admin: TestClient, fake_llm: FakeLlm, tiny_video: Path
) -> None:
    """同时整理几节课按设置：设成 2，两节课的“划分单元”同时在跑。"""
    from conftest import _import_sample

    lessons = [_import_sample(tiny_video, prepared=False) for _ in range(2)]
    saved = admin.put("/api/settings/model", json={"prepare_parallel": 2}).json()
    assert saved["prepare_parallel"] == 2
    assert admin.put("/api/settings/model", json={"prepare_parallel": 21}).status_code == 422
    fake_llm.control.update(delay=0.5)
    configure(admin, fake_llm)  # 等着模型的两节课一起开始
    for lesson_id in lessons:
        assert wait_ready(admin, lesson_id)["row"]["status"] == "ready"
    splits = [c for c in fake_llm.log if c["task"] == "split"]
    assert len(splits) == 2 and max(c["parallel"] for c in splits) == 2
