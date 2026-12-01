"""批改、出题（换一道同类题，或给还没有练习的单元出第一道）：两个后台任务（并发 3）。

接口在 practice.py。
"""

from __future__ import annotations

import logging
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import jobs
from .config import get_config
from .db import session_scope, utcnow
from .llm import Element, Grammar, Image, LlmError, Request, Text, load_settings, run_tagged
from .models import Attempt, Course, Job, PracticeItem, Unit
from .pipeline.prepare import PRACTICE_TAGS, PracticeOut, practice_fields
from .prompting import system_for
from .review import record_verdict
from .subjects import pack_for
from .unit_body import examples_text, explain_text, key_points_text

log = logging.getLogger("westudy.grading")

GRADE_OUTPUT_TOKENS = 1500
VARIANT_OUTPUT_TOKENS = 4000


class GradeOut(BaseModel):
    verdict: Literal["correct", "partial", "wrong", "unreadable"]
    comment: str = ""
    next_step: str = ""
    change: str = ""  # 接着上一次改的：改得怎样


# 回复里的标记（写法见 prompts/grade.md、variant.md）
GRADE_GRAMMAR: Grammar = {"": frozenset({"verdict", "comment", "next_step", "change"})}
VARIANT_GRAMMAR: Grammar = {"": frozenset({"practice"}), "practice": PRACTICE_TAGS}
VERDICT_WORDS = {"correct": "对", "partial": "半对", "wrong": "错"}


def read_grade(root: Element) -> GradeOut:
    fields = {name: root.get(name) for name in ("verdict", "comment", "next_step", "change")}
    return GradeOut.model_validate(fields)


def read_variant(root: Element) -> PracticeOut:
    practices = root.all("practice")
    return PracticeOut.model_validate(practice_fields(practices[0] if practices else None))


def item_context(db: Session, item: PracticeItem) -> str:
    """要点、题目、参考解答、评分要点：批改和换题都发这一段。"""
    unit = db.get(Unit, item.unit_id)
    points = key_points_text(unit.body) if unit else ""
    sections = [
        f"## 方法和要点（{item.method or '未命名'}）\n\n{points or '（没有）'}",
        f"## 题目\n\n{item.prompt}",
        f"## 参考解答\n\n{item.solution or '（没有）'}",
        f"## 评分要点\n\n{item.rubric or '（没有）'}",
    ]
    return "\n\n".join(sections)


def unit_context(unit: Unit) -> str:
    """这个单元讲了什么：给还没有练习的单元出题、回答提问时发这一段。"""
    points = key_points_text(unit.body)
    explain = explain_text(unit.body)
    examples = examples_text(unit.body)
    sections = [
        f"## 单元：{unit.title}" + (f"\n\n目标：{unit.goal}" if unit.goal else ""),
        f"## 讲解\n\n{explain or '（没有）'}",
        f"## 方法和要点（{unit.method or '未命名'}）\n\n{points or '（没有）'}",
        f"## 老师讲过的例题\n\n{examples or '（没有）'}",
    ]
    return "\n\n".join(sections)


def answer_parts(attempt: Attempt, head: str, images_ok: bool) -> list[Text | Image]:
    """一次作答：打字的发文字；手写、拍照的按页的顺序发图片（模型看不了图片时只说有几页）。"""
    if not attempt.images:
        return [Text(f"{head}\n\n{attempt.text}")]
    if not images_ok:
        return [Text(f"{head}\n\n（{len(attempt.images)} 张图片，当前模型看不了图片）")]
    answers = get_config().dir("answers")
    parts: list[Text | Image] = [Text(f"{head}\n\n共 {len(attempt.images)} 张图片，按页的顺序：")]
    for name in attempt.images:
        path = answers / name
        if path.is_file():
            kind = "image/png" if path.suffix == ".png" else "image/jpeg"
            parts.append(Image(path.read_bytes(), kind))
    return parts


def previous_parts(previous: Attempt, images_ok: bool) -> list[Text | Image]:
    """接着改的那一次：当时的作答，和当时给学生的判定、评价、下一步。"""
    lines = []
    if previous.status == "graded":
        result = f"判定：{VERDICT_WORDS.get(previous.verdict, previous.verdict)}"
        if previous.comment:
            lines.append(f"当时的评价：{previous.comment}")
        if previous.next_step:
            lines.append(f"当时给的下一步：{previous.next_step}")
    else:
        result = "没有批改成"
        if previous.error:
            lines.append(f"当时没批改成的原因：{previous.error}")
    parts = answer_parts(previous, f"## 学生上一次的作答（{result}）", images_ok)
    if lines:
        parts.append(Text("\n".join(lines)))
    return parts


def pending_attempts(db: Session) -> list[int]:
    """还在等批改的作答（没配置模型时提交的）。"""
    return list(db.scalars(select(Attempt.id).where(Attempt.status == "grading")))


@jobs.handler("grade")
def grade_attempt(job_id: int) -> None:
    settings = load_settings()
    with session_scope() as db:
        job = db.get(Job, job_id)
        attempt = db.get(Attempt, job.target_id) if job else None
        if attempt is None or attempt.status != "grading":
            return
        if settings is None:
            return  # 还没配置模型：作答先存着，配置好以后会重新排上
        item = db.get(PracticeItem, attempt.item_id)
        assert item is not None
        course = db.get(Course, item.course_id)
        if attempt.images and not settings.supports_images:
            attempt.status = "failed"
            attempt.error = "当前模型不支持图片，请改用打字再提交一次"
            return
        attempt_id, course_id, lesson_id = attempt.id, item.course_id, item.lesson_id
        parts: list[Text | Image] = [Text(item_context(db, item))]
        previous = db.get(Attempt, attempt.previous_id) if attempt.previous_id else None
        hints = f"用过 {attempt.hints_used} 条提示"
        if previous is not None:
            # 接着改的：先给上一次的作答和当时的评价，模型对照着说改得怎样
            parts += previous_parts(previous, settings.supports_images)
            head = f"## 学生的作答（这一次：在上一次的作答上接着改的；{hints}）"
        else:
            head = f"## 学生的作答（{hints}）"
        parts += answer_parts(attempt, head, True)
        request = Request(
            system=system_for("grade", pack_for(course.subject if course else "")),
            user=tuple(parts),
            max_output_tokens=min(GRADE_OUTPUT_TOKENS, settings.max_output_tokens),
            effort=settings.effort_grade,
        )

    failure = ""
    out: GradeOut | None = None
    try:
        out = run_tagged(
            "grade",
            request,
            GRADE_GRAMMAR,
            read_grade,
            settings=settings,
            course_id=course_id,
            lesson_id=lesson_id,
        )
    except LlmError as exc:
        failure = exc.message
        log.warning("作答 %s 批改失败：%s %s", attempt_id, exc.kind, exc.detail[:300])

    with session_scope() as db:
        attempt = db.get(Attempt, attempt_id)
        if attempt is None or attempt.status != "grading":
            return
        if out is None:
            attempt.status = "failed"
            attempt.error = failure
            return
        if out.verdict == "unreadable":
            attempt.status = "failed"
            attempt.error = out.comment or "看不清作答，请重拍一张或改用打字"
            return
        attempt.status = "graded"
        attempt.verdict = out.verdict
        attempt.comment = out.comment
        attempt.next_step = out.next_step
        attempt.change = out.change if attempt.previous_id else ""
        attempt.graded_at = utcnow()
        item = db.get(PracticeItem, attempt.item_id)
        if item is not None:
            record_verdict(db, attempt, item)


@jobs.handler("variant")
def make_variant(job_id: int) -> None:
    """出一道题。

    换一道同类题：照着原题出，新题归在同一个方法下，只有点它的人能看到。
    单元自己的题（origin 是 unit、没有原题）：照着单元的内容出，这门课的人都做这一道。
    """
    settings = load_settings()
    with session_scope() as db:
        job = db.get(Job, job_id)
        item = db.get(PracticeItem, job.target_id) if job else None
        if item is None or item.status != "generating":
            return
        parent = db.get(PracticeItem, item.parent_id) if item.parent_id else None
        unit = db.get(Unit, item.unit_id) if item.origin == "unit" else None
        if parent is not None:
            context = item_context(db, parent)
        elif unit is not None:
            context = unit_context(unit)
        else:
            item.status, item.error = "failed", "原题不见了"
            return
        if settings is None:
            item.status, item.error = "failed", "还没有配置模型"
            return
        course = db.get(Course, item.course_id)
        item_id, course_id, lesson_id = item.id, item.course_id, item.lesson_id
        request = Request(
            system=system_for("variant", pack_for(course.subject if course else "")),
            user=(Text(context),),
            max_output_tokens=min(VARIANT_OUTPUT_TOKENS, settings.max_output_tokens),
            effort=settings.effort_prepare,
        )

    failure = ""
    out: PracticeOut | None = None
    try:
        out = run_tagged(
            "variant",
            request,
            VARIANT_GRAMMAR,
            read_variant,
            settings=settings,
            course_id=course_id,
            lesson_id=lesson_id,
        )
    except LlmError as exc:
        failure = exc.message
        log.warning("出题 %s 失败：%s %s", item_id, exc.kind, exc.detail[:300])

    with session_scope() as db:
        item = db.get(PracticeItem, item_id)
        if item is None:
            return
        if out is None:
            item.status = "failed"
            item.error = failure
            return
        item.prompt = out.prompt.strip()
        item.solution = out.solution
        item.rubric = out.rubric
        item.hints = out.hints
        item.status = "ready"
        item.error = ""
