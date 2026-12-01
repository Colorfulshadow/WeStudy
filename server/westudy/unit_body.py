"""单元内容的结构（见 DESIGN.md 2.2「单元的四页」）。

2026-11-03 起的新版讲义（body 里有 "format": 2）分两层：先是 AI 写的讲解，再是老师这节课独有的东西。

- terms：先弄清楚的几个词。
- explain：讲解，从头讲清楚；detail 是“讲细一点”，默认收起。
- remember：要记住的几条。
- points：老师的重点（考点、强调、口诀、思路），带老师讲到的时刻。
- skip：老师说了解即可、可以略过的。
- examples：老师讲过的例题。

以前的讲义（知识点 / 例题 / 方法）不重新整理也能照常学：读出来时换成新的形状——
知识点当讲解，方法的三条（什么时候用 / 怎么做 / 常见错误）当老师的重点，例题不变。
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel

Tag = Literal["", "ai", "standard", "outline"]
FORMAT = 2


class Term(BaseModel):
    term: str
    body: str


class ExplainBlock(BaseModel):
    title: str
    body: str  # Markdown + LaTeX
    detail: str = ""  # 讲细一点：推导、证明、边界情况，默认收起
    source_ms: int | None = None  # 老师讲到这里的时刻
    tag: Tag = ""  # 只有以前的讲义有：AI 补充 / 标准知识 / 仅讲框架


class Point(BaseModel):
    label: str  # 考点 / 强调 / 口诀 / 思路；以前的讲义是 什么时候用 / 怎么做 / 常见错误
    body: str
    source_ms: int | None = None


class ExampleStep(BaseModel):
    label: str
    body: str


class Example(BaseModel):
    title: str
    body: str = ""
    steps: list[ExampleStep] = []
    source_ms: int | None = None
    tag: Tag = ""


class UnitBody(BaseModel):
    terms: list[Term] = []
    explain: list[ExplainBlock] = []
    remember: list[str] = []
    points: list[Point] = []
    skip: str = ""
    examples: list[Example] = []


def normalize(body: dict[str, Any] | None) -> dict[str, Any]:
    """存着的 body → 新版的形状。以前的讲义按模块说明里的对应关系换过来。"""
    body = body or {}
    if body.get("format") == FORMAT:
        return body
    return {
        "terms": [],
        "explain": [
            {
                "title": point.get("title", ""),
                "body": point.get("body", ""),
                "source_ms": point.get("source_ms"),
                "tag": point.get("tag", ""),
            }
            for point in body.get("knowledge", [])
        ],
        "remember": [],
        "points": [
            {"label": point.get("label", ""), "body": point.get("body", "")}
            for point in body.get("method", [])
        ],
        "skip": "",
        "examples": body.get("examples", []),
    }


def unit_body(body: dict[str, Any] | None) -> UnitBody:
    return UnitBody.model_validate(normalize(body))


def key_points_text(body: dict[str, Any] | None) -> str:
    """要记住的几条和老师的重点：批改、换题时当“方法要点”发给模型。"""
    shaped = normalize(body)
    rows = [f"- {line}" for line in shaped["remember"]]
    rows += [f"- {p.get('label', '')}：{p.get('body', '')}" for p in shaped["points"]]
    return "\n".join(rows)


def examples_text(body: dict[str, Any] | None) -> str:
    blocks = []
    for example in normalize(body)["examples"]:
        steps = "\n".join(
            f"- {s.get('label', '')}：{s.get('body', '')}" for s in example.get("steps") or []
        )
        parts = [f"### {example.get('title', '')}", example.get("body", ""), steps]
        blocks.append("\n\n".join(part for part in parts if part))
    return "\n\n".join(blocks)


def explain_text(body: dict[str, Any] | None) -> str:
    shaped = normalize(body)
    parts = [f"- **{t.get('term', '')}**：{t.get('body', '')}" for t in shaped["terms"]]
    for block in shaped["explain"]:
        detail = block.get("detail") or ""
        text = f"### {block.get('title', '')}\n\n{block.get('body', '')}"
        parts.append(f"{text}\n\n{detail}" if detail else text)
    return "\n\n".join(parts)


# 读得快慢：讲义里的字（公式按原文算），每分钟约这么多，连同中途提问、回看。
# 以前的讲义按 2026-10 底计组第 7-8、11-12 讲的实际用时算（每分钟 56–81 字，含做题）；
# 新版讲义写得更好懂，先按 150 估，等 progress.unit_seconds 记得多了再校准。
READ_CHARS_PER_MINUTE = {FORMAT: 150, 1: 80}
PRACTICE_MINUTES = 6  # 做一题、看批改
MIN_UNIT_MINUTES = 3


def study_minutes(body: dict[str, Any] | None) -> int:
    """学一个单元大约要多久：读讲义（不算收起的“讲细一点”）加做一题。

    以前按视频时长的 0.35 倍估，4 小时的课显示 1 小时出头，实际学了 3–4 小时（2026-11-03 查过）。
    """
    rate = READ_CHARS_PER_MINUTE[FORMAT if (body or {}).get("format") == FORMAT else 1]
    shaped = normalize(body)
    texts = [t.get("body", "") for t in shaped["terms"]]
    texts += [f"{b.get('title', '')}{b.get('body', '')}" for b in shaped["explain"]]
    texts += shaped["remember"]
    texts += [p.get("body", "") for p in shaped["points"]]
    texts.append(examples_text(body))
    chars = len(re.sub(r"\s+", "", "".join(texts)))
    return max(MIN_UNIT_MINUTES, round(chars / rate) + PRACTICE_MINUTES)
