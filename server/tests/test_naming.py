"""自动标题和排序：和 web/src/lib/naming.test.ts 用同一组例子。

保证命令行导入和网页上传得出的标题、顺序一样。
"""

from __future__ import annotations

import pytest

from westudy.naming import AutoTitle, auto_title, auto_titles, chinese_number, upload_order


@pytest.mark.parametrize(
    ("filename", "title", "seq"),
    [
        ("01 函数与极限 1080P.mp4", "第1讲：函数与极限", 1),
        ("02 数列极限.mp4", "第2讲：数列极限", 2),
        ("第12讲 定积分的换元法.mp4", "第12讲：定积分的换元法", 12),
        ("第 12 讲：定积分的换元法.mkv", "第12讲：定积分的换元法", 12),
        ("12-分部积分法.mp4", "第12讲：分部积分法", 12),
        ("L12 Integration by parts.mp4", "第12讲：Integration by parts", 12),
        ("Lecture 12 - Integration.mp4", "第12讲：Integration", 12),
        ("高数基础 第十二讲 定积分.mp4", "第12讲：定积分", 12),
        ("[B站搬运] 03.函数极限计算 4K.mp4", "第3讲：函数极限计算", 3),
        ("线性代数强化-07.mp4", "第7讲：线性代数强化", 7),
        ("P5 矩阵的秩【完整版】.mp4", "第5讲：矩阵的秩", 5),
        ("2025-03-12 概率论 第3课.mp4", "第3讲：概率论", 3),
    ],
)
def test_numbered_titles(filename: str, title: str, seq: int) -> None:
    assert auto_title(filename) == AutoTitle(title, seq, False)


def test_names_without_a_number_are_kept() -> None:
    assert auto_title("期末串讲.mp4") == AutoTitle("期末串讲", None, False)
    assert auto_title("考研数学 1080p.mp4") == AutoTitle("考研数学", None, False)
    assert auto_title("线性代数 3 小时速成.mp4").seq is None  # 中间的数字不当序号


@pytest.mark.parametrize(
    "filename",
    ["VID_20250312_1430.mp4", "IMG_1234.MOV", "20250312.mp4", "录屏 2025-03-12 14.30.05.mp4"],
)
def test_names_that_are_only_digits_or_dates_are_weak(filename: str) -> None:
    result = auto_title(filename)
    assert result.weak and result.seq is None
    assert result.title == filename.rsplit(".", 1)[0]


def test_a_bare_number_is_a_sequence_with_a_weak_title() -> None:
    assert auto_title("08.mp4") == AutoTitle("第8讲", 8, True)


def test_shared_course_name_is_stripped() -> None:
    titles = auto_titles(["高数基础 01 函数.mp4", "高数基础 02 极限.mp4", "高数基础 10 定积分.mp4"])
    assert [t.title for t in titles] == ["第1讲：函数", "第2讲：极限", "第10讲：定积分"]
    assert [t.seq for t in titles] == [1, 2, 10]
    assert [t.title for t in auto_titles(["第1讲 函数.mp4", "第2讲 极限.mp4"])] == [
        "第1讲：函数",
        "第2讲：极限",
    ]
    assert [t.seq for t in auto_titles(["期末串讲.mp4", "期末答疑.mp4"])] == [None, None]
    # 往已有课程里加一个文件：文件名开头是课程名
    assert auto_titles(["线代强化 03 行列式的展开.mp4"], "线代强化")[0] == AutoTitle(
        "第3讲：行列式的展开", 3, False
    )
    assert auto_titles(["高等数学基础-07-导数.mp4"], "高等数学·基础")[0].title == "第7讲：导数"
    assert auto_titles(["期末答疑.mp4"], "线代强化")[0].seq is None
    # 混进一两个名字不一样的文件：其余的照样去掉课程名
    mixed = ["线代强化 01 行列式.mp4", "答疑.mp4", "线代强化 02 矩阵.mp4", "线代强化 03 向量.mp4"]
    assert [t.title for t in auto_titles(mixed)] == [
        "第1讲：行列式",
        "答疑",
        "第2讲：矩阵",
        "第3讲：向量",
    ]


def test_chinese_numbers() -> None:
    assert chinese_number("十二") == 12
    assert chinese_number("二十") == 20
    assert chinese_number("一百零三") == 103
    assert chinese_number("7") == 7
    assert chinese_number("甲") is None


def test_order_numbers_by_value_and_the_rest_by_time() -> None:
    files = [
        ("10 定积分.mp4", 5),
        ("答疑.mp4", 9),
        ("2 极限.mp4", 7),
        ("开班说明.mp4", 1),
        ("1 函数.mp4", 8),
    ]
    ordered = sorted(files, key=lambda f: upload_order(auto_title(f[0]).seq, f[1], f[0]))
    assert [name for name, _ in ordered] == [
        "1 函数.mp4",
        "2 极限.mp4",
        "10 定积分.mp4",
        "开班说明.mp4",
        "答疑.mp4",
    ]
