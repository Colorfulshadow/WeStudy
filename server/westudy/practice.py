"""草稿、作答、提示、批改结果、换题、参考解答。

参考解答、评分要点、没请求的提示，在用户提交或请求之前不发给浏览器。
"""

from __future__ import annotations

import io
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import FileResponse
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import jobs
from .auth import CurrentUser, Db
from .config import get_config
from .courses import require_lesson
from .db import utcnow
from .errors import forbidden, invalid, not_found
from .lessons import get_progress, mark_learned
from .models import Attempt, Mistake, PracticeDraft, PracticeItem, Unit, User
from .settings import model_status

router = APIRouter(tags=["练习"])

Mode = Literal["hand", "type", "photo"]
MAX_IMAGES = 4  # 手写最多 4 页
MAX_IMAGE_BYTES = 12 * 1024 * 1024
MAX_IMAGE_SIDE = 1600  # 长边超过就缩小，省模型费用
MAX_TEXT = 20_000
MAX_STROKES = 4_000_000


class PracticeItemOut(BaseModel):
    id: int
    unit_id: int
    lesson_id: int
    method: str
    prompt: str
    origin: Literal["unit", "variant"]
    status: Literal["ready", "generating", "failed"]  # “换一道同类题”要等模型出题
    error: str  # 出题失败的原因
    hint_total: int


class DraftOut(BaseModel):
    mode: Mode
    text: str
    strokes: str
    # 在哪次作答上接着改；从空白开始写时为空
    base_attempt_id: int | None


class AttemptOut(BaseModel):
    id: int
    created_at: datetime
    mode: Mode
    text: str
    image_count: int
    hints_used: int
    status: Literal["grading", "graded", "failed"]
    verdict: Literal["", "correct", "partial", "wrong"]
    comment: str
    next_step: str
    change: str  # 接着改的：和上一次比改得怎样
    previous_id: int | None  # 在哪次作答上接着改的
    # 能不能“接着改”：手写的要留着笔迹（这个功能上线以前交的手写作答没有）
    can_revise: bool
    error: str
    # 还在等批改的原因：no_model 表示还没配置模型，配置后会自动批改
    blocked: Literal["", "no_model"]


class PracticeState(BaseModel):
    item: PracticeItemOut
    hints: list[str]  # 已经请求过的提示
    draft: DraftOut | None
    attempts: list[AttemptOut]  # 从早到晚
    images_supported: bool  # 当前模型不支持图片时，手写和拍照不可用
    in_mistakes: bool  # 这道题在我的错题本里（批改完由我决定加不加）


class DraftIn(BaseModel):
    mode: Mode
    text: str = Field(default="", max_length=MAX_TEXT)
    strokes: str = Field(default="", max_length=MAX_STROKES)


class HintsOut(BaseModel):
    hints: list[str]


class SolutionOut(BaseModel):
    solution: str


# ---------- 取数 ----------


def require_item(db: Session, user: User, item_id: int) -> PracticeItem:
    item = db.get(PracticeItem, item_id)
    if item is None or (item.owner_id is not None and item.owner_id != user.id):
        raise not_found("没有找到这道题")
    require_lesson(db, user, item.lesson_id)
    return item


def attempt_out(attempt: Attempt, model_ready: bool) -> AttemptOut:
    return AttemptOut(
        id=attempt.id,
        created_at=attempt.created_at,
        mode=attempt.mode,
        text=attempt.text,
        image_count=len(attempt.images),
        hints_used=attempt.hints_used,
        status=attempt.status,
        verdict=attempt.verdict,
        comment=attempt.comment,
        next_step=attempt.next_step,
        change=attempt.change,
        previous_id=attempt.previous_id,
        can_revise=attempt.mode != "hand" or bool(attempt.strokes),
        error=attempt.error,
        blocked="no_model" if attempt.status == "grading" and not model_ready else "",
    )


def draft_out(draft: PracticeDraft) -> DraftOut:
    return DraftOut(
        mode=draft.mode,
        text=draft.text,
        strokes=draft.strokes,
        base_attempt_id=draft.base_attempt_id,
    )


def item_out(item: PracticeItem) -> PracticeItemOut:
    return PracticeItemOut(
        id=item.id,
        unit_id=item.unit_id,
        lesson_id=item.lesson_id,
        method=item.method,
        prompt=item.prompt,
        origin=item.origin,
        status=item.status,
        error=item.error,
        hint_total=len(item.hints),
    )


def practice_state(db: Session, user: User, item: PracticeItem) -> PracticeState:
    draft = db.get(PracticeDraft, (user.id, item.id))
    attempts = db.scalars(
        select(Attempt)
        .where(Attempt.item_id == item.id, Attempt.user_id == user.id)
        .order_by(Attempt.id)
    ).all()
    model_ready, images = model_status(db)
    shown = draft.hints_shown if draft else 0
    return PracticeState(
        item=item_out(item),
        hints=item.hints[:shown],
        draft=draft_out(draft)
        if draft and (draft.text or draft.strokes or draft.base_attempt_id)
        else None,
        attempts=[attempt_out(a, model_ready) for a in attempts],
        images_supported=images or not model_ready,
        in_mistakes=db.scalar(
            select(Mistake.id).where(Mistake.user_id == user.id, Mistake.item_id == item.id)
        )
        is not None,
    )


def _draft(db: Session, user: User, item: PracticeItem) -> PracticeDraft:
    draft = db.get(PracticeDraft, (user.id, item.id))
    if draft is None:
        draft = PracticeDraft(user_id=user.id, item_id=item.id)
        db.add(draft)
        db.flush()  # 写入后各列才有默认值
    return draft


# ---------- 接口 ----------


@router.get("/practice/{item_id}", response_model=PracticeState)
def get_practice(item_id: int, user: CurrentUser, db: Db) -> PracticeState:
    return practice_state(db, user, require_item(db, user, item_id))


@router.put("/practice/{item_id}/draft", status_code=204)
def put_draft(item_id: int, body: DraftIn, user: CurrentUser, db: Db) -> None:
    item = require_item(db, user, item_id)
    draft = _draft(db, user, item)
    draft.mode = body.mode
    draft.text = body.text
    draft.strokes = body.strokes
    draft.updated_at = utcnow()
    db.commit()


@router.delete("/practice/{item_id}/draft", status_code=204)
def delete_draft(item_id: int, user: CurrentUser, db: Db) -> None:
    """不要这份草稿了（点了“再做一次”从空白开始）：写的和“接着改”的那次都清掉，要过的提示还算。"""
    item = require_item(db, user, item_id)
    draft = db.get(PracticeDraft, (user.id, item.id))
    if draft is None:
        return
    draft.text = draft.strokes = ""
    draft.base_attempt_id = None
    draft.updated_at = utcnow()
    db.commit()


@router.post("/practice/{item_id}/hints", response_model=HintsOut)
def reveal_hint(item_id: int, user: CurrentUser, db: Db) -> HintsOut:
    """再给一条提示（整理时已经生成好，不调用模型）。用过几条会记在下一次作答里。"""
    item = require_item(db, user, item_id)
    draft = _draft(db, user, item)
    draft.hints_shown = min(len(item.hints), draft.hints_shown + 1)
    db.commit()
    return HintsOut(hints=item.hints[: draft.hints_shown])


def _store_image(data: bytes, target_stem: str) -> str:
    """校验并缩小一张作答图片，存进 answers/，返回文件名。"""
    if len(data) > MAX_IMAGE_BYTES:
        raise invalid("image_too_large", "图片太大了")
    try:
        source = Image.open(io.BytesIO(data))
        source.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise invalid("bad_image", "这张图片打不开") from exc
    keep_png = source.format == "PNG"
    if max(source.size) > MAX_IMAGE_SIDE:
        source.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
    # 透明的地方铺白底：交给模型的永远是白底
    rgba = source.convert("RGBA")
    image = Image.new("RGB", rgba.size, "#ffffff")
    image.paste(rgba, mask=rgba.getchannel("A"))
    name = f"{target_stem}.{'png' if keep_png else 'jpg'}"
    path = get_config().dir("answers") / name
    if keep_png:
        image.save(path, "PNG", optimize=True)
    else:
        image.save(path, "JPEG", quality=85)
    return name


@router.post("/practice/{item_id}/attempts", response_model=AttemptOut)
async def post_attempt(
    item_id: int,
    user: CurrentUser,
    db: Db,
    mode: Annotated[Mode, Form()],
    text: Annotated[str, Form(max_length=MAX_TEXT)] = "",
    strokes: Annotated[str, Form(max_length=MAX_STROKES)] = "",
    images: Annotated[list[UploadFile] | None, File()] = None,
) -> AttemptOut:
    """交一次作答。手写的除了导出的图片，还带上笔迹（“接着改”时放回纸上）。

    草稿是“接着改”出来的：这次作答记下是在哪次上改的，批改时对照着那一次评价。
    """
    item = require_item(db, user, item_id)
    if item.status != "ready":
        raise invalid("item_not_ready", "这道题还没有准备好")
    files = images or []
    model_ready, images_ok = model_status(db)
    if mode == "type":
        if not text.strip():
            raise invalid("empty_answer", "还没有写解答")
        files = []
    else:
        if not files:
            raise invalid("empty_answer", "还没有写解答")
        if len(files) > MAX_IMAGES:
            raise invalid("too_many_images", f"最多 {MAX_IMAGES} 张图片")
        if model_ready and not images_ok:
            raise invalid("images_unsupported", "当前模型不支持图片，请改用打字")
    draft = db.get(PracticeDraft, (user.id, item.id))
    base = db.get(Attempt, draft.base_attempt_id) if draft and draft.base_attempt_id else None
    attempt = Attempt(
        item_id=item.id,
        user_id=user.id,
        mode=mode,
        text=text.strip() if mode == "type" else "",
        strokes=strokes if mode == "hand" else "",
        previous_id=base.id
        if base is not None and base.item_id == item.id and base.user_id == user.id
        else None,
        hints_used=draft.hints_shown if draft else 0,
        images=[],
    )
    db.add(attempt)
    db.flush()
    stored: list[str] = []
    try:
        for index, upload in enumerate(files, start=1):
            stored.append(_store_image(await upload.read(), f"{attempt.id}_{index}"))
    except Exception:
        for name in stored:
            (get_config().dir("answers") / name).unlink(missing_ok=True)
        raise
    attempt.images = stored
    # 草稿用掉了：下一次作答从空白开始，提示也重新数
    if draft is not None:
        db.delete(draft)
    # 提交了本单元的练习就算“已学”
    if item.origin == "unit":
        unit = db.get(Unit, item.unit_id)
        progress = get_progress(db, user, item.lesson_id)
        if unit is not None and progress is not None and progress.version == unit.version:
            mark_learned(db, progress, unit.idx)
    jobs.enqueue(db, "grade", attempt.id)
    db.commit()
    return attempt_out(attempt, model_ready)


def _require_attempt(db: Session, user: User, attempt_id: int) -> Attempt:
    attempt = db.get(Attempt, attempt_id)
    if attempt is None or attempt.user_id != user.id:
        raise not_found("没有找到这次作答")
    return attempt


@router.get("/attempts/{attempt_id}", response_model=AttemptOut)
def get_attempt(attempt_id: int, user: CurrentUser, db: Db) -> AttemptOut:
    attempt = _require_attempt(db, user, attempt_id)
    return attempt_out(attempt, model_status(db)[0])


@router.post("/attempts/{attempt_id}/regrade", response_model=AttemptOut)
def regrade_attempt(attempt_id: int, user: CurrentUser, db: Db) -> AttemptOut:
    """批改失败后重试同一次作答。"""
    attempt = _require_attempt(db, user, attempt_id)
    if attempt.status != "failed":
        raise invalid("not_failed", "这次作答不需要重新批改")
    attempt.status = "grading"
    attempt.error = ""
    jobs.enqueue(db, "grade", attempt.id)
    db.commit()
    return attempt_out(attempt, model_status(db)[0])


@router.post("/attempts/{attempt_id}/revise", response_model=DraftOut)
def revise_attempt(attempt_id: int, user: CurrentUser, db: Db) -> DraftOut:
    """接着改：把这次作答放回草稿（文字、手写笔迹），在它上面改；提交后批改会对照着这一次评价。

    拍照的照片不进草稿，浏览器自己把这次的几张取回来。
    """
    attempt = _require_attempt(db, user, attempt_id)
    if attempt.status == "grading":
        raise invalid("still_grading", "这次作答还在批改，批改完再改")
    if attempt.mode == "hand" and not attempt.strokes:
        raise invalid("no_strokes", "这次手写没有留下笔迹，只能重新写")
    item = require_item(db, user, attempt.item_id)
    draft = _draft(db, user, item)
    draft.mode = attempt.mode
    draft.text = attempt.text
    draft.strokes = attempt.strokes
    draft.base_attempt_id = attempt.id
    draft.updated_at = utcnow()
    db.commit()
    return draft_out(draft)


@router.get("/attempts/{attempt_id}/images/{index}")
def get_attempt_image(attempt_id: int, index: int, user: CurrentUser, db: Db) -> FileResponse:
    attempt = _require_attempt(db, user, attempt_id)
    if not 1 <= index <= len(attempt.images):
        raise not_found("没有这张图片")
    path = get_config().dir("answers") / attempt.images[index - 1]
    if not path.is_file():
        raise not_found("没有这张图片")
    return FileResponse(path, headers={"Cache-Control": "private, max-age=86400"})


@router.post("/practice/{item_id}/variants", response_model=PracticeItemOut)
def post_variant(item_id: int, user: CurrentUser, db: Db) -> PracticeItemOut:
    """换一道同类题：让模型出一道同一方法的新题（只有自己能看到）。

    出好之前新题的 status 是 generating，前端轮询 GET /practice/{id} 等它变成 ready。
    """
    item = require_item(db, user, item_id)
    if item.status != "ready":
        raise invalid("item_not_ready", "这道题还没有准备好")
    if not model_status(db)[0]:
        raise invalid("no_model", "还没有配置模型，换不了题")
    running = db.scalar(
        select(PracticeItem).where(
            PracticeItem.parent_id == item.id,
            PracticeItem.owner_id == user.id,
            PracticeItem.status == "generating",
        )
    )
    if running is not None:
        return item_out(running)
    variant = PracticeItem(
        unit_id=item.unit_id,
        lesson_id=item.lesson_id,
        course_id=item.course_id,
        method=item.method,
        origin="variant",
        parent_id=item.id,
        owner_id=user.id,
        status="generating",
        hints=[],
    )
    db.add(variant)
    db.flush()
    jobs.enqueue(db, "variant", variant.id)
    db.commit()
    return item_out(variant)


@router.post("/units/{unit_id}/practice", response_model=PracticeItemOut)
def post_unit_practice(unit_id: int, user: CurrentUser, db: Db) -> PracticeItemOut:
    """这个单元还没有练习题时出一道（照着单元的知识点、例题和方法）。

    整理单元时本来会顺带出题；从旧系统搬来的单元没有（旧系统的题是做的时候才出的）。
    已经有题就返回那一道；上次没出成就再出一次。出好之前 status 是 generating。
    """
    unit = db.get(Unit, unit_id)
    if unit is None:
        raise not_found("没有找到这个单元")
    lesson = require_lesson(db, user, unit.lesson_id)
    item = db.scalar(
        select(PracticeItem).where(PracticeItem.unit_id == unit.id, PracticeItem.origin == "unit")
    )
    if item is not None and item.status != "failed":
        return item_out(item)
    if not model_status(db)[0]:
        raise invalid("no_model", "还没有配置模型，出不了题")
    if item is None:
        item = PracticeItem(
            unit_id=unit.id,
            lesson_id=unit.lesson_id,
            course_id=lesson.course_id,
            method=unit.method,
            origin="unit",
            status="generating",
            hints=[],
        )
        db.add(item)
        db.flush()
    else:
        item.status, item.error = "generating", ""
    jobs.enqueue(db, "variant", item.id)
    db.commit()
    return item_out(item)


@router.get("/practice/{item_id}/solution", response_model=SolutionOut)
def get_solution(item_id: int, user: CurrentUser, db: Db) -> SolutionOut:
    """参考解答：提交过才给。"""
    item = require_item(db, user, item_id)
    submitted = db.scalar(
        select(Attempt.id).where(Attempt.item_id == item.id, Attempt.user_id == user.id).limit(1)
    )
    if submitted is None:
        raise forbidden("提交一次作答后才能看参考解答")
    return SolutionOut(solution=item.solution)
