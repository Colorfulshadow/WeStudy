"""课程库搜索。首版只搜标题和方法名，不搜字幕和 PDF 正文。"""

from __future__ import annotations

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import or_, select

from .auth import CurrentUser, Db
from .models import Course, CourseDocument, CourseMember, Document, Lesson, Unit

router = APIRouter(tags=["搜索"])

LIMIT = 8  # 每组最多显示几条


class CourseHit(BaseModel):
    id: int
    name: str
    subject: str


class LessonHit(BaseModel):
    id: int
    title: str
    course_name: str


class UnitHit(BaseModel):
    id: int
    idx: int
    title: str
    method: str
    lesson_id: int
    lesson_title: str
    course_name: str


class DocumentHit(BaseModel):
    id: int
    title: str
    course_id: int
    course_name: str


class SearchResults(BaseModel):
    courses: list[CourseHit]
    lessons: list[LessonHit]
    units: list[UnitHit]
    documents: list[DocumentHit]


def like(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


@router.get("/search", response_model=SearchResults)
def search(user: CurrentUser, db: Db, q: str = Query(min_length=1, max_length=80)) -> SearchResults:
    pattern = like(q.strip())
    if pattern == "%%":
        return SearchResults(courses=[], lessons=[], units=[], documents=[])
    mine = select(CourseMember.course_id).where(CourseMember.user_id == user.id)

    courses = db.scalars(
        select(Course)
        .where(Course.id.in_(mine), Course.name.like(pattern, escape="\\"))
        .order_by(Course.name)
        .limit(LIMIT)
    ).all()
    lessons = db.execute(
        select(Lesson, Course.name)
        .join(Course, Course.id == Lesson.course_id)
        .where(Lesson.course_id.in_(mine), Lesson.title.like(pattern, escape="\\"))
        .order_by(Course.name, Lesson.position)
        .limit(LIMIT)
    ).all()
    units = db.execute(
        select(Unit, Lesson.title, Course.name)
        .join(Lesson, (Lesson.id == Unit.lesson_id) & (Lesson.content_version == Unit.version))
        .join(Course, Course.id == Lesson.course_id)
        .where(
            Lesson.course_id.in_(mine),
            or_(Unit.title.like(pattern, escape="\\"), Unit.method.like(pattern, escape="\\")),
        )
        .order_by(Course.name, Lesson.position, Unit.idx)
        .limit(LIMIT)
    ).all()
    documents = db.execute(
        select(Document, Course.id, Course.name)
        .join(CourseDocument, CourseDocument.document_id == Document.id)
        .join(Course, Course.id == CourseDocument.course_id)
        .where(CourseDocument.course_id.in_(mine), Document.title.like(pattern, escape="\\"))
        .order_by(Document.title)
        .limit(LIMIT)
    ).all()
    return SearchResults(
        courses=[CourseHit(id=c.id, name=c.name, subject=c.subject) for c in courses],
        lessons=[LessonHit(id=le.id, title=le.title, course_name=name) for le, name in lessons],
        units=[
            UnitHit(
                id=unit.id,
                idx=unit.idx,
                title=unit.title,
                method=unit.method,
                lesson_id=unit.lesson_id,
                lesson_title=lesson_title,
                course_name=course_name,
            )
            for unit, lesson_title, course_name in units
        ],
        documents=[
            DocumentHit(id=doc.id, title=doc.title, course_id=course_id, course_name=course_name)
            for doc, course_id, course_name in documents
        ],
    )
