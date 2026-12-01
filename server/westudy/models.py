"""全部数据表（DESIGN.md 4.5）。"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base, utcnow

# ---------- 账号 ----------


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16))  # admin | member
    disabled: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class LoginSession(Base):
    __tablename__ = "sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    expires_at: Mapped[datetime]


class Invite(Base):
    """平台邀请链接：7 天有效，只能用一次，可以撤销。"""

    __tablename__ = "invites"

    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    expires_at: Mapped[datetime]
    used_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    used_at: Mapped[datetime | None]
    revoked_at: Mapped[datetime | None]


# ---------- 课程 ----------


class Course(Base):
    __tablename__ = "courses"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    subject: Mapped[str] = mapped_column(String(40), default="")
    category: Mapped[str] = mapped_column(String(40), default="")
    review_enabled: Mapped[bool] = mapped_column(default=False)  # 到期重做
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class CourseMember(Base):
    __tablename__ = "course_members"

    course_id: Mapped[int] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    role: Mapped[str] = mapped_column(String(16))  # owner | editor | viewer
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class CourseInvite(Base):
    __tablename__ = "course_invites"
    __table_args__ = (UniqueConstraint("course_id", "invitee_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"))
    inviter_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    invitee_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(16))  # editor | viewer
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


# ---------- 课时 ----------


class Lesson(Base):
    __tablename__ = "lessons"

    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    title_edited: Mapped[bool] = mapped_column(default=False)  # 用户改过的标题不会被模型建议覆盖
    title_weak: Mapped[bool] = mapped_column(default=False)  # 文件名只有数字或日期，等模型给标题
    position: Mapped[int] = mapped_column(default=0)
    seq: Mapped[int | None]  # 文件名里认出的序号，用来把后来的课时插到对应位置
    batch_id: Mapped[str] = mapped_column(String(40), default="")  # 同一批上传，用于“撤销本批”

    # uploading | processing | ready | interrupted | unplayable
    status: Mapped[str] = mapped_column(String(16), default="uploading")
    # queued | video | stt | prepare（status=processing 或 interrupted 时有意义）
    stage: Mapped[str] = mapped_column(String(16), default="")
    progress_done: Mapped[int] = mapped_column(default=0)
    progress_total: Mapped[int] = mapped_column(default=0)
    # quota | unreachable | no_model | no_stt_model | failed
    interrupt_reason: Mapped[str] = mapped_column(String(24), default="")
    error: Mapped[str] = mapped_column(Text, default="")
    retry_at: Mapped[datetime | None]
    retry_count: Mapped[int] = mapped_column(default=0)

    source_name: Mapped[str] = mapped_column(String(260), default="")
    source_size: Mapped[int] = mapped_column(default=0)
    # 命令行导入时记下文件内容的校验值：内容相同的文件不重复导入
    source_sha256: Mapped[str] = mapped_column(String(64), default="")
    video_path: Mapped[str] = mapped_column(String(260), default="")  # 相对数据目录
    video_ready: Mapped[bool] = mapped_column(default=False)
    duration_ms: Mapped[int] = mapped_column(default=0)
    has_transcript: Mapped[bool] = mapped_column(default=False)
    content_version: Mapped[int] = mapped_column(default=0)  # 当前可学的内容版本；0 表示还没有
    building_version: Mapped[int] = mapped_column(default=0)  # 正在整理的版本；0 表示没有在整理
    # 划分单元时模型写的一两句：这节课讲什么、重点在哪
    summary: Mapped[str] = mapped_column(Text, default="")

    created_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class Upload(Base):
    """分片上传进度。分片直接写进一个 .part 文件的对应位置，用位图记已收到的分片。"""

    __tablename__ = "uploads"
    __table_args__ = (Index("ix_uploads_fingerprint", "user_id", "filename", "size", "mtime_ms"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    lesson_id: Mapped[int | None] = mapped_column(ForeignKey("lessons.id", ondelete="CASCADE"))
    document_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    filename: Mapped[str] = mapped_column(String(260))
    size: Mapped[int]
    mtime_ms: Mapped[int]
    chunk_size: Mapped[int]
    total_chunks: Mapped[int]
    received: Mapped[bytes]  # 位图，第 n 位为 1 表示第 n 片已收到
    hashes: Mapped[bytes]  # 每片 32 字节的 SHA-256，续传前用来核对是不是同一个文件
    received_bytes: Mapped[int] = mapped_column(default=0)
    completed: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow)


class Transcript(Base):
    __tablename__ = "transcripts"

    lesson_id: Mapped[int] = mapped_column(
        ForeignKey("lessons.id", ondelete="CASCADE"), primary_key=True
    )
    # [{"s": 起始毫秒, "e": 结束毫秒, "t": 文字}]
    sentences: Mapped[list[dict[str, Any]]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class Unit(Base):
    """单元就是章节；单元之间的空隙就是闲话。"""

    __tablename__ = "units"
    __table_args__ = (Index("ix_units_lesson_version", "lesson_id", "version", "idx"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lessons.id", ondelete="CASCADE"))
    version: Mapped[int]
    idx: Mapped[int]  # 从 1 开始
    title: Mapped[str] = mapped_column(String(120))
    goal: Mapped[str] = mapped_column(Text, default="")
    method: Mapped[str] = mapped_column(String(80), default="")
    start_ms: Mapped[int]
    end_ms: Mapped[int]
    keywords: Mapped[list[str]] = mapped_column(JSON, default=list)
    importance: Mapped[str] = mapped_column(String(8), default="")  # key 重点 | skim 了解 | "" 一般
    # 整理好之前为空（NULL）。结构见 unit_body.py
    body: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True))


# ---------- 练习 ----------


class PracticeItem(Base):
    __tablename__ = "practice_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    unit_id: Mapped[int] = mapped_column(ForeignKey("units.id", ondelete="CASCADE"), index=True)
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lessons.id", ondelete="CASCADE"))
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"))
    method: Mapped[str] = mapped_column(String(80), default="")
    prompt: Mapped[str] = mapped_column(Text, default="")
    solution: Mapped[str] = mapped_column(Text, default="")  # 提交过才下发
    rubric: Mapped[str] = mapped_column(Text, default="")  # 评分要点，不下发
    hints: Mapped[list[str]] = mapped_column(JSON, default=list)  # 最多两条，请求了才下发
    origin: Mapped[str] = mapped_column(String(16), default="unit")  # unit | variant
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("practice_items.id", ondelete="CASCADE")
    )
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(16), default="ready")  # ready | generating | failed
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class PracticeDraft(Base):
    __tablename__ = "practice_drafts"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    item_id: Mapped[int] = mapped_column(
        ForeignKey("practice_items.id", ondelete="CASCADE"), primary_key=True
    )
    mode: Mapped[str] = mapped_column(String(8), default="type")  # hand | type | photo
    text: Mapped[str] = mapped_column(Text, default="")
    strokes: Mapped[str] = mapped_column(Text, default="")  # 手写笔迹（JSON 文本，前端自己解释）
    hints_shown: Mapped[int] = mapped_column(default=0)
    # 点了“接着改”：在哪次作答上改的（提交时记进作答）；从空白开始写时为空
    base_attempt_id: Mapped[int | None] = mapped_column(
        ForeignKey("attempts.id", ondelete="SET NULL")
    )
    updated_at: Mapped[datetime] = mapped_column(default=utcnow)


class Attempt(Base):
    __tablename__ = "attempts"
    __table_args__ = (Index("ix_attempts_user_item", "user_id", "item_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("practice_items.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    mode: Mapped[str] = mapped_column(String(8))
    text: Mapped[str] = mapped_column(Text, default="")
    images: Mapped[list[str]] = mapped_column(JSON, default=list)  # 相对 answers/ 的文件名
    # 手写的笔迹（提交时纸上的样子）：“接着改”时放回纸上，还能擦、能接着写
    strokes: Mapped[str] = mapped_column(Text, default="")
    # 在哪次作答上接着改的：批改时那一次也发给模型，对照着说改得怎样
    previous_id: Mapped[int | None] = mapped_column(ForeignKey("attempts.id", ondelete="SET NULL"))
    hints_used: Mapped[int] = mapped_column(default=0)
    status: Mapped[str] = mapped_column(String(16), default="grading")  # grading | graded | failed
    verdict: Mapped[str] = mapped_column(String(8), default="")  # correct | partial | wrong
    comment: Mapped[str] = mapped_column(Text, default="")  # 评价
    next_step: Mapped[str] = mapped_column(Text, default="")  # 下一步
    change: Mapped[str] = mapped_column(Text, default="")  # 接着改的：和上一次比改得怎样
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    graded_at: Mapped[datetime | None]


class Mistake(Base):
    """用户 × 题。批改完由用户决定收不收；重做答对一次算已掌握。"""

    __tablename__ = "mistakes"
    __table_args__ = (UniqueConstraint("user_id", "item_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("practice_items.id", ondelete="CASCADE"))
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"))
    method: Mapped[str] = mapped_column(String(80), default="")
    mastered: Mapped[bool] = mapped_column(default=False)
    last_verdict: Mapped[str] = mapped_column(String(8), default="")
    stage: Mapped[int] = mapped_column(default=0)  # 到期重做的档位
    due_on: Mapped[date | None]  # 下次到期日；课程没开到期重做时为空
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow)


class Question(Base):
    """随时提问：用户选中单元里的一段内容问模型。只有提问的人看得到。"""

    __tablename__ = "questions"
    __table_args__ = (Index("ix_questions_user_unit", "user_id", "unit_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    unit_id: Mapped[int] = mapped_column(ForeignKey("units.id", ondelete="CASCADE"))
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lessons.id", ondelete="CASCADE"))
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"))
    quote: Mapped[str] = mapped_column(Text, default="")  # 选中的文字（公式还原成 LaTeX）
    question: Mapped[str] = mapped_column(Text, default="")  # 空着就是“没看懂，讲一下这段”
    answer: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(16), default="asking")  # asking | answered | failed
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    answered_at: Mapped[datetime | None]


class Progress(Base):
    """用户 × 课时：学到哪、看到哪、用了多久。"""

    __tablename__ = "progress"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    lesson_id: Mapped[int] = mapped_column(
        ForeignKey("lessons.id", ondelete="CASCADE"), primary_key=True
    )
    version: Mapped[int] = mapped_column(default=0)  # 这个人正在学的内容版本
    unit_idx: Mapped[int] = mapped_column(default=1)
    tab: Mapped[int] = mapped_column(default=0)  # 0 讲解 1 老师的重点 2 例题 3 做一题
    view: Mapped[str] = mapped_column(String(8), default="study")  # study | video | split
    video_ms: Mapped[int] = mapped_column(default=0)
    learned: Mapped[list[int]] = mapped_column(JSON, default=list)  # 已学单元的序号
    # 视频实际播放过的几段 [[开始, 结束], …]（毫秒，合并好、从早到晚）；拖过去跳过的不算
    watched: Mapped[list[list[int]]] = mapped_column(JSON, default=list)
    study_seconds: Mapped[int] = mapped_column(default=0)
    # 每个单元用了多少秒 {"版本:序号": 秒}：看新版讲义一个单元实际要学多久
    unit_seconds: Mapped[dict[str, int]] = mapped_column(JSON, default=dict)
    finished_at: Mapped[datetime | None]
    updated_at: Mapped[datetime] = mapped_column(default=utcnow)


# ---------- 资料 ----------


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(200))  # 取文件名
    filename: Mapped[str] = mapped_column(String(260))
    size: Mapped[int] = mapped_column(default=0)
    path: Mapped[str] = mapped_column(String(260), default="")
    page_count: Mapped[int] = mapped_column(default=0)
    # uploading | extracting | ocr | ready | failed
    status: Mapped[str] = mapped_column(String(16), default="uploading")
    scanned_pages: Mapped[int] = mapped_column(default=0)  # 没有文字层的页数
    ocr_done: Mapped[int] = mapped_column(default=0)
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class CourseDocument(Base):
    __tablename__ = "course_documents"

    course_id: Mapped[int] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True
    )
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True
    )
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class DocumentPage(Base):
    __tablename__ = "document_pages"

    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True
    )
    page_no: Mapped[int] = mapped_column(primary_key=True)  # 从 1 开始
    text: Mapped[str] = mapped_column(Text, default="")
    # 去掉空白、统一小写后的文字：PDF 里的字常被空格和换行隔开，检索和匹配都用这一份
    norm: Mapped[str] = mapped_column(Text, default="")
    scanned: Mapped[bool] = mapped_column(default=False)
    ocr_done: Mapped[bool] = mapped_column(default=False)


class UnitPage(Base):
    """单元匹配到的资料页（纯文字检索，取最相关的 1–3 页）。"""

    __tablename__ = "unit_pages"

    unit_id: Mapped[int] = mapped_column(
        ForeignKey("units.id", ondelete="CASCADE"), primary_key=True
    )
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True
    )
    page_no: Mapped[int] = mapped_column(primary_key=True)
    score: Mapped[float] = mapped_column(default=0)


# ---------- 模型、用量、本地模型、后台任务 ----------


class ModelConfig(Base):
    """id=1 是主模型，也存着共用的设置（推理强度、输出上限、每日上限、价格……）；
    其余的行是备用模型，按 position 排，只用到地址、模型、密钥、协议和测试结果。"""

    __tablename__ = "model_config"

    id: Mapped[int] = mapped_column(primary_key=True)
    base_url: Mapped[str] = mapped_column(String(500), default="")
    model: Mapped[str] = mapped_column(String(200), default="")
    api_key_enc: Mapped[str] = mapped_column(Text, default="")
    protocol_pref: Mapped[str] = mapped_column(String(16), default="auto")  # auto|openai|anthropic
    protocol: Mapped[str] = mapped_column(String(16), default="")  # 测试时确认的协议
    supports_images: Mapped[bool] = mapped_column(default=False)
    supports_cache: Mapped[bool] = mapped_column(default=False)
    # 测试连接时探出来的协议细节（这个地址认不认推理强度、输出上限用哪个参数名……），见 llm/
    quirks: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    tested_ok: Mapped[bool] = mapped_column(default=False)
    tested_at: Mapped[datetime | None]
    auto_retry: Mapped[bool] = mapped_column(default=True)
    effort_prepare: Mapped[str] = mapped_column(String(8), default="medium")
    effort_grade: Mapped[str] = mapped_column(String(8), default="low")
    max_output_tokens: Mapped[int] = mapped_column(default=8000)
    context_tokens: Mapped[int] = mapped_column(default=200_000)
    daily_call_limit: Mapped[int] = mapped_column(default=0)  # 0 表示不限
    prepare_parallel: Mapped[int] = mapped_column(default=1)  # 同时整理几节课
    # 价格：每百万 token；都为 0 时用量页不显示金额
    price_input: Mapped[float] = mapped_column(default=0)
    price_output: Mapped[float] = mapped_column(default=0)
    price_cache_write: Mapped[float] = mapped_column(default=0)
    price_cache_read: Mapped[float] = mapped_column(default=0)
    price_currency: Mapped[str] = mapped_column(String(4), default="CNY")  # CNY | USD
    position: Mapped[int] = mapped_column(default=0)  # 备用模型的先后


class LlmCall(Base):
    __tablename__ = "llm_calls"
    __table_args__ = (Index("ix_llm_calls_created", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    purpose: Mapped[str] = mapped_column(String(16))  # prepare | grade | variant | ask | test
    course_id: Mapped[int | None] = mapped_column(ForeignKey("courses.id", ondelete="SET NULL"))
    lesson_id: Mapped[int | None] = mapped_column(ForeignKey("lessons.id", ondelete="SET NULL"))
    model: Mapped[str] = mapped_column(String(200), default="")
    input_tokens: Mapped[int] = mapped_column(default=0)  # 没命中缓存、也没写入缓存的输入
    cache_write_tokens: Mapped[int] = mapped_column(default=0)
    cache_read_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)
    duration_ms: Mapped[int] = mapped_column(default=0)
    ok: Mapped[bool] = mapped_column(default=True)
    error: Mapped[str] = mapped_column(String(40), default="")


class LocalModel(Base):
    __tablename__ = "local_models"

    name: Mapped[str] = mapped_column(String(16), primary_key=True)  # stt | pdf
    # absent | downloading | paused | installing | ready | failed
    status: Mapped[str] = mapped_column(String(16), default="absent")
    downloaded_bytes: Mapped[int] = mapped_column(default=0)
    total_bytes: Mapped[int] = mapped_column(default=0)
    step: Mapped[str] = mapped_column(String(80), default="")  # 正在做什么，给界面显示
    device: Mapped[str] = mapped_column(String(120), default="")  # 就绪后实际用的设备
    error: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(default=utcnow)


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (Index("ix_jobs_pending", "status", "kind", "run_after"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    # media | stt | prepare | document | match | grade | variant | download
    kind: Mapped[str] = mapped_column(String(16))
    target_id: Mapped[int] = mapped_column(default=0)
    target_key: Mapped[str] = mapped_column(String(40), default="")  # 不是数字的对象（本地模型名）
    status: Mapped[str] = mapped_column(String(16), default="queued")  # queued|running|done|failed
    checkpoint: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    error: Mapped[str] = mapped_column(Text, default="")
    run_after: Mapped[datetime] = mapped_column(default=utcnow)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]


# SQLite 默认会重用被删掉的行的编号（取当前最大值加一）。课时、上传、任务这些编号
# 出现在文件路径、后台任务和浏览器缓存里，重用会让旧东西串到新对象上，
# 所以单列整数主键一律用 AUTOINCREMENT，编号永不重用。
for _table in Base.metadata.tables.values():
    _key = list(_table.primary_key.columns)
    if len(_key) == 1 and isinstance(_key[0].type, Integer):
        _table.dialect_options["sqlite"]["autoincrement"] = True
