"""错题本、到期重做。

- 收录：批改完由用户自己决定加不加（2026-10-15 改；以前答“错”“半对”自动收录，
  但批改有时比用户自己的判断严，懂了的题也进来了）。带上题所属的方法。
- 移出：用户随时可以把一道题移出错题本。
- 已掌握：重做答对一次（原题或“换一道同类题”）就算已掌握。
- 到期重做：只对开了这个开关的课程。间隔由学科配置包决定（默认第 1、3、7、14、30 天）；
  答对进下一档，答错回到第一档。
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import CurrentUser, Db
from .courses import visible_version
from .db import utcnow
from .models import (
    Attempt,
    Course,
    CourseMember,
    Lesson,
    Mistake,
    PracticeItem,
    Progress,
    Unit,
    User,
)
from .practice import require_item
from .subjects import pack_for

router = APIRouter(tags=["错题本"])


# ---------- 收录、已掌握、到期日 ----------


def _mistake(db: Session, user_id: int, item_id: int) -> Mistake | None:
    return db.scalar(select(Mistake).where(Mistake.user_id == user_id, Mistake.item_id == item_id))


def due_date(intervals: tuple[int, ...], stage: int, today: date) -> date | None:
    """第 stage 档的下次到期日；所有档都过了就不再到期。"""
    return today + timedelta(days=intervals[stage]) if stage < len(intervals) else None


def _schedule(db: Session, item: PracticeItem) -> tuple[bool, tuple[int, ...]]:
    """这道题所在的课程开没开到期重做，间隔是多少。"""
    course = db.get(Course, item.course_id)
    return bool(course and course.review_enabled), pack_for(
        course.subject if course else ""
    ).intervals_days


def add_mistake(db: Session, user: User, item: PracticeItem) -> Mistake:
    """用户把这道题加进错题本（已经在里面就重新从第一档开始）。"""
    review, intervals = _schedule(db, item)
    last = db.scalar(
        select(Attempt.verdict)
        .where(Attempt.user_id == user.id, Attempt.item_id == item.id, Attempt.status == "graded")
        .order_by(Attempt.id.desc())
        .limit(1)
    )
    mistake = _mistake(db, user.id, item.id)
    if mistake is None:
        mistake = Mistake(
            user_id=user.id, item_id=item.id, course_id=item.course_id, method=item.method
        )
        db.add(mistake)
    mistake.mastered = False
    mistake.last_verdict = last or "wrong"
    mistake.stage = 0
    mistake.due_on = due_date(intervals, 0, date.today()) if review else None
    mistake.updated_at = utcnow()
    return mistake


def record_verdict(
    db: Session, attempt: Attempt, item: PracticeItem, collect: bool = False
) -> None:
    """一次作答批改出结果以后，更新错题本里已有的题。

    不在错题本里的不自动加；collect 为真时（搬旧数据：旧系统是自动收录的）答错、半对的照旧收进来。
    """
    review, intervals = _schedule(db, item)
    today = date.today()
    now = utcnow()
    if attempt.verdict in ("wrong", "partial"):
        mistake = _mistake(db, attempt.user_id, item.id)
        if mistake is None and not collect:
            return
        if mistake is None:
            mistake = Mistake(
                user_id=attempt.user_id,
                item_id=item.id,
                course_id=item.course_id,
                method=item.method,
            )
            db.add(mistake)
        mistake.mastered = False
        mistake.last_verdict = attempt.verdict
        mistake.stage = 0
        mistake.due_on = due_date(intervals, 0, today) if review else None
        mistake.updated_at = now
        return
    if attempt.verdict != "correct":
        return
    # 答对了：这道题在错题本里就算已掌握；它是“换一道同类题”换出来的，原题也算已掌握
    seen: set[int] = set()
    current: PracticeItem | None = item
    while current is not None and current.id not in seen:
        seen.add(current.id)
        mistake = _mistake(db, attempt.user_id, current.id)
        if mistake is not None:
            if current.id == item.id:
                mistake.last_verdict = "correct"
            mistake.mastered = True
            mistake.stage += 1
            mistake.due_on = due_date(intervals, mistake.stage, today) if review else None
            mistake.updated_at = now
        current = db.get(PracticeItem, current.parent_id) if current.parent_id else None


def reschedule_course(db: Session, course: Course) -> None:
    """课程开关了“到期重做”：开的时候给已有的错题排上到期日，关的时候清掉。"""
    mistakes = db.scalars(select(Mistake).where(Mistake.course_id == course.id)).all()
    intervals = pack_for(course.subject).intervals_days
    today = date.today()
    for mistake in mistakes:
        if not course.review_enabled:
            mistake.due_on = None
        elif mistake.due_on is None:
            mistake.due_on = due_date(intervals, mistake.stage, today)


# ---------- 输出 ----------


class MistakeOut(BaseModel):
    id: int
    item_id: int
    unit_id: int
    lesson_id: int
    lesson_title: str
    course_id: int
    course_name: str
    # 这道题所在的单元现在是课时里的第几个；单元来自已经换掉的旧内容时为 null
    unit_idx: int | None
    method: str
    prompt: str
    origin: Literal["unit", "variant"]
    last_verdict: Literal["wrong", "partial", "correct"]
    mastered: bool
    due: bool  # 今天到期（或已经过期）
    updated_at: datetime


class MethodGroupOut(BaseModel):
    method: str
    open_count: int  # 还没掌握的题数
    mistakes: list[MistakeOut]


class CourseOption(BaseModel):
    id: int
    name: str
    subject: str


class MistakesOut(BaseModel):
    groups: list[MethodGroupOut]  # 按“没掌握的题数”从多到少
    due_count: int
    due_courses: list[str]  # 今天有题到期的课程名
    courses: list[CourseOption]  # 我有错题的课程（给筛选用）


def _rows(db: Session, user: User) -> list[tuple[Mistake, PracticeItem, Unit, Lesson, Course]]:
    """我的全部错题（只算我还是成员的课程）。"""
    result = db.execute(
        select(Mistake, PracticeItem, Unit, Lesson, Course)
        .join(PracticeItem, PracticeItem.id == Mistake.item_id)
        .join(Unit, Unit.id == PracticeItem.unit_id)
        .join(Lesson, Lesson.id == PracticeItem.lesson_id)
        .join(Course, Course.id == Mistake.course_id)
        .join(
            CourseMember,
            (CourseMember.course_id == Course.id) & (CourseMember.user_id == user.id),
        )
        .where(Mistake.user_id == user.id, PracticeItem.status == "ready")
        .order_by(Mistake.updated_at.desc(), Mistake.id.desc())
    ).all()
    return [(m, item, unit, lesson, course) for m, item, unit, lesson, course in result]


def _is_due(mistake: Mistake, course: Course, today: date) -> bool:
    return course.review_enabled and mistake.due_on is not None and mistake.due_on <= today


def _mistakes(
    db: Session, user: User, course_id: int | None, subject: str | None
) -> tuple[list[MistakeOut], list[CourseOption]]:
    rows = _rows(db, user)
    lesson_ids = {lesson.id for _, _, _, lesson, _ in rows}
    progress = {
        p.lesson_id: p
        for p in db.scalars(
            select(Progress).where(Progress.user_id == user.id, Progress.lesson_id.in_(lesson_ids))
        )
    }
    today = date.today()
    options: dict[int, CourseOption] = {}
    result = []
    for mistake, item, unit, lesson, course in rows:
        options.setdefault(
            course.id, CourseOption(id=course.id, name=course.name, subject=course.subject)
        )
        if course_id is not None and course.id != course_id:
            continue
        if subject is not None and course.subject != subject:
            continue
        current = unit.version == visible_version(lesson, progress.get(lesson.id))
        result.append(
            MistakeOut(
                id=mistake.id,
                item_id=item.id,
                unit_id=unit.id,
                lesson_id=lesson.id,
                lesson_title=lesson.title,
                course_id=course.id,
                course_name=course.name,
                unit_idx=unit.idx if current else None,
                method=mistake.method,
                prompt=item.prompt,
                origin=item.origin,
                last_verdict=mistake.last_verdict or "wrong",
                mastered=mistake.mastered,
                due=_is_due(mistake, course, today),
                updated_at=mistake.updated_at,
            )
        )
    courses = sorted(options.values(), key=lambda option: (option.subject, option.name))
    return result, courses


# ---------- 接口 ----------


@router.get("/mistakes", response_model=MistakesOut)
def list_mistakes(
    user: CurrentUser,
    db: Db,
    course: int | None = Query(default=None),
    subject: str | None = Query(default=None),
    mastered: bool = Query(default=False),
) -> MistakesOut:
    """错题本：按方法分组。默认不显示已掌握的。"""
    mistakes, courses = _mistakes(db, user, course, subject)
    due = [m for m in mistakes if m.due]
    groups: dict[str, list[MistakeOut]] = {}
    for mistake in mistakes:
        if mistake.mastered and not mastered:
            continue
        groups.setdefault(mistake.method, []).append(mistake)
    ordered = [
        MethodGroupOut(
            method=method,
            open_count=sum(1 for m in items if not m.mastered),
            # 组内：没掌握的在前，各自按时间从近到远
            mistakes=sorted(items, key=lambda m: m.mastered),
        )
        for method, items in groups.items()
    ]
    ordered.sort(key=lambda group: (-group.open_count, group.method))
    return MistakesOut(
        groups=ordered,
        due_count=len(due),
        due_courses=list(dict.fromkeys(m.course_name for m in due)),
        courses=courses,
    )


@router.get("/mistakes/due", response_model=list[MistakeOut])
def list_due(
    user: CurrentUser,
    db: Db,
    course: int | None = Query(default=None),
    subject: str | None = Query(default=None),
) -> list[MistakeOut]:
    """今天到期的题（到期重做一次一题地做）。只算开了“到期重做”的课程。"""
    mistakes, _ = _mistakes(db, user, course, subject)
    return [m for m in reversed(mistakes) if m.due]  # 先错的先做


class MistakeMark(BaseModel):
    in_mistakes: bool


@router.put("/practice/{item_id}/mistake", response_model=MistakeMark)
def put_mistake(item_id: int, user: CurrentUser, db: Db) -> MistakeMark:
    """把这道题加进错题本（批改完由用户决定）。"""
    add_mistake(db, user, require_item(db, user, item_id))
    db.commit()
    return MistakeMark(in_mistakes=True)


@router.delete("/practice/{item_id}/mistake", response_model=MistakeMark)
def delete_mistake(item_id: int, user: CurrentUser, db: Db) -> MistakeMark:
    """移出错题本；本来就不在里面也算成功。"""
    item = require_item(db, user, item_id)
    mistake = _mistake(db, user.id, item.id)
    if mistake is not None:
        db.delete(mistake)
        db.commit()
    return MistakeMark(in_mistakes=False)
