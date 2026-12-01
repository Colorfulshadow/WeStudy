"""看视频也算学习：记下视频实际播放过哪几段，按看过的部分算已学（DESIGN.md 2.2“算已学的规则”）。

纯计算，不碰数据库；记录和判定在 lessons.put_progress。
"""

from __future__ import annotations

from collections.abc import Iterable

WATCHED_UNIT = 0.8  # 单元在视频里的那一段播放过八成，这个单元算已学
WATCHED_LESSON = 0.9  # 还没有单元的课（只有视频）：整节播放过九成算学完
JOIN_GAP_MS = 1000  # 两段之间空不到 1 秒的接起来
MAX_RANGES = 500  # 东一段西一段看得再碎也只留这么多段（合并后通常只有几段）


def merge_ranges(ranges: Iterable[Iterable[int]], duration_ms: int) -> list[list[int]]:
    """把播放过的几段合并成不重叠、从早到晚的几段；超出视频长度的截掉，不成段的丢掉。"""
    pairs = []
    for item in ranges:
        values = list(item)
        if len(values) != 2:
            continue
        start = max(0, int(values[0]))
        end = min(int(values[1]), duration_ms) if duration_ms else int(values[1])
        if end > start:
            pairs.append((start, end))
    merged: list[list[int]] = []
    for start, end in sorted(pairs):
        if merged and start <= merged[-1][1] + JOIN_GAP_MS:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return merged[-MAX_RANGES:]


def covered_ms(ranges: list[list[int]], start: int, end: int) -> int:
    """[start, end) 这一段里播放过多少毫秒（ranges 已经合并好）。"""
    return sum(max(0, min(b, end) - max(a, start)) for a, b in ranges)


def unit_watched(ranges: list[list[int]], start: int, end: int) -> bool:
    return end > start and covered_ms(ranges, start, end) >= WATCHED_UNIT * (end - start)


def watched_percent(ranges: list[list[int]], duration_ms: int) -> int:
    """整节课播放过百分之几（向下取整）。"""
    if not duration_ms:
        return 0
    return min(100, covered_ms(ranges, 0, duration_ms) * 100 // duration_ms)
