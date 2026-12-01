"""资料（PDF）：加到课程、从课程移除、看整本、看某一页的图、在本课程的资料里搜索。

书名取文件名。同一本书可以给多门课用（不重复上传）；别的课程还在用时，从一门课移除不会删文件。
解析和单元匹配在 pipeline/pdf.py。
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, model_validator
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from . import jobs
from .auth import CurrentUser, Db
from .config import get_config
from .courses import require_course
from .errors import conflict, invalid, not_found
from .models import (
    CourseDocument,
    CourseMember,
    Document,
    DocumentPage,
    Lesson,
    Unit,
    UnitPage,
    Upload,
    User,
)
from .pipeline.pdf import normalize, pdf_ready, render_page
from .uploads import FileIn, UploadState, new_upload, part_path, upload_state

router = APIRouter(tags=["资料"])

SEARCH_LIMIT = 30
SNIPPET_BEFORE = 24
SNIPPET_AFTER = 56


class DocumentRow(BaseModel):
    id: int
    title: str
    size: int
    page_count: int
    status: Literal["uploading", "extracting", "ocr", "ready", "failed"]
    scanned_pages: int  # 没有文字层的页数
    ocr_done: int  # 其中已经识别出文字的页数
    ocr_available: bool  # 本地的 PDF 识别模型装好了没有
    error: str
    upload_percent: int | None  # 只在 status=uploading 时有
    mine: bool  # 是不是我上传的


class NewDocumentIn(BaseModel):
    """二选一：file 上传一份新的；document_id 从已上传的资料里选一份。"""

    file: FileIn | None = None
    document_id: int | None = None

    @model_validator(mode="after")
    def _one_of(self) -> NewDocumentIn:
        if (self.file is None) == (self.document_id is None):
            raise ValueError("file 和 document_id 只能给一个")
        return self


class NewDocumentOut(BaseModel):
    document: DocumentRow
    upload: UploadState | None  # 新上传的才有


class PageHit(BaseModel):
    document_id: int
    document_title: str
    page_no: int
    snippet: str  # 命中位置前后的一小段


# ---------- 取数、权限 ----------


def document_rows(db: Session, user: User, documents: list[Document]) -> list[DocumentRow]:
    if not documents:
        return []
    uploads = {
        upload.document_id: upload
        for upload in db.scalars(
            select(Upload).where(
                Upload.document_id.in_([d.id for d in documents]), Upload.completed.is_(False)
            )
        )
    }
    ocr = pdf_ready(db)
    rows = []
    for document in documents:
        upload = uploads.get(document.id)
        percent = None
        if document.status == "uploading" and upload is not None and upload.size:
            percent = int(upload.received_bytes * 100 / upload.size)
        rows.append(
            DocumentRow(
                id=document.id,
                title=document.title,
                size=document.size,
                page_count=document.page_count,
                status=document.status,
                scanned_pages=document.scanned_pages,
                ocr_done=document.ocr_done,
                ocr_available=ocr,
                error=document.error,
                upload_percent=percent,
                mine=document.owner_id == user.id,
            )
        )
    return rows


def course_documents(db: Session, user: User, course_id: int) -> list[DocumentRow]:
    documents = list(
        db.scalars(
            select(Document)
            .join(CourseDocument, CourseDocument.document_id == Document.id)
            .where(CourseDocument.course_id == course_id)
            .order_by(CourseDocument.created_at, Document.id)
        )
    )
    return document_rows(db, user, documents)


def require_document(db: Session, user: User, document_id: int) -> Document:
    """我上传的，或者我所在的某门课在用的资料。"""
    document = db.get(Document, document_id)
    if document is None:
        raise not_found("没有找到这份资料")
    if document.owner_id != user.id:
        shared = db.scalar(
            select(CourseDocument.course_id)
            .join(CourseMember, CourseMember.course_id == CourseDocument.course_id)
            .where(CourseDocument.document_id == document_id, CourseMember.user_id == user.id)
            .limit(1)
        )
        if shared is None:
            raise not_found("没有找到这份资料")
    return document


def delete_document(db: Session, document: Document) -> None:
    """删掉资料本身：文件、页面图缓存、没传完的上传。"""
    config = get_config()
    for upload_id in db.scalars(select(Upload.id).where(Upload.document_id == document.id)):
        part_path(upload_id).unlink(missing_ok=True)
    document_id = document.id
    db.delete(document)
    db.flush()
    (config.dir("documents") / f"{document_id}.pdf").unlink(missing_ok=True)
    shutil.rmtree(config.dir("pages") / str(document_id), ignore_errors=True)


# ---------- 接口 ----------


@router.get("/courses/{course_id}/documents", response_model=list[DocumentRow])
def list_course_documents(course_id: int, user: CurrentUser, db: Db) -> list[DocumentRow]:
    """这门课的资料。"""
    require_course(db, user, course_id)
    return course_documents(db, user, course_id)


@router.post("/courses/{course_id}/documents", response_model=NewDocumentOut)
def add_document(course_id: int, body: NewDocumentIn, user: CurrentUser, db: Db) -> NewDocumentOut:
    """给课程添加资料：上传一份新的 PDF，或者从已上传的资料里选一份（不重复上传）。"""
    require_course(db, user, course_id, "editor")
    if body.document_id is not None:
        document = require_document(db, user, body.document_id)
        linked = db.get(CourseDocument, (course_id, document.id))
        if linked is None:
            db.add(CourseDocument(course_id=course_id, document_id=document.id))
            db.flush()
            jobs.enqueue(db, "match", course_id)
        db.commit()
        return NewDocumentOut(document=document_rows(db, user, [document])[0], upload=None)

    file = body.file
    assert file is not None
    if Path(file.filename).suffix.lower() != ".pdf":
        raise invalid("not_pdf", f"“{file.filename}”不是 PDF 文件")
    document = Document(
        owner_id=user.id,
        title=Path(file.filename).stem.strip()[:200] or file.filename,
        filename=file.filename,
        size=file.size,
        status="uploading",
    )
    db.add(document)
    db.flush()
    db.add(CourseDocument(course_id=course_id, document_id=document.id))
    upload = new_upload(db, user, file, document_id=document.id)
    db.commit()
    return NewDocumentOut(
        document=document_rows(db, user, [document])[0], upload=upload_state(upload)
    )


@router.delete("/courses/{course_id}/documents/{document_id}", status_code=204)
def remove_document(course_id: int, document_id: int, user: CurrentUser, db: Db) -> None:
    """从本课程移除。别的课程还在用时不删文件。"""
    require_course(db, user, course_id, "editor")
    link = db.get(CourseDocument, (course_id, document_id))
    if link is None:
        raise not_found("这门课里没有这份资料")
    db.delete(link)
    # 这门课的单元不再指向这份资料的页
    units = (
        select(Unit.id)
        .join(Lesson, Lesson.id == Unit.lesson_id)
        .where(Lesson.course_id == course_id)
    )
    db.execute(
        delete(UnitPage).where(UnitPage.document_id == document_id, UnitPage.unit_id.in_(units))
    )
    db.flush()
    still_used = db.scalar(
        select(CourseDocument.course_id).where(CourseDocument.document_id == document_id).limit(1)
    )
    document = db.get(Document, document_id)
    if still_used is None and document is not None:
        delete_document(db, document)
    db.commit()


@router.get("/documents", response_model=list[DocumentRow])
def my_documents(user: CurrentUser, db: Db) -> list[DocumentRow]:
    """我上传过的资料（“从已上传的资料中选”用）。"""
    documents = list(
        db.scalars(
            select(Document)
            .where(Document.owner_id == user.id, Document.status != "uploading")
            .order_by(Document.created_at.desc())
        )
    )
    return document_rows(db, user, documents)


def _file(document: Document) -> Path:
    path = get_config().data_dir / document.path
    if not document.path or not path.is_file():
        raise not_found("这份资料还没有传完")
    return path


@router.get("/documents/{document_id}/file")
def get_file(document_id: int, user: CurrentUser, db: Db) -> FileResponse:
    """整本 PDF，交给浏览器自带的阅读器（自带页内搜索）。"""
    document = require_document(db, user, document_id)
    name = quote(document.filename)
    return FileResponse(
        _file(document),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"inline; filename*=UTF-8''{name}",
            "Cache-Control": "private, max-age=3600",
        },
    )


@router.get("/documents/{document_id}/pages/{page_no}.png")
def get_page_image(document_id: int, page_no: int, user: CurrentUser, db: Db) -> FileResponse:
    """某一页的图（第一次看时渲染，之后用缓存；缓存可以随时删）。"""
    document = require_document(db, user, document_id)
    if not 1 <= page_no <= document.page_count:
        raise not_found("没有这一页")
    target = get_config().dir("pages") / str(document.id) / f"{page_no}.png"
    if not target.is_file():
        try:
            render_page(_file(document), page_no, target)
        except Exception as exc:
            raise not_found("这一页显示不出来") from exc
    return FileResponse(
        target, media_type="image/png", headers={"Cache-Control": "private, max-age=86400"}
    )


@router.get("/courses/{course_id}/documents/search", response_model=list[PageHit])
def search_documents(
    course_id: int, user: CurrentUser, db: Db, q: str = Query(min_length=1, max_length=80)
) -> list[PageHit]:
    """在本课程的全部资料里搜：返回命中的页和命中位置前后的一小段。"""
    require_course(db, user, course_id)
    needle = normalize(q)
    if not needle:
        return []
    like = "%" + needle.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    rows = db.execute(
        select(Document.id, Document.title, DocumentPage.page_no, DocumentPage.norm)
        .join(DocumentPage, DocumentPage.document_id == Document.id)
        .join(CourseDocument, CourseDocument.document_id == Document.id)
        .where(CourseDocument.course_id == course_id, DocumentPage.norm.like(like, escape="\\"))
        .order_by(Document.id, DocumentPage.page_no)
        .limit(SEARCH_LIMIT)
    ).all()
    hits = []
    for document_id, title, page_no, norm in rows:
        at = norm.find(needle)
        start = max(0, at - SNIPPET_BEFORE)
        end = min(len(norm), at + len(needle) + SNIPPET_AFTER)
        snippet = ("…" if start else "") + norm[start:end] + ("…" if end < len(norm) else "")
        hits.append(
            PageHit(document_id=document_id, document_title=title, page_no=page_no, snippet=snippet)
        )
    return hits


@router.post("/documents/{document_id}/retry", response_model=DocumentRow)
def retry_document(document_id: int, user: CurrentUser, db: Db) -> DocumentRow:
    """解析失败后重试；装好 PDF 识别模型后，让还没识别的扫描页开始识别。"""
    document = require_document(db, user, document_id)
    if document.status in ("uploading", "extracting", "ocr"):
        raise conflict("busy", "这份资料正在处理")
    if document.status == "failed":
        document.status = "extracting"
        document.error = ""
        jobs.enqueue(db, "document", document.id)
    elif document.scanned_pages > document.ocr_done:
        if not pdf_ready(db):
            raise invalid("no_pdf_model", "PDF 识别模型还没下载")
        document.status = "ocr"
        jobs.enqueue(db, "ocr", document.id)
    db.commit()
    return document_rows(db, user, [document])[0]
