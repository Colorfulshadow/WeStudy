"""Convert Marker page blocks to WeStudy Markdown and source coordinates."""
import html as html_entities
import re
from typing import Any

def normalize(output: dict[str, Any], markdown: Any) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    pages = output.get("children", [])
    if len(pages) != 1:
        raise ValueError("single_page_required")
    page = pages[0]
    bounds = page["bbox"]
    width, height = bounds[2] - bounds[0], bounds[3] - bounds[1]
    if width <= 0 or height <= 0:
        raise ValueError("page_geometry")

    def walk(node: dict[str, Any]) -> None:
        if node.get("children"):
            for child in node["children"]:
                walk(child)
            return
        kind = node["block_type"].split(".")[-1]
        if kind in {"PageHeader", "PageFooter"}:
            return
        html = node.get("html", "")
        html = re.sub(r"<(script|style)\b[^>]*>.*?</\1\s*>", "", html, flags=re.S | re.I)
        # Markdown escaping must never change LaTeX underscores, asterisks or entities.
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
        box = node["bbox"]
        rectangle = [
            max(0.0, min(1.0, (box[i] - bounds[i % 2]) / (width if i % 2 == 0 else height)))
            for i in range(4)
        ]
        if rectangle[0] >= rectangle[2] or rectangle[1] >= rectangle[3]:
            if not text:
                return  # Zero-area layout sliver with no content (seen at page edges).
            raise ValueError("block_geometry")
        flags = []
        if kind in {"Equation", "Table", "Figure", "Picture", "Diagram", "ComplexRegion"}:
            flags.append("visual_content")
        if not text or "�" in text or "<content-ref" in html:
            flags.append("incomplete_text")
        if "$" in text or re.search(r"\\(frac|int|sqrt|sum|begin)", text):
            flags.append("formula")
        if len(text) > 16000:
            raise ValueError("block_capacity")
        result.append(
            {
                "source_id": node["id"],
                "kind": kind,
                "content_md": text,
                "locator": {
                    "rectangle": rectangle,
                    "polygon": node.get("polygon"),
                    "section_hierarchy": node.get("section_hierarchy") or {},
                },
                "quality_flags": list(dict.fromkeys(flags)),
            }
        )

    walk(page)
    return result
