"""Anthropic 协议（Claude）。只有这个文件用 anthropic SDK。

- 固定不变的前缀（公共规则、学科层、任务说明、课时提纲）后面放缓存标记，同一节课的后续请求读缓存。
- 用流式请求再取最终结果：长输出不会被中途的空闲超时掐断。
- 推理强度走 adaptive thinking + effort；旧模型或中转不认这两个参数时，测试连接会探出来并关掉。
"""

from __future__ import annotations

import base64
from typing import Any

import anthropic

from .base import Endpoint, Image, LlmError, Reply, Request, Usage, output_limit, patience


def _content(request: Request) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    for part in request.user:
        if isinstance(part, Image):
            data = base64.standard_b64encode(part.data).decode("ascii")
            source = {"type": "base64", "media_type": part.media_type, "data": data}
            blocks.append({"type": "image", "source": source})
        else:
            block: dict[str, Any] = {"type": "text", "text": part.text}
            if part.cache:
                block["cache_control"] = {"type": "ephemeral"}
            blocks.append(block)
    return blocks


def _system(request: Request) -> list[dict[str, Any]]:
    blocks = []
    for part in request.system:
        block: dict[str, Any] = {"type": "text", "text": part.text}
        if part.cache:
            block["cache_control"] = {"type": "ephemeral"}
        blocks.append(block)
    return blocks


def complete(endpoint: Endpoint, request: Request) -> Reply:
    effort_on = bool(request.effort) and bool(endpoint.quirks.get("effort", True))
    params: dict[str, Any] = {
        "model": endpoint.model,
        "max_tokens": output_limit(request, effort_on),
        "system": _system(request),
        "messages": [{"role": "user", "content": _content(request)}],
    }
    if effort_on:
        params["thinking"] = {"type": "adaptive"}
        params["output_config"] = {"effort": request.effort}
    seconds, retries = patience(endpoint)
    try:
        # 显式传入密钥：SDK 就不会去读环境变量里的其他凭据
        with (
            anthropic.Anthropic(
                api_key=endpoint.api_key or "none",
                base_url=endpoint.base_url,
                timeout=anthropic.Timeout(seconds, connect=10.0),
                max_retries=retries,
            ) as client,
            client.messages.stream(**params) as stream,
        ):
            message = stream.get_final_message()
    except anthropic.APIError as exc:
        raise _translate(exc) from exc

    usage = Usage(
        input_tokens=message.usage.input_tokens or 0,
        cache_write_tokens=message.usage.cache_creation_input_tokens or 0,
        cache_read_tokens=message.usage.cache_read_input_tokens or 0,
        output_tokens=message.usage.output_tokens or 0,
    )
    text = "".join(block.text for block in message.content if block.type == "text")
    if message.stop_reason == "refusal":
        return Reply(text=text, usage=usage, stop="refusal")
    if message.stop_reason in ("max_tokens", "model_context_window_exceeded"):
        return Reply(text=text, usage=usage, stop="length")
    return Reply(text=text, usage=usage)


def _translate(exc: anthropic.APIError) -> LlmError:
    detail = getattr(exc, "message", "") or str(exc)
    low = detail.lower()
    if isinstance(exc, anthropic.APIConnectionError):  # 包括超时
        return LlmError("unreachable", detail, transport=True)
    if isinstance(exc, (anthropic.AuthenticationError, anthropic.PermissionDeniedError)):
        return LlmError("auth", detail)
    if isinstance(exc, anthropic.NotFoundError):
        return LlmError("no_model" if "model" in low else "wrong_protocol", detail)
    if isinstance(exc, anthropic.RateLimitError):
        return LlmError("quota", detail)
    if isinstance(exc, anthropic.BadRequestError):
        if "credit balance" in low or "billing" in low:
            return LlmError("quota", detail)
        return LlmError("bad_request", detail)
    if isinstance(exc, anthropic.APIStatusError):
        if exc.status_code == 402:
            return LlmError("quota", detail)
        if exc.status_code == 413:
            return LlmError("bad_request", "发给模型的内容太长了")
        if exc.status_code >= 500:  # 包括 529 过载
            return LlmError("unreachable", detail)
        if exc.status_code == 405:
            return LlmError("wrong_protocol", detail)
    return LlmError("failed", detail)
