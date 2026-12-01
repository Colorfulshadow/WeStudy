"""自动标题和自动排序（DESIGN.md 2.1）：命令行批量导入用。

规则和网页上传面板里的一模一样（web/src/lib/naming.ts），两边各有一份测试、用同一组例子。不调用模型。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_CN_DIGITS = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5}
_CN_DIGITS |= {"六": 6, "七": 7, "八": 8, "九": 9}


@dataclass(frozen=True)
class AutoTitle:
    title: str
    seq: int | None  # 文件名里认出的序号
    weak: bool  # 文件名只剩数字或日期：先用它，整理时让模型给一个标题


def chinese_number(text: str) -> int | None:
    """“十二”“二十”“一百零三”→ 数字；认不出返回 None。"""
    if re.fullmatch(r"[0-9]+", text):
        return int(text)
    total = current = 0
    for char in text:
        if char in _CN_DIGITS:
            current = _CN_DIGITS[char]
        elif char == "十":
            total += (current or 1) * 10
            current = 0
        elif char == "百":
            total += (current or 1) * 100
            current = 0
        else:
            return None
    return total + current


_EXTENSION = re.compile(r"\.[A-Za-z0-9]{2,5}$")
_BRACKETS = re.compile(r"[\[【][^\]】]*[\]】]")
_RESOLUTION = re.compile(
    r"(?<![A-Za-z0-9])(?:[0-9]{3,4}[pP]|[248][kK]|[0-9]{3,4}[xX×][0-9]{3,4}"
    r"|[hH]\.?26[45]|HEVC|AVC|AAC)(?![A-Za-z0-9])"
)
_DATE = re.compile(
    r"(?<![0-9])(?:19|20)[0-9]{2}[-._年]?(?:0?[1-9]|1[0-2])[-._月]?"
    r"(?:0?[1-9]|[12][0-9]|3[01])日?(?![0-9])"
)
_CAMERA_PREFIX = re.compile(
    r"^(?:VID|IMG|MOV|MVI|DSC|REC|PXL|video|record(?:ing)?"
    r"|screen[ _-]?record(?:ing)?|录屏|屏幕录制|录制)",
    re.IGNORECASE,
)
_NUMERAL = r"[0-9]{1,3}|[零一二两三四五六七八九十百]{1,5}"
# “第12讲”“第 12 课”“第十二节”
_ORDINAL = re.compile(rf"第\s*({_NUMERAL})\s*[讲課课节節集章回期次]")
# 开头的 “12-”“12.”“L12”“Lecture 12”“P12”“EP12”
_LEADING = re.compile(
    r"^(?:lecture|lesson|lec|ep|[lp])?\s*0*([0-9]{1,3})(?=$|[\s\-–—_.、:：)）])", re.IGNORECASE
)
# 结尾的 “-12”“_12”“ 12”
_TRAILING = re.compile(r"[\s\-–—_]0*([0-9]{1,3})$")
_EDGES = re.compile(r"^[\s\-–—_.、:：·|()（）]+|[\s\-–—_.、:：·|(（]+$")


def _tidy(text: str) -> str:
    return _EDGES.sub("", re.sub(r"[_\s]+", " ", text)).strip()


def stem_of(filename: str) -> str:
    return _EXTENSION.sub("", filename)


def _numbered(seq: int | None, before: str, after: str) -> AutoTitle:
    # 序号后面有内容就用后面的（前面多半是课程名）；没有就用前面的
    topic = after or before
    if seq is None:
        return AutoTitle(topic, None, False)
    return AutoTitle(f"第{seq}讲：{topic}" if topic else f"第{seq}讲", seq, False)


def auto_title(filename: str) -> AutoTitle:
    """01 函数与极限 1080P.mp4 → 第1讲：函数与极限"""
    stem = stem_of(filename)

    # 去掉相机 / 录屏前缀和分隔符以后只剩数字：这个名字说明不了内容
    bare = re.sub(r"[\s\-_.:：()（）]+", "", _CAMERA_PREFIX.sub("", stem))
    if re.fullmatch(r"[0-9]*", bare):
        short = re.fullmatch(r"0*([0-9]{1,3})", stem.strip())
        if short:
            return AutoTitle(f"第{int(short[1])}讲", int(short[1]), True)
        return AutoTitle(stem, None, True)

    rest = _tidy(_DATE.sub(" ", _RESOLUTION.sub(" ", _BRACKETS.sub(" ", stem))))
    ordinal = _ORDINAL.search(rest)
    if ordinal:
        before = _tidy(rest[: ordinal.start()])
        return _numbered(chinese_number(ordinal[1]), before, _tidy(rest[ordinal.end() :]))
    leading = _LEADING.search(rest)
    if leading:
        return _numbered(int(leading[1]), "", _tidy(rest[leading.end() :]))
    trailing = _TRAILING.search(rest)
    if trailing:
        return _numbered(int(trailing[1]), _tidy(rest[: trailing.start()]), "")
    return AutoTitle(rest or stem, None, False)


def _pair_prefix(a: str, b: str) -> str:
    """两个名字开头相同的部分（多半是课程名），停在数字前面。"""
    length = 0
    while length < len(a) and length < len(b) and a[length] == b[length]:
        length += 1
    return re.sub(r"(?:第\s*)?[0-9零一二两三四五六七八九十百]*$", "", a[:length])


def _shared_prefix(stems: list[str]) -> str:
    """一批文件名里大多数（至少一半）开头相同的部分。混进一两个名字不一样的不影响。"""
    if len(stems) < 2:
        return ""
    candidates = {
        prefix
        for i, a in enumerate(stems)
        for b in stems[i + 1 :]
        if (prefix := _pair_prefix(a, b)).strip()
    }
    best, best_count = "", 0
    for prefix in candidates:
        count = sum(1 for stem in stems if stem.startswith(prefix))
        # 用它开头的文件最多的那个；一样多时取更长的（再一样就按字典序，保证结果确定）
        if (count, len(prefix), prefix) > (best_count, len(best), best):
            best, best_count = prefix, count
    return best if best_count >= 2 and best_count * 2 >= len(stems) else ""


def _course_name_length(stem: str, course_name: str) -> int:
    """文件名开头是课程名（中间的空格、间隔号可有可无）时，课程名占了多少个字符；不是就返回 0。"""
    chars = list(re.sub(r"[\s·・\-_]+", "", course_name))
    if len(chars) < 2:
        return 0
    pattern = r"[\s·・\-_]*".join(re.escape(char) for char in chars)
    match = re.match(pattern, stem, re.IGNORECASE)
    return match.end() if match else 0


def auto_titles(filenames: list[str], course_name: str = "") -> list[AutoTitle]:
    """一批文件一起起名：单看认不出序号时，去掉开头的课程名再认一次。"""
    prefix = _shared_prefix([stem_of(name) for name in filenames])
    titles = []
    for filename in filenames:
        own = auto_title(filename)
        if own.seq is not None or own.weak:
            titles.append(own)
            continue
        if prefix and filename.startswith(prefix):
            skip = len(prefix)
        else:
            skip = _course_name_length(stem_of(filename), course_name)
        if not skip:
            titles.append(own)
            continue
        without = auto_title(filename[skip:])
        titles.append(without if without.seq is not None and not without.weak else own)
    return titles


def _natural(name: str) -> list[tuple[int, int, str]]:
    """文件名里的数字按大小比（2 在 10 前面）。"""
    return [
        (0, int(part), "") if part.isdigit() else (1, 0, part)
        for part in re.split(r"([0-9]+)", name)
    ]


def upload_order(seq: int | None, modified_ms: int, name: str) -> tuple[object, ...]:
    """排序用的键：有序号的按序号排在前面；没有序号的按文件修改时间排在后面。"""
    if seq is not None:
        return (0, seq, _natural(name))
    return (1, modified_ms, _natural(name))
