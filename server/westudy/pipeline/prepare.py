"""整理：划分单元 → 整理各单元（讲解、老师的重点、例题，同时出练习和提示）。见 DESIGN.md 4.6。

一节课固定是 1 次“划分单元”加每个单元 1 次“整理单元”。先跑第 1 个单元（把固定的开头写进缓存），
再并发跑其余单元（读缓存）。单元整理好一个就存一个：中断后继续时，只做还没做完的。
"""

from __future__ import annotations

import logging
import math
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .. import jobs
from ..config import get_config
from ..db import session_scope
from ..llm import (
    Element,
    Grammar,
    Image,
    LlmError,
    Request,
    Settings,
    Text,
    load_settings,
    run_tagged,
)
from ..models import (
    Course,
    Document,
    DocumentPage,
    Job,
    Lesson,
    PracticeItem,
    Transcript,
    Unit,
    UnitPage,
)
from ..prompting import system_for
from ..subjects import SubjectPack, pack_for
from ..unit_body import FORMAT
from .flow import advance, interrupt, schedule_retry
from .media import frame_jpeg, keyframe_scores
from .pdf import match_units

log = logging.getLogger("westudy.prepare")

UNIT_WORKERS = 3  # 同时整理几个单元
# 每个单元给模型看几张截图：大约每分钟一张，至少 MIN_FRAMES、至多 MAX_FRAMES
# （一页幻灯片一张，题目常常只在幻灯片上）
MIN_FRAMES = 4
MAX_FRAMES = 12
MAX_PAGES = 3  # 每个单元最多带几页资料
PAGE_CHARS = 3000  # 每页资料最多带这么多字
# 换页：关键帧之间的画面变化比这个单元平时的变化（下四分位数）大这么多倍，并且至少有 SCENE_FLOOR。
# 录屏的幻灯片只占画面一部分、字又小，换一页常常只有 0.01 上下；有人走动的录像平时就一直在变。
SCENE_NOISE = 6
SCENE_FLOOR = 0.004
# 字幕合并成行：一行不超过这么多字、这么长时间；停顿超过这么久就另起一行
LINE_CHARS = 60
LINE_MS = 20_000
LINE_GAP_MS = 2_000
# 估算 token 用：一个汉字按 1.5 个 token 算（宁可多估，免得超出上下文）
TOKENS_PER_CHAR = 1.5
# 划分出的单元只盖住了这么少的字幕：多半是模型写到一半就停了（2026-10 有一节课只划分了前 48 分钟，
# 后面 3 小时的真题讲解都被当成闲话），带着这个情况再划分一次。课间、开场一般占一到两成。
MIN_COVERAGE = 0.6
IMPORTANCE = {"重点": "key", "了解": "skim"}

Tag = Literal["", "ai", "standard", "outline"]


# ---------- 模型输出的形状 ----------


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _tag(value: Any) -> str:
    return value if value in ("ai", "standard", "outline") else ""


class SplitUnit(BaseModel):
    title: str = Field(min_length=1)
    goal: str = ""
    method: str = ""
    start: str
    end: str
    keywords: list[str] = []
    importance: str = ""  # key | skim | ""

    _fix_importance = field_validator("importance", mode="before")(
        lambda v: IMPORTANCE.get(_text(v), "")
    )

    @field_validator("keywords", mode="before")
    @classmethod
    def _keywords(cls, value: str) -> list[str]:
        """一行里用顿号、逗号或空格隔开。"""
        return [word for word in re.split(r"[,，、;；\s]+", value) if word][:8]


class SplitOut(BaseModel):
    lesson_title: str = ""
    lesson_summary: str = ""
    units: list[SplitUnit] = Field(min_length=1)


class TermOut(BaseModel):
    term: str = Field(min_length=1)
    body: str


class ExplainOut(BaseModel):
    title: str
    body: str
    detail: str = ""
    source: str | None = None

    _fix_source = field_validator("source", mode="before")(lambda v: _text(v) or None)


class PointOut(BaseModel):
    label: str = ""
    body: str = Field(min_length=1)
    source: str | None = None

    _fix_source = field_validator("source", mode="before")(lambda v: _text(v) or None)


class StepOut(BaseModel):
    label: str = ""
    body: str


class ExampleOut(BaseModel):
    title: str
    body: str = ""
    steps: list[StepOut] = []
    source: str | None = None
    tag: Tag = ""

    _fix_source = field_validator("source", mode="before")(lambda v: _text(v) or None)
    _fix_tag = field_validator("tag", mode="before")(_tag)


class PracticeOut(BaseModel):
    """一道练习：整理单元时出 1 道；“换一道同类题”时也是这个形状。"""

    prompt: str = Field(min_length=1)
    solution: str = ""
    rubric: str = ""
    hints: list[str] = []

    @field_validator("hints")
    @classmethod
    def _two(cls, value: list[str]) -> list[str]:
        return [hint for hint in value if hint][:2]


class UnitOut(BaseModel):
    terms: list[TermOut] = []
    explain: list[ExplainOut] = Field(min_length=1)
    remember: list[str] = []
    points: list[PointOut] = []
    skip: str = ""
    examples: list[ExampleOut] = []
    practice: PracticeOut


# ---------- 回复里的标记（写法见 prompts/split.md、unit.md） ----------

SPLIT_GRAMMAR: Grammar = {
    "": frozenset({"lesson_title", "lesson_summary", "unit"}),
    "unit": frozenset({"heading", "goal", "method", "keywords"}),
}
PRACTICE_TAGS = frozenset({"prompt", "solution", "rubric", "hint"})
UNIT_GRAMMAR: Grammar = {
    "": frozenset({"term", "explain", "remember", "point", "skip", "example", "practice"}),
    "explain": frozenset({"heading", "detail"}),
    "example": frozenset({"heading", "step"}),
    "practice": PRACTICE_TAGS,
}


def read_split(root: Element) -> SplitOut:
    return SplitOut.model_validate(
        {
            "lesson_title": root.get("lesson_title"),
            "lesson_summary": root.get("lesson_summary"),
            "units": [
                {
                    "title": unit.get("heading"),
                    "goal": unit.get("goal"),
                    "method": unit.get("method"),
                    "start": unit.attrs.get("start", ""),
                    "end": unit.attrs.get("end", ""),
                    "keywords": unit.get("keywords"),
                    "importance": unit.attrs.get("importance", ""),
                }
                for unit in root.all("unit")
            ],
        }
    )


def practice_fields(practice: Element | None) -> dict[str, Any] | None:
    if practice is None:
        return None
    return {
        "prompt": practice.get("prompt"),
        "solution": practice.get("solution"),
        "rubric": practice.get("rubric"),
        "hints": [hint.text for hint in practice.all("hint")],
    }


def read_unit(root: Element) -> UnitOut:
    practices = root.all("practice")
    return UnitOut.model_validate(
        {
            "terms": [
                {"term": term.attrs.get("name", ""), "body": term.text} for term in root.all("term")
            ],
            "explain": [
                {
                    "title": block.get("heading"),
                    "body": block.text,
                    "detail": block.get("detail"),
                    "source": block.attrs.get("source"),
                }
                for block in root.all("explain")
            ],
            "remember": [line.text for line in root.all("remember") if line.text],
            "points": [
                {
                    "label": point.attrs.get("label", ""),
                    "body": point.text,
                    "source": point.attrs.get("source"),
                }
                for point in root.all("point")
            ],
            "skip": root.get("skip"),
            "examples": [
                {
                    "title": example.get("heading"),
                    "body": example.text,
                    "steps": [
                        {"label": step.attrs.get("label", ""), "body": step.text}
                        for step in example.all("step")
                    ],
                    "source": example.attrs.get("source"),
                    "tag": example.attrs.get("tag", ""),
                }
                for example in root.all("example")
            ],
            "practice": practice_fields(practices[0] if practices else None),
        }
    )


# ---------- 字幕 ----------


@dataclass(frozen=True)
class Line:
    start_ms: int
    end_ms: int
    text: str


def clock(ms: int) -> str:
    seconds = max(0, ms) // 1000
    return f"{seconds // 3600}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"


def parse_clock(text: str | None) -> int | None:
    """'1:12:04'、'12:04'、'[0:04:20]' → 毫秒；认不出来返回 None。"""
    match = re.search(r"(?:(\d+):)?(\d{1,2}):(\d{2})", text or "")
    if match is None:
        return None
    hours, minutes, seconds = (int(part or 0) for part in match.groups())
    return (hours * 3600 + minutes * 60 + seconds) * 1000


def transcript_lines(sentences: list[dict[str, Any]]) -> list[Line]:
    """把一句一句的字幕并成行：模型按行首的时间定位，行太碎的话时间标记比正文还费 token。"""
    lines: list[Line] = []
    start = end = 0
    parts: list[str] = []
    for sentence in sentences:
        s, e, text = int(sentence["s"]), int(sentence["e"]), str(sentence["t"]).strip()
        if not text:
            continue
        length = sum(len(part) for part in parts)
        if parts and (
            length + len(text) > LINE_CHARS or e - start > LINE_MS or s - end > LINE_GAP_MS
        ):
            lines.append(Line(start, end, "".join(parts)))
            parts = []
        if not parts:
            start = s
        parts.append(text)
        end = max(end, e)
    if parts:
        lines.append(Line(start, end, "".join(parts)))
    return lines


def render(lines: list[Line]) -> str:
    return "\n".join(f"[{clock(line.start_ms)}] {line.text}" for line in lines)


def nearest(lines: list[Line], ms: int) -> int:
    """行首时间离 ms 最近的那一行的下标。"""
    return min(range(len(lines)), key=lambda i: abs(lines[i].start_ms - ms))


def split_spans(lines: list[Line], units: list[SplitUnit]) -> list[tuple[int, int, SplitUnit]]:
    """把模型给的起止时间对到字幕行上：按时间排好，去掉重叠和对不上的。"""
    spans: list[tuple[int, int, SplitUnit]] = []
    for unit in units:
        start, end = parse_clock(unit.start), parse_clock(unit.end)
        if start is None or end is None:
            continue
        first, last = nearest(lines, start), nearest(lines, end)
        if last >= first:
            spans.append((first, last, unit))
    spans.sort(key=lambda span: span[0])
    result: list[tuple[int, int, SplitUnit]] = []
    for first, last, unit in spans:
        if result and first <= result[-1][1]:
            first = result[-1][1] + 1
        if first <= last:
            result.append((first, last, unit))
    return result


def coverage(lines: list[Line], spans: list[tuple[int, int, SplitUnit]]) -> float:
    """划分出的单元盖住了多少字幕（按字数算）。"""
    total = sum(len(line.text) for line in lines)
    inside = sum(len(lines[i].text) for first, last, _ in spans for i in range(first, last + 1))
    return inside / total if total else 1.0


def chunk_lines(lines: list[Line], budget_tokens: int) -> list[list[Line]]:
    """字幕超过模型的上下文长度时，按时间切成几段分别划分单元。"""
    total = sum(len(line.text) + 10 for line in lines) * TOKENS_PER_CHAR
    count = max(1, math.ceil(total / max(2000, budget_tokens)))
    if count == 1:
        return [lines]
    size = math.ceil(len(lines) / count)
    return [lines[i : i + size] for i in range(0, len(lines), size)]


# ---------- 一节课的上下文 ----------


@dataclass(frozen=True)
class Context:
    lesson_id: int
    course_id: int
    version: int
    course_name: str
    subject: str
    pack: SubjectPack
    video: Path | None
    lines: list[Line]
    settings: Settings


def next_version(db: Session, lesson: Lesson) -> int:
    highest = db.scalar(select(func.max(Unit.version)).where(Unit.lesson_id == lesson.id)) or 0
    return max(highest, lesson.content_version, lesson.building_version) + 1


def existing_methods(db: Session, course_id: int) -> list[str]:
    """本课程已有的方法名：整理新课时把它们发给模型，同一个方法沿用同一个名字。"""
    rows = db.scalars(
        select(Unit.method)
        .join(Lesson, Lesson.id == Unit.lesson_id)
        .where(
            Lesson.course_id == course_id,
            Unit.version == Lesson.content_version,
            Unit.method != "",
        )
        .distinct()
        .order_by(Unit.method)
    )
    return list(rows)


def version_units(db: Session, lesson_id: int, version: int) -> list[Unit]:
    return list(
        db.scalars(
            select(Unit)
            .where(Unit.lesson_id == lesson_id, Unit.version == version)
            .order_by(Unit.idx)
        )
    )


# ---------- 第一步：划分单元 ----------


def split_lesson(ctx: Context) -> None:
    settings = ctx.settings
    with session_scope() as db:
        lesson = db.get(Lesson, ctx.lesson_id)
        if lesson is None:
            return
        title = lesson.title
        methods = existing_methods(db, ctx.course_id)
    budget = settings.context_tokens - settings.max_output_tokens - 16_000
    chunks = chunk_lines(ctx.lines, budget)
    known = "、".join(methods) if methods else "（还没有）"
    found: list[tuple[int, int, SplitUnit]] = []
    suggested = summary = ""
    offset = 0

    def ask(chunk: list[Line], note: str) -> tuple[SplitOut, list[tuple[int, int, SplitUnit]]]:
        request = Request(
            system=system_for("split", ctx.pack),
            user=(
                Text(f"课程：{ctx.course_name}（{ctx.subject or '未分科目'}）\n课时：{title}"),
                Text(f"## 字幕\n\n{render(chunk)}"),
                Text(f"## 本课程已有的方法名\n\n{known}{note}"),
            ),
            max_output_tokens=settings.max_output_tokens,
            effort=settings.effort_prepare,
        )
        out = run_tagged(
            "prepare",
            request,
            SPLIT_GRAMMAR,
            read_split,
            settings=settings,
            course_id=ctx.course_id,
            lesson_id=ctx.lesson_id,
        )
        return out, split_spans(chunk, out.units)

    for number, chunk in enumerate(chunks, start=1):
        note = ""
        if len(chunks) > 1:
            before = "；".join(unit.title for _, _, unit in found) or "（这是第一段）"
            note = (
                f"\n\n这节课的字幕太长，分成了 {len(chunks)} 段，这是第 {number} 段。"
                f"只划分这一段。前面几段已经划分出的单元：{before}"
            )
        out, spans = ask(chunk, note)
        covered = coverage(chunk, spans)
        if covered < MIN_COVERAGE:
            stop = clock(chunk[spans[-1][1]].end_ms) if spans else clock(chunk[0].start_ms)
            log.info("课时 %s 划分只盖住了 %.0f%% 的字幕，再划分一次", ctx.lesson_id, covered * 100)
            again = (
                f"{note}\n\n上一次划分出的单元只盖住了 {covered:.0%} 的字幕，停在 {stop}，"
                "后面还有讲课内容。重新划分整段字幕：从第一句讲课一直到最后一句讲课都要落在单元里。"
            )
            retry, retry_spans = ask(chunk, again)
            if coverage(chunk, retry_spans) > covered:
                out, spans = retry, retry_spans
        suggested = suggested or out.lesson_title.strip()
        summary = summary or out.lesson_summary.strip()
        for first, last, unit in spans:
            found.append((offset + first, offset + last, unit))
        offset += len(chunk)
    if not found:
        raise LlmError("format", say="模型划分出的单元和字幕的时间对不上")

    with session_scope() as db:
        lesson = db.get(Lesson, ctx.lesson_id)
        if lesson is None or lesson.building_version != ctx.version:
            return
        created = [
            Unit(
                lesson_id=lesson.id,
                version=ctx.version,
                idx=idx,
                title=unit.title.strip()[:120],
                goal=unit.goal.strip(),
                method=unit.method.strip()[:80],
                start_ms=ctx.lines[first].start_ms,
                end_ms=ctx.lines[last].end_ms,
                keywords=unit.keywords,
                importance=unit.importance,
                body=None,
            )
            for idx, (first, last, unit) in enumerate(found, start=1)
        ]
        db.add_all(created)
        db.flush()
        # 在本课程的资料里给每个单元找最相关的几页：整理单元时把这几页的文字一起发给模型
        match_units(db, ctx.course_id, created)
        # 文件名只有数字或日期的课时：用模型顺带给的标题；用户手动改过的不动
        if suggested and lesson.title_weak and not lesson.title_edited:
            lesson.title = suggested[:200]
            lesson.title_weak = False
        if summary:
            lesson.summary = summary[:400]
        lesson.progress_total = len(found)
        lesson.progress_done = 0


# ---------- 第二步：整理单元 ----------


def outline_text(ctx: Context, title: str, units: list[Unit]) -> str:
    marks = {"key": "【重点】", "skim": "【了解】"}
    rows = [
        f"{unit.idx}. {marks.get(unit.importance, '')}{unit.title}"
        f"（{clock(unit.start_ms)}–{clock(unit.end_ms)}）：{unit.goal}"
        + (f"　方法：{unit.method}" if unit.method else "")
        for unit in units
    ]
    head = f"课程：{ctx.course_name}（{ctx.subject or '未分科目'}）\n课时：{title}"
    return f"## 课时提纲\n\n{head}\n\n" + "\n".join(rows)


def unit_lines(lines: list[Line], start_ms: int, end_ms: int) -> list[Line]:
    return [line for line in lines if start_ms <= line.start_ms < end_ms]


def scene_threshold(scores: list[tuple[int, float]]) -> float:
    """这个单元里画面变化多大才算换页：比平时的变化大很多。"""
    levels = sorted(score for _, score in scores[1:])
    usual = levels[len(levels) // 4] if levels else 0.0
    return max(SCENE_FLOOR, usual * SCENE_NOISE)


def frame_budget(start_ms: int, end_ms: int) -> int:
    """这个单元最多给几张截图：大约每分钟一张。"""
    return min(MAX_FRAMES, max(MIN_FRAMES, -(-(end_ms - start_ms) // 60_000)))


def pick_frame_times(scores: list[tuple[int, float]], start_ms: int, end_ms: int) -> list[int]:
    """给模型看哪几个时刻的画面：每次换页之前的最后一个画面（这一页写满、题目还在的样子），加上单元结尾。

    换页前的画面离得再近也是不同的两页，都留着（以前按“20 秒内只留后一个”合并，单元末尾那页题目
    被下一单元的第一页顶掉了）。超出 frame_budget 时留变化最大的那些：
    真的换了一页比在页上写几笔变得多。
    没检测到换页（一直在同一块板上写）时按时间均匀取。
    """
    budget = frame_budget(start_ms, end_ms)
    times = [ms for ms, _ in scores]
    threshold = scene_threshold(scores)
    turns = [
        (times[i - 1], score) for i, (_, score) in enumerate(scores) if i and score > threshold
    ]
    if len(turns) > budget - 1:
        turns = sorted(turns, key=lambda turn: turn[1], reverse=True)[: budget - 1]
    picks = [ms for ms, _ in turns]
    picks.append(times[-1] if times else max(start_ms, end_ms - 2000))
    if not turns:
        span = end_ms - start_ms
        picks = [start_ms + span * k // budget for k in range(1, budget)] + picks
    return sorted(set(picks))


def unit_frames(video: Path, start_ms: int, end_ms: int) -> list[tuple[int, bytes]]:
    scores = keyframe_scores(video, start_ms, max(1000, end_ms - start_ms))
    frames = []
    for ms in pick_frame_times(scores, start_ms, end_ms):
        data = frame_jpeg(video, ms)
        if data:
            frames.append((ms, data))
    return frames


def unit_pages(db: Session, unit_id: int) -> list[tuple[str, int, str]]:
    """这个单元匹配到的资料页：（资料名，页码，文字）。"""
    rows = db.execute(
        select(Document.title, DocumentPage.page_no, DocumentPage.text)
        .join(UnitPage, UnitPage.document_id == Document.id)
        .join(
            DocumentPage,
            (DocumentPage.document_id == UnitPage.document_id)
            & (DocumentPage.page_no == UnitPage.page_no),
        )
        .where(UnitPage.unit_id == unit_id)
        .order_by(UnitPage.score.desc(), UnitPage.page_no)
        .limit(MAX_PAGES)
    ).all()
    return [(title, page_no, text) for title, page_no, text in rows if text.strip()]


def source_ms(text: str | None, lines: list[Line], start_ms: int, end_ms: int) -> int | None:
    """“老师讲到这里的时刻”只认这个单元字幕里真有的时间，对不上就不要。"""
    ms = parse_clock(text)
    if ms is None or not lines or not start_ms - 5000 <= ms <= end_ms:
        return None
    return lines[nearest(lines, ms)].start_ms


def unit_body(out: UnitOut, lines: list[Line], start_ms: int, end_ms: int) -> dict[str, Any]:
    """存进 units.body 的新版讲义（结构见 unit_body.py）。"""
    return {
        "format": FORMAT,
        "terms": [{"term": t.term.strip(), "body": t.body.strip()} for t in out.terms],
        "explain": [
            {
                "title": b.title.strip(),
                "body": b.body.strip(),
                "detail": b.detail.strip(),
                "source_ms": source_ms(b.source, lines, start_ms, end_ms),
            }
            for b in out.explain
        ],
        "remember": [line.strip() for line in out.remember],
        "points": [
            {
                "label": p.label.strip(),
                "body": p.body.strip(),
                "source_ms": source_ms(p.source, lines, start_ms, end_ms),
            }
            for p in out.points
        ],
        "skip": out.skip.strip(),
        "examples": [
            {
                "title": e.title.strip(),
                "body": e.body.strip(),
                "steps": [{"label": s.label.strip(), "body": s.body.strip()} for s in e.steps],
                "source_ms": source_ms(e.source, lines, start_ms, end_ms),
                "tag": e.tag,
            }
            for e in out.examples
        ],
    }


def prepare_unit(ctx: Context, outline: str, unit_id: int) -> None:
    with session_scope() as db:
        unit = db.get(Unit, unit_id)
        if unit is None or unit.body is not None:
            return
        idx, title, goal, method = unit.idx, unit.title, unit.goal, unit.method
        start_ms, end_ms = unit.start_ms, unit.end_ms
        pages = unit_pages(db, unit_id)
    lines = unit_lines(ctx.lines, start_ms, end_ms)
    span = f"{clock(start_ms)}–{clock(end_ms)}"
    minutes = max(1, round((end_ms - start_ms) / 60_000))
    head = (
        f"## 要整理的单元\n\n第 {idx} 单元：{title}\n目标：{goal}\n方法：{method}\n"
        f"时间：{span}（老师讲了约 {minutes} 分钟）"
    )
    parts: list[Text | Image] = [
        Text(outline, cache=True),
        Text(f"{head}\n\n## 这个单元的字幕\n\n{render(lines)}"),
    ]
    if pages:
        text = "\n\n".join(
            f"### 《{name}》第 {page_no} 页\n\n{content.strip()[:PAGE_CHARS]}"
            for name, page_no, content in pages
        )
        parts.append(Text(f"## 教材里相关的页\n\n{text}"))
    if ctx.settings.supports_images and ctx.video is not None:
        frames = unit_frames(ctx.video, start_ms, end_ms)
        if frames:
            moments = "、".join(clock(ms) for ms, _ in frames)
            parts.append(Text(f"## 这段视频的画面截图（依次是 {moments}）"))
            parts += [Image(data, "image/jpeg") for _, data in frames]
    request = Request(
        system=system_for("unit", ctx.pack),
        user=tuple(parts),
        max_output_tokens=ctx.settings.max_output_tokens,
        effort=ctx.settings.effort_prepare,
        images_optional=True,
    )
    out = run_tagged(
        "prepare",
        request,
        UNIT_GRAMMAR,
        read_unit,
        settings=ctx.settings,
        course_id=ctx.course_id,
        lesson_id=ctx.lesson_id,
    )
    with session_scope() as db:
        unit = db.get(Unit, unit_id)
        lesson = db.get(Lesson, ctx.lesson_id)
        if unit is None or lesson is None:
            return  # 整理到一半，课时被删了或者又从头重新整理了
        unit.body = unit_body(out, lines, start_ms, end_ms)
        db.execute(
            delete(PracticeItem).where(
                PracticeItem.unit_id == unit.id, PracticeItem.origin == "unit"
            )
        )
        db.add(
            PracticeItem(
                unit_id=unit.id,
                lesson_id=lesson.id,
                course_id=lesson.course_id,
                method=unit.method,
                prompt=out.practice.prompt.strip(),
                solution=out.practice.solution,
                rubric=out.practice.rubric,
                hints=out.practice.hints,
                origin="unit",
            )
        )
        db.flush()
        if lesson.building_version == ctx.version:
            lesson.progress_done = (
                db.scalar(
                    select(func.count())
                    .select_from(Unit)
                    .where(
                        Unit.lesson_id == lesson.id,
                        Unit.version == ctx.version,
                        Unit.body.is_not(None),
                    )
                )
                or 0
            )


def prepare_units(ctx: Context) -> None:
    with session_scope() as db:
        lesson = db.get(Lesson, ctx.lesson_id)
        if lesson is None:
            return
        units = version_units(db, ctx.lesson_id, ctx.version)
        outline = outline_text(ctx, lesson.title, units)
        pending = [unit.id for unit in units if unit.body is None]
        lesson.progress_total = len(units)
        lesson.progress_done = len(units) - len(pending)
    if not pending:
        return
    prepare_unit(ctx, outline, pending[0])  # 先跑一个：把固定的开头写进缓存
    rest = pending[1:]
    if not rest:
        return
    failures: list[BaseException] = []
    with ThreadPoolExecutor(max_workers=UNIT_WORKERS, thread_name_prefix="westudy-unit") as pool:
        futures = [pool.submit(prepare_unit, ctx, outline, unit_id) for unit_id in rest]
        for future in as_completed(futures):
            if future.cancelled():
                continue
            failure = future.exception()
            if failure is not None:
                failures.append(failure)
                for other in futures:  # 出错了：还没开始的单元先不做，留到“继续”
                    other.cancel()
    if failures:
        retryable = [f for f in failures if isinstance(f, LlmError) and f.retryable]
        raise (retryable or failures)[0]


# ---------- 任务 ----------


@jobs.handler("prepare")
def prepare_lesson(job_id: int) -> None:
    settings = load_settings()
    config = get_config()
    with session_scope() as db:
        job = db.get(Job, job_id)
        lesson = db.get(Lesson, job.target_id) if job else None
        if lesson is None or not lesson.has_transcript:
            return
        if not lesson.building_version:
            if lesson.content_version:
                return  # 已经整理好了
            lesson.building_version = next_version(db, lesson)
        if settings is None:
            interrupt(lesson, "no_model")
            return
        course = db.get(Course, lesson.course_id)
        transcript = db.get(Transcript, lesson.id)
        assert course is not None
        video = config.data_dir / lesson.video_path if lesson.video_path else None
        ctx = Context(
            lesson_id=lesson.id,
            course_id=course.id,
            version=lesson.building_version,
            course_name=course.name,
            subject=course.subject,
            pack=pack_for(course.subject),
            video=video if video is not None and lesson.video_ready and video.is_file() else None,
            lines=transcript_lines(transcript.sentences if transcript else []),
            settings=settings,
        )
        lesson.status = "processing"
        lesson.stage = "prepare"
        lesson.interrupt_reason = ""
        lesson.error = ""
        lesson.retry_at = None
        if not ctx.lines:
            interrupt(lesson, "failed", "这节课没有识别出字幕，没法整理")
            return
        split_done = bool(version_units(db, lesson.id, ctx.version))
        if not split_done:
            lesson.progress_done = 0
            lesson.progress_total = 0

    retry_in: float | None = None
    try:
        if not split_done:
            split_lesson(ctx)
        prepare_units(ctx)
    except LlmError as exc:
        log.warning(
            "课时 %s 整理中断：%s %s", ctx.lesson_id, exc.kind, (exc.detail or exc.say)[:300]
        )
        with session_scope() as db:
            lesson = db.get(Lesson, ctx.lesson_id)
            if lesson is None:
                return
            if exc.retryable:
                retry_in = schedule_retry(db, lesson, exc.interrupt_reason, exc.message)
            else:
                interrupt(lesson, "failed", exc.message)
        if retry_in is not None:
            raise jobs.Retry(retry_in, exc.message) from exc
        return
    except Exception as exc:
        with session_scope() as db:
            lesson = db.get(Lesson, ctx.lesson_id)
            if lesson is not None:
                interrupt(lesson, "failed", f"整理时出错：{type(exc).__name__}")
        raise

    finish(ctx)


def finish(ctx: Context) -> None:
    from ..lessons import drop_unused_versions

    with session_scope() as db:
        lesson = db.get(Lesson, ctx.lesson_id)
        if lesson is None or lesson.building_version != ctx.version:
            return
        units = version_units(db, lesson.id, ctx.version)
        if not units or any(unit.body is None for unit in units):
            interrupt(lesson, "failed", "还有单元没有整理完")
            return
        lesson.content_version = ctx.version
        lesson.building_version = 0
        lesson.retry_count = 0
        advance(db, lesson)
        db.flush()
        # 旧版本的单元：还有人在学的留着（等本人点“切换”），没人学的删掉
        stale = db.scalars(
            select(Unit.version)
            .where(Unit.lesson_id == lesson.id, Unit.version != ctx.version)
            .distinct()
        ).all()
        for version in stale:
            drop_unused_versions(db, lesson, version)
