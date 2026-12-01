"""课时、视频、字幕、单元、学习进度、截图。"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Query
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .auth import CurrentUser, Db
from .config import get_config
from .courses import (
    LessonRow,
    Role,
    course_role,
    lesson_rows,
    require_course,
    require_lesson,
    visible_version,
)
from .db import utcnow
from .errors import conflict, invalid, not_found
from .models import (
    Attempt,
    Course,
    CourseMember,
    Document,
    Lesson,
    PracticeItem,
    Progress,
    Transcript,
    Unit,
    UnitPage,
    Upload,
    User,
)
from .pipeline.flow import advance
from .pipeline.media import MediaError, grab_frame
from .pipeline.prepare import next_version
from .settings import model_status
from .unit_body import UnitBody, study_minutes, unit_body
from .uploads import FileIn, UploadState, is_video, new_upload, part_path, upload_state
from .watching import WATCHED_LESSON, covered_ms, merge_ranges, unit_watched, watched_percent

router = APIRouter(tags=["课时"])

Verdict = Literal["correct", "partial", "wrong"]
# 还没整理好的单元先按它在视频里时长的这么多估；整理好以后按讲义的字数估（study_minutes）
STUDY_RATIO = 0.35
MIN_UNIT_MINUTES = 3


# 单元正文的结构（units.body）见 unit_body.py


# ---------- 输出 ----------


class UnitBrief(BaseModel):
    id: int
    idx: int
    title: str
    start_ms: int
    end_ms: int
    importance: Literal["key", "skim", ""]  # 重点 / 了解 / 一般
    minutes: int  # 预计学多久
    ready: bool  # 整理好了没有
    learned: bool
    verdict: Verdict | None  # 我在这个单元练习上最近一次的判定
    grading: bool  # 有一次作答正在批改


class LessonProgress(BaseModel):
    unit_idx: int
    tab: int
    view: Literal["study", "video", "split"]
    video_ms: int
    study_seconds: int
    finished: bool
    learned: list[int]  # 已学单元的序号（看视频看到的也在里面）
    watched_percent: int  # 视频实际播放过百分之几


class LessonRef(BaseModel):
    id: int
    title: str


class CourseRef(BaseModel):
    id: int
    name: str
    subject: str


class LessonDetail(BaseModel):
    id: int
    course: CourseRef
    role: Role
    row: LessonRow
    title: str
    summary: str  # 这节课讲什么、重点在哪（新版整理才有）
    has_transcript: bool
    sentence_count: int
    units: list[UnitBrief]
    progress: LessonProgress
    estimated_minutes: int  # 预计学完整节课要多久
    update_available: bool  # 重新整理出了新内容，等本人点“切换”
    next_lesson: LessonRef | None
    model_ready: bool  # 模型配置好了没有（没有的话，提交的作答先存着）


class PageRef(BaseModel):
    document_id: int
    document_title: str
    page_no: int


class UnitDetail(BaseModel):
    id: int
    lesson_id: int
    idx: int
    title: str
    goal: str
    method: str
    start_ms: int
    end_ms: int
    body: UnitBody
    pages: list[PageRef]  # 匹配到的资料页
    practice_id: int | None


class Sentence(BaseModel):
    s: int  # 起始毫秒
    e: int  # 结束毫秒
    t: str


class TranscriptOut(BaseModel):
    sentences: list[Sentence]


class LessonPatch(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class ProgressIn(BaseModel):
    unit_idx: int | None = Field(default=None, ge=1)
    tab: int | None = Field(default=None, ge=0, le=3)
    view: Literal["study", "video", "split"] | None = None
    video_ms: int | None = Field(default=None, ge=0)
    learned_idx: int | None = Field(default=None, ge=1)  # 把这个单元记为已学
    add_seconds: int | None = Field(default=None, ge=0, le=120)  # 这段时间里在前台学了多久
    switch_version: bool | None = None  # 切换到重新整理出的新内容
    # 上次报告以后视频实际播放过的几段 [[开始, 结束], …]（毫秒）
    watched: list[tuple[int, int]] | None = Field(default=None, max_length=200)
    # 自己标：True 标为已学完（全部单元都算已学）；
    # False 标为没学过（已学的、看过的都清掉，用时保留）
    finished: bool | None = None

    @field_validator("video_ms", mode="before")
    @classmethod
    def _whole_ms(cls, value: Any) -> Any:
        """播放器给的位置带小数（currentTime × 1000）：取整，不因为小数整个请求被拒。"""
        return round(value) if isinstance(value, float) else value

    @field_validator("watched", mode="before")
    @classmethod
    def _whole_ranges(cls, value: Any) -> Any:
        if not isinstance(value, list):
            return value
        return [
            [round(x) if isinstance(x, float) else x for x in item]
            if isinstance(item, list)
            else item
            for item in value
        ]


class ContinueSegment(BaseModel):
    start_ms: int
    end_ms: int
    state: Literal["done", "current", "todo"]


class ContinueCard(BaseModel):
    course_id: int
    course_name: str
    lesson_id: int
    lesson_title: str
    kind: Literal["resume", "next"]  # 接着学没学完的课时 / 学完后的下一课时
    unit_idx: int
    unit_count: int
    minutes_left: int
    duration_ms: int
    frame_ms: int
    video_ready: bool
    segments: list[ContinueSegment]


# ---------- 取数 ----------


def unit_minutes(unit: Unit) -> int:
    if unit.body is not None:
        return study_minutes(unit.body)
    return max(MIN_UNIT_MINUTES, round((unit.end_ms - unit.start_ms) * STUDY_RATIO / 60_000))


def get_progress(db: Session, user: User, lesson_id: int) -> Progress | None:
    return db.get(Progress, (user.id, lesson_id))


def units_of(db: Session, lesson_id: int, version: int) -> list[Unit]:
    if not version:
        return []
    return list(
        db.scalars(
            select(Unit)
            .where(Unit.lesson_id == lesson_id, Unit.version == version)
            .order_by(Unit.idx)
        )
    )


def latest_verdicts(db: Session, user: User, unit_ids: list[int]) -> dict[int, tuple[str, str]]:
    """每个单元自带的那道题上，我最近一次作答的（状态，判定）。"""
    if not unit_ids:
        return {}
    rows = db.execute(
        select(PracticeItem.unit_id, Attempt.status, Attempt.verdict)
        .join(Attempt, Attempt.item_id == PracticeItem.id)
        .where(
            PracticeItem.unit_id.in_(unit_ids),
            PracticeItem.origin == "unit",
            Attempt.user_id == user.id,
        )
        .order_by(Attempt.id)
    ).all()
    return {unit_id: (status, verdict) for unit_id, status, verdict in rows}


def unit_briefs(db: Session, user: User, units: list[Unit], learned: list[int]) -> list[UnitBrief]:
    verdicts = latest_verdicts(db, user, [unit.id for unit in units])
    briefs = []
    for unit in units:
        status, verdict = verdicts.get(unit.id, ("", ""))
        briefs.append(
            UnitBrief(
                id=unit.id,
                idx=unit.idx,
                title=unit.title,
                start_ms=unit.start_ms,
                end_ms=unit.end_ms,
                importance=unit.importance if unit.importance in ("key", "skim") else "",
                minutes=unit_minutes(unit),
                ready=unit.body is not None,
                learned=unit.idx in learned,
                verdict=verdict if status == "graded" and verdict else None,
                grading=status == "grading",
            )
        )
    return briefs


def progress_out(progress: Progress | None, duration_ms: int) -> LessonProgress:
    if progress is None:
        return LessonProgress(
            unit_idx=1,
            tab=0,
            view="study",
            video_ms=0,
            study_seconds=0,
            finished=False,
            learned=[],
            watched_percent=0,
        )
    return LessonProgress(
        unit_idx=progress.unit_idx,
        tab=progress.tab,
        view=progress.view,
        video_ms=progress.video_ms,
        study_seconds=progress.study_seconds,
        finished=progress.finished_at is not None,
        learned=list(progress.learned),
        watched_percent=watched_percent(progress.watched, duration_ms),
    )


def lesson_detail(db: Session, user: User, lesson: Lesson) -> LessonDetail:
    course = db.get(Course, lesson.course_id)
    role = course_role(db, user, lesson.course_id)
    assert course is not None and role is not None
    progress = get_progress(db, user, lesson.id)
    version = visible_version(lesson, progress)
    units = units_of(db, lesson.id, version)
    learned = progress.learned if progress and progress.version == version else []
    transcript = db.get(Transcript, lesson.id) if lesson.has_transcript else None
    following = db.scalar(
        select(Lesson)
        .where(
            Lesson.course_id == lesson.course_id,
            (Lesson.position > lesson.position)
            | ((Lesson.position == lesson.position) & (Lesson.id > lesson.id)),
        )
        .order_by(Lesson.position, Lesson.id)
        .limit(1)
    )
    return LessonDetail(
        id=lesson.id,
        course=CourseRef(id=course.id, name=course.name, subject=course.subject),
        role=role,
        row=lesson_rows(db, user, [lesson])[0],
        title=lesson.title,
        summary=lesson.summary,
        has_transcript=lesson.has_transcript,
        sentence_count=len(transcript.sentences) if transcript else 0,
        units=unit_briefs(db, user, units, learned),
        progress=progress_out(progress, lesson.duration_ms),
        estimated_minutes=sum(unit_minutes(unit) for unit in units),
        update_available=bool(
            progress and progress.version and 0 < progress.version < lesson.content_version
        ),
        next_lesson=LessonRef(id=following.id, title=following.title) if following else None,
        model_ready=model_status(db)[0],
    )


# ---------- 接口：课时 ----------


class NewLessonIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    title_edited: bool  # 用户在上传面板里改过标题
    title_weak: bool  # 文件名只有数字或日期：整理时让模型给一个标题
    seq: int | None  # 文件名里认出的序号
    file: FileIn


class LessonBatchIn(BaseModel):
    batch_id: str = Field(min_length=1, max_length=40)
    items: list[NewLessonIn] = Field(min_length=1, max_length=200)


class NewLessonOut(BaseModel):
    lesson_id: int
    title: str
    upload: UploadState


def place_new_lessons(existing: list[Lesson], new: list[Lesson]) -> list[Lesson]:
    """自动排序规则 3：有序号的插到对应位置，没有序号的排到最后。

    new 的顺序是上传面板里的顺序（用户可能拖过），同一个位置上保持这个顺序。
    """
    ordered = list(existing)
    originals = set(map(id, existing))
    tail: list[Lesson] = []
    for lesson in new:
        if lesson.seq is None:
            tail.append(lesson)
            continue
        numbered = [
            i for i, other in enumerate(ordered) if id(other) in originals and other.seq is not None
        ]
        at = next((i for i in numbered if (ordered[i].seq or 0) > lesson.seq), None)
        if at is None and numbered:
            # 比已有的序号都大：紧跟在最后一个有序号的课时后面（已有的“答疑”之类没序号的留在更后面）
            at = numbered[-1] + 1
            while at < len(ordered) and id(ordered[at]) not in originals:
                at += 1  # 刚插在这里的其他新课时：保持面板里的顺序
        if at is None:
            ordered.append(lesson)  # 已有的课时都没有序号
        else:
            ordered.insert(at, lesson)
    return ordered + tail


@router.post("/courses/{course_id}/lessons", response_model=list[NewLessonOut])
def create_lessons(
    course_id: int, body: LessonBatchIn, user: CurrentUser, db: Db
) -> list[NewLessonOut]:
    """批量创建课时，返回各自的上传。"""
    require_course(db, user, course_id, "editor")
    for item in body.items:
        if not is_video(item.file.filename):
            raise invalid("not_video", f"“{item.file.filename}”不是视频文件")
    existing = list(
        db.scalars(
            select(Lesson).where(Lesson.course_id == course_id).order_by(Lesson.position, Lesson.id)
        )
    )
    created = [
        Lesson(
            course_id=course_id,
            title=item.title.strip() or item.file.filename,
            title_edited=item.title_edited,
            title_weak=item.title_weak and not item.title_edited,
            seq=item.seq,
            batch_id=body.batch_id,
            status="uploading",
            source_name=item.file.filename,
            source_size=item.file.size,
            created_by=user.id,
        )
        for item in body.items
    ]
    db.add_all(created)
    for position, lesson in enumerate(place_new_lessons(existing, created), start=1):
        lesson.position = position
    db.flush()
    result = []
    for lesson, item in zip(created, body.items, strict=True):
        upload = new_upload(db, user, item.file, lesson_id=lesson.id)
        result.append(
            NewLessonOut(lesson_id=lesson.id, title=lesson.title, upload=upload_state(upload))
        )
    db.commit()
    return result


@router.post("/lessons/{lesson_id}/continue", response_model=LessonRow)
def continue_lesson(lesson_id: int, user: CurrentUser, db: Db) -> LessonRow:
    """整理中断后继续。"""
    lesson = require_lesson(db, user, lesson_id, "editor")
    if lesson.status != "interrupted":
        raise invalid("not_interrupted", "这个课时没有中断")
    lesson.retry_count = 0
    advance(db, lesson)
    db.commit()
    return lesson_rows(db, user, [lesson])[0]


@router.post("/courses/{course_id}/continue", status_code=204)
def continue_course(course_id: int, user: CurrentUser, db: Db) -> None:
    """全部继续：这门课里所有中断的课时。"""
    require_course(db, user, course_id, "editor")
    lessons = db.scalars(
        select(Lesson).where(Lesson.course_id == course_id, Lesson.status == "interrupted")
    ).all()
    for lesson in lessons:
        lesson.retry_count = 0
        advance(db, lesson)
    db.commit()


@router.post("/lessons/{lesson_id}/reprepare", response_model=LessonRow)
def reprepare_lesson(lesson_id: int, user: CurrentUser, db: Db) -> LessonRow:
    """从头重新整理：用当前模型重新生成全部单元。新内容出来之前，旧单元照常能学。"""
    lesson = require_lesson(db, user, lesson_id, "editor")
    if not lesson.has_transcript:
        raise invalid("no_transcript", "这节课还没有字幕，没法整理")
    if lesson.status == "processing":
        raise conflict("busy", "这节课正在处理，等它停下来再试")
    if not model_status(db)[0]:
        raise invalid("no_model", "还没有配置模型")
    abandoned = lesson.building_version  # 上一次没整理完的半成品
    lesson.building_version = next_version(db, lesson)
    lesson.retry_count = 0
    db.flush()
    if abandoned:
        drop_unused_versions(db, lesson, abandoned)
    advance(db, lesson)
    db.commit()
    return lesson_rows(db, user, [lesson])[0]


@router.get("/lessons/{lesson_id}", response_model=LessonDetail)
def get_lesson(lesson_id: int, user: CurrentUser, db: Db) -> LessonDetail:
    return lesson_detail(db, user, require_lesson(db, user, lesson_id))


@router.patch("/lessons/{lesson_id}", response_model=LessonDetail)
def patch_lesson(lesson_id: int, body: LessonPatch, user: CurrentUser, db: Db) -> LessonDetail:
    lesson = require_lesson(db, user, lesson_id, "editor")
    lesson.title = body.title.strip() or lesson.title
    lesson.title_edited = True
    db.commit()
    return lesson_detail(db, user, lesson)


def remove_lesson_files(lesson_id: int, answer_files: list[str]) -> None:
    """删课时后清掉它的视频、截图、上传到一半的文件和作答图片。"""
    config = get_config()
    shutil.rmtree(config.dir("videos") / str(lesson_id), ignore_errors=True)
    shutil.rmtree(config.dir("frames") / str(lesson_id), ignore_errors=True)
    for name in answer_files:
        (config.dir("answers") / name).unlink(missing_ok=True)


def delete_lesson(db: Session, lesson: Lesson) -> None:
    answer_files = [
        name
        for images in db.scalars(
            select(Attempt.images)
            .join(PracticeItem, PracticeItem.id == Attempt.item_id)
            .where(PracticeItem.lesson_id == lesson.id)
        )
        for name in images
    ]
    upload_ids = list(db.scalars(select(Upload.id).where(Upload.lesson_id == lesson.id)))
    lesson_id = lesson.id
    db.delete(lesson)
    db.flush()
    remove_lesson_files(lesson_id, answer_files)
    for upload_id in upload_ids:
        part_path(upload_id).unlink(missing_ok=True)


@router.delete("/lessons/{lesson_id}", status_code=204)
def delete_lesson_api(lesson_id: int, user: CurrentUser, db: Db) -> None:
    lesson = require_lesson(db, user, lesson_id, "editor")
    delete_lesson(db, lesson)
    db.commit()


def video_file(lesson: Lesson) -> Path:
    path = get_config().data_dir / lesson.video_path
    if not lesson.video_ready or not lesson.video_path or not path.is_file():
        raise not_found("视频还没有处理好")
    return path


@router.get("/lessons/{lesson_id}/video")
def get_video(lesson_id: int, user: CurrentUser, db: Db) -> FileResponse:
    """视频文件，支持拖动进度（Range）。"""
    lesson = require_lesson(db, user, lesson_id)
    return FileResponse(video_file(lesson), media_type="video/mp4")


def _vtt_time(ms: int) -> str:
    hours, rest = divmod(ms, 3_600_000)
    minutes, rest = divmod(rest, 60_000)
    seconds, millis = divmod(rest, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}.{millis:03d}"


@router.get("/lessons/{lesson_id}/captions.vtt")
def get_captions(lesson_id: int, user: CurrentUser, db: Db) -> Response:
    lesson = require_lesson(db, user, lesson_id)
    transcript = db.get(Transcript, lesson.id)
    lines = ["WEBVTT", ""]
    for sentence in transcript.sentences if transcript else []:
        text = str(sentence["t"]).replace("-->", "→").strip()
        if text:
            lines += [f"{_vtt_time(sentence['s'])} --> {_vtt_time(sentence['e'])}", text, ""]
    return Response("\n".join(lines), media_type="text/vtt; charset=utf-8")


@router.get("/lessons/{lesson_id}/transcript", response_model=TranscriptOut)
def get_transcript(lesson_id: int, user: CurrentUser, db: Db) -> TranscriptOut:
    lesson = require_lesson(db, user, lesson_id)
    transcript = db.get(Transcript, lesson.id)
    sentences: list[dict[str, Any]] = transcript.sentences if transcript else []
    return TranscriptOut(sentences=[Sentence(**s) for s in sentences])


@router.get("/lessons/{lesson_id}/frame")
def get_frame(
    lesson_id: int, user: CurrentUser, db: Db, ms: int = Query(default=0, ge=0)
) -> FileResponse:
    """视频在某一时刻的截图（按秒缓存）。"""
    lesson = require_lesson(db, user, lesson_id)
    video = video_file(lesson)
    second = min(ms, max(0, lesson.duration_ms - 1000)) // 1000
    folder = get_config().dir("frames") / str(lesson.id)
    target = folder / f"{second}.jpg"
    if not target.exists():
        try:
            grab_frame(video, second, target)
        except MediaError as exc:
            raise not_found("取不到这一刻的画面") from exc
    return FileResponse(
        target, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"}
    )


# ---------- 接口：学习进度 ----------


@router.put("/lessons/{lesson_id}/progress", response_model=LessonProgress)
def put_progress(lesson_id: int, body: ProgressIn, user: CurrentUser, db: Db) -> LessonProgress:
    lesson = require_lesson(db, user, lesson_id)
    progress = get_progress(db, user, lesson.id)
    if progress is None:
        progress = Progress(
            user_id=user.id, lesson_id=lesson.id, version=visible_version(lesson, None), learned=[]
        )
        db.add(progress)
        db.flush()  # 写入后各列才有默认值
    if not progress.version:
        progress.version = visible_version(lesson, None)
    if body.switch_version and lesson.content_version > progress.version:
        # 新内容的单元和旧的对不上，从第 1 单元重新开始；用时保留
        old_version = progress.version
        progress.version = lesson.content_version
        progress.unit_idx = 1
        progress.tab = 0
        progress.learned = []
        progress.finished_at = None
        db.flush()
        drop_unused_versions(db, lesson, old_version)
    if body.unit_idx is not None:
        progress.unit_idx = body.unit_idx
    if body.tab is not None:
        progress.tab = body.tab
    if body.view is not None:
        progress.view = body.view
    if body.video_ms is not None:
        progress.video_ms = body.video_ms
    if body.add_seconds:
        progress.study_seconds += body.add_seconds
        if view_counts_unit(progress):
            key = f"{progress.version}:{progress.unit_idx}"
            seconds = dict(progress.unit_seconds or {})
            seconds[key] = seconds.get(key, 0) + body.add_seconds
            progress.unit_seconds = seconds
    if body.learned_idx is not None:
        mark_learned(db, progress, body.learned_idx)
    if body.watched:
        progress.watched = merge_ranges([*progress.watched, *body.watched], lesson.duration_ms)
    if body.finished is not None:
        mark_finished(db, progress, body.finished)
    # 每次都按看过的部分再算一遍：单元是后来才整理出来的、切换到了新内容，看过的照样算
    apply_watched(db, progress, lesson)
    progress.updated_at = utcnow()
    db.commit()
    return progress_out(progress, lesson.duration_ms)


def view_counts_unit(progress: Progress) -> bool:
    """这段时间算在当前单元上：在学习视图或并排里（只看视频时不算某个单元）。"""
    return progress.view in ("study", "split") and progress.version > 0


def unit_indexes(db: Session, progress: Progress) -> set[int]:
    return set(
        db.scalars(
            select(Unit.idx).where(
                Unit.lesson_id == progress.lesson_id, Unit.version == progress.version
            )
        )
    )


def mark_learned(db: Session, progress: Progress, idx: int) -> None:
    """记一个单元已学（规则见 apply_watched）。单元都学了，这节课就学完了。"""
    indexes = unit_indexes(db, progress)
    if idx not in indexes:
        return
    if idx not in progress.learned:
        progress.learned = sorted([*progress.learned, idx])
    if progress.finished_at is None and indexes <= set(progress.learned):
        progress.finished_at = utcnow()


def apply_watched(db: Session, progress: Progress, lesson: Lesson) -> None:
    """算“已学”的规则（不管是做题还是看视频，用同一套）：一个单元算已学，满足任意一条——
    点了下一单元；提交了这个单元的练习；这个单元在视频里的那一段实际播放过八成。
    这里管第三条。还没有单元的课（只有视频）：整节播放过九成算学完。
    """
    if not progress.watched:
        return
    units = db.execute(
        select(Unit.idx, Unit.start_ms, Unit.end_ms).where(
            Unit.lesson_id == lesson.id, Unit.version == progress.version
        )
    ).all()
    if not units:
        duration = lesson.duration_ms
        whole = duration and covered_ms(progress.watched, 0, duration) >= WATCHED_LESSON * duration
        if progress.finished_at is None and whole:
            progress.finished_at = utcnow()
        return
    for idx, start, end in units:
        if idx not in progress.learned and unit_watched(progress.watched, start, end):
            mark_learned(db, progress, idx)


def mark_finished(db: Session, progress: Progress, finished: bool) -> None:
    """自己标：已学完（全部单元都算已学）；没学过（已学的、看过的都清掉，从头开始，用时保留）。"""
    if finished:
        progress.learned = sorted(unit_indexes(db, progress))
        progress.finished_at = progress.finished_at or utcnow()
    else:
        progress.learned = []
        progress.watched = []
        progress.finished_at = None


def drop_unused_versions(db: Session, lesson: Lesson, version: int) -> None:
    """旧版本的单元：没有人还在学它时删掉。

    有人在上面做过题的单元留着（不再显示在课时里）：作答记录和错题本里的题还要用到它。
    """
    if version in (lesson.content_version, lesson.building_version):
        return
    still_used = db.scalar(
        select(Progress.user_id)
        .where(Progress.lesson_id == lesson.id, Progress.version == version)
        .limit(1)
    )
    if still_used is None:
        answered = (
            select(PracticeItem.unit_id)
            .join(Attempt, Attempt.item_id == PracticeItem.id)
            .where(PracticeItem.lesson_id == lesson.id)
        )
        db.execute(
            delete(Unit).where(
                Unit.lesson_id == lesson.id, Unit.version == version, Unit.id.not_in(answered)
            )
        )


# ---------- 接口：单元 ----------


@router.get("/units/{unit_id}", response_model=UnitDetail)
def get_unit(unit_id: int, user: CurrentUser, db: Db) -> UnitDetail:
    unit = db.get(Unit, unit_id)
    if unit is None:
        raise not_found("没有找到这个单元")
    require_lesson(db, user, unit.lesson_id)
    practice_id = db.scalar(
        select(PracticeItem.id).where(
            PracticeItem.unit_id == unit.id, PracticeItem.origin == "unit"
        )
    )
    return UnitDetail(
        id=unit.id,
        lesson_id=unit.lesson_id,
        idx=unit.idx,
        title=unit.title,
        goal=unit.goal,
        method=unit.method,
        start_ms=unit.start_ms,
        end_ms=unit.end_ms,
        body=unit_body(unit.body),
        pages=unit_page_refs(db, unit.id),
        practice_id=practice_id,
    )


# ---------- 接口：继续学习 ----------


@router.get("/me/continue", response_model=list[ContinueCard])
def get_continue(user: CurrentUser, db: Db) -> list[ContinueCard]:
    """最近学过的 3 门课，各给出“下一步”：没学完的课时，或学完后的下一课时。"""
    recent = db.execute(
        select(Progress, Lesson)
        .join(Lesson, Lesson.id == Progress.lesson_id)
        .join(
            CourseMember,
            (CourseMember.course_id == Lesson.course_id) & (CourseMember.user_id == user.id),
        )
        .where(Progress.user_id == user.id)
        .order_by(Progress.updated_at.desc())
        .limit(60)
    ).all()
    cards: list[ContinueCard] = []
    seen: set[int] = set()
    for progress, lesson in recent:
        if lesson.course_id in seen:
            continue
        seen.add(lesson.course_id)
        card = _continue_card(db, user, progress, lesson)
        if card is not None:
            cards.append(card)
        if len(cards) == 3:
            break
    return cards


def _continue_card(
    db: Session, user: User, progress: Progress, lesson: Lesson
) -> ContinueCard | None:
    kind: Literal["resume", "next"] = "resume"
    target, target_progress = lesson, progress
    if progress.finished_at is not None:
        # 这个课时学完了：找这门课里排在后面、还没学完的第一个可学课时
        kind = "next"
        candidates = db.execute(
            select(Lesson, Progress)
            .outerjoin(Progress, (Progress.lesson_id == Lesson.id) & (Progress.user_id == user.id))
            .where(
                Lesson.course_id == lesson.course_id,
                Lesson.position > lesson.position,
                Lesson.content_version > 0,
            )
            .order_by(Lesson.position, Lesson.id)
        ).all()
        match = next(((le, p) for le, p in candidates if p is None or p.finished_at is None), None)
        if match is None:
            return None
        target, target_progress = match
        if target_progress is not None:
            kind = "resume"
    version = visible_version(target, target_progress)
    units = units_of(db, target.id, version)
    if not units:
        return None
    course = db.get(Course, target.course_id)
    assert course is not None
    learned = (
        target_progress.learned if target_progress and target_progress.version == version else []
    )
    current = target_progress.unit_idx if target_progress else 1
    current_unit = next((unit for unit in units if unit.idx == current), units[0])
    # 看视频或者视频和单元并排看时，封面用视频停下的那一帧
    video_view = target_progress is not None and target_progress.view in ("video", "split")
    return ContinueCard(
        course_id=course.id,
        course_name=course.name,
        lesson_id=target.id,
        lesson_title=target.title,
        kind=kind,
        unit_idx=current_unit.idx,
        unit_count=len(units),
        minutes_left=sum(unit_minutes(unit) for unit in units if unit.idx not in learned),
        duration_ms=target.duration_ms,
        frame_ms=target_progress.video_ms
        if video_view and target_progress
        else current_unit.start_ms,
        video_ready=target.video_ready,
        segments=[
            ContinueSegment(
                start_ms=unit.start_ms,
                end_ms=unit.end_ms,
                state="done"
                if unit.idx in learned
                else "current"
                if unit.idx == current_unit.idx
                else "todo",
            )
            for unit in units
        ],
    )


def unit_page_refs(db: Session, unit_id: int) -> list[PageRef]:
    rows = db.execute(
        select(UnitPage.document_id, Document.title, UnitPage.page_no)
        .join(Document, Document.id == UnitPage.document_id)
        .where(UnitPage.unit_id == unit_id)
        .order_by(UnitPage.score.desc(), UnitPage.page_no)
    ).all()
    return [
        PageRef(document_id=document_id, document_title=title, page_no=page_no)
        for document_id, title, page_no in rows
    ]
