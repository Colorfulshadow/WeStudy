"""分片上传、断点续传、校验。

每片 8 MiB，带自己的 SHA-256；服务器核对后直接写进 .part 文件的对应位置。
同一片重发相同内容算成功，内容不同则拒绝。关掉页面后，把同一个文件再拖进来，
按文件名、大小、修改时间认出未完成的上传，从断点继续。
"""

from __future__ import annotations

import hashlib
import shutil
import threading
from collections import defaultdict
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Body, Header
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import jobs
from .auth import CurrentUser, Db
from .config import get_config
from .db import utcnow
from .errors import ApiError, conflict, invalid, not_found
from .models import Document, Lesson, Upload, User
from .pipeline.flow import advance

router = APIRouter(tags=["上传"])

CHUNK_SIZE = 8 * 1024 * 1024
FREE_SPACE_MARGIN = 2 * 1024**3  # 传完以后磁盘至少还要剩这么多
DIGEST = 32
VIDEO_EXTENSIONS = frozenset(
    {".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi", ".flv", ".ts", ".mts", ".m2ts", ".wmv"}
)

# 同一个上传的几片会同时到；改位图要一个一个来
_locks: dict[int, threading.Lock] = defaultdict(threading.Lock)


class FileIn(BaseModel):
    filename: str = Field(min_length=1, max_length=260)
    size: int = Field(gt=0)
    mtime_ms: int = Field(ge=0)  # 文件的修改时间


class UploadState(BaseModel):
    id: int
    filename: str
    size: int
    chunk_size: int
    total_chunks: int
    received: list[int]  # 已收到的分片序号
    hashes: list[str]  # 与 received 一一对应的 SHA-256


class ResumeIn(BaseModel):
    files: list[FileIn] = Field(max_length=500)


class ResumeMatch(BaseModel):
    index: int  # 对应请求里的第几个文件
    upload: UploadState
    course_id: int | None
    lesson_id: int | None
    document_id: int | None
    title: str


def part_path(upload_id: int) -> Path:
    return get_config().dir("uploads") / f"{upload_id}.part"


def is_video(filename: str) -> bool:
    return Path(filename).suffix.lower() in VIDEO_EXTENSIONS


def _bit(bitmap: bytes, index: int) -> bool:
    return bool(bitmap[index // 8] >> (index % 8) & 1)


def upload_state(upload: Upload) -> UploadState:
    received = [i for i in range(upload.total_chunks) if _bit(upload.received, i)]
    return UploadState(
        id=upload.id,
        filename=upload.filename,
        size=upload.size,
        chunk_size=upload.chunk_size,
        total_chunks=upload.total_chunks,
        received=received,
        hashes=[upload.hashes[i * DIGEST : (i + 1) * DIGEST].hex() for i in received],
    )


def new_upload(
    db: Session,
    user: User,
    file: FileIn,
    *,
    lesson_id: int | None = None,
    document_id: int | None = None,
) -> Upload:
    free = shutil.disk_usage(get_config().data_dir).free
    if free < file.size + FREE_SPACE_MARGIN:
        raise ApiError(507, "disk_full", "数据目录所在的磁盘空间不够")
    total = (file.size + CHUNK_SIZE - 1) // CHUNK_SIZE
    upload = Upload(
        user_id=user.id,
        lesson_id=lesson_id,
        document_id=document_id,
        filename=file.filename,
        size=file.size,
        mtime_ms=file.mtime_ms,
        chunk_size=CHUNK_SIZE,
        total_chunks=total,
        received=bytes((total + 7) // 8),
        hashes=bytes(total * DIGEST),
    )
    db.add(upload)
    db.flush()
    return upload


def _owned(db: Session, user: User, upload_id: int) -> Upload:
    upload = db.get(Upload, upload_id)
    if upload is None or upload.user_id != user.id:
        raise not_found("没有找到这次上传")
    return upload


# ---------- 接口 ----------


@router.post("/uploads", response_model=list[ResumeMatch])
def find_unfinished(body: ResumeIn, user: CurrentUser, db: Db) -> list[ResumeMatch]:
    """按文件名、大小、修改时间找回未完成的上传。"""
    matches = []
    for index, file in enumerate(body.files):
        upload = db.scalars(
            select(Upload)
            .where(
                Upload.user_id == user.id,
                Upload.filename == file.filename,
                Upload.size == file.size,
                Upload.mtime_ms == file.mtime_ms,
                Upload.completed.is_(False),
            )
            .order_by(Upload.id.desc())
        ).first()
        if upload is None:
            continue
        lesson = db.get(Lesson, upload.lesson_id) if upload.lesson_id else None
        document = db.get(Document, upload.document_id) if upload.document_id else None
        matches.append(
            ResumeMatch(
                index=index,
                upload=upload_state(upload),
                course_id=lesson.course_id if lesson else None,
                lesson_id=upload.lesson_id,
                document_id=upload.document_id,
                title=lesson.title if lesson else document.title if document else file.filename,
            )
        )
    return matches


@router.put("/uploads/{upload_id}/chunks/{index}", status_code=204)
def put_chunk(
    upload_id: int,
    index: int,
    user: CurrentUser,
    db: Db,
    data: Annotated[bytes, Body(media_type="application/octet-stream")],
    x_chunk_sha256: Annotated[str, Header()],
) -> None:
    digest = hashlib.sha256(data).digest()
    if digest.hex() != x_chunk_sha256.lower():
        raise invalid("chunk_checksum_mismatch", "这一片传输时损坏了，请重试")
    with _locks[upload_id]:
        upload = _owned(db, user, upload_id)
        db.refresh(upload)
        if upload.completed:
            raise conflict("upload_completed", "这次上传已经完成")
        if not 0 <= index < upload.total_chunks:
            raise invalid("bad_chunk_index", "分片序号超出范围")
        offset = index * upload.chunk_size
        if len(data) != min(upload.chunk_size, upload.size - offset):
            raise invalid("bad_chunk_size", "分片大小不对")
        stored = upload.hashes[index * DIGEST : (index + 1) * DIGEST]
        if _bit(upload.received, index):
            if stored == digest:
                return  # 同一片重发：已经有了
            raise conflict("chunk_conflict", "这一片和之前收到的内容不一样，请重新选择原文件")
        path = part_path(upload.id)
        with path.open("r+b" if path.exists() else "w+b") as target:
            target.seek(offset)
            target.write(data)
        bitmap = bytearray(upload.received)
        bitmap[index // 8] |= 1 << (index % 8)
        hashes = bytearray(upload.hashes)
        hashes[index * DIGEST : (index + 1) * DIGEST] = digest
        upload.received = bytes(bitmap)
        upload.hashes = bytes(hashes)
        upload.received_bytes += len(data)
        upload.updated_at = utcnow()
        db.commit()


@router.post("/uploads/{upload_id}/complete", status_code=204)
def complete_upload(upload_id: int, user: CurrentUser, db: Db) -> None:
    """所有分片到齐：文件归位，开始处理。"""
    with _locks[upload_id]:
        upload = _owned(db, user, upload_id)
        db.refresh(upload)
        if upload.completed:
            return
        if upload.received_bytes != upload.size:
            raise conflict("upload_incomplete", "还有分片没传完")
        source = part_path(upload.id)
        config = get_config()
        if upload.lesson_id is not None:
            lesson = db.get(Lesson, upload.lesson_id)
            assert lesson is not None
            folder = config.dir("videos") / str(lesson.id)
            folder.mkdir(parents=True, exist_ok=True)
            target = folder / f"source{Path(upload.filename).suffix.lower()}"
            shutil.move(source, target)
            advance(db, lesson)
        elif upload.document_id is not None:
            document = db.get(Document, upload.document_id)
            assert document is not None
            target = config.dir("documents") / f"{document.id}.pdf"
            shutil.move(source, target)
            document.path = f"documents/{document.id}.pdf"
            document.status = "extracting"
            jobs.enqueue(db, "document", document.id)
        upload.completed = True
        upload.updated_at = utcnow()
        db.commit()
    _locks.pop(upload_id, None)


@router.delete("/uploads/{upload_id}", status_code=204)
def cancel_upload(upload_id: int, user: CurrentUser, db: Db) -> None:
    """放弃一次没传完的上传：连同为它建的课时或资料一起删掉。"""
    from .documents import delete_document
    from .lessons import delete_lesson

    upload = _owned(db, user, upload_id)
    if upload.completed:
        raise conflict("upload_completed", "这次上传已经完成")
    lesson = db.get(Lesson, upload.lesson_id) if upload.lesson_id else None
    document = db.get(Document, upload.document_id) if upload.document_id else None
    if lesson is not None:
        delete_lesson(db, lesson)
    elif document is not None:
        delete_document(db, document)
    else:
        db.delete(upload)
        part_path(upload_id).unlink(missing_ok=True)
    db.commit()
    _locks.pop(upload_id, None)
