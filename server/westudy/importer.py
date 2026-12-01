"""命令行批量导入：`westudy import <文件夹> --course 高等数学 --subject 数学`。

标题和排序规则与网页相同；视频旁边有同名 .nfo 文件时用里面的标题；内容相同的文件不重复导入。
原文件不动（复制进数据目录）。处理视频、识别字幕、整理由服务的后台任务接着做。

`westudy course-intake <目录>`：课程管理器每天下载的新课自动进对应课程（见 intake_course_manager）。
"""

from __future__ import annotations

import hashlib
import html
import re
import shutil
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .config import get_config
from .courses import CourseIn, create_course
from .lessons import place_new_lessons
from .models import Course, CourseMember, Lesson, LlmCall, Mistake, PracticeItem, User
from .naming import auto_titles, upload_order
from .pipeline.flow import advance
from .uploads import FREE_SPACE_MARGIN, VIDEO_EXTENSIONS


@dataclass
class ImportResult:
    course: Course
    created: bool  # 课程是这次新建的
    imported: list[Lesson]
    skipped: list[Path]  # 内容相同、已经在这门课里的


def find_videos(folder: Path) -> list[Path]:
    if folder.is_file():
        return [folder] if folder.suffix.lower() in VIDEO_EXTENSIONS else []
    return sorted(
        path
        for path in folder.rglob("*")
        if path.is_file() and path.suffix.lower() in VIDEO_EXTENSIONS
    )


def nfo_title(video: Path) -> str:
    """视频旁边同名 .nfo 里的标题（<title>…</title>）；没有这个文件或者读不出来就是空字符串。"""
    nfo = video.with_suffix(".nfo")
    if not nfo.is_file():
        return ""
    try:
        text = nfo.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ""
    match = re.search(r"<title>\s*(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?\s*</title>", text, re.DOTALL)
    if match is None:
        return ""
    title = re.sub(r"\s+", " ", match[1]).strip()
    for entity, char in (("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"')):
        title = title.replace(entity, char)
    return title[:200]


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(8 * 1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def find_course(db: Session, user: User, name: str) -> Course | None:
    """这个人能改的课程里叫这个名字的那一门。"""
    return db.scalar(
        select(Course)
        .join(CourseMember, CourseMember.course_id == Course.id)
        .where(
            Course.name == name,
            CourseMember.user_id == user.id,
            CourseMember.role.in_(("owner", "editor")),
        )
        .order_by(Course.id)
    )


def import_folder(
    db: Session,
    user: User,
    folder: Path,
    course_name: str,
    subject: str = "",
    category: str = "",
    report: Callable[[str], None] = lambda _line: None,
) -> ImportResult:
    videos = find_videos(folder)
    if not videos:
        raise ValueError(f"“{folder}”里没有视频文件")
    name = course_name.strip() or (folder.stem if folder.is_file() else folder.name)
    course = find_course(db, user, name)
    created = course is None
    if course is None:
        course = create_course(db, user, CourseIn(name=name, subject=subject, category=category))

    config = get_config()
    needed = sum(path.stat().st_size for path in videos)
    if shutil.disk_usage(config.data_dir).free < needed + FREE_SPACE_MARGIN:
        raise ValueError("数据目录所在的磁盘空间不够")

    existing = list(
        db.scalars(
            select(Lesson).where(Lesson.course_id == course.id).order_by(Lesson.position, Lesson.id)
        )
    )
    known_hashes = {lesson.source_sha256 for lesson in existing if lesson.source_sha256}
    known_files = {(lesson.source_name, lesson.source_size) for lesson in existing}

    titles = auto_titles([path.name for path in videos], course.name)
    ordered = sorted(
        zip(videos, titles, strict=True),
        key=lambda pair: upload_order(
            pair[1].seq, int(pair[0].stat().st_mtime * 1000), pair[0].name
        ),
    )
    batch = f"import-{int(time.time())}"
    imported: list[tuple[Lesson, Path]] = []
    skipped: list[Path] = []
    for path, auto in ordered:
        size = path.stat().st_size
        report(f"读取 {path.name}")
        digest = sha256_of(path)
        # 内容相同的不重复导入（网页上传的课时没有记校验值：按文件名和大小认）
        if digest in known_hashes or (path.name, size) in known_files:
            skipped.append(path)
            continue
        known_hashes.add(digest)
        title = nfo_title(path)
        lesson = Lesson(
            course_id=course.id,
            title=title or auto.title,
            title_edited=bool(title),
            title_weak=auto.weak and not title,
            seq=auto.seq,
            batch_id=batch,
            status="processing",
            stage="queued",
            source_name=path.name,
            source_size=size,
            source_sha256=digest,
            created_by=user.id,
        )
        db.add(lesson)
        imported.append((lesson, path))

    lessons = [lesson for lesson, _ in imported]
    for position, lesson in enumerate(place_new_lessons(existing, lessons), start=1):
        lesson.position = position
    db.flush()
    for lesson, path in imported:
        target = config.dir("videos") / str(lesson.id) / f"source{path.suffix.lower()}"
        target.parent.mkdir(parents=True, exist_ok=True)
        report(f"复制 {path.name} → {lesson.title}")
        shutil.copyfile(path, target)
        advance(db, lesson)
    return ImportResult(course=course, created=created, imported=lessons, skipped=skipped)


# 课程管理器（每天下载网课的那套脚本）的目录：科目/分类/日期_时间_班级 第N讲_教室ID.mp4。
# 它把一节课处理完（字幕、AI 标题）才会在旁边写 .default.zh.srt 和 .nfo。
_CLASSROOM_IDS = re.compile(r"_(\d{6,}(?:\+\d{6,})*)(?:_part\d+)?\.mp4$", re.IGNORECASE)
_DATE_TIME = re.compile(r"^\d{4}-\d{2}-\d{2}_\d{4}(?:-\d{4})?_")
_LECTURE = re.compile(r"\s*第\d+(?:-\d+)?讲$")
_LECTURE_SEPARATOR = re.compile(r"^(.*?第[\d\-]+讲)[\s｜|:：]+")
FINISHED_SIDECARS = (".default.zh.srt", ".nfo")
STAGES = {"1": "基础", "2": "强化", "3": "冲刺"}  # .nfo 里的 <season>；4 是专题专项班
STAGE_RANK = {"基础": 1, "强化": 2, "冲刺": 3}
NO_STAGE_SUBJECTS = frozenset({"408计算机"})

# 课程管理器按老师分小科：一位老师讲两门课就会分错（408 的数据结构老师也讲操作系统）。
# 新东方的接口里没有小科字段（只有“第 N 讲”、科目和老师），所以按 .nfo 里的内容摘要再判断一次：
# 另一门课的术语明显更多（至少 CONTENT_MIN_HITS 次，并且是原分类的 2 倍以上）才换分类。
CONTENT_CATEGORIES: dict[str, dict[str, tuple[str, ...]]] = {
    "408计算机": {
        "数据结构": (
            "线性表",
            "顺序表",
            "链表",
            "栈",
            "队列",
            "二叉树",
            "树",
            "森林",
            "哈夫曼",
            "并查集",
            "图的",
            "邻接",
            "遍历",
            "最小生成树",
            "最短路径",
            "拓扑排序",
            "关键路径",
            "查找",
            "散列",
            "哈希",
            "B树",
            "B+树",
            "红黑树",
            "KMP",
            "排序",
            "堆",
        ),
        "操作系统": (
            "进程",
            "线程",
            "调度",
            "死锁",
            "信号量",
            "PV",
            "P/V",
            "互斥",
            "同步",
            "临界区",
            "管程",
            "银行家",
            "系统调用",
            "内核态",
            "用户态",
            "页表",
            "分页",
            "分段",
            "页面置换",
            "虚拟内存",
            "缺页",
            "文件系统",
            "索引节点",
            "磁盘调度",
            "装入",
            "链接",
        ),
        "计算机组成原理": (
            "补码",
            "原码",
            "浮点",
            "运算器",
            "ALU",
            "存储器",
            "主存",
            "Cache",
            "指令",
            "寻址",
            "CPU",
            "数据通路",
            "微程序",
            "流水线",
            "总线",
            "DMA",
            "I/O 接口",
            "I/O接口",
            "中断屏蔽",
            "溢出",
            "标志位",
            "多体交叉",
            "TLB",
        ),
        "计算机网络": (
            "TCP",
            "UDP",
            "IP",
            "子网",
            "CIDR",
            "路由",
            "滑动窗口",
            "拥塞",
            "以太网",
            "CSMA",
            "MAC",
            "ARP",
            "DNS",
            "HTTP",
            "物理层",
            "数据链路层",
            "传输层",
            "网络层",
            "应用层",
            "交换机",
            "NAT",
            "时延",
            "协议",
        ),
    },
}
CONTENT_MIN_HITS = 6


@dataclass
class IntakeItem:
    video: Path
    subject: str
    category: str
    title: str
    course: Course | None = None
    lesson: Lesson | None = None


@dataclass
class IntakeMove:
    """已经导入的课时该换一门课：按内容分错了，或者课程管理器补上了老师的小科、换了分类目录。"""

    lesson: Lesson
    source: Course
    category: str
    title: str
    refile: bool = False  # 课程管理器换了分类目录（以前按老师名建的分类）
    target: Course | None = None
    from_name: str = ""  # 移动前所在课程的名字（整门课换分类时课程会改名）

    def __post_init__(self) -> None:
        self.from_name = self.from_name or self.source.name


@dataclass
class IntakeResult:
    items: list[IntakeItem]
    created: list[Course]
    waiting: list[Path]  # 课程管理器还没处理完（缺字幕或 .nfo），下次再导入
    moved: list[IntakeMove] = field(default_factory=list)


def classroom_ids(filename: str) -> frozenset[str]:
    """`…_605422046+605421986.mp4` → 两个教室 ID；合并过的课、换了分类目录的课都靠它认。"""
    match = _CLASSROOM_IDS.search(filename)
    return frozenset(match[1].split("+")) if match else frozenset()


def _class_name(filename: str) -> str:
    """`2026-09-08_1900_数二专题（二） 第1讲_605912158.mp4` → `数二专题（二）`。"""
    stem = _DATE_TIME.sub("", _CLASSROOM_IDS.sub("", filename))
    return _LECTURE.sub("", stem).strip()


def _nfo_season(video: Path) -> str:
    try:
        text = video.with_suffix(".nfo").read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ""
    match = re.search(r"<season>\s*(\d+)\s*</season>", text)
    return match[1] if match else ""


def course_manager_title(subject: str, video: Path) -> str:
    """.nfo 里的 AI 标题加阶段前缀：【强化】高数 第17讲：…；专题班用班级名，408 不加。"""
    title = nfo_title(video) or _DATE_TIME.sub("", _CLASSROOM_IDS.sub("", video.name))
    title = _LECTURE_SEPARATOR.sub(r"\1：", title, count=1)
    if subject in NO_STAGE_SUBJECTS:
        return title[:200]
    prefix = STAGES.get(_nfo_season(video) or "1") or _class_name(video.name) or "专题"
    return f"【{prefix}】{title}"[:200]


def _nfo_summary(video: Path, category: str) -> str:
    """.nfo 里说明这节课讲了什么的文字：标题（去掉“分类 第N讲：”）、简介、一句话概括、标签。"""
    try:
        text = video.with_suffix(".nfo").read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ""
    parts: list[str] = []
    for tag in ("title", "plot", "tagline", "tag"):
        pattern = rf"<{tag}>\s*(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?\s*</{tag}>"
        for raw in re.findall(pattern, text, re.DOTALL):
            value = html.unescape(raw).strip()
            if tag == "tag" and value == category:
                continue  # 课程管理器照目录写的分类标签，不算内容
            parts.append(value.split("：", 1)[-1] if tag == "title" else value)
    return "\n".join(parts)


def _nfo_teachers(video: Path) -> set[str]:
    """.nfo 里的讲师（<actor><name>…</name>）。"""
    try:
        text = video.with_suffix(".nfo").read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return set()
    names = re.findall(r"<actor>\s*<name>(.*?)</name>", text, re.DOTALL)
    return {html.unescape(name).strip() for name in names} - {""}


ROLE_RANK = {"viewer": 0, "editor": 1, "owner": 2}


def _shared_members(db: Session, courses: list[Course], me: int) -> dict[int, str]:
    """这几门课每一门都有的成员（不含自己）→ 他们在这几门课里最低的角色；课程主人只给到协作者。"""
    shared: dict[int, str] | None = None
    for course in courses:
        roles = {
            member.user_id: member.role
            for member in db.scalars(
                select(CourseMember).where(
                    CourseMember.course_id == course.id, CourseMember.user_id != me
                )
            )
        }
        if shared is None:
            shared = roles
        else:
            shared = {
                uid: min(role, roles[uid], key=ROLE_RANK.__getitem__)
                for uid, role in shared.items()
                if uid in roles
            }
    return {uid: "editor" if role == "owner" else role for uid, role in (shared or {}).items()}


def content_category(subject: str, category: str, video: Path) -> str:
    """按 .nfo 的内容判断这节课属于哪个小科；拿不准就还用目录给的分类。"""
    rules = CONTENT_CATEGORIES.get(subject)
    if not rules or category not in rules:
        return category
    summary = _nfo_summary(video, category)
    scores = {name: sum(summary.count(word) for word in words) for name, words in rules.items()}
    best = max(scores, key=lambda name: scores[name])
    if best == category or scores[best] < CONTENT_MIN_HITS or scores[best] < 2 * scores[category]:
        return category
    return best


def _retitle(title: str, old: str, new: str) -> str:
    """课程管理器的 AI 标题以分类开头（“数据结构 第29-30讲：…”）：换分类时一起换。"""
    return re.sub(
        rf"^((?:【[^】]*】)?){re.escape(old)}(?=\s)", lambda m: m[1] + new, title, count=1
    )


def _stage_order(title: str, source_name: str) -> tuple[int, str]:
    """基础 → 强化 → 冲刺 → 专题，同一阶段里按上课日期时间。"""
    match = re.match(r"^【([^】]+)】", title)
    rank = 1 if match is None else STAGE_RANK.get(match[1], 4)
    return rank, source_name[:15]


def _place(existing: list[Lesson], lesson: Lesson) -> None:
    """按阶段和上课时间把课时插进这门课（existing 已按顺序排好），重新编号；已有课时的先后不变。"""
    key = _stage_order(lesson.title, lesson.source_name)
    at = 0
    for index, other in enumerate(existing):
        if _stage_order(other.title, other.source_name) <= key:
            at = index + 1
    existing.insert(at, lesson)
    for position, row in enumerate(existing, start=1):
        row.position = position


def _ordered(db: Session, course_id: int, *, without: int | None = None) -> list[Lesson]:
    return list(
        db.scalars(
            select(Lesson)
            .where(Lesson.course_id == course_id, Lesson.id != (without or 0))
            .order_by(Lesson.position, Lesson.id)
        )
    )


def move_lesson(db: Session, lesson: Lesson, target: Course, title: str) -> None:
    """把课时移到另一门课：练习题、错题、用量记录跟着走；两门课各自重新编号。"""
    for position, row in enumerate(_ordered(db, lesson.course_id, without=lesson.id), start=1):
        row.position = position
    existing = _ordered(db, target.id)
    lesson.course_id = target.id
    lesson.title = title
    _place(existing, lesson)
    items = select(PracticeItem.id).where(PracticeItem.lesson_id == lesson.id)
    db.execute(update(Mistake).where(Mistake.item_id.in_(items)).values(course_id=target.id))
    db.execute(
        update(PracticeItem).where(PracticeItem.lesson_id == lesson.id).values(course_id=target.id)
    )
    db.execute(update(LlmCall).where(LlmCall.lesson_id == lesson.id).values(course_id=target.id))
    db.flush()


def _copy_with_sha256(source: Path, target: Path) -> str:
    digest = hashlib.sha256()
    with source.open("rb") as reader, target.open("wb") as writer:
        while block := reader.read(8 * 1024 * 1024):
            digest.update(block)
            writer.write(block)
    return digest.hexdigest()


def intake_course_manager(
    db: Session,
    user: User,
    root: Path,
    dry_run: bool = False,
    report: Callable[[str], None] = lambda _line: None,
) -> IntakeResult:
    """把课程管理器处理完、WeStudy 里还没有的课时导入“科目/分类”相同的课程。

    按教室 ID 去重；没有对应课程就新建（名字跟同科目的其他课程一个叫法，成员带上同科目
    每门课都有的人）；按阶段和上课时间插进去，已有课时的顺序不动。分类先按 .nfo 的内容再判断
    一次（content_category）：以前按目录分错、还留在原课程里的课时，这次一并移到该去的课程。
    课程管理器没给某位老师配小科时按老师名建分类；补上以后课时换了目录，也跟着换过去
    （整门课都换走、新分类还没有课程时，整门课换分类，不新建课程）。
    每导入或移动一节就提交一次，中途停了下次接着做。
    """
    editable = list(
        db.scalars(
            select(Course)
            .join(CourseMember, CourseMember.course_id == Course.id)
            .where(CourseMember.user_id == user.id, CourseMember.role.in_(("owner", "editor")))
            .order_by(Course.id)
        )
    )
    imported: dict[str, Lesson] = {}  # 教室 ID → 已经导入的课时
    for lesson in db.scalars(select(Lesson).where(Lesson.course_id.in_([c.id for c in editable]))):
        for cid in classroom_ids(lesson.source_name):
            imported[cid] = lesson
    known = set(imported)

    items: list[IntakeItem] = []
    moves: list[IntakeMove] = []
    waiting: list[Path] = []
    for subject_dir in sorted(p for p in root.iterdir() if p.is_dir() and p.name[0] not in "._"):
        for category_dir in sorted(p for p in subject_dir.iterdir() if p.is_dir()):
            subject, folder = subject_dir.name, category_dir.name
            for video in sorted(category_dir.glob("*.mp4")):
                ids = classroom_ids(video.name)
                if not ids:
                    continue
                category = content_category(subject, folder, video)
                if ids & known:
                    found = next((imported[i] for i in sorted(ids) if i in imported), None)
                    source = next((c for c in editable if found and c.id == found.course_id), None)
                    if (
                        found is None
                        or source is None
                        or any(move.lesson is found for move in moves)
                    ):
                        continue
                    in_folder_course = (source.subject, source.category) == (subject, folder)
                    if category != folder and in_folder_course:
                        title = _retitle(found.title, folder, category)
                        moves.append(IntakeMove(found, source, category, title))
                    elif (
                        source.subject == subject
                        and source.category not in ("", category)
                        and source.category in _nfo_teachers(video)
                    ):
                        title = _retitle(found.title, source.category, category)
                        moves.append(IntakeMove(found, source, category, title, refile=True))
                    continue
                stem = video.name[: -len(video.suffix)]
                if not all((category_dir / (stem + s)).is_file() for s in FINISHED_SIDECARS):
                    waiting.append(video)
                    continue
                known |= ids
                title = _retitle(course_manager_title(subject, video), folder, category)
                items.append(IntakeItem(video, subject, category, title))
    if dry_run:
        return IntakeResult(items=items, created=[], waiting=waiting, moved=moves)

    created: list[Course] = []

    def existing_course(subject: str, category: str) -> Course | None:
        return next((c for c in editable if (c.subject, c.category) == (subject, category)), None)

    def default_name(subject: str, category: str, besides: Course | None = None) -> str:
        # 同一科目的课程都用分类当名字（改过名）时，新课程也只叫分类
        plain = any(
            c.subject == subject and c.name == c.category and c is not besides for c in editable
        )
        return category if plain else f"{subject}·{category}"

    def course_for(subject: str, category: str, split_from: Course | None = None) -> Course:
        course = existing_course(subject, category)
        if course is not None:
            return course
        # 从原课程分出来的：原课程的其他成员这里也有同样的权限；
        # 新的分类：同科目每门课都有的成员（比如每门政治课都给了旁听的人）这里也有
        siblings = [c for c in editable if c.subject == subject]
        members = _shared_members(db, [split_from] if split_from else siblings, user.id)
        name = default_name(subject, category)
        course = create_course(db, user, CourseIn(name=name, subject=subject, category=category))
        for user_id, role in members.items():
            db.add(CourseMember(course_id=course.id, user_id=user_id, role=role))
        editable.append(course)
        created.append(course)
        return course

    def rekey(move: IntakeMove) -> None:
        """整门课的课时都换到同一个新分类、那个分类还没有课程：这门课直接换分类（成员、设置都不变）。"""
        source = move.source
        if existing_course(source.subject, move.category) is not None:
            return
        moving = {m.lesson.id for m in moves if m.source is source and m.category == move.category}
        if any(lesson.id not in moving for lesson in _ordered(db, source.id)):
            return
        if source.name in (source.category, f"{source.subject}·{source.category}"):
            source.name = default_name(source.subject, move.category, besides=source)
        source.category = move.category

    for move in moves:
        if move.refile:
            rekey(move)
        move.target = course_for(move.source.subject, move.category, split_from=move.source)
        if move.target is move.source:
            move.lesson.title = move.title
        else:
            move_lesson(db, move.lesson, move.target, move.title)
        report(f"  「{move.from_name}」→「{move.target.name}」{move.title}")
        db.commit()
    if not items:
        return IntakeResult(items=items, created=created, waiting=waiting, moved=moves)

    config = get_config()
    needed = sum(item.video.stat().st_size for item in items)
    if shutil.disk_usage(config.data_dir).free < needed + FREE_SPACE_MARGIN:
        raise ValueError("数据目录所在的磁盘空间不够")

    batch = f"intake-{int(time.time())}"
    for item in items:
        # 先复制（几 GB 要几十秒），再开写事务：复制期间占着数据库的写锁，服务那边的任务会报
        # “database is locked”失败
        report(f"复制 {item.video.name}")
        staging = config.dir("videos") / f".intake-{batch}{item.video.suffix.lower()}"
        try:
            digest = _copy_with_sha256(item.video, staging)
        except BaseException:
            staging.unlink(missing_ok=True)
            raise
        fresh = existing_course(item.subject, item.category) is None
        course = course_for(item.subject, item.category)
        if fresh and item.category in _nfo_teachers(item.video):
            report(
                f"  注意：分类“{item.category}”是老师的名字，"
                "课程管理器的教师学科映射里还没有这位老师。补上以后，已经导入的课时会跟着换到新分类"
            )
        existing = _ordered(db, course.id)
        lesson = Lesson(
            course_id=course.id,
            title=item.title,
            title_edited=True,  # 课程管理器的 AI 标题，不让模型建议覆盖
            batch_id=batch,
            status="processing",
            stage="queued",
            source_name=item.video.name,
            source_size=item.video.stat().st_size,
            source_sha256=digest,
            created_by=user.id,
        )
        db.add(lesson)
        _place(existing, lesson)
        db.flush()
        target = config.dir("videos") / str(lesson.id) / f"source{item.video.suffix.lower()}"
        target.parent.mkdir(parents=True, exist_ok=True)
        staging.replace(target)
        report(f"  → 「{course.name}」{item.title}")
        advance(db, lesson)
        db.commit()
        item.course, item.lesson = course, lesson
    return IntakeResult(items=items, created=created, waiting=waiting, moved=moves)
