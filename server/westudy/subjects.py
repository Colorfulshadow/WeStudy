"""读取学科配置包：一个带头部字段的 Markdown 文件（DESIGN.md 4.6）。

默认 5 份随程序发布；在数据目录的 subjects/ 里放一个同名文件就能覆盖。只读取内容，不执行任何代码。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from fastapi import APIRouter
from pydantic import BaseModel

from .auth import CurrentUser
from .config import get_config, resource_dir

router = APIRouter(tags=["学科"])

GENERAL = "general"
DEFAULT_INTERVALS = (1, 3, 7, 14, 30)


@dataclass(frozen=True)
class SubjectPack:
    id: str
    name: str
    keywords: tuple[str, ...] = ()
    review_default_on: bool = False
    intervals_days: tuple[int, ...] = DEFAULT_INTERVALS
    grading: str = "method_first"
    hotwords: tuple[str, ...] = ()
    sections: dict[str, str] = field(default_factory=dict)  # “整理时”“批改时”“答疑时”

    @property
    def prepare_notes(self) -> str:
        return self.sections.get("整理时", "")

    @property
    def grading_notes(self) -> str:
        return self.sections.get("批改时", "")

    @property
    def answering_notes(self) -> str:
        return self.sections.get("答疑时", "")


def parse_pack(text: str, fallback_id: str) -> SubjectPack:
    head: dict[str, Any] = {}
    body = text
    match = re.match(r"\A---\s*\n(.*?)\n---\s*\n?(.*)\Z", text, re.DOTALL)
    if match:
        loaded = yaml.safe_load(match.group(1))
        head = loaded if isinstance(loaded, dict) else {}
        body = match.group(2)
    sections: dict[str, str] = {}
    for part in re.split(r"^## +", body, flags=re.MULTILINE)[1:]:
        title, _, content = part.partition("\n")
        sections[title.strip()] = content.strip()
    raw_review = head.get("review")
    review: dict[str, Any] = raw_review if isinstance(raw_review, dict) else {}
    intervals = tuple(
        int(d) for d in review.get("intervals_days") or DEFAULT_INTERVALS if int(d) > 0
    )
    return SubjectPack(
        id=str(head.get("id") or fallback_id),
        name=str(head.get("name") or fallback_id),
        keywords=tuple(str(k) for k in head.get("keywords") or ()),
        review_default_on=bool(review.get("default_on", False)),
        intervals_days=intervals or DEFAULT_INTERVALS,
        grading=str(head.get("grading") or "method_first"),
        hotwords=tuple(str(w) for w in head.get("hotwords") or ()),
        sections=sections,
    )


@lru_cache(maxsize=1)
def _load(override_dir: Path) -> dict[str, SubjectPack]:
    packs: dict[str, SubjectPack] = {}
    for folder in (resource_dir("subjects"), override_dir):
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.md")):
            pack = parse_pack(path.read_text(encoding="utf-8"), path.stem)
            packs[pack.id] = pack
    return packs


def all_packs() -> dict[str, SubjectPack]:
    return _load(get_config().dir("subjects"))


def reload_packs() -> None:
    _load.cache_clear()


def pack_for(subject: str) -> SubjectPack:
    """课程的“科目”就是选一个配置包；用户自己输入的新科目用“通用”包。"""
    packs = all_packs()
    name = subject.strip()
    for pack in packs.values():
        if pack.name == name or pack.id == name:
            return pack
    # 名字不完全一样，但明显是同一科（“考研数学”“408计算机”）：科目名里带着配置包的名字或关键词
    lowered = name.lower()
    for pack in packs.values():
        if pack.id != GENERAL and lowered and pack.name.lower() in lowered:
            return pack
    for pack in packs.values():
        if any(len(k) >= 2 and k.lower() in lowered for k in pack.keywords):
            return pack
    return packs.get(GENERAL) or SubjectPack(id=GENERAL, name="通用")


class SubjectOut(BaseModel):
    name: str
    keywords: list[str]  # 上传时按课程名里的关键词猜科目
    review_default_on: bool


@router.get("/subjects", response_model=list[SubjectOut])
def list_subjects(_: CurrentUser) -> list[SubjectOut]:
    return [
        SubjectOut(
            name=pack.name, keywords=list(pack.keywords), review_default_on=pack.review_default_on
        )
        for pack in all_packs().values()
        if pack.id != GENERAL
    ]
