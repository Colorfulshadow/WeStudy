"""把识别出的字（带时间）切成字幕。

规则沿用旧系统里验证过的做法：
- SeACo 的时间戳属于没有标点的原始字；CT-Punc 加的标点按字对齐回原始字上，不用带标点的文本去套时间戳（会越套越偏）。
- 句号、问号、叹号处断；停顿超过 0.8 秒处断；逗号处在够长时断；
  一条字幕最多 30 个字、8 秒，超了就在最近的词边界断（jieba 分词，热词不拆开）。
- 英语每个单词是一个“字”：单词之间补空格，大小写跟带标点的文本走，两个英文字母算一个字宽。

只用标准库；jieba 没装时每个字后面都算词边界。
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any

PUNCTUATION = frozenset("，。！？；：、,.!?;:…")
STRONG = frozenset("。！？.!?")
SOFT = frozenset("，；：、,;:")

MAX_CHARS = 30
MAX_SECONDS = 8.0
GAP_SECONDS = 0.8

# (整段文字, 热词) → 这段文字里每个词结束的位置
WordEnds = Callable[[str, str], set[int]]


class AlignmentError(RuntimeError):
    """原始字和时间戳对不上，这一窗的结果没法定时。"""


@dataclass(frozen=True)
class Token:
    start_ms: int
    end_ms: int
    lexical: str  # 原始字
    text: str  # 原始字（大小写按带标点的文本）+ 跟在后面的标点


def _plain(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


LATIN_WORD = re.compile(r"[A-Za-z0-9'][A-Za-z0-9'\-]*")


def is_latin_word(token: str) -> bool:
    return LATIN_WORD.fullmatch(token) is not None


def _spaced(previous: Token, token: Token) -> bool:
    return is_latin_word(previous.lexical) and is_latin_word(token.lexical)


def join_tokens(tokens: Sequence[Token]) -> str:
    """拼成一条字幕：相邻两个英文单词之间补一个空格，中文照旧紧挨着。"""
    parts: list[str] = []
    for index, token in enumerate(tokens):
        if index and _spaced(tokens[index - 1], token):
            parts.append(" ")
        parts.append(token.text)
    return _plain("".join(parts))


def text_width(text: str) -> float:
    """字幕的宽度，按汉字算：英文字母、数字和空格各算半个。"""
    return sum(0.5 if char.isascii() and (char.isalnum() or char == " ") else 1 for char in text)


def _fold(char: str) -> str:
    lower = char.lower()
    return lower if len(lower) == 1 else char  # 少数字母变小写后不止一个字符，会打乱位置


def punctuate(raw_tokens: list[str], punctuated: str) -> list[str]:
    """每个原始字加上带标点文本里的大小写和跟在它后面的标点。对不齐（不到 90%）就原样返回。"""
    raw_chars: list[str] = []
    char_token: list[int] = []
    for index, token in enumerate(raw_tokens):
        for char in token:
            if not char.isspace():
                raw_chars.append(char)
                char_token.append(index)

    plain_chars: list[str] = []
    marks_after: dict[int, str] = {}
    for char in punctuated:
        if char.isspace():
            continue
        if char in PUNCTUATION:
            if plain_chars:
                at = len(plain_chars) - 1
                marks_after[at] = marks_after.get(at, "") + char
            continue
        plain_chars.append(char)
    if not raw_chars or not plain_chars:
        return list(raw_tokens)

    # 标点模型会把句首的英文单词改成大写，比较时不分大小写
    raw_surface = "".join(map(_fold, raw_chars))
    plain_surface = "".join(map(_fold, plain_chars))
    if raw_surface == plain_surface:
        plain_to_raw = {i: i for i in range(len(raw_chars))}
    else:
        matcher = SequenceMatcher(None, plain_surface, raw_surface, autojunk=False)
        plain_to_raw = {}
        for block in matcher.get_matching_blocks():
            for offset in range(block.size):
                plain_to_raw[block.a + offset] = block.b + offset
        if len(plain_to_raw) / max(len(raw_chars), len(plain_chars)) < 0.90:
            return list(raw_tokens)

    for plain_index, raw_index in plain_to_raw.items():
        raw_chars[raw_index] = plain_chars[plain_index]
    cased: list[str] = []
    cursor = 0
    for token in raw_tokens:
        size = sum(1 for char in token if not char.isspace())
        cased.append("".join(raw_chars[cursor : cursor + size]))
        cursor += size

    mapped = sorted(plain_to_raw)
    for plain_index, marks in marks_after.items():
        raw_index = plain_to_raw.get(plain_index)
        if raw_index is None:
            earlier = [i for i in mapped if i < plain_index]
            if not earlier:
                continue
            raw_index = plain_to_raw[earlier[-1]]
        cased[char_token[raw_index]] += marks
    return cased


def timed_tokens(document: dict[str, Any]) -> list[Token]:
    """把一段识别结果变成带时间的字（标点挂在前一个字上）。"""
    raw_text = str(document.get("raw_text") or "")
    raw_tokens = [token for token in raw_text.split() if token]
    timestamps = list(document.get("timestamp") or [])
    if not raw_tokens:
        return []
    if len(raw_tokens) != len(timestamps):
        compact = list(re.sub(r"\s+", "", raw_text))
        if len(compact) != len(timestamps):
            raise AlignmentError(f"字和时间戳数量不一致：{len(raw_tokens)} / {len(timestamps)}")
        raw_tokens = compact
    texts = punctuate(raw_tokens, str(document.get("text") or ""))
    tokens = []
    for token, text, stamp in zip(raw_tokens, texts, timestamps, strict=True):
        start = max(0, round(float(stamp[0])))
        end = max(start + 20, round(float(stamp[1])))
        tokens.append(Token(start, end, token, text))
    return tokens


def _safe_boundaries(tokens: Sequence[Token], hotwords: str, word_ends: WordEnds | None) -> set[int]:
    """在哪些字后面断开是安全的（一个词在那里结束）。英文单词本身就是一个词。"""
    latin = {index for index, token in enumerate(tokens) if is_latin_word(token.lexical)}
    if word_ends is not None:
        surface = "".join(token.lexical for token in tokens)
        end_to_index: dict[int, int] = {}
        cursor = 0
        for index, token in enumerate(tokens):
            cursor += len(token.lexical)
            end_to_index[cursor] = index
        ends = word_ends(surface, hotwords)
        boundaries = {index for offset, index in end_to_index.items() if offset in ends} | latin
        if boundaries:
            return boundaries
    return set(range(len(tokens)))


def cut_subtitles(
    tokens: Sequence[Token], hotwords: str = "", word_ends: WordEnds | None = None
) -> list[dict[str, Any]]:
    if not tokens:
        return []
    safe = _safe_boundaries(tokens, hotwords, word_ends)
    max_ms = int(MAX_SECONDS * 1000)
    gap_ms = int(GAP_SECONDS * 1000)
    min_clause = max(6, min(12, MAX_CHARS // 2))
    output: list[dict[str, Any]] = []
    start = 0
    while start < len(tokens):
        chosen: int | None = None
        last_safe: int | None = None
        chars = 0.0
        for index in range(start, len(tokens)):
            token = tokens[index]
            chars += text_width(token.text)
            if index > start and _spaced(tokens[index - 1], token):
                chars += text_width(" ")
            duration = token.end_ms - tokens[start].start_ms
            trailing = token.text[-1:]
            gap = tokens[index + 1].start_ms - token.end_ms if index + 1 < len(tokens) else 0
            if index in safe:
                last_safe = index
            if trailing in STRONG or gap >= gap_ms:
                chosen = index
                break
            if trailing in SOFT and (chars >= min_clause or duration >= max_ms * 0.55):
                chosen = index
                break
            if chars >= MAX_CHARS or duration >= max_ms:
                chosen = last_safe if last_safe is not None else index
                break
        if chosen is None:
            chosen = len(tokens) - 1
        group = tokens[start : chosen + 1]
        text = join_tokens(group)
        if text and any(char not in PUNCTUATION for char in text):
            output.append(
                {
                    "start_ms": group[0].start_ms,
                    "end_ms": max(group[0].start_ms + 80, group[-1].end_ms),
                    "text": text,
                }
            )
        start = chosen + 1
    return output


def jieba_word_ends() -> WordEnds | None:
    """用 jieba 找词边界；每组热词一个分词器，互不影响。"""
    try:
        import jieba
    except ImportError:
        return None
    tokenizers: dict[str, Any] = {}

    def word_ends(surface: str, hotwords: str) -> set[int]:
        tokenizer = tokenizers.get(hotwords)
        if tokenizer is None:
            tokenizer = jieba.Tokenizer()
            for word in hotwords.split():
                if len(word) > 1:
                    tokenizer.add_word(word, freq=1_000_000)
            tokenizers[hotwords] = tokenizer
        return {int(end) for _word, _start, end in tokenizer.tokenize(surface)}

    return word_ends
