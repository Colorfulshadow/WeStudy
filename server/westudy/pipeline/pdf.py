"""PDF：取文字层、渲染页面图、给单元匹配资料页。扫描页的识别在 pdf_ocr.py。

有文字层的页直接取文字（几秒完成）；没有文字层的页记为“扫描页”，等本地的 PDF 识别模型。
单元匹配是纯文字检索，不调用模型：按单元的方法名、标题和关键词，在本课程的资料里取最相关的 1–3 页。
"""

from __future__ import annotations

import logging
import re
import threading
from dataclasses import dataclass
from pathlib import Path

import pypdfium2
import pypdfium2.raw as pdfium_c
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .. import jobs
from ..config import get_config
from ..db import session_scope
from ..models import (
    CourseDocument,
    Document,
    DocumentPage,
    Job,
    Lesson,
    LocalModel,
    Unit,
    UnitPage,
)

log = logging.getLogger("westudy.pdf")

# PDFium 不能多线程同时用：取文字、渲染页面图都排队
PDFIUM = threading.Lock()
MIN_TEXT_CHARS = 16  # 一页上的字比这还少、又有图片：当它是扫描页
MAX_PAGES = 5000
PAGE_IMAGE_WIDTH = 1400
MAX_UNIT_PAGES = 3

_SPACE = re.compile(r"\s+")


def normalize(text: str) -> str:
    return _SPACE.sub("", text).lower()


# ---------- 取文字层 ----------


def page_texts(path: Path) -> list[tuple[str, bool]]:
    """每一页的（文字层，是不是扫描页）。打不开抛 PdfiumError。

    扫描页：几乎没有文字，而且页面上有图片。字少但没有图片的页（章节的扉页、空白页）不算。
    """
    pages: list[tuple[str, bool]] = []
    with PDFIUM:
        document = pypdfium2.PdfDocument(path)
        count = len(document)
    try:
        if count > MAX_PAGES:
            raise ValueError(f"这个 PDF 有 {count} 页，超过了 {MAX_PAGES} 页的上限")
        for index in range(count):
            # 一页锁一次：大文件解析的时候，看页面图的请求还能插进来
            with PDFIUM:
                page = document[index]
                textpage = page.get_textpage()
                text = textpage.get_text_bounded().replace("\x00", "").strip()
                textpage.close()
                scanned = False
                if len(normalize(text)) < MIN_TEXT_CHARS:
                    images = page.get_objects(filter=(pdfium_c.FPDF_PAGEOBJ_IMAGE,), max_depth=3)
                    scanned = next(iter(images), None) is not None
                page.close()
            pages.append((text, scanned))
    finally:
        with PDFIUM:
            document.close()
    return pages


def render_page(path: Path, page_no: int, target: Path) -> None:
    """把一页渲染成 PNG（宽约 1400 像素）。"""
    target.parent.mkdir(parents=True, exist_ok=True)
    with PDFIUM:
        document = pypdfium2.PdfDocument(path)
        try:
            page = document[page_no - 1]
            scale = PAGE_IMAGE_WIDTH / max(1.0, page.get_width())
            image = page.render(scale=min(scale, 4.0)).to_pil()
        finally:
            document.close()
    staging = target.with_suffix(".tmp")
    image.convert("RGB").save(staging, "PNG", optimize=True)
    staging.replace(target)


def pdf_ready(db: Session) -> bool:
    model = db.get(LocalModel, "pdf")
    return model is not None and model.status == "ready"


@jobs.handler("document")
def extract_document(job_id: int) -> None:
    """资料上传完成后：取文字层 →（有扫描页并且装了识别模型时）识别扫描页 → 单元匹配。"""
    config = get_config()
    with session_scope() as db:
        job = db.get(Job, job_id)
        document = db.get(Document, job.target_id) if job else None
        if document is None or not document.path:
            return
        document_id = document.id
        path = config.data_dir / document.path
        document.status = "extracting"
        document.error = ""

    failure = ""
    texts: list[tuple[str, bool]] = []
    try:
        texts = page_texts(path)
    except ValueError as exc:
        failure = str(exc)
    except (pypdfium2.PdfiumError, OSError) as exc:
        failure = "这个 PDF 打不开（文件损坏，或者加了密码）"
        log.warning("资料 %s 解析失败：%s", document_id, exc)

    with session_scope() as db:
        document = db.get(Document, document_id)
        if document is None:
            return
        if failure or not texts:
            document.status = "failed"
            document.error = failure or "这个 PDF 里没有页面"
            return
        db.execute(delete(DocumentPage).where(DocumentPage.document_id == document_id))
        scanned = 0
        for number, (text, is_scanned) in enumerate(texts, start=1):
            scanned += is_scanned
            db.add(
                DocumentPage(
                    document_id=document_id,
                    page_no=number,
                    text=text,
                    norm=normalize(text),
                    scanned=is_scanned,
                    ocr_done=False,
                )
            )
        document.page_count = len(texts)
        document.scanned_pages = scanned
        document.ocr_done = 0
        if scanned and pdf_ready(db):
            document.status = "ocr"
            jobs.enqueue(db, "ocr", document_id)
        else:
            document.status = "ready"
        enqueue_matching(db, document_id)


# ---------- 单元匹配资料页 ----------


@dataclass(frozen=True)
class Page:
    document_id: int
    page_no: int
    norm: str


def unit_terms(unit: Unit) -> list[tuple[str, float]]:
    """检索词和权重：方法名最重要，其次是单元标题和关键词。"""
    weighted: dict[str, float] = {}
    for text, weight in [(unit.method, 3.0), (unit.title, 2.0), *((k, 2.0) for k in unit.keywords)]:
        term = normalize(text)
        if len(term) >= 2:
            weighted[term] = max(weight, weighted.get(term, 0.0))
    return list(weighted.items())


def best_pages(
    pages: list[Page], terms: list[tuple[str, float]], limit: int = MAX_UNIT_PAGES
) -> list[tuple[Page, float]]:
    """最相关的几页。只出现一个泛泛的词不算：至少命中两个不同的词，或者命中了权重最高的那个词。"""
    if not terms:
        return []
    top_weight = max(weight for _, weight in terms)
    scored: list[tuple[Page, float]] = []
    for page in pages:
        score = 0.0
        distinct = 0
        strong = False
        for term, weight in terms:
            count = page.norm.count(term)
            if count:
                distinct += 1
                strong = strong or weight == top_weight
                score += weight * min(count, 4)
        if score and (distinct >= 2 or strong):
            scored.append((page, score))
    scored.sort(key=lambda item: (-item[1], item[0].document_id, item[0].page_no))
    if not scored:
        return []
    # 比最好的那页差太多的不要
    floor = scored[0][1] * 0.5
    return [item for item in scored[:limit] if item[1] >= floor]


def course_pages(db: Session, course_id: int) -> list[Page]:
    rows = db.execute(
        select(DocumentPage.document_id, DocumentPage.page_no, DocumentPage.norm)
        .join(CourseDocument, CourseDocument.document_id == DocumentPage.document_id)
        .where(CourseDocument.course_id == course_id, DocumentPage.norm != "")
    ).all()
    return [Page(document_id, page_no, norm) for document_id, page_no, norm in rows]


def match_units(db: Session, course_id: int, units: list[Unit]) -> None:
    """给这些单元重新匹配资料页。"""
    if not units:
        return
    pages = course_pages(db, course_id)
    db.execute(delete(UnitPage).where(UnitPage.unit_id.in_([unit.id for unit in units])))
    for unit in units:
        for page, score in best_pages(pages, unit_terms(unit)):
            db.add(
                UnitPage(
                    unit_id=unit.id,
                    document_id=page.document_id,
                    page_no=page.page_no,
                    score=score,
                )
            )


def match_course(db: Session, course_id: int) -> None:
    """这门课的全部单元（当前内容和正在整理的）重新匹配。资料比课时晚上传时靠它补上。"""
    units = list(
        db.scalars(
            select(Unit)
            .join(Lesson, Lesson.id == Unit.lesson_id)
            .where(
                Lesson.course_id == course_id,
                (Unit.version == Lesson.content_version)
                | (Unit.version == Lesson.building_version),
            )
        )
    )
    match_units(db, course_id, units)


def enqueue_matching(db: Session, document_id: int) -> None:
    """资料的文字变了：用到它的每门课都重新匹配。"""
    course_ids = db.scalars(
        select(CourseDocument.course_id).where(CourseDocument.document_id == document_id)
    )
    for course_id in course_ids:
        jobs.enqueue(db, "match", course_id)


@jobs.handler("match")
def match_job(job_id: int) -> None:
    with session_scope() as db:
        job = db.get(Job, job_id)
        if job is not None:
            match_course(db, job.target_id)
