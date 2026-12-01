"""PDF 识别子进程（Marker + Surya）。主程序先启动 llama.cpp 服务（Surya 的识别模型跑在里面），
再启动它，一行一个 JSON 地对话：

    启动后  → {"ready": true}
    ← {"path": "book.pdf", "page": 12}
    → {"text": "这一页的文字（Markdown，公式是 LaTeX）"}   或   {"error": "……"}

环境变量（都由主程序给）：
    SURYA_INFERENCE_URL、WESTUDY_OCR_API_KEY   llama.cpp 服务的地址和这一次用的临时密钥
    OCR_ERROR_MODEL_CHECKPOINT                 判断文字层好坏的小模型（在 CPU 上跑）

模型只从本地加载，不联网。这个文件不引用主程序的任何代码。
"""

from __future__ import annotations

import argparse
import html as html_entities
import importlib.metadata
import json
import os
import re
import sys
from typing import Any

VERSIONS = {"marker-pdf": "2.0.0", "surya-ocr": "0.22.1"}
SKIPPED = {"PageHeader", "PageFooter"}


def page_text(output: dict[str, Any], markdown: Any) -> str:
    """把 Marker 给出的一页（一棵块的树）变成一段 Markdown 文字。页眉页脚不要。"""
    pages = output.get("children", [])
    if len(pages) != 1:
        raise ValueError("应该正好是一页")
    parts: list[str] = []

    def walk(node: dict[str, Any]) -> None:
        if node.get("children"):
            for child in node["children"]:
                walk(child)
            return
        kind = node["block_type"].split(".")[-1]
        if kind in SKIPPED:
            return
        html = node.get("html", "")
        html = re.sub(r"<(script|style)\b[^>]*>.*?</\1\s*>", "", html, flags=re.S | re.I)
        # 公式先换成占位符：转 Markdown 时不能动 LaTeX 里的下划线、星号和转义
        formulas: list[str] = []
        prefix = "WESTUDYMATH"
        while prefix in html:
            prefix += "X"

        def protect(match: re.Match[str]) -> str:
            delimiter = "$$" if 'display="block"' in match[0] else "$"
            formulas.append(delimiter + html_entities.unescape(match[1]) + delimiter)
            return f"{prefix}{len(formulas) - 1}TOKEN"

        protected = re.sub(r"<math\b[^>]*>(.*?)</math>", protect, html, flags=re.S)
        text = str(
            markdown(protected, strip=["img", "script", "style", "a"], heading_style="ATX")
        ).strip()
        for index, formula in enumerate(formulas):
            text = text.replace(f"{prefix}{index}TOKEN", formula)
        if kind == "TableOfContents":
            text = re.sub(r"\.{4,}", " ", text)
        if text:
            parts.append(text)

    walk(pages[0])
    return "\n\n".join(parts)


def load_models() -> dict[str, Any]:
    from marker.models import create_model_dict
    from openai import OpenAI
    from surya.inference import SuryaInferenceManager
    from surya.inference.backends.base import ServerHandle
    from surya.inference.backends.llamacpp import LlamaCppBackend
    from surya.ocr_error import OCRErrorPredictor

    class OwnedBackend(LlamaCppBackend):  # type: ignore[misc]
        handle: Any = None
        _client: Any = None

        # 识别服务由主程序启动并带着临时密钥：这里绝不自己去找别的服务，也不自己再启动一个
        def start(self) -> Any:
            if self.handle is None:
                self.handle = ServerHandle(
                    base_url=os.environ["SURYA_INFERENCE_URL"],
                    model_name="datalab-to/surya-ocr-2",
                    spawned_by_us=False,
                )
                self._client = OpenAI(
                    api_key=os.environ["WESTUDY_OCR_API_KEY"],
                    base_url=self.handle.base_url,
                    max_retries=0,
                )
            return self.handle

    manager = SuryaInferenceManager(method="llamacpp")
    manager.backend = OwnedBackend()
    models = create_model_dict(inference_manager=manager)
    # 那个小的分类模型留在这个进程里跑（CPU），不交给别的常驻服务
    models["ocr_error_model"] = OCRErrorPredictor.local(
        checkpoint=os.environ["OCR_ERROR_MODEL_CHECKPOINT"], device="cpu"
    )
    return dict(models)


def convert(path: str, number: int, models: dict[str, Any]) -> str:
    from markdownify import markdownify
    from marker.converters.pdf import PdfConverter

    converter = PdfConverter(
        artifact_dict=models,
        renderer="marker.renderers.json.JSONRenderer",
        config={
            "page_range": [number - 1],
            "mode": "balanced",
            "use_llm": False,
            "disable_image_extraction": True,
        },
    )
    return page_text(converter(path).model_dump(mode="json"), markdownify)


def main() -> int:
    parser = argparse.ArgumentParser(prog="westudy_pdf")
    parser.add_argument("--check", action="store_true", help="只加载模型，然后退出")
    args = parser.parse_args()

    # 库打印的东西一律去 stderr，stdout 只留给协议
    protocol = os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="utf-8")
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    sys.stdout = sys.stderr

    def send(message: dict[str, Any]) -> None:
        protocol.write(json.dumps(message, ensure_ascii=False) + "\n")
        protocol.flush()

    try:
        for package, wanted in VERSIONS.items():
            found = importlib.metadata.version(package)
            if found != wanted:
                raise RuntimeError(f"{package} 应该是 {wanted}，装的是 {found}")
        models = load_models()
    except Exception as exc:  # 加载失败的原因五花八门，原样报给主程序
        send({"ready": False, "error": f"{type(exc).__name__}: {exc}"})
        return 3
    send({"ready": True})
    if args.check:
        return 0

    sys.stdin.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
            number = int(request["page"])
            if not 1 <= number <= 5000:
                raise ValueError("页码不对")
            send({"text": convert(str(request["path"]), number, models)})
        except Exception as exc:
            send({"error": f"{type(exc).__name__}: {exc}"})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
