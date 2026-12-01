"""一次性迁移：把旧系统（PostgreSQL + data 目录）的数据搬进一个空的新数据目录。见 DESIGN.md 4.10。

只读旧系统：旧数据库用只读事务，旧文件只读不改（视频用硬链接或复制）。
这个文件只在第一个正式版本里提供，之后删除；新系统本身不读旧格式。
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

import psycopg
from cryptography.fernet import Fernet, InvalidToken
from psycopg.rows import dict_row
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import crypto, jobs
from .config import get_config
from .models import (
    Attempt,
    Course,
    CourseDocument,
    CourseInvite,
    CourseMember,
    Document,
    Lesson,
    LlmCall,
    Mistake,
    ModelConfig,
    PracticeItem,
    Progress,
    Transcript,
    Unit,
    User,
)
from .review import record_verdict
from .subjects import pack_for

VideoMode = Literal["link", "copy", "skip"]
Row = dict[str, Any]

VERDICTS = {"correct": "correct", "partially_correct": "partial", "incorrect": "wrong"}
PURPOSES = {"transcript": "prepare", "frames": "prepare", "probe": "test"}
EFFORTS = {"low": "low", "medium": "medium", "high": "high", "xhigh": "high", "max": "high"}
# 旧“方法”的说明里用加粗小标题分段；对应到新的方法三条
METHOD_LABELS = {"识别信号": "什么时候用", "关键步骤": "怎么做", "常见错误": "常见错误"}


@dataclass
class Report:
    counts: Counter[str] = field(default_factory=Counter)
    skipped: list[str] = field(default_factory=list)

    def skip(self, what: str) -> None:
        self.skipped.append(what)

    def lines(self) -> list[str]:
        result = ["搬了："]
        result += [f"  {name} {count}" for name, count in self.counts.items()]
        if self.skipped:
            result.append(f"跳过 {len(self.skipped)} 项：")
            for item, count in Counter(self.skipped).items():
                result.append(f"  {item}" + (f"（{count} 项）" if count > 1 else ""))
        else:
            result.append("没有跳过的。")
        return result


# ---------- 读旧系统 ----------


def read_old_env(old_root: Path) -> dict[str, str]:
    """旧项目根目录下 .env 里的设置（数据库地址、数据目录、主密钥）。"""
    values: dict[str, str] = {}
    path = old_root / ".env"
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.match(r"\s*([A-Z0-9_]+)\s*=\s*(.*?)\s*$", line)
        if match:
            values[match[1]] = match[2].strip("'\"")
    return values


def connect_readonly(url: str) -> psycopg.Connection[Row]:
    clean = url.replace("postgresql+psycopg://", "postgresql://")
    connection = psycopg.connect(clean, autocommit=True, row_factory=dict_row)
    connection.execute("SET default_transaction_read_only = on")
    return connection


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(8 * 1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def place_file(source: Path, target: Path, link: bool) -> str:
    """把旧文件放到新位置：同一个盘用硬链接（不多占空间），否则复制。返回用了哪种。"""
    target.parent.mkdir(parents=True, exist_ok=True)
    if link:
        try:
            os.link(source, target)
            return "link"
        except OSError:
            pass  # 不在同一个盘，或者文件系统不支持硬链接
    shutil.copyfile(source, target)
    return "copy"


# ---------- 旧正文里多转义了一层的地方 ----------

# 旧系统里有些模型输出多转义了一层，存下来就是坏的（旧系统原样显示，那里也是坏的）：
#   换行成了“反斜杠 + n”两个字符；LaTeX 命令成了两个反斜杠（\\frac）。
# 搬过来时修掉。难点是别把真正的 LaTeX 改坏：\neq、\nabla 不是换行，矩阵里的 \\ 是换行不是多转义。

_LITERAL_NEWLINE = re.compile(r"\\n([A-Za-z]*)")
# 以 n 开头的 LaTeX 命令：“\n” 后面跟着的字母连起来是这些词时，它不是换行
_N_COMMANDS = frozenset(
    """
    nabla neg not nu nexists nequiv newline nolimits nonumber notag
    nparallel nsubseteq nsupseteq ncong nsim nprec nsucc
    nrightarrow nleftarrow nleftrightarrow nRightarrow nLeftarrow nLeftrightarrow
    """.split()  # noqa: SIM905
)
# 这几个是关系符号，只会夹在公式中间（$a\ne b$）。前面不是公式里的东西时（比如刚开始一个公式：
# “$$\nmid=…”），就是换行后面跟着一个碰巧以这些字母开头的词
_N_RELATIONS = frozenset({"ne", "neq", "ni", "notin", "nmid", "nleq", "ngeq", "nless", "ngtr"})
_MID_FORMULA = frozenset(" })]_^{|('")
# 里面的 \\ 是换行的地方：\begin…\end 环境和 \substack{…}。
# 第 1 组：\begin 前面多出来的那个反斜杠（有的话，整个环境都多转义了一层）
_ENVIRONMENT = re.compile(
    r"(\\?)\\begin\{.*?\\end\{[^}]*\}|\\substack\{(?:[^{}]|\{[^{}]*\})*\}", re.DOTALL
)
# 多转义的命令：两个反斜杠后面跟着命令名（至少两个字母），或者空格和标点（\, \; \! \% 和“\ ”）
_DOUBLED_COMMAND = re.compile(r"(?<!\\)\\\\(?=[A-Za-z]{2}|[ ,;:!%])")
_ROW_BREAK = "\x00"
_LOST_SYMBOL = re.compile(r"\$[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]+\$")


def _real_newlines(text: str) -> str:
    def replace(match: re.Match[str]) -> str:
        word = "n" + match.group(1)
        if word in _N_COMMANDS:
            return match.group(0)
        if word in _N_RELATIONS:
            before = text[match.start() - 1] if match.start() else ""
            if before in _MID_FORMULA or (before.isascii() and before.isalnum()):
                return match.group(0)
        return "\n" + match.group(1)

    return _LITERAL_NEWLINE.sub(replace, text)


def tidy_text(text: str) -> str:
    """修掉旧正文里多转义的换行和 LaTeX 命令；本来就对的不动（再跑一遍结果不变）。"""
    # 旧库里有几处符号存成了看不见的控制字符。箭头（“保护现场$\x14$中断处理”）认得出来，换回去；
    # 整个公式只剩一个控制字符的，是什么符号已经无从知道，去掉它（留着只会显示成一块报错）
    text = _LOST_SYMBOL.sub(" ", text.replace("\x14", "\\to "))
    if "\\" not in text:
        return text
    # 先修命令。矩阵、分段函数这些环境里的 \\ 是换行，不动；环境外面“\\ + 命令”是多转义。
    # 连 \begin 都成了 \\begin 的环境是整个多转义了：里面四个反斜杠才是换行，两个的是命令
    pieces: list[str] = []
    at = 0
    for environment in _ENVIRONMENT.finditer(text):
        pieces.append(_DOUBLED_COMMAND.sub(r"\\", text[at : environment.start()]))
        inside = environment.group(0)
        if environment.group(1):
            inside = _DOUBLED_COMMAND.sub(r"\\", inside.replace("\\" * 4, _ROW_BREAK))
            inside = inside.replace(_ROW_BREAK, "\\\\")
        pieces.append(inside)
        at = environment.end()
    pieces.append(_DOUBLED_COMMAND.sub(r"\\", text[at:]))
    return _real_newlines("".join(pieces))


# ---------- 整理结果：旧格式 → 新单元 ----------


def _clip(text: str, limit: int) -> str:
    return text.strip()[:limit]


def _text(value: Any) -> str:
    return tidy_text(str(value or "")).strip()


def method_points(methods: list[Row]) -> list[dict[str, str]]:
    """旧的“方法”（步骤 + 一段带小标题的说明）→ 新的方法要点。"""
    points: list[dict[str, str]] = []
    for method in methods:
        steps = [_text(step) for step in method.get("steps") or [] if str(step).strip()]
        sections: dict[str, str] = {}
        rationale = _text(method.get("rationale"))
        parts = re.split(r"\*\*([^*\n]{2,12})\*\*\s*[：:]", rationale)
        if len(parts) >= 3:
            for label, body in zip(parts[1::2], parts[2::2], strict=False):
                sections[label.strip()] = body.strip()
        elif rationale:
            sections["要点"] = rationale
        if steps:
            sections["关键步骤"] = "\n".join(f"{n}. {step}" for n, step in enumerate(steps, 1))
        prefix = f"{_text(method.get('title'))} · " if len(methods) > 1 else ""
        ordered = [label for label in METHOD_LABELS if label in sections]
        ordered += [label for label in sections if label not in METHOD_LABELS]
        for label in ordered:
            body = sections[label]
            if body and "见 steps" not in body[:12]:
                points.append({"label": prefix + METHOD_LABELS.get(label, label), "body": body})
    return points


def convert_units(document: Row, segments: dict[int, tuple[int, int]]) -> list[dict[str, Any]]:
    """把一份旧的整理结果转成新单元的字段。转不了（没有单元、对不上字幕）返回空列表。"""
    plan = document.get("plan") or {}
    scope = {str(s.get("id")): s for s in plan.get("original_scope") or [] if isinstance(s, dict)}
    origins: dict[str, str] = plan.get("origins") or {}
    by_id: dict[str, Row] = {}
    example_ids: set[str] = set()
    for name in ("knowledge_items", "teacher_examples", "methods"):
        for item in document.get(name) or []:
            if isinstance(item, dict) and item.get("id"):
                by_id[str(item["id"])] = item
                if name == "teacher_examples":
                    example_ids.add(str(item["id"]))

    def moment(item: Row) -> int | None:
        ranges = [r for r in item.get("source_ranges") or [] if isinstance(r, list) and r]
        first = min((int(r[0]) for r in ranges), default=None)
        return segments[first][0] if first is not None and first in segments else None

    def span(unit: Row, items: list[Row]) -> tuple[int, int] | None:
        """单元在视频里的起止：先看划分时记下的范围，没有就用它各条内容引用的字幕范围。"""
        own = scope.get(str(unit.get("id")))
        ranges: list[tuple[int, int]] = []
        if own and own.get("first") is not None and own.get("last") is not None:
            ranges.append((int(own["first"]), int(own["last"])))
        else:
            for item in items:
                for r in item.get("source_ranges") or []:
                    if isinstance(r, list) and len(r) == 2:
                        ranges.append((int(r[0]), int(r[1])))
        ranges = [r for r in ranges if r[0] in segments and r[1] in segments]
        if not ranges:
            return None
        return segments[min(r[0] for r in ranges)][0], segments[max(r[1] for r in ranges)][1]

    def tag(item: Row) -> str:
        origin = origins.get(str(item.get("id")), "course")
        if item.get("demonstration_extent") in ("framework", "variation_only"):
            return "outline"
        if origin == "course":
            return ""
        return "standard" if origin == "standard_knowledge" else "ai"

    units: list[dict[str, Any]] = []
    for unit in document.get("units") or []:
        if not isinstance(unit, dict):
            continue
        ids = [*(unit.get("knowledge_ids") or []), *(unit.get("example_ids") or [])]
        ids += [*(unit.get("supplementary_ids") or [])]
        items = [by_id[str(i)] for i in ids if str(i) in by_id]
        methods = [by_id[str(i)] for i in unit.get("method_ids") or [] if str(i) in by_id]
        when = span(unit, [*items, *methods])
        if when is None:
            continue
        knowledge: list[dict[str, Any]] = []
        examples: list[dict[str, Any]] = []
        for item in items:
            entry = {
                "title": _clip(_text(item.get("title")), 300),
                "body": _text(item.get("content_md")),
                "source_ms": moment(item),
                "tag": tag(item),
            }
            # 旧格式里例题的正文是一整段（题目、分析、解答），没有分步
            if str(item.get("id")) in example_ids:
                examples.append({**entry, "steps": []})
            else:
                knowledge.append(entry)
        units.append(
            {
                "old_id": str(unit.get("id")),
                "title": _clip(_text(unit.get("title")) or "未命名单元", 120),
                "goal": _text(unit.get("goal")),
                "method": _clip(_text(methods[0].get("title")), 80) if methods else "",
                "start_ms": when[0],
                "end_ms": when[1],
                "body": {
                    "knowledge": knowledge,
                    "examples": examples,
                    "method": method_points(methods),
                },
            }
        )
    units.sort(key=lambda u: (u["start_ms"], u["end_ms"]))
    return units


def practice_fields(document: Row) -> dict[str, Any] | None:
    """旧练习的私有文档 → 题面、参考解答、评分要点。旧题没有预先生成的两条提示。"""
    prompt = _text(document.get("public_problem_md"))
    if not prompt:
        return None
    rubric = document.get("private_rubric") or {}
    criteria = []
    for number, criterion in enumerate(rubric.get("criteria") or [], start=1):
        description = _text(criterion.get("description"))
        passing = _text(criterion.get("pass_condition"))
        criteria.append(f"{number}. {description}" + (f"（{passing}）" if passing else ""))
    return {
        "prompt": prompt,
        "solution": _text(rubric.get("solution_md")),
        "rubric": "\n".join(criteria),
        "hints": [],
    }


# ---------- 迁移 ----------


@dataclass
class Options:
    old_url: str
    old_data: Path
    master_key: str = ""
    videos: VideoMode = "link"
    verify: bool = True
    courses: tuple[str, ...] = ()  # 只搬这些名字的课程；空着就全搬


def migrate(db: Session, options: Options, say: Callable[[str], None] = print) -> Report:
    """把旧系统搬进当前（空的）数据目录。调用方负责提交。"""
    if db.scalar(select(func.count()).select_from(User)):
        raise ValueError("新数据目录里已经有账号了：迁移要搬进一个空的数据目录")
    config = get_config()
    report = Report()
    old = connect_readonly(options.old_url)
    try:
        users = _users(db, old, report)
        courses = _courses(db, old, users, options, report)
        lessons = _lessons(db, old, users, courses, options, report, say)
        _practice(db, old, users, lessons, options, report)
        _progress(db, old, users, lessons, report)
        _documents(db, old, users, courses, options, report)
        _model(db, old, options, report)
        _usage(db, old, courses, report)
    finally:
        old.close()
    (config.data_dir / "migration-report.txt").write_text(
        "\n".join(report.lines()) + "\n", encoding="utf-8"
    )
    return report


def _users(db: Session, old: psycopg.Connection[Row], report: Report) -> dict[Any, User]:
    users: dict[Any, User] = {}
    for row in old.execute("select * from users order by created_at").fetchall():
        user = User(
            name=_clip(row["display_name"], 80) or row["email"],
            email=row["email"].strip().lower(),
            password_hash=row["password_hash"],  # 同为 Argon2，不用重设密码
            role="admin" if row["platform_role"] == "admin" else "member",
            disabled=row["status"] != "active",
            created_at=row["created_at"],
        )
        db.add(user)
        users[row["id"]] = user
        report.counts["账号"] += 1
    db.flush()
    return users


def _courses(
    db: Session,
    old: psycopg.Connection[Row],
    users: dict[Any, User],
    options: Options,
    report: Report,
) -> dict[Any, Course]:
    courses: dict[Any, Course] = {}
    rows = old.execute("select * from courses where deleted_at is null order by created_at")
    for row in rows.fetchall():
        if options.courses and row["title"] not in options.courses:
            continue
        subject = (row["subject"] or "").strip()
        course = Course(
            name=_clip(row["title"], 120),
            subject=_clip(subject, 40),
            category=_clip(row["category"] or "", 40),
            review_enabled=pack_for(subject).review_default_on,
            created_by=users[row["created_by"]].id,
            created_at=row["created_at"],
        )
        db.add(course)
        courses[row["id"]] = course
        report.counts["课程"] += 1
    db.flush()
    for row in old.execute("select * from course_members").fetchall():
        joined, user = courses.get(row["course_id"]), users.get(row["user_id"])
        if joined is None or user is None:
            continue
        role = row["role"] if row["role"] in ("owner", "editor", "viewer") else "viewer"
        db.add(CourseMember(course_id=joined.id, user_id=user.id, role=role))
        report.counts["课程成员"] += 1
    by_email = {user.email: user for user in users.values()}
    pending = old.execute(
        "select * from course_invitations where accepted_at is null and declined_at is null "
        "and revoked_at is null and expires_at > now()"
    )
    for row in pending.fetchall():
        target = courses.get(row["course_id"])
        if target is None:
            continue
        invitee = by_email.get(row["email"].strip().lower())
        if invitee is None:
            report.skip(f"课程邀请：{row['email']} 还没注册，新系统只能邀请已注册的人")
            continue
        db.add(
            CourseInvite(
                course_id=target.id,
                inviter_id=users[row["invited_by"]].id,
                invitee_id=invitee.id,
                role="editor" if row["role"] == "editor" else "viewer",
            )
        )
        report.counts["还没处理的课程邀请"] += 1
    db.flush()
    return courses


@dataclass
class MovedLesson:
    lesson: Lesson
    curriculum_id: Any
    units: dict[str, Unit]  # 旧单元编号（U003）→ 新单元


def _lessons(
    db: Session,
    old: psycopg.Connection[Row],
    users: dict[Any, User],
    courses: dict[Any, Course],
    options: Options,
    report: Report,
    say: Callable[[str], None],
) -> dict[Any, MovedLesson]:
    config = get_config()
    moved: dict[Any, MovedLesson] = {}
    rows = old.execute(
        "select l.*, a.storage_key, a.size_bytes, a.sha256, a.original_filename, a.duration_ms, "
        "a.playable, a.playback_content_type, c.document, c.transcript_id "
        "from lessons l left join media_assets a on a.id = l.video_asset_id "
        "left join curriculum_revisions c on c.id = l.curriculum_revision_id "
        "where l.deleted_at is null order by l.course_id, l.position, l.created_at"
    ).fetchall()
    rows = [row for row in rows if row["course_id"] in courses]
    for number, row in enumerate(rows, start=1):
        course = courses[row["course_id"]]
        label = f"{course.name} / {row['title']}"
        say(f"课时 {number}/{len(rows)}：{label}")
        lesson = Lesson(
            course_id=course.id,
            title=_clip(row["title"], 200),
            title_edited=True,  # 旧系统里的标题原样保留，不会被模型建议的标题覆盖
            position=row["position"],
            batch_id="migrate-v1",
            status="ready",
            source_name=_clip(row["original_filename"] or "", 260),
            source_size=row["size_bytes"] or 0,
            source_sha256=row["sha256"] or "",
            duration_ms=row["duration_ms"] or 0,
            created_by=users[row["created_by"]].id,
            created_at=row["created_at"],
        )
        db.add(lesson)
        db.flush()

        # 视频
        source = options.old_data / row["storage_key"] if row["storage_key"] else None
        playable = bool(row["playable"]) and row["playback_content_type"] == "video/mp4"
        if options.videos == "skip":
            pass
        elif source is None or not source.is_file():
            report.skip(f"视频：{label} 的视频文件在旧数据目录里找不到")
        elif options.verify and row["sha256"] and sha256_of(source) != row["sha256"]:
            report.skip(f"视频：{label} 的文件和旧系统记录的校验值对不上，没有搬")
        else:
            folder = config.dir("videos") / str(lesson.id)
            if playable:
                how = place_file(source, folder / "video.mp4", options.videos == "link")
                lesson.video_path = f"videos/{lesson.id}/video.mp4"
                lesson.video_ready = True
            else:
                # 浏览器不能直接播的格式：交给新流程处理一遍
                how = place_file(source, folder / "source.mp4", options.videos == "link")
            report.counts["视频（硬链接）" if how == "link" else "视频（复制）"] += 1

        # 当前字幕版本
        segments: dict[int, tuple[int, int]] = {}
        if row["transcript_id"] is not None:
            rows_ = old.execute(
                "select seq, start_ms, end_ms, text from transcript_segments "
                "where revision_id = %s order by seq",
                (row["transcript_id"],),
            ).fetchall()
            segments = {r["seq"]: (r["start_ms"], r["end_ms"]) for r in rows_}
            sentences = [
                {"s": r["start_ms"], "e": r["end_ms"], "t": r["text"]}
                for r in rows_
                if r["text"].strip()
            ]
            if sentences:
                db.add(Transcript(lesson_id=lesson.id, sentences=sentences))
                lesson.has_transcript = True
                report.counts["字幕"] += 1

        # 当前生效的整理结果
        units: dict[str, Unit] = {}
        converted = convert_units(row["document"] or {}, segments) if row["document"] else []
        for idx, fields in enumerate(converted, start=1):
            unit = Unit(
                lesson_id=lesson.id,
                version=1,
                idx=idx,
                title=fields["title"],
                goal=fields["goal"],
                method=fields["method"],
                start_ms=fields["start_ms"],
                end_ms=fields["end_ms"],
                keywords=[],
                body=fields["body"],
            )
            db.add(unit)
            units[fields["old_id"]] = unit
            report.counts["单元"] += 1
        if converted:
            lesson.content_version = 1
            report.counts["整理好的课时"] += 1
        else:
            lesson.status = "interrupted"
            lesson.interrupt_reason = "failed"
            lesson.error = "旧的整理结果转换不了，可以在 ⋯ 里“从头重新整理”"
            report.skip(f"整理结果：{label} 的格式转换不了，可以在课时菜单里“从头重新整理”")
        waiting = config.dir("videos") / str(lesson.id) / "source.mp4"
        if not lesson.video_ready and waiting.is_file():
            lesson.status = "processing"
            lesson.stage = "queued"
            jobs.enqueue(db, "media", lesson.id)
        db.flush()
        moved[row["id"]] = MovedLesson(lesson, row["curriculum_revision_id"], units)
        report.counts["课时"] += 1
    return moved


def _practice(
    db: Session,
    old: psycopg.Connection[Row],
    users: dict[Any, User],
    lessons: dict[Any, MovedLesson],
    options: Options,
    report: Report,
) -> None:
    config = get_config()
    current = {moved.curriculum_id: moved for moved in lessons.values()}
    items: dict[tuple[int, str], PracticeItem] = {}  # （课时，旧单元编号）→ 这个单元的练习
    by_template: dict[Any, PracticeItem] = {}

    def new_item(moved: MovedLesson, unit: Unit, fields: dict[str, Any], row: Row) -> PracticeItem:
        item = PracticeItem(
            unit_id=unit.id,
            lesson_id=moved.lesson.id,
            course_id=moved.lesson.course_id,
            method=unit.method,
            created_at=row["created_at"],
            **fields,
        )
        db.add(item)
        return item

    templates = old.execute("select * from practice_templates order by created_at").fetchall()
    for row in templates:
        moved = current.get(row["curriculum_revision_id"])
        unit = moved.units.get(row["unit_id"]) if moved else None
        fields = practice_fields(row["private_document"] or {})
        if moved is None or unit is None or fields is None:
            continue
        key = (moved.lesson.id, row["unit_id"])
        if key not in items:
            items[key] = new_item(moved, unit, fields, row)
            report.counts["练习题"] += 1
        by_template[row["id"]] = items[key]
    db.flush()

    exercises = old.execute(
        "select e.*, s.user_id, s.lesson_id from study_exercises e "
        "join study_sessions s on s.id = e.session_id order by e.created_at"
    ).fetchall()
    exercise_items: dict[Any, tuple[PracticeItem, User]] = {}
    for row in exercises:
        if row["lesson_id"] not in lessons:
            continue  # 这个课时不在这次要搬的范围里
        moved = current.get(row["curriculum_revision_id"])
        unit = moved.units.get(row["unit_id"]) if moved else None
        user = users.get(row["user_id"])
        if moved is None or unit is None or user is None:
            report.skip("练习：一道题属于已经换掉的旧整理结果（单元对不上了），没有搬")
            continue
        item = by_template.get(row["template_id"])
        if item is None:
            fields = practice_fields(row["private_document"] or {})
            if fields is None:
                report.skip(f"练习：{moved.lesson.title} 里一道题没有题面，没有搬")
                continue
            key = (moved.lesson.id, row["unit_id"])
            if key not in items:
                item = items[key] = new_item(moved, unit, fields, row)
            else:  # 这个单元已经有题了：这一道算“换一道同类题”，只属于做它的人
                db.flush()
                item = new_item(moved, unit, fields, row)
                item.origin, item.parent_id, item.owner_id = "variant", items[key].id, user.id
            report.counts["练习题"] += 1
        exercise_items[row["id"]] = (item, user)
    db.flush()

    images = {
        str(row["id"]): row
        for row in old.execute("select * from study_answer_images where deleted_at is null")
    }
    attempts = old.execute("select * from study_attempts order by created_at").fetchall()
    for row in attempts:
        found = exercise_items.get(row["exercise_id"])
        if found is None:
            continue
        item, user = found
        evaluation = row["evaluation"] or {}
        recommendation = evaluation.get("recommendation") or {}
        outcome = evaluation.get("outcome")
        verdict = VERDICTS.get(str(outcome), "")
        attempt = Attempt(
            item_id=item.id,
            user_id=user.id,
            mode="type",
            text=row["answer"] or "",
            images=[],
            hints_used=len((row["context"] or {}).get("hints") or []),
            status="graded" if verdict else "failed",
            verdict=verdict,
            comment=str(recommendation.get("feedback_md") or "").strip(),
            next_step=str(recommendation.get("next_action") or "").strip(),
            error="" if verdict else "旧系统里这次作答没有给出判定，可以点“重新批改”",
            created_at=row["created_at"],
            graded_at=row["created_at"] if verdict else None,
        )
        db.add(attempt)
        db.flush()
        image = (row["context"] or {}).get("image") or {}
        picture = images.get(str(image.get("id")))
        if picture is not None:
            source = options.old_data / picture["storage_key"]
            if source.is_file():
                name = f"{attempt.id}_1{source.suffix.lower() or '.png'}"
                shutil.copyfile(source, config.dir("answers") / name)
                attempt.images = [name]
                attempt.mode = "photo"
                report.counts["作答图片"] += 1
            else:
                report.skip("作答图片：一张手写照片在旧数据目录里找不到")
        if verdict:
            record_verdict(
                db, attempt, item, collect=True
            )  # 旧系统自动收录：答错、半对的归进错题本
        report.counts["作答"] += 1
    db.flush()
    report.counts["错题"] = db.scalar(select(func.count()).select_from(Mistake)) or 0


def _progress(
    db: Session,
    old: psycopg.Connection[Row],
    users: dict[Any, User],
    lessons: dict[Any, MovedLesson],
    report: Report,
) -> None:
    seen: set[tuple[int, int]] = set()
    rows = old.execute("select * from study_sessions order by updated_at desc").fetchall()
    for row in rows:
        moved, user = lessons.get(row["lesson_id"]), users.get(row["user_id"])
        if moved is None or user is None or not moved.units:
            continue
        key = (user.id, moved.lesson.id)
        if key in seen:
            continue
        seen.add(key)
        unit = moved.units.get(row["method_id"] or "")
        db.add(
            Progress(
                user_id=user.id,
                lesson_id=moved.lesson.id,
                version=1,
                unit_idx=unit.idx if unit is not None else 1,  # 对不上新单元的从第 1 单元开始
                video_ms=max(0, row["position_ms"] or 0),
                learned=[],
                updated_at=row["updated_at"],
            )
        )
        report.counts["学习位置"] += 1


def _documents(
    db: Session,
    old: psycopg.Connection[Row],
    users: dict[Any, User],
    courses: dict[Any, Course],
    options: Options,
    report: Report,
) -> None:
    config = get_config()
    links = old.execute("select * from course_documents where active").fetchall()
    wanted = {link["document_id"] for link in links if link["course_id"] in courses}
    documents: dict[Any, Document] = {}
    for row in old.execute("select * from library_documents order by created_at").fetchall():
        if options.courses and row["id"] not in wanted:
            continue
        source = options.old_data / row["storage_key"]
        owner = users.get(row["owner_id"])
        if owner is None or not source.is_file():
            report.skip(f"资料：{row['filename']} 的文件在旧数据目录里找不到")
            continue
        document = Document(
            owner_id=owner.id,
            title=_clip(row["title"] or Path(row["filename"]).stem, 200),
            filename=_clip(row["filename"], 260),
            size=row["size_bytes"],
            status="extracting",  # 页面文字由新流程重新提取（几秒钟）
            created_at=row["created_at"],
        )
        db.add(document)
        db.flush()
        place_file(source, config.dir("documents") / f"{document.id}.pdf", link=False)
        document.path = f"documents/{document.id}.pdf"
        jobs.enqueue(db, "document", document.id)
        documents[row["id"]] = document
        report.counts["资料"] += 1
    linked: set[tuple[int, int]] = set()
    for link in links:
        course, used = courses.get(link["course_id"]), documents.get(link["document_id"])
        if course is None or used is None or (course.id, used.id) in linked:
            continue
        linked.add((course.id, used.id))
        db.add(CourseDocument(course_id=course.id, document_id=used.id))
        report.counts["课程和资料的关联"] += 1


def _model(db: Session, old: psycopg.Connection[Row], options: Options, report: Report) -> None:
    row = old.execute(
        "select * from provider_profiles where enabled order by updated_at desc limit 1"
    ).fetchone()
    if row is None:
        return
    key = ""
    if row["secret_ciphertext"]:
        try:
            token = row["secret_ciphertext"].encode("ascii")
            key = Fernet(options.master_key.encode("ascii")).decrypt(token).decode("utf-8")
        except (InvalidToken, ValueError):
            report.skip("模型密钥：用旧主密钥解不开，请在 设置 → 模型 里重新填一次密钥")
    anthropic = str(row["api_protocol"]).startswith("anthropic")
    context = row["context_window_tokens"] or 200_000
    db.add(
        ModelConfig(
            id=1,
            base_url=row["endpoint"],
            model=row["model_id"],
            api_key_enc=crypto.encrypt(key),
            protocol_pref="anthropic" if anthropic else "openai",
            tested_ok=False,  # 到 设置 → 模型 点一次“测试并保存”，确认协议和能力后才启用
            effort_prepare=EFFORTS.get(str(row["reasoning_effort"]), "medium"),
            context_tokens=max(4000, min(int(context), 4_000_000)),
            daily_call_limit=row["daily_call_limit"] or 0,
            quirks={},
        )
    )
    report.counts["模型配置（要在设置里点一次“测试并保存”）"] += 1


def _usage(
    db: Session, old: psycopg.Connection[Row], courses: dict[Any, Course], report: Report
) -> None:
    models = {row["id"]: row["model_id"] for row in old.execute("select * from provider_profiles")}
    rows = old.execute(
        "select * from usage_calls where input_tokens is not null order by created_at"
    ).fetchall()
    for row in rows:
        course = courses.get(row["course_id"])
        created: datetime = row["created_at"]
        db.add(
            LlmCall(
                created_at=created,
                purpose=PURPOSES.get(row["category"], "prepare"),
                course_id=course.id if course else None,
                model=models.get(row["provider_id"], ""),
                input_tokens=row["input_tokens"] or 0,
                output_tokens=row["output_tokens"] or 0,
                ok=row["state"] == "settled",
                error="" if row["state"] == "settled" else str(row["state"])[:40],
            )
        )
        report.counts["调用记录"] += 1
