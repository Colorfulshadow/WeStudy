"""课程、课时顺序。所有查询按课程成员身份过滤。"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .auth import CurrentUser, Db
from .db import utcnow
from .errors import forbidden, invalid, not_found
from .models import (
    Course,
    CourseDocument,
    CourseMember,
    Document,
    Lesson,
    Mistake,
    Progress,
    Unit,
    Upload,
    User,
)
from .subjects import pack_for
from .watching import watched_percent

router = APIRouter(tags=["课程"])

Role = Literal["owner", "editor", "viewer"]
_RANK = {"viewer": 0, "editor": 1, "owner": 2}
# 最后一片在这么久之内收到，才算“正在上传”；否则是“上传未完成”
UPLOAD_ACTIVE_WINDOW = timedelta(seconds=30)


# ---------- 权限 ----------


def course_role(db: Session, user: User, course_id: int) -> Role | None:
    role = db.scalar(
        select(CourseMember.role).where(
            CourseMember.course_id == course_id, CourseMember.user_id == user.id
        )
    )
    return role  # type: ignore[return-value]


def require_course(db: Session, user: User, course_id: int, need: Role = "viewer") -> Course:
    """取课程并检查角色：viewer 学员、editor 协作者、owner 所有者。"""
    course = db.get(Course, course_id)
    role = course_role(db, user, course_id) if course else None
    if course is None or role is None:
        raise not_found("没有找到这门课")
    if _RANK[role] < _RANK[need]:
        raise forbidden("只有协作者能改这门课" if need == "editor" else "只有所有者能做这个操作")
    return course


def require_lesson(db: Session, user: User, lesson_id: int, need: Role = "viewer") -> Lesson:
    lesson = db.get(Lesson, lesson_id)
    if lesson is None or course_role(db, user, lesson.course_id) is None:
        raise not_found("没有找到这个课时")
    require_course(db, user, lesson.course_id, need)
    return lesson


# ---------- 输出 ----------


class CourseCard(BaseModel):
    id: int
    name: str
    subject: str
    category: str
    role: Role
    lesson_count: int
    finished_count: int  # 我已学完的课时数
    started: bool  # 我学过其中任何一个课时
    busy_count: int  # 正在上传或处理的课时数


class LessonRow(BaseModel):
    id: int
    title: str
    duration_ms: int
    status: Literal["uploading", "processing", "ready", "interrupted", "unplayable"]
    stage: Literal["", "queued", "video", "stt", "prepare"]
    progress_done: int
    progress_total: int
    interrupt_reason: Literal["", "quota", "unreachable", "no_model", "no_stt_model", "failed"]
    retry_at: datetime | None
    error: str
    upload_percent: int | None  # 只在 status=uploading 时有
    upload_active: bool
    video_ready: bool
    unit_count: int
    learned_count: int  # 我已学的单元数
    finished: bool
    watched_percent: int  # 我把这节课的视频实际播放过百分之几（只看视频的人也有进度）


class CourseDetail(BaseModel):
    id: int
    name: str
    subject: str
    category: str
    review_enabled: bool
    role: Role
    lessons: list[LessonRow]
    mistake_count: int  # 我在这门课里还没掌握的错题


class CourseIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    subject: str = Field(default="", max_length=40)
    category: str = Field(default="", max_length=40)


class CoursePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    subject: str | None = Field(default=None, max_length=40)
    category: str | None = Field(default=None, max_length=40)
    review_enabled: bool | None = None


class LessonOrderIn(BaseModel):
    lesson_ids: list[int]


def visible_version(lesson: Lesson, progress: Progress | None) -> int:
    """这个人现在看到的是哪个内容版本。

    第一次整理时，整理好一个单元就能学一个，所以直接看正在整理的版本；
    重新整理时，旧内容照常能学，新版本整理完、本人点了“切换”才换过去。
    """
    if progress is not None and progress.version:
        return progress.version
    return lesson.content_version or lesson.building_version


def lesson_rows(db: Session, user: User, lessons: list[Lesson]) -> list[LessonRow]:
    if not lessons:
        return []
    ids = [lesson.id for lesson in lessons]
    progress = {
        p.lesson_id: p
        for p in db.scalars(
            select(Progress).where(Progress.user_id == user.id, Progress.lesson_id.in_(ids))
        )
    }
    unit_counts: dict[tuple[int, int], int] = {
        (lesson_id, version): count
        for lesson_id, version, count in db.execute(
            select(Unit.lesson_id, Unit.version, func.count())
            .where(Unit.lesson_id.in_(ids))
            .group_by(Unit.lesson_id, Unit.version)
        )
    }
    uploads = {
        u.lesson_id: u
        for u in db.scalars(
            select(Upload).where(Upload.lesson_id.in_(ids), Upload.completed.is_(False))
        )
    }
    now = utcnow()
    rows = []
    for lesson in lessons:
        mine = progress.get(lesson.id)
        version = visible_version(lesson, mine)
        upload = uploads.get(lesson.id)
        percent = None
        active = False
        if lesson.status == "uploading" and upload is not None:
            percent = int(upload.received_bytes * 100 / upload.size) if upload.size else 0
            active = now - upload.updated_at < UPLOAD_ACTIVE_WINDOW
        rows.append(
            LessonRow(
                id=lesson.id,
                title=lesson.title,
                duration_ms=lesson.duration_ms,
                status=lesson.status,
                stage=lesson.stage,
                progress_done=lesson.progress_done,
                progress_total=lesson.progress_total,
                interrupt_reason=lesson.interrupt_reason,
                retry_at=lesson.retry_at,
                error=lesson.error,
                upload_percent=percent,
                upload_active=active,
                video_ready=lesson.video_ready,
                unit_count=unit_counts.get((lesson.id, version), 0),
                learned_count=len(mine.learned) if mine and mine.version == version else 0,
                finished=bool(mine and mine.finished_at and mine.version == version),
                watched_percent=watched_percent(mine.watched, lesson.duration_ms) if mine else 0,
            )
        )
    return rows


# ---------- 接口 ----------


@router.get("/courses", response_model=list[CourseCard])
def list_courses(user: CurrentUser, db: Db) -> list[CourseCard]:
    rows = db.execute(
        select(Course, CourseMember.role)
        .join(CourseMember, CourseMember.course_id == Course.id)
        .where(CourseMember.user_id == user.id)
        .order_by(Course.subject, Course.category, Course.created_at)
    ).all()
    if not rows:
        return []
    ids = [course.id for course, _ in rows]
    lesson_counts = dict(
        db.execute(
            select(Lesson.course_id, func.count())
            .where(Lesson.course_id.in_(ids))
            .group_by(Lesson.course_id)
        ).all()
    )
    busy_counts = dict(
        db.execute(
            select(Lesson.course_id, func.count())
            .where(Lesson.course_id.in_(ids), Lesson.status.in_(("uploading", "processing")))
            .group_by(Lesson.course_id)
        ).all()
    )
    mine = db.execute(
        select(Lesson.course_id, func.count(), func.count(Progress.finished_at))
        .join(Progress, Progress.lesson_id == Lesson.id)
        .where(Lesson.course_id.in_(ids), Progress.user_id == user.id)
        .group_by(Lesson.course_id)
    ).all()
    started = {course_id: (touched, finished) for course_id, touched, finished in mine}
    return [
        CourseCard(
            id=course.id,
            name=course.name,
            subject=course.subject,
            category=course.category,
            role=role,
            lesson_count=lesson_counts.get(course.id, 0),
            finished_count=started.get(course.id, (0, 0))[1],
            started=course.id in started,
            busy_count=busy_counts.get(course.id, 0),
        )
        for course, role in rows
    ]


def create_course(db: Session, user: User, body: CourseIn) -> Course:
    name = body.name.strip()
    if not name:
        raise invalid("bad_name", "课程名称不能为空")
    subject = body.subject.strip()
    course = Course(
        name=name,
        subject=subject,
        category=body.category.strip(),
        # 到期重做默认开不开，由学科配置包决定
        review_enabled=pack_for(subject).review_default_on,
        created_by=user.id,
    )
    db.add(course)
    db.flush()
    db.add(CourseMember(course_id=course.id, user_id=user.id, role="owner"))
    return course


@router.post("/courses", response_model=CourseCard)
def post_course(body: CourseIn, user: CurrentUser, db: Db) -> CourseCard:
    course = create_course(db, user, body)
    db.commit()
    return CourseCard(
        id=course.id,
        name=course.name,
        subject=course.subject,
        category=course.category,
        role="owner",
        lesson_count=0,
        finished_count=0,
        started=False,
        busy_count=0,
    )


def course_detail(db: Session, user: User, course: Course) -> CourseDetail:
    role = course_role(db, user, course.id)
    assert role is not None
    lessons = list(
        db.scalars(
            select(Lesson).where(Lesson.course_id == course.id).order_by(Lesson.position, Lesson.id)
        )
    )
    mistakes = db.scalar(
        select(func.count())
        .select_from(Mistake)
        .where(
            Mistake.user_id == user.id,
            Mistake.course_id == course.id,
            Mistake.mastered.is_(False),
        )
    )
    return CourseDetail(
        id=course.id,
        name=course.name,
        subject=course.subject,
        category=course.category,
        review_enabled=course.review_enabled,
        role=role,
        lessons=lesson_rows(db, user, lessons),
        mistake_count=mistakes or 0,
    )


@router.get("/courses/{course_id}", response_model=CourseDetail)
def get_course(course_id: int, user: CurrentUser, db: Db) -> CourseDetail:
    return course_detail(db, user, require_course(db, user, course_id))


@router.patch("/courses/{course_id}", response_model=CourseDetail)
def patch_course(course_id: int, body: CoursePatch, user: CurrentUser, db: Db) -> CourseDetail:
    course = require_course(db, user, course_id, "editor")
    if body.name is not None:
        course.name = body.name.strip() or course.name
    if body.subject is not None:
        course.subject = body.subject.strip()
    if body.category is not None:
        course.category = body.category.strip()
    if body.review_enabled is not None and body.review_enabled != course.review_enabled:
        from .review import reschedule_course

        course.review_enabled = body.review_enabled
        reschedule_course(db, course)
    db.commit()
    return course_detail(db, user, course)


@router.delete("/courses/{course_id}", status_code=204)
def delete_course(course_id: int, user: CurrentUser, db: Db) -> None:
    """删除课程：课时、视频、字幕、单元和所有人的作答一起删除。"""
    from .documents import delete_document
    from .lessons import delete_lesson

    course = require_course(db, user, course_id, "owner")
    for lesson in db.scalars(select(Lesson).where(Lesson.course_id == course.id)).all():
        delete_lesson(db, lesson)
    documents = db.scalars(
        select(Document)
        .join(CourseDocument, CourseDocument.document_id == Document.id)
        .where(CourseDocument.course_id == course.id)
    ).all()
    db.delete(course)
    db.flush()
    # 只有这门课在用的资料一起删；别的课程还在用的留着
    for document in documents:
        used = db.scalar(
            select(CourseDocument.course_id)
            .where(CourseDocument.document_id == document.id)
            .limit(1)
        )
        if used is None:
            delete_document(db, document)
    db.commit()


@router.put("/courses/{course_id}/lesson-order", status_code=204)
def put_lesson_order(course_id: int, body: LessonOrderIn, user: CurrentUser, db: Db) -> None:
    require_course(db, user, course_id, "editor")
    lessons = {
        lesson.id: lesson
        for lesson in db.scalars(select(Lesson).where(Lesson.course_id == course_id))
    }
    if sorted(body.lesson_ids) != sorted(lessons):
        raise invalid("bad_order", "课时列表已经变了，请刷新后再调整")
    for position, lesson_id in enumerate(body.lesson_ids, start=1):
        lessons[lesson_id].position = position
    db.commit()
