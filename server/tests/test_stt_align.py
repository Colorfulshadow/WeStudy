"""语音识别子进程里切字幕的规则（runtimes/stt/westudy_stt/align.py，只用标准库）。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "runtimes" / "stt"))

from westudy_stt.align import cut_subtitles, timed_tokens  # noqa: E402


def document(raw: str, punctuated: str, step: int = 300) -> dict[str, object]:
    tokens = raw.split()
    return {
        "raw_text": raw,
        "text": punctuated,
        "timestamp": [[i * step, i * step + step - 50] for i in range(len(tokens))],
    }


def texts(doc: dict[str, object]) -> list[str]:
    return [item["text"] for item in cut_subtitles(timed_tokens(doc))]


def test_english_words_keep_spaces_case_and_sentence_breaks() -> None:
    doc = document(
        "these are delegation which asks when should humans do work and when should ai",
        " These are delegation, which asks when should humans do work? And when should AI.",
    )
    assert texts(doc) == [
        "These are delegation, which asks when should humans do work?",
        "And when should AI.",
    ]


def test_english_period_ends_a_subtitle() -> None:
    doc = document("closely in brief these are", "closely in brief. These are")
    assert texts(doc) == ["closely in brief.", "These are"]


def test_chinese_stays_tight_and_mixed_text_has_no_extra_spaces() -> None:
    doc = document("我 们 用 AI 工 具 写 代 码", "我们用AI工具写代码。")
    assert texts(doc) == ["我们用AI工具写代码。"]


def test_long_english_breaks_between_words() -> None:
    words = " ".join(f"word{i}" for i in range(30))
    for line in texts(document(words, words, step=200)):
        assert all(part.startswith("word") for part in line.split(" "))
        assert len(line) <= 70
