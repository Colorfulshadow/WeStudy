"""模型配置、测试连接、用量。（本地模型在 local_models.py。）"""

from __future__ import annotations

import socket
from collections import defaultdict
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from typing import Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import control, crypto, jobs
from .auth import AdminUser, Db
from .config import get_config, lan_fixed, reset_config_cache, save_config
from .db import utcnow
from .errors import conflict, invalid, not_found
from .llm import forget_cooldowns, test_connection
from .models import Attempt, Course, LlmCall, ModelConfig
from .pipeline.flow import resume_waiting

router = APIRouter(tags=["设置"])

Effort = Literal["low", "medium", "high"]
ProtocolPref = Literal["auto", "openai", "anthropic"]
Currency = Literal["CNY", "USD"]
PURPOSE_LABELS = {
    "prepare": "整理",
    "grade": "批改",
    "variant": "出题",
    "ask": "提问",
    "test": "测试",
}


def model_status(db: Session) -> tuple[bool, bool]:
    """（模型配置好了没有，支不支持图片）"""
    config = db.get(ModelConfig, 1)
    ready = bool(config and config.tested_ok)
    return ready, bool(config and config.supports_images)


# ---------- 模型 ----------

MAX_BACKUPS = 5


class BackupModel(BaseModel):
    """一个备用模型：主模型出错时按顺序换用。"""

    id: int
    base_url: str
    model: str
    key_tail: str
    protocol_pref: ProtocolPref
    protocol: Literal["", "openai", "anthropic"]
    supports_images: bool
    tested_ok: bool


class ModelSettings(BaseModel):
    base_url: str
    model: str
    key_tail: str  # 密钥的后 4 位；没有密钥时是空字符串
    protocol_pref: ProtocolPref
    protocol: Literal["", "openai", "anthropic"]  # 测试时确认的协议
    supports_images: bool
    supports_cache: bool
    tested_ok: bool
    tested_at: datetime | None
    auto_retry: bool
    effort_prepare: Effort
    effort_grade: Effort
    max_output_tokens: int
    context_tokens: int
    daily_call_limit: int  # 0 表示不限
    prepare_parallel: int  # 同时整理几节课
    price_input: float  # 每百万 token；四个都是 0 时用量页不显示金额
    price_output: float
    price_cache_write: float
    price_cache_read: float
    price_currency: Currency
    backups: list[BackupModel]  # 备用模型，按换用的先后排


class ModelTestIn(BaseModel):
    base_url: str = Field(min_length=1, max_length=500)
    model: str = Field(min_length=1, max_length=200)
    api_key: str | None = Field(max_length=500)  # null 表示沿用已保存的密钥
    protocol_pref: ProtocolPref


class BackupTestIn(ModelTestIn):
    id: int | None = None  # 改哪个备用模型；不给就是加一个新的


class BackupOrderIn(BaseModel):
    ids: list[int] = Field(max_length=20)  # 备用模型新的先后


class ModelTestOut(BaseModel):
    ok: bool
    error: str  # 没通过时的原因：地址打不开 / 密钥无效 / 没有这个模型 / 没有按要求的格式输出
    settings: ModelSettings


class ModelPatch(BaseModel):
    auto_retry: bool | None = None
    effort_prepare: Effort | None = None
    effort_grade: Effort | None = None
    max_output_tokens: int | None = Field(default=None, ge=1000, le=128_000)
    context_tokens: int | None = Field(default=None, ge=4000, le=4_000_000)
    daily_call_limit: int | None = Field(default=None, ge=0, le=1_000_000)
    prepare_parallel: int | None = Field(default=None, ge=1, le=jobs.MAX_PREPARE_PARALLEL)
    price_input: float | None = Field(default=None, ge=0, le=100_000)
    price_output: float | None = Field(default=None, ge=0, le=100_000)
    price_cache_write: float | None = Field(default=None, ge=0, le=100_000)
    price_cache_read: float | None = Field(default=None, ge=0, le=100_000)
    price_currency: Currency | None = None


def _config(db: Session) -> ModelConfig:
    config = db.get(ModelConfig, 1)
    if config is None:
        config = ModelConfig(id=1)
        db.add(config)
        db.flush()  # 写入后各列才有默认值
    return config


def _key_tail(config: ModelConfig) -> str:
    key = crypto.decrypt(config.api_key_enc)
    return key[-4:] if len(key) >= 8 else ("····" if key else "")


def _backups(db: Session) -> list[ModelConfig]:
    return list(
        db.scalars(
            select(ModelConfig)
            .where(ModelConfig.id != 1)
            .order_by(ModelConfig.position, ModelConfig.id)
        )
    )


def _settings(db: Session, config: ModelConfig) -> ModelSettings:
    return ModelSettings(
        base_url=config.base_url,
        model=config.model,
        key_tail=_key_tail(config),
        protocol_pref=config.protocol_pref,
        protocol=config.protocol,
        supports_images=config.supports_images,
        supports_cache=config.supports_cache,
        tested_ok=config.tested_ok,
        tested_at=config.tested_at,
        auto_retry=config.auto_retry,
        effort_prepare=config.effort_prepare,
        effort_grade=config.effort_grade,
        max_output_tokens=config.max_output_tokens,
        context_tokens=config.context_tokens,
        daily_call_limit=config.daily_call_limit,
        prepare_parallel=config.prepare_parallel,
        price_input=config.price_input,
        price_output=config.price_output,
        price_cache_write=config.price_cache_write,
        price_cache_read=config.price_cache_read,
        price_currency=config.price_currency,
        backups=[
            BackupModel(
                id=backup.id,
                base_url=backup.base_url,
                model=backup.model,
                key_tail=_key_tail(backup),
                protocol_pref=backup.protocol_pref,
                protocol=backup.protocol,
                supports_images=backup.supports_images,
                tested_ok=backup.tested_ok,
            )
            for backup in _backups(db)
        ],
    )


@router.get("/settings/model", response_model=ModelSettings)
def get_model(_: AdminUser, db: Db) -> ModelSettings:
    settings = _settings(db, _config(db))
    db.commit()
    return settings


@router.put("/settings/model", response_model=ModelSettings)
def put_model(body: ModelPatch, _: AdminUser, db: Db) -> ModelSettings:
    """自动重试和高级参数：改了就存，不需要重新测试。地址、模型、密钥、协议走“测试并保存”。"""
    config = _config(db)
    for name, value in body.model_dump(exclude_none=True).items():
        setattr(config, name, value)
    db.commit()
    return _settings(db, config)


def _host(url: str) -> str:
    return urlsplit(url.strip()).netloc.lower()


def _try_and_save(config: ModelConfig, body: ModelTestIn) -> str:
    """测试连接，通过了就把地址、模型、密钥、协议和探出来的能力存进 config；返回没通过的原因。"""
    base_url, model = body.base_url.strip(), body.model.strip()
    if not base_url.startswith(("http://", "https://")) or not _host(base_url):
        raise invalid("bad_url", "地址要以 http:// 或 https:// 开头")
    if body.api_key is not None:
        key = body.api_key.strip()
    elif config.base_url and _host(config.base_url) == _host(base_url):
        key = crypto.decrypt(config.api_key_enc)
    else:
        key = ""  # 换了地址：不把原来那个地址的密钥发过去
    result = test_connection(base_url, model, key, body.protocol_pref)
    if not result.ok:
        return result.error
    config.base_url = base_url
    config.model = model
    config.api_key_enc = crypto.encrypt(key)
    config.protocol_pref = body.protocol_pref
    config.protocol = result.protocol
    config.supports_images = result.supports_images
    config.supports_cache = result.protocol == "anthropic"
    config.quirks = result.quirks
    config.tested_ok = True
    config.tested_at = utcnow()
    forget_cooldowns()
    return ""


@router.post("/settings/model/test", response_model=ModelTestOut)
def test_model(body: ModelTestIn, _: AdminUser, db: Db) -> ModelTestOut:
    """测试并保存：通过了才保存；没通过时原来的配置不动。"""
    config = _config(db)
    db.commit()
    error = _try_and_save(config, body)
    if error:
        db.rollback()
        return ModelTestOut(ok=False, error=error, settings=_settings(db, _config(db)))
    # 等着模型的课时自动继续；没配置模型时提交的作答现在批改
    resume_waiting(db, "no_model")
    for attempt_id in db.scalars(select(Attempt.id).where(Attempt.status == "grading")):
        jobs.enqueue(db, "grade", attempt_id)
    db.commit()
    return ModelTestOut(ok=True, error="", settings=_settings(db, config))


@router.post("/settings/model/backups", response_model=ModelTestOut)
def test_backup(body: BackupTestIn, _: AdminUser, db: Db) -> ModelTestOut:
    """加一个备用模型或改一个已有的：和主模型一样，测试通过了才保存。"""
    if body.id is not None:
        backup = db.get(ModelConfig, body.id)
        if backup is None or backup.id == 1:
            raise not_found("没有这个备用模型")
    else:
        backups = _backups(db)
        if len(backups) >= MAX_BACKUPS:
            raise invalid("too_many", f"最多 {MAX_BACKUPS} 个备用模型")
        last = max((b.position for b in backups), default=0)
        backup = ModelConfig(position=last + 1)
    db.commit()
    error = _try_and_save(backup, body)
    if error:
        db.rollback()
        return ModelTestOut(ok=False, error=error, settings=_settings(db, _config(db)))
    if backup.id is None:
        db.add(backup)
    db.commit()
    return ModelTestOut(ok=True, error="", settings=_settings(db, _config(db)))


@router.delete("/settings/model/backups/{backup_id}", response_model=ModelSettings)
def delete_backup(backup_id: int, _: AdminUser, db: Db) -> ModelSettings:
    backup = db.get(ModelConfig, backup_id)
    if backup is None or backup.id == 1:
        raise not_found("没有这个备用模型")
    db.delete(backup)
    db.commit()
    return _settings(db, _config(db))


@router.put("/settings/model/backups/order", response_model=ModelSettings)
def order_backups(body: BackupOrderIn, _: AdminUser, db: Db) -> ModelSettings:
    """调整备用模型的先后：ids 按新的顺序列出全部备用模型。"""
    backups = {b.id: b for b in _backups(db)}
    if sorted(body.ids) != sorted(backups):
        raise invalid("bad_order", "备用模型的列表变了，刷新一下再排")
    for position, backup_id in enumerate(body.ids, start=1):
        backups[backup_id].position = position
    db.commit()
    return _settings(db, _config(db))


# ---------- 局域网访问 ----------


class NetworkOut(BaseModel):
    lan: bool  # 允许局域网访问
    fixed: bool  # 访问范围是启动时定的（Docker 里靠端口映射），在设置里改不了
    port: int
    addresses: list[str]  # 同一网络里的人可以用这些地址打开
    restarting: bool  # 改完以后服务正在自己重启


class NetworkIn(BaseModel):
    lan: bool


def lan_addresses(port: int) -> list[str]:
    """这台电脑在局域网里的地址。"""
    found: list[str] = []
    try:
        # 不会真的发包：只是问系统“要去外面的话从哪个网卡走”
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("10.255.255.255", 1))
            found.append(probe.getsockname()[0])
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            found.append(str(info[4][0]))
    except OSError:
        pass
    usable = [ip for ip in dict.fromkeys(found) if not ip.startswith(("127.", "169.254."))]
    return [f"http://{ip}:{port}" for ip in usable]


def _network(restarting: bool = False) -> NetworkOut:
    config = get_config()
    fixed = lan_fixed()
    return NetworkOut(
        lan=config.lan,
        fixed=fixed,
        port=config.port,
        # 容器里看到的是容器自己的地址，别人用不了，不列
        addresses=[] if fixed else lan_addresses(config.port),
        restarting=restarting,
    )


@router.get("/settings/network", response_model=NetworkOut)
def get_network(_: AdminUser) -> NetworkOut:
    return _network()


@router.put("/settings/network", response_model=NetworkOut)
def put_network(body: NetworkIn, _: AdminUser) -> NetworkOut:
    """允许 / 不允许局域网访问。保存后服务自己重启一下，换一个监听地址。"""
    config = get_config()
    if body.lan == config.lan:
        return _network()
    if lan_fixed():
        raise conflict(
            "fixed", "这台服务器的访问范围是启动时定的（Docker 的端口映射），在这里改不了"
        )
    save_config(replace(config, lan=body.lan))
    reset_config_cache()
    return _network(restarting=control.request_restart())


# ---------- 用量 ----------


class UsageDay(BaseModel):
    date: date
    input_tokens: int  # 没命中缓存的输入（含写入缓存的）
    cache_read_tokens: int
    output_tokens: int


class UsageShare(BaseModel):
    label: str
    share: float  # 0–1


class UsageOut(BaseModel):
    days: list[UsageDay]
    calls: int
    input_tokens: int  # 全部输入，含缓存写入和缓存读取
    output_tokens: int
    cache_hit_rate: float | None  # 缓存读取占全部输入的比例；没有输入时为 null
    cost: float | None  # 按填写的价格估算；没填价格时为 null
    currency: Currency
    by_purpose: list[UsageShare]
    by_course: list[UsageShare]


def _local_midnight(day: date) -> datetime:
    return datetime(day.year, day.month, day.day).astimezone().astimezone(UTC)


def _shares(weights: dict[str, float], limit: int) -> list[UsageShare]:
    total = sum(weights.values())
    if total <= 0:
        return []
    ranked = sorted(weights.items(), key=lambda pair: pair[1], reverse=True)
    top = [(label, weight) for label, weight in ranked if label != "其他"][:limit]
    rest = total - sum(weight for _, weight in top)
    if rest > total * 0.0005:
        top.append(("其他", rest))
    return [UsageShare(label=label, share=weight / total) for label, weight in top if weight > 0]


@router.get("/usage", response_model=UsageOut)
def get_usage(
    _: AdminUser,
    db: Db,
    span: Literal["7d", "30d", "month"] = Query(default="7d", alias="range"),
) -> UsageOut:
    """按天、按用途、按课程汇总的模型用量。天按这台电脑的本地时间分。"""
    today = datetime.now().astimezone().date()
    if span == "month":
        first = today.replace(day=1)
    else:
        first = today - timedelta(days=6 if span == "7d" else 29)
    config = db.get(ModelConfig, 1)
    prices = (
        (config.price_input, config.price_cache_write, config.price_cache_read, config.price_output)
        if config
        else (0.0, 0.0, 0.0, 0.0)
    )
    priced = any(prices)
    p_in, p_write, p_read, p_out = prices
    # 没单独填缓存价格时按输入价算（宁可多估）
    p_write = p_write or p_in
    p_read = p_read or p_in

    def cost_of(call: LlmCall) -> float:
        return (
            call.input_tokens * p_in
            + call.cache_write_tokens * p_write
            + call.cache_read_tokens * p_read
            + call.output_tokens * p_out
        ) / 1_000_000

    calls = db.scalars(select(LlmCall).where(LlmCall.created_at >= _local_midnight(first))).all()
    names = {course_id: name for course_id, name in db.execute(select(Course.id, Course.name))}
    days = {
        first + timedelta(days=offset): UsageDay(
            date=first + timedelta(days=offset),
            input_tokens=0,
            cache_read_tokens=0,
            output_tokens=0,
        )
        for offset in range((today - first).days + 1)
    }
    by_purpose: dict[str, float] = defaultdict(float)
    by_course: dict[str, float] = defaultdict(float)
    total_in = total_read = total_out = 0
    cost = 0.0
    for call in calls:
        day = days.get(call.created_at.astimezone().date())
        fresh = call.input_tokens + call.cache_write_tokens
        if day is not None:
            day.input_tokens += fresh
            day.cache_read_tokens += call.cache_read_tokens
            day.output_tokens += call.output_tokens
        total_in += fresh + call.cache_read_tokens
        total_read += call.cache_read_tokens
        total_out += call.output_tokens
        amount = cost_of(call)
        cost += amount
        weight = amount if priced else float(fresh + call.cache_read_tokens + call.output_tokens)
        by_purpose[PURPOSE_LABELS.get(call.purpose, call.purpose)] += weight
        course = names.get(call.course_id) if call.course_id is not None else None
        by_course[course or "其他"] += weight
    return UsageOut(
        days=list(days.values()),
        calls=len(calls),
        input_tokens=total_in,
        output_tokens=total_out,
        cache_hit_rate=total_read / total_in if total_in else None,
        cost=round(cost, 4) if priced else None,
        currency=config.price_currency if config else "CNY",
        by_purpose=_shares(by_purpose, 4),
        by_course=_shares(by_course, 3),
    )
