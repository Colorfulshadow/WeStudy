"""随时提问：选中单元里的一段内容（或者不选，问整个单元）问模型（DESIGN 2.2「随时提问」）。

一次提问是一个后台任务，网页轮询结果。问答按单元保存，只有提问的人看得到。
发给模型的：这个单元整理好的内容、老师讲这个单元时的字幕、这个单元最近几次问答、选中的文字和问题。
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import jobs
from .auth import CurrentUser, Db
from .courses import require_lesson
from .db import session_scope, utcnow
from .errors import invalid, not_found
from .grading import unit_context
from .llm import Element, Grammar, LlmError, Request, Text, load_settings, run_tagged
from .models import Course, Job, Lesson, Question, Transcript, Unit, User
from .prompting import system_for
from .settings import model_status
from .subjects import pack_for

log = logging.getLogger("westudy.asking")

router = APIRouter(tags=["提问"])

ASK_OUTPUT_TOKENS = 4000
MAX_QUOTE = 2000
MAX_QUESTION = 1000
TRANSCRIPT_CHARS = 12_000  # 这个单元的字幕最多带这么多字（一个单元通常十几到四十分钟）
HISTORY = 4  # 带上这个单元里最近几次问答，追问时模型知道前面说过什么
DEFAULT_QUESTION = "没看懂，讲一下这段。"


class QuestionIn(BaseModel):
    quote: str = Field(default="", max_length=MAX_QUOTE)
    question: str = Field(default="", max_length=MAX_QUESTION)


class QuestionOut(BaseModel):
    id: int
    unit_id: int
    quote: str
    question: str  # 空着就是“没看懂，讲一下这段”
    answer: str
    status: Literal["asking", "answered", "failed"]
    error: str
    created_at: datetime


ANSWER_GRAMMAR: Grammar = {"": frozenset({"answer"})}  # 写法见 prompts/ask.md


def read_answer(root: Element) -> str:
    answer = root.get("answer")
    if not answer:
        raise ValueError("回复里没有 <answer>")  # 和别的格式问题一样重试一次
    return answer


def question_out(question: Question) -> QuestionOut:
    return QuestionOut(
        id=question.id,
        unit_id=question.unit_id,
        quote=question.quote,
        question=question.question,
        answer=question.answer,
        status=question.status,
        error=question.error,
        created_at=question.created_at,
    )


def _require_unit(db: Session, user: User, unit_id: int) -> Unit:
    unit = db.get(Unit, unit_id)
    if unit is None:
        raise not_found("没有找到这个单元")
    require_lesson(db, user, unit.lesson_id)
    return unit


def _require_question(db: Session, user: User, question_id: int) -> Question:
    question = db.get(Question, question_id)
    if question is None or question.user_id != user.id:
        raise not_found("没有找到这个问题")
    return question


def _transcript(db: Session, unit: Unit) -> str:
    """老师讲这个单元时的字幕，每行带上时间。"""
    transcript = db.get(Transcript, unit.lesson_id)
    if transcript is None:
        return ""
    lines: list[str] = []
    used = 0
    for sentence in transcript.sentences:
        start = int(sentence.get("s", 0))
        if start < unit.start_ms or start > unit.end_ms:
            continue
        text = str(sentence.get("t", "")).strip()
        if not text:
            continue
        seconds = start // 1000
        line = f"{seconds // 3600}:{seconds // 60 % 60:02d}:{seconds % 60:02d} {text}"
        used += len(line)
        if used > TRANSCRIPT_CHARS:
            lines.append("……（后面的字幕太长，省略）")
            break
        lines.append(line)
    return "\n".join(lines)


def _history(db: Session, question: Question) -> str:
    earlier = db.scalars(
        select(Question)
        .where(
            Question.user_id == question.user_id,
            Question.unit_id == question.unit_id,
            Question.id < question.id,
            Question.status == "answered",
        )
        .order_by(Question.id.desc())
        .limit(HISTORY)
    ).all()
    blocks = []
    for old in reversed(earlier):
        quote = f"选中的内容：{old.quote}\n" if old.quote else ""
        blocks.append(f"{quote}问：{old.question or DEFAULT_QUESTION}\n答：{old.answer}")
    return "\n\n---\n\n".join(blocks)


# ---------- 接口 ----------


@router.get("/units/{unit_id}/questions", response_model=list[QuestionOut])
def list_questions(unit_id: int, user: CurrentUser, db: Db) -> list[QuestionOut]:
    """我在这个单元问过的问题，从早到晚。"""
    unit = _require_unit(db, user, unit_id)
    rows = db.scalars(
        select(Question)
        .where(Question.user_id == user.id, Question.unit_id == unit.id)
        .order_by(Question.id)
    ).all()
    return [question_out(row) for row in rows]


@router.post("/units/{unit_id}/questions", response_model=QuestionOut)
def ask(unit_id: int, body: QuestionIn, user: CurrentUser, db: Db) -> QuestionOut:
    """提一个问题：后台去问模型，网页轮询 /questions/{id} 拿回答。"""
    unit = _require_unit(db, user, unit_id)
    quote, text = body.quote.strip(), body.question.strip()
    if not quote and not text:
        raise invalid("empty", "选中一段内容，或者写下想问的")
    if not model_status(db)[0]:
        raise invalid("no_model", "还没有配置模型，问不了")
    lesson = db.get(Lesson, unit.lesson_id)
    assert lesson is not None
    question = Question(
        user_id=user.id,
        unit_id=unit.id,
        lesson_id=lesson.id,
        course_id=lesson.course_id,
        quote=quote,
        question=text,
    )
    db.add(question)
    db.flush()
    jobs.enqueue(db, "ask", question.id)
    db.commit()
    return question_out(question)


@router.get("/questions/{question_id}", response_model=QuestionOut)
def get_question(question_id: int, user: CurrentUser, db: Db) -> QuestionOut:
    return question_out(_require_question(db, user, question_id))


@router.post("/questions/{question_id}/retry", response_model=QuestionOut)
def retry_question(question_id: int, user: CurrentUser, db: Db) -> QuestionOut:
    """没答上来的再问一次。"""
    question = _require_question(db, user, question_id)
    if question.status != "failed":
        return question_out(question)
    if not model_status(db)[0]:
        raise invalid("no_model", "还没有配置模型，问不了")
    question.status, question.error = "asking", ""
    jobs.enqueue(db, "ask", question.id)
    db.commit()
    return question_out(question)


@router.delete("/questions/{question_id}", status_code=204)
def delete_question(question_id: int, user: CurrentUser, db: Db) -> None:
    db.delete(_require_question(db, user, question_id))
    db.commit()


# ---------- 后台任务 ----------


@jobs.handler("ask")
def answer_question(job_id: int) -> None:
    settings = load_settings()
    with session_scope() as db:
        job = db.get(Job, job_id)
        question = db.get(Question, job.target_id) if job else None
        if question is None or question.status != "asking":
            return
        if settings is None:
            question.status, question.error = "failed", "还没有配置模型"
            return
        unit = db.get(Unit, question.unit_id)
        lesson = db.get(Lesson, question.lesson_id)
        course = db.get(Course, question.course_id)
        if unit is None or lesson is None or course is None:
            question.status, question.error = "failed", "这个单元已经不在了"
            return
        transcript = _transcript(db, unit)
        # 单元内容和字幕在同一个单元里每次都一样：放在前面打上缓存标记，追问时读缓存
        material = "\n\n".join(
            [
                f"## 课程：{course.name}\n\n## 课时：{lesson.title}",
                unit_context(unit),
                f"## 老师讲这个单元时的字幕\n\n{transcript or '（没有字幕）'}",
            ]
        )
        history = _history(db, question)
        asked = "\n\n".join(
            part
            for part in [
                f"## 之前在这个单元的问答\n\n{history}" if history else "",
                f"## 学生选中的内容\n\n{question.quote or '（没有选中，问的是整个单元）'}",
                f"## 学生的问题\n\n{question.question or DEFAULT_QUESTION}",
            ]
            if part
        )
        request = Request(
            system=system_for("ask", pack_for(course.subject)),
            user=(Text(material, cache=True), Text(asked)),
            max_output_tokens=min(ASK_OUTPUT_TOKENS, settings.max_output_tokens),
            effort=settings.effort_grade,
        )
        question_id, course_id, lesson_id = question.id, course.id, lesson.id

    failure = ""
    answer = ""
    try:
        answer = run_tagged(
            "ask",
            request,
            ANSWER_GRAMMAR,
            read_answer,
            settings=settings,
            course_id=course_id,
            lesson_id=lesson_id,
        )
    except LlmError as exc:
        failure = exc.message
        log.warning("提问 %s 没有答上来：%s %s", question_id, exc.kind, exc.detail[:300])

    with session_scope() as db:
        question = db.get(Question, question_id)
        if question is None or question.status != "asking":
            return
        if not answer:
            question.status = "failed"
            question.error = failure or "模型没有给出回答"
            return
        question.status = "answered"
        question.answer = answer
        question.answered_at = utcnow()
