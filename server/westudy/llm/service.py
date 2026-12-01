"""调用模型：选协议、记用量、每日上限、备用模型、取出回复里的标记、测试连接。

格式不对带着问题重试 1 次，还不对就换下一个模型；写到输出上限被截断就加大上限再试。
主模型出错（额度、连不上、密钥、没有这个模型、请求被拒）时按顺序换备用模型，见 DESIGN.md 2.5。
"""

from __future__ import annotations

import io
import logging
import random
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any, Literal

import httpx2
from PIL import Image as PilImage
from sqlalchemy import func, select

from .. import crypto
from ..db import session_scope
from ..models import LlmCall, ModelConfig
from . import anthropic_protocol, openai_protocol
from .base import (
    Element,
    Endpoint,
    Grammar,
    Image,
    LlmError,
    Protocol,
    Reply,
    Request,
    Text,
    Usage,
    normalize_base_url,
    parse_reply,
)

log = logging.getLogger("westudy.llm")

Purpose = Literal["prepare", "grade", "variant", "ask", "test"]


@dataclass(frozen=True)
class Target:
    """一个能调用的模型：主模型或某个备用模型。"""

    endpoint: Endpoint
    supports_images: bool


@dataclass(frozen=True)
class Settings:
    """调用时用到的模型配置（从数据库里取出来的一份快照）。"""

    endpoint: Endpoint
    supports_images: bool
    effort_prepare: str
    effort_grade: str
    max_output_tokens: int
    context_tokens: int
    daily_call_limit: int
    backups: tuple[Target, ...] = ()  # 主模型出错时按顺序换用

    @property
    def targets(self) -> tuple[Target, ...]:
        return (Target(self.endpoint, self.supports_images), *self.backups)


def _target(config: ModelConfig) -> Target | None:
    if not config.tested_ok or config.protocol not in ("anthropic", "openai"):
        return None
    protocol: Protocol = "anthropic" if config.protocol == "anthropic" else "openai"
    endpoint = Endpoint(
        protocol=protocol,
        base_url=normalize_base_url(config.base_url, protocol),
        model=config.model,
        api_key=crypto.decrypt(config.api_key_enc),
        quirks=dict(config.quirks or {}),
    )
    return Target(endpoint, config.supports_images)


def load_settings() -> Settings | None:
    """当前的模型配置；主模型没配置或没测试通过时是 None。"""
    with session_scope() as db:
        config = db.get(ModelConfig, 1)
        main = _target(config) if config is not None else None
        if config is None or main is None:
            return None
        backups = db.scalars(
            select(ModelConfig)
            .where(ModelConfig.id != 1)
            .order_by(ModelConfig.position, ModelConfig.id)
        ).all()
        return Settings(
            endpoint=main.endpoint,
            supports_images=main.supports_images,
            effort_prepare=config.effort_prepare,
            effort_grade=config.effort_grade,
            max_output_tokens=config.max_output_tokens,
            context_tokens=config.context_tokens,
            daily_call_limit=config.daily_call_limit,
            backups=tuple(t for t in map(_target, backups) if t is not None),
        )


def complete(endpoint: Endpoint, request: Request) -> Reply:
    try:
        if endpoint.protocol == "anthropic":
            return anthropic_protocol.complete(endpoint, request)
        return openai_protocol.complete(endpoint, request)
    except (httpx2.HTTPError, OSError) as exc:
        # 流式读到一半断了：SDK 不一定包装成自己的异常
        raise LlmError("unreachable", str(exc), transport=True) from exc


def _today_start() -> datetime:
    """本机时间今天零点。"""
    now = datetime.now().astimezone()
    return now.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)


def _record(
    purpose: str,
    model: str,
    usage: Usage,
    duration_ms: int,
    error: str,
    course_id: int | None,
    lesson_id: int | None,
) -> None:
    try:
        with session_scope() as db:
            db.add(
                LlmCall(
                    purpose=purpose,
                    course_id=course_id,
                    lesson_id=lesson_id,
                    model=model,
                    input_tokens=usage.input_tokens,
                    cache_write_tokens=usage.cache_write_tokens,
                    cache_read_tokens=usage.cache_read_tokens,
                    output_tokens=usage.output_tokens,
                    duration_ms=duration_ms,
                    ok=not error,
                    error=error,
                )
            )
    except Exception:
        # 课程或课时刚好被删了（外键对不上）之类：用量少记一条，不影响调用本身
        log.exception("记录模型用量时出错")


def _call(
    purpose: str,
    endpoint: Endpoint,
    request: Request,
    course_id: int | None = None,
    lesson_id: int | None = None,
) -> Reply:
    started = time.monotonic()
    error = ""
    usage = Usage()
    try:
        reply = complete(endpoint, request)
        usage = reply.usage
        if reply.stop == "refusal":
            raise LlmError("refused", usage=usage)
        if reply.stop == "length":
            raise LlmError("truncated", usage=usage)
        return reply
    except LlmError as exc:
        error = exc.kind
        usage = exc.usage
        raise
    finally:
        duration = round((time.monotonic() - started) * 1000)
        _record(purpose, endpoint.model, usage, duration, error, course_id, lesson_id)


# 这些错误说明这个模型现在用不了（换一个模型可能就行）：换下一个
FAILOVER = frozenset({"quota", "unreachable", "auth", "no_model", "wrong_protocol", "bad_request"})
# 出过这类错的模型，这么久之内先跳过（一节课十来次调用，不必每次都先撞一次墙）。
# 请求被拒（bad_request）多半是这一次的内容的问题（比如太长），不算模型坏了。
COOL_DOWN = frozenset({"quota", "unreachable", "auth", "no_model", "wrong_protocol"})
COOLDOWN_SECONDS = 300
# 模型 → （跳过到什么时候，因为什么错）
_cooling: dict[tuple[str, str], tuple[float, LlmError]] = {}


def forget_cooldowns() -> None:
    """模型配置改了（重新测试过）：之前记下的“先跳过”都不算了。"""
    _cooling.clear()


def _key(endpoint: Endpoint) -> tuple[str, str]:
    return endpoint.base_url, endpoint.model


def _fit(target: Target, request: Request) -> Request | None:
    """这个模型看不了图片时：截图可有可无就去掉；作答的图片必须看，就不用这个模型。"""
    if target.supports_images or not any(isinstance(p, Image) for p in request.user):
        return request
    if not request.images_optional:
        return None
    return replace(request, user=tuple(p for p in request.user if not isinstance(p, Image)))


def _check_daily_limit(settings: Settings) -> None:
    if settings.daily_call_limit <= 0:
        return
    with session_scope() as db:
        used = db.scalar(
            select(func.count())
            .select_from(LlmCall)
            .where(LlmCall.created_at >= _today_start(), LlmCall.purpose != "test")
        )
    if (used or 0) >= settings.daily_call_limit:
        raise LlmError("quota", say="今天的调用次数到了设置里的上限")


def _run_from(
    purpose: Purpose,
    request: Request,
    settings: Settings,
    start: int,
    course_id: int | None,
    lesson_id: int | None,
) -> tuple[Reply, int]:
    """从第 start 个模型起依次试，返回回复和用的是第几个。

    都不行时抛最该让人知道的那个错：有额度或网络的问题时抛它（开了自动重试的话过一会儿再试），
    否则抛最后一个。截断、拒绝回答不换模型，交给调用的人处理（截断会加大上限再问）。
    """
    targets = settings.targets
    errors: list[LlmError] = []
    now = time.monotonic()
    skipped: list[LlmError] = []  # 正在冷却、这次跳过的模型当时出的错
    order = []
    for i in range(start, len(targets)):
        until, why = _cooling.get(_key(targets[i].endpoint), (0.0, None))
        if until > now and why is not None:
            skipped.append(why)
        else:
            order.append(i)
    if not order:  # 都在冷却：还是按顺序试一遍，总比直接失败好
        order, skipped = list(range(start, len(targets))), []
    for index in order:
        target = targets[index]
        fitted = _fit(target, request)
        if fitted is None:
            continue
        _check_daily_limit(settings)
        endpoint = target.endpoint
        if index != order[-1]:
            endpoint = replace(endpoint, quirks={**endpoint.quirks, "no_retry": True})
        try:
            return _call(purpose, endpoint, fitted, course_id, lesson_id), index
        except LlmError as exc:
            exc.target = index
            if exc.kind not in FAILOVER or exc.say:
                raise
            if exc.kind in COOL_DOWN:
                _cooling[_key(target.endpoint)] = (time.monotonic() + COOLDOWN_SECONDS, exc)
            errors.append(exc)
            if index != order[-1]:
                log.warning(
                    "%s 出错（%s），换下一个模型：%s",
                    target.endpoint.model,
                    exc.kind,
                    (exc.detail or exc.message)[:200],
                )
    if not errors:
        raise LlmError("failed", say="能用的模型都看不了图片")
    # 跳过的模型（比如刚被限流的主模型）是暂时用不了：也算进去。
    # 2026-11-03 主模型被限流、跳过它以后只试了备用模型，备用模型报“密钥无效”，
    # 整节课就停在“处理出错”，不会自动重试；其实过一会儿主模型就好了。
    retryable = [e for e in [*skipped, *errors] if e.retryable]
    raise (retryable or errors)[-1]


def run(
    purpose: Purpose,
    request: Request,
    *,
    settings: Settings | None = None,
    course_id: int | None = None,
    lesson_id: int | None = None,
) -> Reply:
    """调用一次模型并记下用量（主模型不行时换备用模型）。出错抛 LlmError。"""
    settings = settings or load_settings()
    if settings is None:
        raise LlmError("failed", say="还没有配置模型")
    return _run_from(purpose, request, settings, 0, course_id, lesson_id)[0]


# 被截断时最多把输出上限加到这么多（另加思考的余量）：Sonnet、Opus 一次都能写这么长，十分钟内写得完
OUTPUT_CEILING = 48_000


def run_tagged[T](
    purpose: Purpose,
    request: Request,
    grammar: Grammar,
    read: Callable[[Element], T],
    *,
    settings: Settings | None = None,
    course_id: int | None = None,
    lesson_id: int | None = None,
) -> T:
    """调用模型，按 grammar 取出回复里的标记，再用 read 读成结果。

    标记不全、内容对不上（read 抛 ValueError，pydantic 的校验错误也是）：最多重试 1 次，不做修补。

    写到输出上限被截断：把上限翻倍再问，直到 OUTPUT_CEILING。设置里的“单次最大输出”
    是起点：平常的回答用不了那么多，碰上内容特别多的单元（408 的长单元、截图多）才加。
    """
    settings = settings or load_settings()
    if settings is None:
        raise LlmError("failed", say="还没有配置模型")
    roots = sorted(grammar.get("", frozenset()))
    asked = replace(request, user=(*request.user, Text(_format_reminder(roots))))
    start = 0
    formats = 0
    while True:
        try:
            reply, used = _run_from(purpose, asked, settings, start, course_id, lesson_id)
        except LlmError as exc:
            bigger = min(OUTPUT_CEILING, asked.max_output_tokens * 2)
            if exc.kind != "truncated" or bigger <= asked.max_output_tokens:
                raise
            log.warning(
                "回复写到上限被截断（%s）：上限从 %d 加到 %d 再试",
                purpose,
                asked.max_output_tokens,
                bigger,
            )
            asked = replace(asked, max_output_tokens=bigger)
            start = exc.target
            continue
        try:
            return read(_parse(reply.text, grammar, roots))
        except ValueError as exc:
            problem = str(exc)
            log.warning("模型的回复不符合格式（%s）：%s", purpose, problem[:300])
            formats += 1
            if formats < 2:
                # 同样的请求多半还是同样的回复：告诉它哪里不对再问一次
                note = Text(f"你上一次的回复不符合格式：{problem[:200]}。{_format_reminder(roots)}")
                asked = replace(asked, user=(*request.user, note))
                start = used
                continue
            if used + 1 >= len(settings.targets):
                raise LlmError("format", problem) from exc
            log.warning("换下一个模型再试（%s）", purpose)
            asked = replace(asked, user=(*request.user, Text(_format_reminder(roots))))
            start = used + 1
            formats = 0


def _format_reminder(roots: list[str]) -> str:
    """放在请求最后再说一遍输出的格式。

    Claude 照系统提示里的「输出」写；GPT 一类模型更看重最后读到的话，
    前面的材料（比如之前的问答“答：……”）是什么样子它就跟着写成什么样子，标记就丢了。
    """
    tags = "、".join(f"<{name}>" for name in roots)
    return f"按任务说明里「输出」的格式回复：只输出约定的标记（{tags}），标记外面不写任何文字。"


def _parse(text: str, grammar: Grammar, roots: list[str]) -> Element:
    """取出标记。只约定了一个纯文字标记（比如回答提问的 <answer>）却没写标记时，整段回复就是它。"""
    root = parse_reply(text, grammar)
    if len(roots) != 1 or roots[0] in grammar or root.children:
        return root
    plain = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
    fenced = re.fullmatch(r"```[\w-]*\n(.*)\n```", plain, flags=re.DOTALL)
    if fenced:
        plain = fenced.group(1).strip()
    plain = re.sub(r"^(答|回答)\s*[:：]\s*", "", plain)
    if plain:
        root.children.append(Element(roots[0], text=plain))
    return root


# ---------- 测试连接 ----------

PROBE_SYSTEM = "这是一次连接测试。只按要求的格式输出，不要输出别的内容。"
PROBE_TEXT = "请原样输出这一行：<ok>yes</ok>"
PROBE_IMAGE = (
    "这张图片的左半边和右半边分别是什么颜色？从 红、绿、蓝、黄、黑、白 里选，"
    "只输出：<left>颜色</left><right>颜色</right>"
)
PROBE_GRAMMAR: Grammar = {"": frozenset({"ok", "left", "right"})}
PROBE_COLORS = {
    "红": (220, 30, 30),
    "绿": (30, 160, 60),
    "蓝": (30, 70, 220),
    "黄": (245, 215, 30),
    "黑": (0, 0, 0),
    "白": (255, 255, 255),
}
# 都失败时，报最能说明问题的那个错
_ERROR_RANK = [
    "quota",
    "auth",
    "no_model",
    "format",
    "truncated",
    "refused",
    "bad_request",
    "failed",
    "unreachable",
    "wrong_protocol",
]
TEST_MESSAGES = {
    "unreachable": "地址打不开",
    "auth": "密钥无效",
    "no_model": "没有这个模型",
    "format": "这个模型没有按要求的格式输出",
    "wrong_protocol": "这个地址不是 OpenAI 兼容接口，也不是 Anthropic 接口",
}


@dataclass
class TestResult:
    ok: bool
    error: str = ""
    protocol: str = ""
    quirks: dict[str, Any] = field(default_factory=dict)
    supports_images: bool = False


def _default_quirks(protocol: Protocol) -> dict[str, Any]:
    if protocol == "anthropic":
        return {"effort": True}
    return {"effort": True, "token_param": "max_tokens", "stream_usage": True}


def _relax(quirks: dict[str, Any], protocol: Protocol, detail: str) -> bool:
    """请求被拒绝（400）：关掉一项对方可能不认的参数再试。没有可关的了返回 False。"""
    if protocol == "anthropic":
        if quirks["effort"]:
            quirks["effort"] = False
            return True
        return False
    low = detail.lower()
    if "max_completion_tokens" in low and quirks["token_param"] == "max_tokens":
        quirks["token_param"] = "max_completion_tokens"
        return True
    named = (
        ("effort", ("reasoning", "effort")),
        ("stream_usage", ("stream_options", "include_usage")),
    )
    for key, words in named:
        if quirks[key] and any(word in low for word in words):
            quirks[key] = False
            return True
    # 错误信息里看不出是哪一项：从最不通用的开始，一项一项关
    for key in ("effort", "stream_usage"):
        if quirks[key]:
            quirks[key] = False
            return True
    if quirks["token_param"] == "max_tokens":
        quirks["token_param"] = "max_completion_tokens"
        return True
    return False


def _probe_text(endpoint: Endpoint) -> Endpoint:
    """能不能连上、能不能按格式输出；顺便探出这个地址认哪些参数。"""
    quirks = _default_quirks(endpoint.protocol)
    request = Request(
        system=(Text(PROBE_SYSTEM),),
        user=(Text(PROBE_TEXT),),
        max_output_tokens=256,
        effort="low",
    )
    for _ in range(6):
        candidate = Endpoint(
            protocol=endpoint.protocol,
            base_url=endpoint.base_url,
            model=endpoint.model,
            api_key=endpoint.api_key,
            quirks={**quirks, "quick": True},
        )
        try:
            reply = _call("test", candidate, request)
        except LlmError as exc:
            if exc.kind == "bad_request" and _relax(quirks, endpoint.protocol, exc.detail):
                continue
            raise
        try:
            answer = parse_reply(reply.text, PROBE_GRAMMAR)
        except ValueError as exc:
            raise LlmError("format", reply.text[:200]) from exc
        if answer.get("ok") != "yes":
            raise LlmError("format", reply.text[:200])
        return Endpoint(
            protocol=endpoint.protocol,
            base_url=endpoint.base_url,
            model=endpoint.model,
            api_key=endpoint.api_key,
            quirks=quirks,
        )
    raise LlmError("bad_request", "试了几种参数组合都被拒绝")


def _probe_image(endpoint: Endpoint) -> bool:
    """能不能看图：发一张左右两色的小图，看它答不答得对。"""
    left, right = random.sample(list(PROBE_COLORS), 2)
    picture = PilImage.new("RGB", (256, 128), PROBE_COLORS[left])
    picture.paste(PROBE_COLORS[right], (128, 0, 256, 128))
    buffer = io.BytesIO()
    picture.save(buffer, "PNG")
    request = Request(
        system=(Text(PROBE_SYSTEM),),
        user=(Image(buffer.getvalue(), "image/png"), Text(PROBE_IMAGE)),
        max_output_tokens=256,
        effort="low",
    )
    quick = Endpoint(
        protocol=endpoint.protocol,
        base_url=endpoint.base_url,
        model=endpoint.model,
        api_key=endpoint.api_key,
        quirks={**endpoint.quirks, "quick": True},
    )
    try:
        answer = parse_reply(_call("test", quick, request).text, PROBE_GRAMMAR)
    except LlmError as exc:
        if exc.retryable:
            raise
        return False
    except ValueError:
        return False
    return answer.get("left") == left and answer.get("right") == right


def test_connection(base_url: str, model: str, api_key: str, preference: str) -> TestResult:
    """测试并识别协议：先按模型名猜（claude 开头的先试 Anthropic 协议），再实际请求确认。"""
    order: list[Protocol]
    if preference == "anthropic":
        order = ["anthropic"]
    elif preference == "openai":
        order = ["openai"]
    elif "claude" in model.lower():
        order = ["anthropic", "openai"]
    else:
        order = ["openai", "anthropic"]
    errors: list[LlmError] = []
    for protocol in order:
        endpoint = Endpoint(
            protocol=protocol,
            base_url=normalize_base_url(base_url, protocol),
            model=model,
            api_key=api_key,
        )
        try:
            working = _probe_text(endpoint)
            images = _probe_image(working)
        except LlmError as exc:
            errors.append(exc)
            if exc.transport or exc.kind == "quota":
                break  # 根本没连上，或者已经确认是额度问题：换协议也一样
            continue
        return TestResult(
            ok=True, protocol=protocol, quirks=dict(working.quirks), supports_images=images
        )
    worst = min(errors, key=lambda exc: _ERROR_RANK.index(exc.kind))
    message = TEST_MESSAGES.get(worst.kind, worst.message)
    if worst.kind == "wrong_protocol" and len(order) == 1:
        message = "这个地址不支持所选的协议"
    if worst.kind == "unreachable" and worst.detail:
        message = f"{message}：{worst.detail[:160]}"
    return TestResult(ok=False, error=message)
