"""假的模型服务：同时会说 Anthropic 协议和 OpenAI 兼容协议，给后端测试和端到端走查用。

不联网、不花钱，回复是按请求内容算出来的固定结果：
- 划分单元：把字幕按行平均分成几个单元（第一个是重点，第二个是了解），带一句课时概要；
- 整理单元：一个要先弄清楚的词、两块讲解（第一块带“讲细一点”）、两条要记住的、
  两条老师的重点、一句可以略过的、一道例题、一道练习（带公式）；
- 批改：作答里有“错”判错，有“半”判半对，有“看不清”说看不清，其余判对；
  接着上一次改的，另外说“修改正确”或“修改有误”，带上上一次的判定；
- 换一道同类题、回答提问（把选中的内容和问题说回去）、连接测试（文字和看图）。

用模型名和密钥模拟各种情况：
- 密钥 bad-key → 401；密钥 no-quota → 429；
- 模型名以 missing 开头 → 没有这个模型；
- 模型名里有 openai-only → 不认 Anthropic 协议；anthropic-only → 不认 OpenAI 协议；
- noimage → 不认图片；noformat → 不按格式输出；noeffort → 不认推理强度；
- shortsplit → 第一次划分只划出开头一小段（像写到一半就停了），被告知“只盖住了”以后才划分完整；
- flaky → 测试连接能过，真正干活时 503（测备用模型）；lockedout → 测试连接能过，干活时 403；
  badformat → 测试连接能过，干活时不按格式输出；
- forgetful → 干活时第一次不写标记，被告知“上一次的回复不符合格式”以后才写；
- plain → 像 GPT：回答提问时照着之前问答的样子写“答：……”，不写 <answer>（提醒了也不写）；
- picky → 只认 max_completion_tokens，不认 response_format 和 stream_options；
- chatty → 标记前后多说几句话、先写一段 <think>、整个回复包在代码块里，
  正文里有代码（<stdio.h>、a<b、$PATH）、表格里的公式带竖线（真模型会这样）。

POST /__control 改运行时行为：
{"delay": 秒, "fail": "quota"|"down"|"", "fail_after": n, "units": n,
"need_tokens": n, "reset": true}；
need_tokens：整理单元的回答要这么多 token 才写得完，请求给的输出上限不够就截断（测试“输出被截断”）；
GET /__log 看收到过哪些请求。

单独运行：python fake_llm.py --port 9398
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from PIL import Image

COLORS = {
    "红": (220, 30, 30),
    "绿": (30, 160, 60),
    "蓝": (30, 70, 220),
    "黄": (245, 215, 30),
    "黑": (0, 0, 0),
    "白": (255, 255, 255),
}
TASKS = {
    "# 任务：划分单元": "split",
    "# 任务：整理一个单元": "unit",
    "# 任务：批改一次作答": "grade",
    "# 任务：换一道同类题": "variant",
    "# 任务：回答学生的提问": "ask",
    "连接测试": "probe",
}


def tokens(text: str) -> int:
    return max(1, len(text) // 2)


def nearest_color(pixel: tuple[int, ...]) -> str:
    def distance(name: str) -> int:
        return sum((a - b) ** 2 for a, b in zip(COLORS[name], pixel[:3], strict=True))

    return min(COLORS, key=distance)


class Parsed:
    """把两种协议的请求读成同一个样子。"""

    def __init__(self, protocol: str, body: dict[str, Any]) -> None:
        self.protocol = protocol
        self.model = str(body.get("model", ""))
        self.stream = bool(body.get("stream"))
        self.body = body
        self.system = ""
        self.texts: list[str] = []
        self.images: list[bytes] = []
        self.cache_prefixes: list[str] = []  # 每个缓存标记之前的全部内容
        seen = ""
        if protocol == "anthropic":
            system = body.get("system") or []
            if isinstance(system, str):
                system = [{"type": "text", "text": system}]
            for block in system:
                self.system += block.get("text", "") + "\n\n"
                seen += block.get("text", "")
                if block.get("cache_control"):
                    self.cache_prefixes.append(seen)
            for message in body.get("messages") or []:
                content = message.get("content")
                if isinstance(content, str):
                    content = [{"type": "text", "text": content}]
                for block in content or []:
                    if block.get("type") == "text":
                        self.texts.append(block["text"])
                        seen += block["text"]
                    elif block.get("type") == "image":
                        data = base64.b64decode(block["source"]["data"])
                        self.images.append(data)
                        seen += hashlib.sha256(data).hexdigest()
                    if block.get("cache_control"):
                        self.cache_prefixes.append(seen)
        else:
            for message in body.get("messages") or []:
                content = message.get("content")
                if message.get("role") == "system":
                    self.system += content if isinstance(content, str) else ""
                    continue
                if isinstance(content, str):
                    content = [{"type": "text", "text": content}]
                for block in content or []:
                    if block.get("type") == "text":
                        self.texts.append(block["text"])
                    elif block.get("type") == "image_url":
                        url = block["image_url"]["url"]
                        self.images.append(base64.b64decode(url.split(",", 1)[1]))
        # 请求最后那句“按格式回复”的提醒、上一次不符合格式的说明：单独记下，不算在内容里
        self.reminded = any(t.startswith(REMINDER) for t in self.texts)
        self.corrected = any(t.startswith(CORRECTION) for t in self.texts)
        self.texts = [t for t in self.texts if not t.startswith((REMINDER, CORRECTION))]
        self.user = "\n\n".join(self.texts)
        self.task = next((name for mark, name in TASKS.items() if mark in self.system), "other")

    @property
    def effort(self) -> bool:
        if self.protocol == "anthropic":
            return "thinking" in self.body or "output_config" in self.body
        return "reasoning_effort" in self.body


# ---------- 各类任务的回复（标记的写法见 prompts/） ----------

REMINDER = "按任务说明里「输出」的格式回复"
CORRECTION = "你上一次的回复不符合格式"


def tag(name: str, content: str, **attrs: str | None) -> str:
    head = "".join(f' {key}="{value}"' for key, value in attrs.items() if value)
    return f"<{name}{head}>\n{content}\n</{name}>"


def answer_probe(request: Parsed) -> str:
    if request.images:
        picture = Image.open(io.BytesIO(request.images[0])).convert("RGB")
        width, height = picture.size
        left = nearest_color(picture.getpixel((width // 4, height // 2)))  # type: ignore[arg-type]
        right = nearest_color(picture.getpixel((width * 3 // 4, height // 2)))  # type: ignore[arg-type]
        return f"<left>{left}</left><right>{right}</right>"
    return "<ok>yes</ok>"


def answer_split(request: Parsed, unit_count: int, short: bool = False) -> str:
    transcript = request.user.split("## 字幕", 1)[-1].split("## 本课程已有的方法名", 1)[0]
    times = re.findall(r"^\[(\d+:\d{2}:\d{2})\]", transcript, flags=re.MULTILINE)
    known = request.user.split("## 本课程已有的方法名", 1)[-1]
    reuse = re.findall(r"方法[甲乙丙丁]", known)
    count = max(1, min(unit_count, len(times) // 2 or 1))
    size = len(times) // count
    if short and "只盖住了" not in known:
        count = 1  # 写到一半就停了：只有开头一小段
        times = times[: max(2, len(times) // 6)]
        size = len(times)
    parts = [
        "<lesson_title>模型起的课时标题</lesson_title>",
        "<lesson_summary>这节课讲三部分，第甲部分是重点，第乙部分了解即可。</lesson_summary>",
    ]
    levels = {0: "重点", 1: "了解"}
    for index in range(count):
        first = index * size
        last = len(times) - 1 if index == count - 1 else first + size - 1
        name = "甲乙丙丁戊己庚辛"[index % 8]
        method = reuse[index] if index < len(reuse) else f"方法{name}"
        fields = [
            f"<heading>第{name}部分</heading>",
            f"<goal>学会第{name}部分讲的方法</goal>",
            f"<method>{method}</method>",
            f"<keywords>关键词{name}、换元、积分</keywords>",
        ]
        level = levels.get(index, "一般")
        unit = tag("unit", "\n".join(fields), start=times[first], end=times[last], importance=level)
        parts.append(unit)
    return "\n\n".join(parts)


CHATTY_CODE = '```c\n#include <stdio.h>\nif (a<b && $PATH) printf("%d\\n", x);\n```'
CHATTY_TABLE = "| 结构 | 空间 |\n|---|---|\n| 邻接矩阵 | $O(|V|^2)$ |"


def answer_unit(request: Parsed, chatty: bool) -> str:
    match = re.search(r"第 (\d+) 单元：(.+)", request.user)
    index, title = (match.group(1), match.group(2).strip()) if match else ("1", "单元")
    section = request.user.split("## 这个单元的字幕", 1)[-1]
    times = re.findall(r"^\[(\d+:\d{2}:\d{2})\]", section, flags=re.MULTILINE)
    first = times[0] if times else None
    later = times[len(times) // 2] if times else None
    pictures = f"（看了 {len(request.images)} 张截图）" if request.images else ""
    pages = "（参考了教材页）" if "## 教材里相关的页" in request.user else ""
    term = '<term name="原函数">导数等于被积函数的那个函数，例如 $x^2$ 是 $2x$ 的原函数。</term>'
    explain = [
        tag(
            "explain",
            f"<heading>{title}的要点</heading>\n"
            f"这是{title}的第一块讲解{pictures}{pages}：$\\frac{{1}}{{2}}\\theta^2$。"
            + (f"\n\n{CHATTY_CODE}\n\n{CHATTY_TABLE}" if chatty else "")
            + "\n<detail>\n推导：对 $\\theta^2$ 求导再除以 2。\n</detail>",
            source=first,
        ),
        tag(
            "explain",
            "<heading>补充结论</heading>\n$$\\int_a^b f(x)\\,dx = F(b) - F(a)$$",
            source="9:59:59",  # 故意给一个不在这个单元里的时间：应当被丢掉
        ),
    ]
    remember = [
        "<remember>先找原函数，再代上下限。</remember>",
        "<remember>上限减下限。</remember>",
    ]
    points = [
        tag("point", f"{title}这类题每年都考。", label="考点", source=later),
        tag("point", "“上减下，别代反”。", label="口诀"),
    ]
    skip = "<skip>反常积分的部分了解即可。</skip>"
    steps = [
        tag("step", "幂函数的原函数次数加一。", label="找原函数"),
        tag("step", "上限减下限，得到结果。", label="代入"),
    ]
    example = tag(
        "example",
        f"<heading>例：计算 $\\int_0^1 x^{index}\\,dx$</heading>\n" + "\n".join(steps),
        source=later,
    )
    practice = make_practice(
        f"计算 $\\int_0^2 x^{index}\\,dx$（{title}）",
        "先求原函数，再代入上下限。",
        "1. 求出原函数\n2. 代入上下限\n3. 结果正确",
        ["想想幂函数的原函数。", "原函数的次数比被积函数高一次。"],
    )
    text = "\n\n".join([term, *explain, *remember, *points, skip, example, practice])
    if chatty:
        text = (
            "<think>先想想 <explain> 怎么写</think>\n好的，下面是整理结果：\n"
            f"```xml\n{text}\n```\n以上。"
        )
    return text


def make_practice(prompt: str, solution: str, rubric: str, hints: list[str]) -> str:
    fields = [
        tag("prompt", prompt),
        tag("solution", solution),
        tag("rubric", rubric),
        *(f"<hint>{hint}</hint>" for hint in hints),
    ]
    return tag("practice", "\n".join(fields))


def answer_grade(request: Parsed) -> str:
    answer = request.user.split("## 学生的作答", 1)[-1]
    if "看不清" in answer:
        verdict, comment, step = "unreadable", "第 2 步看不清，请重拍。", ""
    elif "错" in answer:
        verdict, comment, step = "wrong", "方法不对：你把上下限代反了。", "回看知识点，再算一遍。"
    elif "半" in answer or request.images:
        verdict = "partial"
        comment = f"方法对，最后一步算错了（看了 {len(request.images)} 张图）。"
        step = "把最后一步重算一遍。"
    else:
        verdict, comment, step = "correct", "方法和结果都对。", ""
    parts = [f"<verdict>{verdict}</verdict>", f"<comment>{comment}</comment>"]
    if step:
        parts.append(f"<next_step>{step}</next_step>")
    # 接着上一次改的：说改得怎样，并把上一次的判定说回去（测试据此确认上一次也发过来了）
    previous = request.user.split("## 学生上一次的作答（", 1)
    if len(previous) == 2:
        before = previous[1].split("）", 1)[0]
        seen = "，看过当时的评价" if "当时的评价：" in previous[1] else ""
        change = "修改正确" if verdict == "correct" else "修改有误"
        parts.append(f"<change>{change}（上一次{before}{seen}）</change>")
    return "\n".join(parts)


def answer_ask(request: Parsed) -> str:
    """把选中的内容和问题原样说回去，测试据此确认发过来的是什么；追问时说一句“接着上面说”。"""
    quote = request.user.split("## 学生选中的内容", 1)[-1].split("## 学生的问题", 1)[0].strip()
    question = request.user.split("## 学生的问题", 1)[-1].strip()
    follow = "接着上面说，" if "## 之前在这个单元的问答" in request.user else ""
    has_transcript = "## 老师讲这个单元时的字幕" in request.user
    short = quote[:30]
    if short.count("$") % 2:  # 别把公式截成一半，不然后面的字都会被当成公式
        short = short[: short.rindex("$")]
    answer = f"{follow}关于「{short}」：{question}——举个例子，$x^2$ 在 $x=3$ 时是 $9$。"
    if has_transcript:
        answer += "（看过字幕）"
    return tag("answer", answer)


def answer_variant(request: Parsed) -> str:
    # 没有原题（给还没有练习的单元出第一道）时，发来的是单元的知识点和例题
    first = any("## 老师讲过的例题" in text for text in request.texts)
    return make_practice(
        ("做一题" if first else "换一道") + "：计算 $\\int_1^3 2x\\,dx$",
        "原函数是 $x^2$，结果是 $8$。",
        "1. 求出原函数\n2. 代入上下限\n3. 结果为 8",
        ["还是找原函数。", "$2x$ 的原函数是 $x^2$。"],
    )


# ---------- 服务 ----------


class FakeLlm:
    def __init__(self, port: int = 0) -> None:
        self.log: list[dict[str, Any]] = []
        self.cache: set[str] = set()
        self.control: dict[str, Any] = {"delay": 0.0, "fail": "", "fail_after": 0, "units": 3}
        self.lock = threading.Lock()
        self.active = 0
        fake = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format: str, *args: Any) -> None:
                pass

            def do_GET(self) -> None:
                if self.path == "/__log":
                    fake.send_json(self, 200, fake.log)
                else:
                    fake.send_json(self, 404, {"error": "not found"})

            def do_POST(self) -> None:
                length = int(self.headers.get("content-length") or 0)
                body = json.loads(self.rfile.read(length) or b"{}")
                if self.path == "/__control":
                    with fake.lock:
                        fake.control.update(body)
                        if body.get("reset"):
                            fake.log.clear()
                            fake.cache.clear()
                    fake.send_json(self, 200, fake.control)
                elif self.path == "/v1/messages":
                    fake.handle(self, Parsed("anthropic", body))
                elif self.path == "/v1/chat/completions":
                    fake.handle(self, Parsed("openai", body))
                else:
                    fake.send_json(self, 404, {"error": "not found"})

        class Server(ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, request: Any, client_address: Any) -> None:
                pass  # 对方收完就断开连接，不算错误

        self.server = Server(("127.0.0.1", port), Handler)
        self.thread: threading.Thread | None = None

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def start(self) -> FakeLlm:
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    # ----- 回应 -----

    def send_json(self, handler: BaseHTTPRequestHandler, status: int, payload: Any) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode()
        handler.send_response(status)
        handler.send_header("content-type", "application/json")
        handler.send_header("content-length", str(len(data)))
        handler.end_headers()
        handler.wfile.write(data)

    def fail(
        self, handler: BaseHTTPRequestHandler, request: Parsed, status: int, kind: str, text: str
    ) -> None:
        self.record(request, status=status)
        if request.protocol == "anthropic":
            payload = {"type": "error", "error": {"type": kind, "message": text}}
        else:
            payload = {"error": {"message": text, "type": kind, "code": kind}}
        self.send_json(handler, status, payload)

    def record(self, request: Parsed, status: int = 200, **extra: Any) -> None:
        with self.lock:
            self.log.append(
                {
                    "protocol": request.protocol,
                    "model": request.model,
                    "task": request.task,
                    "status": status,
                    "images": len(request.images),
                    "cache_marks": len(request.cache_prefixes),
                    "effort": request.effort,
                    "parallel": self.active,
                    "reminded": request.reminded,
                    "corrected": request.corrected,
                    **extra,
                }
            )

    def handle(self, handler: BaseHTTPRequestHandler, request: Parsed) -> None:
        with self.lock:
            self.active += 1
        try:
            self.respond(handler, request)
        finally:
            with self.lock:
                self.active -= 1

    def respond(self, handler: BaseHTTPRequestHandler, request: Parsed) -> None:
        model = request.model
        anthropic = request.protocol == "anthropic"
        key = (
            handler.headers.get("x-api-key", "")
            if anthropic
            else handler.headers.get("authorization", "").removeprefix("Bearer ")
        )
        if ("openai-only" in model and anthropic) or ("anthropic-only" in model and not anthropic):
            self.send_json(handler, 404, {"error": "not found"})
            return
        if key == "bad-key":
            self.fail(handler, request, 401, "authentication_error", "invalid api key")
            return
        if key == "no-quota":
            self.fail(handler, request, 429, "rate_limit_error", "rate limit exceeded")
            return
        if model.startswith("missing"):
            self.fail(handler, request, 404, "not_found_error", f"model: {model} not found")
            return
        if "noeffort" in model and request.effort:
            self.fail(handler, request, 400, "invalid_request_error", "effort is not supported")
            return
        if "noimage" in model and request.images:
            self.fail(handler, request, 400, "invalid_request_error", "image input not supported")
            return
        if "picky" in model and not anthropic:
            body = request.body
            if "max_tokens" in body:
                text = "Unsupported parameter: 'max_tokens'. Use 'max_completion_tokens' instead."
                self.fail(handler, request, 400, "invalid_request_error", text)
                return
            for name in ("response_format", "stream_options"):
                if name in body:
                    text = f"Unrecognized request argument supplied: {name}"
                    self.fail(handler, request, 400, "invalid_request_error", text)
                    return
        with self.lock:
            failing = self.control["fail"] if self.control["fail_after"] <= 0 else ""
            if self.control["fail"] and request.task != "probe":
                self.control["fail_after"] -= 1
            delay = float(self.control["delay"])
            unit_count = int(self.control["units"])
        if failing and request.task != "probe":
            if failing == "quota":
                self.fail(handler, request, 429, "rate_limit_error", "rate limit exceeded")
            else:
                self.fail(handler, request, 503, "api_error", "service unavailable")
            return
        if delay and request.task != "probe":
            time.sleep(delay)

        working = request.task != "probe"
        if "flaky" in model and working:
            self.fail(handler, request, 503, "api_error", "service unavailable")
            return
        if "lockedout" in model and working:  # 中转只放官方客户端进来：测试连接能过，干活时 403
            text = "This account only allows Codex official clients"
            self.fail(handler, request, 403, "forbidden_error", text)
            return
        if "noformat" in model or ("badformat" in model and working):
            text = "好的，我来回答这个问题。"
        elif "forgetful" in model and working and not request.corrected:
            text = "我先说说思路，格式稍后补上。"
        elif "plain" in model and request.task == "ask":
            tagged = answer_ask(request)
            text = "答：" + tagged.removeprefix("<answer>\n").removesuffix("\n</answer>")
        elif request.task == "probe":
            text = answer_probe(request)
        elif request.task == "split":
            text = answer_split(request, unit_count, "shortsplit" in model)
        elif request.task == "unit":
            text = answer_unit(request, "chatty" in model)
        elif request.task == "grade":
            text = answer_grade(request)
        elif request.task == "variant":
            text = answer_variant(request)
        elif request.task == "ask":
            text = answer_ask(request)
        else:
            text = ""

        # 回答要 need_tokens 才写得完：请求给的输出上限不够，就只写一半、报“到上限了”
        need = int(self.control.get("need_tokens", 0))
        cap = int(request.body.get("max_tokens") or request.body.get("max_completion_tokens") or 0)
        cut = bool(need and request.task == "unit" and cap and cap < need)
        if cut:
            text = text[: len(text) // 2]

        total = tokens(request.system) + sum(tokens(t) for t in request.texts)
        total += 1000 * len(request.images)
        read = write = 0
        with self.lock:
            if anthropic:
                hits = [p for p in request.cache_prefixes if p in self.cache]
                if hits:
                    read = tokens(max(hits, key=len))
                longest = max(request.cache_prefixes, key=len, default="")
                if longest and longest not in self.cache:
                    write = tokens(longest) - read
                self.cache.update(request.cache_prefixes)
            elif request.system in self.cache:
                read = tokens(request.system)  # 相同的开头自动缓存
            else:
                self.cache.add(request.system)
        fresh = max(0, total - read - write)
        output = tokens(text)
        self.record(request, read=read, write=write, max_tokens=cap, cut=cut)
        if anthropic:
            self.send_anthropic(handler, request, text, fresh, write, read, output, cut)
        else:
            self.send_openai(handler, request, text, total, read, output, cut)

    def send_events(self, handler: BaseHTTPRequestHandler, events: list[str]) -> None:
        handler.send_response(200)
        handler.send_header("content-type", "text/event-stream")
        handler.send_header("cache-control", "no-cache")
        handler.send_header("connection", "close")
        handler.end_headers()
        for event in events:
            handler.wfile.write(event.encode())
            handler.wfile.flush()
        handler.close_connection = True

    def send_anthropic(
        self,
        handler: BaseHTTPRequestHandler,
        request: Parsed,
        text: str,
        fresh: int,
        write: int,
        read: int,
        output: int,
        cut: bool = False,
    ) -> None:
        stop = "max_tokens" if cut else "end_turn"
        usage = {
            "input_tokens": fresh,
            "cache_creation_input_tokens": write,
            "cache_read_input_tokens": read,
            "output_tokens": output,
        }
        message = {
            "id": "msg_fake",
            "type": "message",
            "role": "assistant",
            "model": request.model,
            "content": [{"type": "text", "text": text}],
            "stop_reason": stop,
            "stop_sequence": None,
            "usage": usage,
        }
        if not request.stream:
            self.send_json(handler, 200, message)
            return

        def event(name: str, data: dict[str, Any]) -> str:
            payload = json.dumps({"type": name, **data}, ensure_ascii=False)
            return f"event: {name}\ndata: {payload}\n\n"

        start = {
            **message,
            "content": [],
            "stop_reason": None,
            "usage": {**usage, "output_tokens": 0},
        }
        half = len(text) // 2
        events = [
            event("message_start", {"message": start}),
            event(
                "content_block_start", {"index": 0, "content_block": {"type": "text", "text": ""}}
            ),
        ]
        for piece in (text[:half], text[half:]):
            delta = {"type": "text_delta", "text": piece}
            events.append(event("content_block_delta", {"index": 0, "delta": delta}))
        events += [
            event("content_block_stop", {"index": 0}),
            event(
                "message_delta",
                {
                    "delta": {"stop_reason": stop, "stop_sequence": None},
                    "usage": {"output_tokens": output},
                },
            ),
            event("message_stop", {}),
        ]
        self.send_events(handler, events)

    def send_openai(
        self,
        handler: BaseHTTPRequestHandler,
        request: Parsed,
        text: str,
        prompt: int,
        read: int,
        output: int,
        cut: bool = False,
    ) -> None:
        finish = "length" if cut else "stop"
        usage = {
            "prompt_tokens": prompt,
            "completion_tokens": output,
            "total_tokens": prompt + output,
            "prompt_tokens_details": {"cached_tokens": read},
        }
        base = {"id": "chatcmpl-fake", "created": int(time.time()), "model": request.model}
        if not request.stream:
            choice = {
                "index": 0,
                "message": {"role": "assistant", "content": text},
                "finish_reason": finish,
            }
            payload = {**base, "object": "chat.completion", "choices": [choice], "usage": usage}
            self.send_json(handler, 200, payload)
            return

        def chunk(delta: dict[str, Any], finish: str | None, **extra: Any) -> str:
            choices = [{"index": 0, "delta": delta, "finish_reason": finish}]
            payload = {**base, "object": "chat.completion.chunk", "choices": choices, **extra}
            return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

        half = len(text) // 2
        events = [
            chunk({"role": "assistant", "content": text[:half]}, None),
            chunk({"content": text[half:]}, None),
            chunk({}, finish),
        ]
        if (request.body.get("stream_options") or {}).get("include_usage"):
            tail = {**base, "object": "chat.completion.chunk", "choices": [], "usage": usage}
            events.append(f"data: {json.dumps(tail, ensure_ascii=False)}\n\n")
        events.append("data: [DONE]\n\n")
        self.send_events(handler, events)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=9398)
    args = parser.parse_args()
    fake = FakeLlm(args.port)
    print(f"假模型服务在 {fake.url}", flush=True)
    fake.server.serve_forever()


if __name__ == "__main__":
    main()
