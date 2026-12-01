"""读取提示词（prompts/ 里的 6 个文件），拼出每类请求里固定不变的开头。

开头每次一字不差，才能命中提示缓存：公共规则 + 学科层在最前面（所有任务共用），
后面跟这类任务的说明。两块后面各放一个缓存标记。回答提问时，学科包的“答疑时”跟在任务说明后面
（只有这一类任务用，放进共用的学科层会让别的任务白白多带）。
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from .config import resource_dir
from .llm import Text
from .subjects import SubjectPack

Task = Literal["split", "unit", "grade", "variant", "ask"]


@lru_cache(maxsize=8)
def load(name: str) -> str:
    return (resource_dir("prompts") / f"{name}.md").read_text(encoding="utf-8").strip()


def system_for(task: Task, pack: SubjectPack) -> tuple[Text, Text]:
    subject = f"# 学科：{pack.name}"
    if pack.prepare_notes:
        subject += f"\n\n## 整理时\n\n{pack.prepare_notes}"
    if pack.grading_notes:
        subject += f"\n\n## 批改时\n\n{pack.grading_notes}"
    instructions = load(task)
    if task == "ask" and pack.answering_notes:
        instructions += f"\n\n## 这个学科答疑时\n\n{pack.answering_notes}"
    return (
        Text(f"{load('common')}\n\n{subject}", cache=True),
        Text(instructions, cache=True),
    )
