"""OpenAI 兼容协议（OpenAI、DeepSeek、Ollama、LM Studio、各家中转）。只有这个文件用 openai SDK。

各家“兼容”的程度不一样，差别记在 quirks 里（测试连接时探出来）：
- token_param：输出上限用 max_tokens 还是 max_completion_tokens；
- effort：认不认 reasoning_effort；
- stream_usage：流式请求能不能带回用量。

相同的前缀由服务商自动缓存，不用（也不能）打缓存标记。
"""

from __future__ import annotations

import base64
from typing import Any

import openai

from .base import Endpoint, Image, LlmError, Reply, Request, Usage, output_limit, patience


def _user_content(request: Request) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    for part in request.user:
        if isinstance(part, Image):
            data = base64.standard_b64encode(part.data).decode("ascii")
            url = f"data:{part.media_type};base64,{data}"
            blocks.append({"type": "image_url", "image_url": {"url": url}})
        else:
            blocks.append({"type": "text", "text": part.text})
    return blocks


def _params(endpoint: Endpoint, request: Request) -> dict[str, Any]:
    quirks = endpoint.quirks
    effort_on = bool(request.effort) and bool(quirks.get("effort", True))
    token_param = str(quirks.get("token_param") or "max_tokens")
    # 只有 max_completion_tokens 把推理的 token 也算进上限，才需要多留
    reserve = effort_on and token_param == "max_completion_tokens"
    params: dict[str, Any] = {
        "model": endpoint.model,
        "messages": [
            {"role": "system", "content": "\n\n".join(part.text for part in request.system)},
            {"role": "user", "content": _user_content(request)},
        ],
        token_param: output_limit(request, reserve),
        "stream": True,
    }
    if quirks.get("stream_usage", True):
        params["stream_options"] = {"include_usage": True}
    if effort_on:
        params["reasoning_effort"] = request.effort
    return params


def _usage(raw: Any) -> Usage:
    if raw is None:
        return Usage()
    prompt = int(raw.prompt_tokens or 0)
    details = raw.prompt_tokens_details
    read = int(getattr(details, "cached_tokens", 0) or 0)
    write = int(getattr(details, "cache_write_tokens", 0) or 0)
    extra = raw.model_extra or {}
    if not read:  # DeepSeek 把命中缓存的数量放在顶层
        read = int(extra.get("prompt_cache_hit_tokens") or 0)
    return Usage(
        input_tokens=max(0, prompt - read - write),
        cache_write_tokens=write,
        cache_read_tokens=read,
        output_tokens=int(raw.completion_tokens or 0),
    )


def complete(endpoint: Endpoint, request: Request) -> Reply:
    params = _params(endpoint, request)
    pieces: list[str] = []
    finish = ""
    usage = Usage()
    seconds, retries = patience(endpoint)
    try:
        with openai.OpenAI(
            api_key=endpoint.api_key or "none",  # 本机模型（Ollama、LM Studio）不需要密钥
            base_url=endpoint.base_url,
            timeout=openai.Timeout(seconds, connect=10.0),
            max_retries=retries,
        ) as client:
            stream = client.chat.completions.create(**params)
            for chunk in stream:
                if chunk.usage is not None:
                    usage = _usage(chunk.usage)
                if not chunk.choices:
                    continue
                choice = chunk.choices[0]
                if choice.delta is not None and choice.delta.content:
                    pieces.append(choice.delta.content)
                if choice.finish_reason:
                    finish = choice.finish_reason
    except openai.APIError as exc:
        raise _translate(exc) from exc

    text = "".join(pieces)
    if finish == "content_filter":
        return Reply(text=text, usage=usage, stop="refusal")
    if finish == "length":
        return Reply(text=text, usage=usage, stop="length")
    return Reply(text=text, usage=usage)


def _translate(exc: openai.APIError) -> LlmError:
    detail = getattr(exc, "message", "") or str(exc)
    low = detail.lower()
    if isinstance(exc, openai.APIConnectionError):  # 包括超时
        return LlmError("unreachable", detail, transport=True)
    if isinstance(exc, (openai.AuthenticationError, openai.PermissionDeniedError)):
        return LlmError("auth", detail)
    if isinstance(exc, openai.NotFoundError):
        return LlmError("no_model" if "model" in low else "wrong_protocol", detail)
    if isinstance(exc, openai.RateLimitError):
        return LlmError("quota", detail)
    if isinstance(exc, openai.BadRequestError):
        if "model" in low and ("not exist" in low or "not found" in low or "does not" in low):
            return LlmError("no_model", detail)
        return LlmError("bad_request", detail)
    if isinstance(exc, openai.APIStatusError):
        if exc.status_code == 402:  # DeepSeek：余额不足
            return LlmError("quota", detail)
        if exc.status_code >= 500:
            return LlmError("unreachable", detail)
        if exc.status_code == 405:
            return LlmError("wrong_protocol", detail)
    return LlmError("failed", detail)
