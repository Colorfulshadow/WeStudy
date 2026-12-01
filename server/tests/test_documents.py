"""资料：上传 PDF、取文字层、页面图、检索、单元匹配页、给多门课用。"""

from __future__ import annotations

import hashlib
import io
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from conftest import wait_until
from fake_llm import FakeLlm
from fastapi.testclient import TestClient
from pdf_fixture import chinese_pdf, scanned_pdf, text_pdf
from PIL import Image
from test_model import configure, wait_ready

from westudy.models import Unit
from westudy.pipeline.pdf import Page, best_pages, normalize, unit_terms

BOOK = text_pdf(
    [
        ["Contents", "Substitution ......... 2", "Integration by parts ......... 3"],
        ["Chapter 1 Substitution", "Substitution changes the variable.", "Substitution again."],
        ["Chapter 2 Integration by parts", "Integration by parts: u dv = uv - v du."],
        ["Exercises", "Nothing related here."],
        ["End"],  # 字很少，但不是扫描页
    ]
)


def course(client: TestClient, name: str = "线性代数") -> int:
    return int(client.post("/api/courses", json={"name": name, "subject": "数学"}).json()["id"])


def upload_pdf(client: TestClient, course_id: int, name: str, data: bytes) -> dict[str, Any]:
    created = client.post(
        f"/api/courses/{course_id}/documents",
        json={"file": {"filename": name, "size": len(data), "mtime_ms": 1_700_000_000_000}},
    )
    assert created.status_code == 200, created.text
    body = created.json()
    upload_id = body["upload"]["id"]
    sent = client.put(
        f"/api/uploads/{upload_id}/chunks/0",
        content=data,
        headers={
            "content-type": "application/octet-stream",
            "x-chunk-sha256": hashlib.sha256(data).hexdigest(),
        },
    )
    assert sent.status_code == 204, sent.text
    assert client.post(f"/api/uploads/{upload_id}/complete").status_code == 204
    document_id = body["document"]["id"]

    def done() -> bool:
        rows = client.get(f"/api/courses/{course_id}/documents").json()
        return next(r for r in rows if r["id"] == document_id)["status"] in ("ready", "failed")

    wait_until(done)
    rows = client.get(f"/api/courses/{course_id}/documents").json()
    row: dict[str, Any] = next(r for r in rows if r["id"] == document_id)
    return row


def test_matching_picks_the_most_relevant_pages() -> None:
    assert normalize("分部 积分\n法 ABC") == "分部积分法abc"
    unit = Unit(title="分部积分", method="分部积分法", keywords=["反对幂指三", "x"])
    terms = dict(unit_terms(unit))
    assert terms == {"分部积分法": 3.0, "分部积分": 2.0, "反对幂指三": 2.0}  # 一个字的词不要
    pages = [
        Page(1, 1, "目录分部积分法第3页换元法第2页"),  # 目录：只提到一次
        Page(1, 2, "换元法换元必换限"),
        Page(1, 3, "分部积分法口诀反对幂指三分部积分法例题分部积分法"),
        Page(1, 4, "反对幂指三的顺序"),  # 只命中一个次要的词：不算
    ]
    found = best_pages(pages, list(terms.items()))
    assert [(page.page_no, score) for page, score in found] == [(3, 17.0)]
    # 差不多相关的页一起给，最多 3 页
    many = [Page(1, n, "分部积分法分部积分法") for n in range(1, 6)]
    assert [page.page_no for page, _ in best_pages(many, list(terms.items()))] == [1, 2, 3]


def test_upload_parse_view_and_search(
    admin: TestClient, data_dir: Path, join: Callable[..., TestClient]
) -> None:
    course_id = course(admin)
    row = upload_pdf(admin, course_id, "Calculus (7th).pdf", BOOK)
    assert row["title"] == "Calculus (7th)"  # 书名取文件名
    assert (row["status"], row["page_count"], row["scanned_pages"]) == ("ready", 5, 0)
    assert row["mine"] is True and row["upload_percent"] is None
    document_id = row["id"]

    # 看某一页的图；看整本
    image = admin.get(f"/api/documents/{document_id}/pages/3.png")
    assert image.status_code == 200 and image.headers["content-type"] == "image/png"
    assert Image.open(io.BytesIO(image.content)).width == 1400
    assert (data_dir / "pages" / str(document_id) / "3.png").is_file()  # 缓存下来了
    assert admin.get(f"/api/documents/{document_id}/pages/9.png").status_code == 404
    whole = admin.get(f"/api/documents/{document_id}/file")
    assert whole.headers["content-type"] == "application/pdf" and whole.content == BOOK
    assert "inline" in whole.headers["content-disposition"]

    # 搜本课程的资料：不管 PDF 里的字被空格和换行隔成什么样
    hits = admin.get(f"/api/courses/{course_id}/documents/search", params={"q": "by Parts"}).json()
    assert [hit["page_no"] for hit in hits] == [1, 3]
    assert hits[1]["document_title"] == "Calculus (7th)" and "udv=uv-vdu" in hits[1]["snippet"]
    assert admin.get(f"/api/courses/{course_id}/documents/search?q=zzz").json() == []

    # 不是 PDF 的不收；学员不能加资料；课程外的人看不到
    wrong = admin.post(
        f"/api/courses/{course_id}/documents",
        json={"file": {"filename": "notes.docx", "size": 10, "mtime_ms": 1}},
    )
    assert wrong.status_code == 422 and wrong.json()["code"] == "not_pdf"
    outsider = join()
    assert outsider.get(f"/api/documents/{document_id}/file").status_code == 404
    assert outsider.get(f"/api/courses/{course_id}/documents").status_code == 404


def test_broken_and_scanned_files(admin: TestClient) -> None:
    course_id = course(admin)
    broken = upload_pdf(admin, course_id, "broken.pdf", b"this is not a pdf at all")
    assert broken["status"] == "failed" and "打不开" in broken["error"]
    assert admin.post(f"/api/documents/{broken['id']}/retry").json()["status"] == "extracting"

    scanned = upload_pdf(admin, course_id, "scan.pdf", scanned_pdf(3))
    # 扫描件：没有文字层的页数记下来，等本地的 PDF 识别模型
    assert (scanned["status"], scanned["page_count"], scanned["scanned_pages"]) == ("ready", 3, 3)
    assert scanned["ocr_done"] == 0 and scanned["ocr_available"] is False
    retry = admin.post(f"/api/documents/{scanned['id']}/retry")
    assert retry.status_code == 422 and retry.json()["code"] == "no_pdf_model"
    assert admin.get(f"/api/documents/{scanned['id']}/pages/1.png").status_code == 200


def test_one_book_for_several_courses(admin: TestClient, data_dir: Path) -> None:
    first, second = course(admin, "高数基础"), course(admin, "高数强化")
    document_id = upload_pdf(admin, first, "book.pdf", BOOK)["id"]
    stored = data_dir / "documents" / f"{document_id}.pdf"
    assert stored.is_file()
    assert [d["id"] for d in admin.get("/api/documents").json()] == [document_id]

    # 从已上传的资料中选：不重复上传
    picked = admin.post(f"/api/courses/{second}/documents", json={"document_id": document_id})
    assert picked.status_code == 200 and picked.json()["upload"] is None
    assert [d["id"] for d in admin.get(f"/api/courses/{second}/documents").json()] == [document_id]

    # 从第一门课移除：别的课程还在用，文件不删
    assert admin.delete(f"/api/courses/{first}/documents/{document_id}").status_code == 204
    assert admin.get(f"/api/courses/{first}/documents").json() == []
    assert stored.is_file()
    # 最后一门课也移除（或者那门课被删了）：文件一起删掉
    assert admin.delete(f"/api/courses/{second}").status_code == 204
    assert not stored.exists() and admin.get("/api/documents").json() == []


def test_units_get_matching_pages(admin: TestClient, sample: int) -> None:
    from westudy.db import session_scope

    lesson = admin.get(f"/api/lessons/{sample}").json()
    course_id = lesson["course"]["id"]
    first, second = lesson["units"][0]["id"], lesson["units"][1]["id"]
    with session_scope() as db:
        unit = db.get(Unit, first)
        assert unit is not None
        unit.method = "Substitution"
        unit = db.get(Unit, second)
        assert unit is not None
        unit.method, unit.keywords = "Integration by parts", ["uv"]

    # 资料比课时晚上传：解析完自动补上匹配的页
    document_id = upload_pdf(admin, course_id, "book.pdf", BOOK)["id"]
    wait_until(lambda: admin.get(f"/api/units/{second}").json()["pages"])
    pages = admin.get(f"/api/units/{second}").json()["pages"]
    assert pages == [{"document_id": document_id, "document_title": "book", "page_no": 3}]
    assert [p["page_no"] for p in admin.get(f"/api/units/{first}").json()["pages"]] == [2]

    # 从课程移除资料：单元上的页也没了
    admin.delete(f"/api/courses/{course_id}/documents/{document_id}")
    assert admin.get(f"/api/units/{second}").json()["pages"] == []


def test_matched_pages_are_sent_to_the_model(
    admin: TestClient, fake_llm: FakeLlm, raw_sample: int
) -> None:
    book = chinese_pdf(["目录", "第甲部分\n方法甲：关键词甲\n方法甲的例题", "别的内容"])
    if book is None:
        pytest.skip("这台电脑上没有中文字体，做不出带中文的 PDF")
    course_id = admin.get(f"/api/lessons/{raw_sample}").json()["course"]["id"]
    document_id = upload_pdf(admin, course_id, "教材.pdf", book)["id"]

    configure(admin, fake_llm)
    detail = wait_ready(admin, raw_sample)
    unit = admin.get(f"/api/units/{detail['units'][0]['id']}").json()
    assert unit["pages"] == [{"document_id": document_id, "document_title": "教材", "page_no": 2}]
    # 整理这个单元时，这一页的文字一起发给了模型
    assert "（参考了教材页）" in unit["body"]["explain"][0]["body"]
    other = admin.get(f"/api/units/{detail['units'][1]['id']}").json()
    assert other["pages"] == [] and "参考了教材页" not in other["body"]["explain"][0]["body"]
