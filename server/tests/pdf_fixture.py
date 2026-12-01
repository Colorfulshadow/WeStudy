"""测试用的 PDF：有文字层的、扫描件（只有图片）、带中文的。

单独运行可以生成一份文件，给端到端走查用：
    python pdf_fixture.py chinese out.pdf "第一页的字" "第二页的字"
"""

from __future__ import annotations

import ctypes
import io
import sys
from pathlib import Path

import pypdfium2
import pypdfium2.raw as pdfium_c
from PIL import Image

# 中文字体：Windows、macOS、常见的 Linux 发行版各找一个
CJK_FONTS = (
    Path(r"C:\Windows\Fonts\simhei.ttf"),
    Path(r"C:\Windows\Fonts\Deng.ttf"),
    Path("/System/Library/Fonts/Supplemental/Arial Unicode.ttf"),
    Path("/usr/share/fonts/truetype/wqy/wqy-microhei.ttc"),
    Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
)


def text_pdf(pages: list[list[str]]) -> bytes:
    """每页几行英文字（标准字体 Helvetica，不用嵌字体）。"""
    objects: list[bytes] = [b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    pages_id = 2 + 2 * len(pages)
    kids = []
    for lines in pages:
        text = " ".join(
            "({}) Tj T*".format(line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)"))
            for line in lines
        )
        stream = f"BT /F1 12 Tf 72 720 Td 16 TL {text} ET".encode("latin-1")
        objects.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream))
        content_id = len(objects)
        objects.append(
            b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 612 792] /Contents %d 0 R "
            b"/Resources << /Font << /F1 1 0 R >> >> >>" % (pages_id, content_id)
        )
        kids.append(len(objects))
    kid_refs = " ".join(f"{kid} 0 R" for kid in kids).encode()
    objects.append(b"<< /Type /Pages /Kids [%s] /Count %d >>" % (kid_refs, len(kids)))
    objects.append(b"<< /Type /Catalog /Pages %d 0 R >>" % pages_id)

    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n%s\nendobj\n" % (number, body))
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1))
    for offset in offsets:
        out.write(b"%010d 00000 n \n" % offset)
    out.write(
        b"trailer\n<< /Size %d /Root %d 0 R >>\nstartxref\n%d\n%%%%EOF\n"
        % (len(objects) + 1, len(objects), xref)
    )
    return out.getvalue()


def scanned_pdf(pages: int = 1) -> bytes:
    """扫描件：每页只有一张图，没有文字层。"""
    images = [Image.new("RGB", (600, 800), (250, 250, 245)) for _ in range(pages)]
    out = io.BytesIO()
    images[0].save(out, "PDF", save_all=True, append_images=images[1:])
    return out.getvalue()


def chinese_pdf(pages: list[str]) -> bytes | None:
    """带中文文字层的 PDF（每页的文字按换行分行）。这台电脑上找不到中文字体时返回 None。"""
    font_path = next((path for path in CJK_FONTS if path.exists()), None)
    if font_path is None:
        return None
    data = font_path.read_bytes()
    buffer = (ctypes.c_uint8 * len(data)).from_buffer_copy(data)
    document = pypdfium2.PdfDocument.new()
    font = pdfium_c.FPDFText_LoadFont(
        document.raw, buffer, len(data), pdfium_c.FPDF_FONT_TRUETYPE, True
    )
    for text in pages:
        page = document.new_page(595, 842)
        y = 780.0
        for line in text.split("\n"):
            encoded = line.encode("utf-16-le") + b"\x00\x00"
            wide = (ctypes.c_ushort * (len(encoded) // 2)).from_buffer_copy(encoded)
            obj = pdfium_c.FPDFPageObj_CreateTextObj(document.raw, font, 14)
            pdfium_c.FPDFText_SetText(obj, wide)
            pdfium_c.FPDFPageObj_Transform(obj, 1, 0, 0, 1, 50, y)
            pdfium_c.FPDFPage_InsertObject(page.raw, obj)
            y -= 24
        page.gen_content()
        page.close()
    out = io.BytesIO()
    document.save(out)
    document.close()
    return out.getvalue()


if __name__ == "__main__":
    kind, target, *content = sys.argv[1:]
    if kind == "chinese":
        made = chinese_pdf(content)
        if made is None:
            raise SystemExit("这台电脑上没有找到中文字体")
    elif kind == "scanned":
        made = scanned_pdf(int(content[0]) if content else 1)
    else:
        made = text_pdf([page.split("|") for page in content])
    Path(target).write_bytes(made)
