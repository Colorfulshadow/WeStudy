"""模型接入层的公共部分：请求、回复、用量、错误，以及从回复里取出标记。

两种协议各一个文件（anthropic_protocol.py、openai_protocol.py），都只认这里的类型。
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

Protocol = Literal["anthropic", "openai"]

# quota 额度不足或限流；unreachable 连不上；auth 密钥无效；no_model 没有这个模型；
# wrong_protocol 这个地址不认这种协议；bad_request 请求被拒绝；refused 模型拒绝回答；
# truncated 输出被截断；format 没按格式输出；failed 其他
ErrorKind = Literal[
    "quota",
    "unreachable",
    "auth",
    "no_model",
    "wrong_protocol",
    "bad_request",
    "refused",
    "truncated",
    "format",
    "failed",
]

MESSAGES: dict[str, str] = {
    "quota": "额度不足或被限流",
    "unreachable": "模型连不上",
    "auth": "密钥无效",
    "no_model": "没有这个模型",
    "wrong_protocol": "这个地址不支持这种协议",
    "bad_request": "模型拒绝了这次请求",
    "refused": "模型拒绝回答",
    "truncated": "输出加大到上限也写不完，内容太长了",
    "format": "模型没有按格式输出",
    "failed": "调用模型失败",
}

# 推理（思考）的 token 也算在输出上限里：开了推理强度时，在“单次最大输出”之外再留出这么多
THINKING_HEADROOM = {"low": 2_000, "medium": 6_000, "high": 12_000}


@dataclass(frozen=True)
class Text:
    text: str
    # 到这一块为止的内容每次请求都一字不差：在它后面放缓存标记（只有 Anthropic 协议用得上）
    cache: bool = False


@dataclass(frozen=True)
class Image:
    data: bytes
    media_type: str = "image/jpeg"


Part = Text | Image


@dataclass(frozen=True)
class Request:
    system: tuple[Text, ...]
    user: tuple[Part, ...]
    max_output_tokens: int
    effort: str = ""  # low | medium | high；空着就不传
    # 图片可有可无（整理时的截图）：换到看不了图片的模型时去掉图片照样问；
    # 作答的照片、手写必须看，看不了图片的模型就不用
    images_optional: bool = False


@dataclass(frozen=True)
class Endpoint:
    protocol: Protocol
    base_url: str
    model: str
    api_key: str
    quirks: Mapping[str, Any] = field(default_factory=dict)


@dataclass
class Usage:
    input_tokens: int = 0  # 没命中缓存、也没写入缓存的输入
    cache_write_tokens: int = 0
    cache_read_tokens: int = 0
    output_tokens: int = 0


@dataclass
class Reply:
    text: str
    usage: Usage
    stop: Literal["end", "length", "refusal"] = "end"


class LlmError(Exception):
    def __init__(
        self,
        kind: ErrorKind,
        detail: str = "",
        usage: Usage | None = None,
        transport: bool = False,
        say: str = "",
    ) -> None:
        self.kind: ErrorKind = kind
        self.detail = detail.strip()  # 对方的原话，进日志
        self.usage = usage or Usage()
        self.transport = transport  # 根本没收到对方的回应（地址不对、断网、超时）
        self.say = say  # 我们自己写好的、直接给用户看的一句话
        self.target = 0  # 出错的是第几个模型（0 是主模型，后面是备用模型）
        super().__init__(self.message)

    @property
    def message(self) -> str:
        """给用户看的一句话。"""
        if self.say:
            return self.say
        base = MESSAGES[self.kind]
        if self.detail and self.kind in ("bad_request", "failed", "unreachable"):
            return f"{base}：{self.detail[:200]}"
        return base

    @property
    def retryable(self) -> bool:
        """过一会儿再试可能就好了。"""
        return self.kind in ("quota", "unreachable")

    @property
    def interrupt_reason(self) -> str:
        """课时“整理中断”的原因。"""
        return self.kind if self.retryable else "failed"


def output_limit(request: Request, effort_on: bool) -> int:
    headroom = THINKING_HEADROOM.get(request.effort, 0) if effort_on else 0
    return request.max_output_tokens + headroom


def patience(endpoint: Endpoint) -> tuple[float, int]:
    """（总超时秒数，SDK 自动重试次数）。测试连接时要快点给结果：不重试，一分钟就放弃。
    后面还有备用模型时也不重试（no_retry）：出错了直接换下一个，比原地重试快。"""
    if endpoint.quirks.get("quick"):
        return 60.0, 0
    return 600.0, 0 if endpoint.quirks.get("no_retry") else 2


# ---------- 地址 ----------


def normalize_base_url(base_url: str, protocol: Protocol) -> str:
    """用户填的地址五花八门：两个 SDK 各自需要的形式不一样。

    - Anthropic SDK 自己会加 /v1/messages：把结尾的 /v1 去掉。
    - OpenAI SDK 只加 /chat/completions：只填了主机名时补上 /v1，带路径的（/v1、/api/v3……）原样用。
    """
    url = base_url.strip().rstrip("/")
    for suffix in ("/chat/completions", "/messages"):
        if url.endswith(suffix):
            url = url[: -len(suffix)]
    if protocol == "anthropic":
        return url[:-3] if url.endswith("/v1") else url
    has_path = "/" in url.split("://", 1)[-1]
    return url if has_path else f"{url}/v1"


# ---------- 从回复里取内容 ----------
#
# 模型的回复是一串标记，标记里面原样写 Markdown 和 LaTeX，不转义
# （写法见 prompts/common.md「输出」）：
#
#   <explain source="0:05:10">
#   <heading>邻接矩阵</heading>
#   正文，公式 $\frac{1}{2}$、代码块、表格照常写
#   </explain>
#
# 只认这次任务约定的标记名，其余的 < > 都是正文（代码里的 <stdio.h>、a<b）。

# 标记 → 里面可以有哪些标记。不在表里的标记里面只有文字，一直到它的结束标记为止。
Grammar = Mapping[str, frozenset[str]]

_TAG = re.compile(r'<(/?)([a-z_]+)((?:\s+[a-z_]+="[^"]*")*)\s*>')
_ATTR = re.compile(r'([a-z_]+)="([^"]*)"')
_THINK = re.compile(r"<think>.*?</think>", re.DOTALL)


@dataclass
class Element:
    name: str
    attrs: dict[str, str] = field(default_factory=dict)
    text: str = ""  # 不在下一层标记里的文字，去掉首尾空白
    children: list[Element] = field(default_factory=list)

    def all(self, name: str) -> list[Element]:
        return [child for child in self.children if child.name == name]

    def get(self, name: str) -> str:
        """第一个叫 name 的下一层标记里的文字；没有就是空字符串。"""
        return next((child.text for child in self.children if child.name == name), "")


def parse_reply(text: str, grammar: Grammar) -> Element:
    """从模型的回复里取出标记。标记外面的文字不要；缺了结束标记抛 ValueError。"""
    root = Element("")
    _read(_THINK.sub("", text), 0, root, grammar)
    return root


def _read(text: str, pos: int, element: Element, grammar: Grammar) -> int:
    """从 pos 开始读 element 的内容，返回它的结束标记后面的位置。"""
    allowed = grammar.get(element.name)
    if allowed is None:
        close = text.find(f"</{element.name}>", pos)
        if close < 0:
            raise ValueError(f"<{element.name}> 没有结束标记")
        element.text = text[pos:close].strip()
        return close + len(element.name) + 3
    parts: list[str] = []
    while (match := _TAG.search(text, pos)) is not None:
        closing, name, attrs = match.groups()
        parts.append(text[pos : match.start()])
        if closing and name == element.name:
            element.text = "".join(parts).strip()
            return match.end()
        if closing or name not in allowed:
            parts.append(match.group())  # 不是约定的标记：正文的一部分
            pos = match.end()
            continue
        child = Element(name, dict(_ATTR.findall(attrs)))
        pos = _read(text, match.end(), child, grammar)
        element.children.append(child)
    if element.name:
        raise ValueError(f"<{element.name}> 没有结束标记")
    return len(text)
