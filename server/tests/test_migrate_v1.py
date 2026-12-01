"""旧数据迁移里的格式转换（不需要旧数据库的部分）。

完整的迁移是对着真实的旧库走查的，见 docs/walkthrough.md。
"""

from __future__ import annotations

from typing import Any

from westudy.migrate_v1 import Report, convert_units, method_points, practice_fields, tidy_text

# 字幕序号 → （起，止）毫秒
SEGMENTS = {seq: (seq * 1000, seq * 1000 + 900) for seq in range(100)}


def document() -> dict[str, Any]:
    """一份旧的整理结果（按旧库里真实数据的形状缩小的）。"""
    return {
        "units": [
            {
                "id": "U002",
                "title": "含变限积分的极限",
                "goal": "会对变限积分求导",
                "knowledge_ids": ["U002:K1"],
                "example_ids": ["U002:E1"],
                "method_ids": ["U002:M1"],
                "supplementary_ids": ["U002:K9"],  # 指向不存在的条目：忽略
            },
            {
                "id": "U001",
                "title": "冲刺导览",
                "goal": "",
                "knowledge_ids": ["U001:K1"],
                "example_ids": [],
                "method_ids": [],
                "supplementary_ids": [],
            },
            {"id": "U003", "title": "对不上字幕的单元", "knowledge_ids": [], "method_ids": []},
        ],
        "knowledge_items": [
            {
                "id": "U001:K1",
                "title": "两类考法",
                "content_md": "正文一",
                "source_ranges": [[3, 9]],
            },
            {
                "id": "U002:K1",
                "title": "变限积分求导",
                "content_md": "正文 $x^2$",
                "source_ranges": [[14, 20], [12, 13]],
            },
        ],
        "teacher_examples": [
            {
                "id": "U002:E1",
                "title": "例一",
                "content_md": "**题目**……",
                "source_ranges": [[30, 40]],
                "demonstration_extent": "framework",
            }
        ],
        "methods": [
            {
                "id": "U002:M1",
                "title": "先化分母，再求导",
                "steps": ["判断未定式", "对变限积分求导"],
                "rationale": "**识别信号**：分子是变限积分。\n\n**关键步骤**：见 steps。\n\n"
                "**条件检查**：换元要换上下限。\n\n**常见错误**：漏换上下限。",
            }
        ],
        "plan": {
            "origins": {"U001:K1": "standard_knowledge", "U002:K1": "course"},
            "original_scope": [
                {"id": "U001", "first": 0, "last": 10},
                {"id": "U002", "first": 11, "last": 60},
                {"id": "U003", "first": 500, "last": 600},  # 字幕里没有这些序号
            ],
        },
    }


def test_old_curriculum_becomes_units() -> None:
    units = convert_units(document(), SEGMENTS)
    assert [unit["title"] for unit in units] == [
        "冲刺导览",
        "含变限积分的极限",
    ]  # 按时间排；对不上的丢掉
    first, second = units
    assert (first["start_ms"], first["end_ms"]) == (0, 10_900)
    assert first["body"]["knowledge"] == [
        {"title": "两类考法", "body": "正文一", "source_ms": 3000, "tag": "standard"}
    ]
    assert first["method"] == "" and first["body"]["method"] == []

    assert (second["start_ms"], second["end_ms"]) == (11_000, 60_900)
    assert second["method"] == "先化分母，再求导"
    assert second["body"]["knowledge"][0]["source_ms"] == 12_000  # 引用的最早那一句
    assert second["body"]["examples"] == [
        {"title": "例一", "body": "**题目**……", "source_ms": 30_000, "tag": "outline", "steps": []}
    ]
    assert second["body"]["method"] == [
        {"label": "什么时候用", "body": "分子是变限积分。"},
        {"label": "怎么做", "body": "1. 判断未定式\n2. 对变限积分求导"},
        {"label": "常见错误", "body": "漏换上下限。"},
        {"label": "条件检查", "body": "换元要换上下限。"},
    ]
    # 没有划分时记下的范围：用各条内容引用的字幕范围
    plain = document()
    del plain["plan"]["original_scope"]
    spans = [(u["start_ms"], u["end_ms"]) for u in convert_units(plain, SEGMENTS)]
    assert spans == [(3000, 9900), (12_000, 40_900)]
    assert convert_units({"units": []}, SEGMENTS) == []


def test_method_without_sections_and_several_methods() -> None:
    assert method_points([{"title": "甲", "steps": [], "rationale": "一段没有小标题的说明"}]) == [
        {"label": "要点", "body": "一段没有小标题的说明"}
    ]
    points = method_points(
        [
            {"title": "甲", "steps": ["第一步"], "rationale": ""},
            {"title": "乙", "steps": [], "rationale": "**常见错误**：算错"},
        ]
    )
    assert points == [
        {"label": "甲 · 怎么做", "body": "1. 第一步"},
        {"label": "乙 · 常见错误", "body": "算错"},
    ]


def test_old_exercise_becomes_practice_item() -> None:
    fields = practice_fields(
        {
            "public_problem_md": " 计算 $\\int_0^1 x\\,dx$ ",
            "hints": [{"level": 0, "content_md": "旧提示不搬"}],
            "private_rubric": {
                "solution_md": "原函数是 $x^2/2$",
                "criteria": [
                    {"description": "求出原函数", "pass_condition": "写出 x²/2"},
                    {"description": "结果正确", "pass_condition": ""},
                ],
            },
        }
    )
    assert fields == {
        "prompt": "计算 $\\int_0^1 x\\,dx$",
        "solution": "原函数是 $x^2/2$",
        "rubric": "1. 求出原函数（写出 x²/2）\n2. 结果正确",
        "hints": [],
    }
    assert practice_fields({"public_problem_md": ""}) is None


def test_text_escaped_once_too_often_is_repaired() -> None:
    """旧库里真实出现过的几种写法（旧系统原样显示，所以那里也是坏的）。"""
    # 换行成了“反斜杠 + n”两个字符
    assert tidy_text(r"**解决什么问题**：区分网络。\n\n**直观解释**：共享信道。") == (
        "**解决什么问题**：区分网络。\n\n**直观解释**：共享信道。"
    )
    assert tidy_text(r"步骤：\n1. 判断\n2. 求导\n- 检验\nA. 选项") == (
        "步骤：\n1. 判断\n2. 求导\n- 检验\nA. 选项"
    )
    # LaTeX 命令不是换行
    for formula in (
        r"$x\ne x_0$",
        r"$b,d\neq 0$",
        r"$\nabla f$",
        r"$\neg a_{15}\neg b$",
        r"$a_n\not\to0$",
        r"$a\notin\Omega$",
        r"$\nu$",
    ):
        assert tidy_text(formula) == formula
    # 换行后面碰巧跟着字母：代码、变量名
    assert tidy_text(r"```c\nint f1(unsigned n)\n{\n    return n;\n}\n```") == (
        "```c\nint f1(unsigned n)\n{\n    return n;\n}\n```"
    )
    assert tidy_text(r"每轮计算\n$$\nmid=\left\lfloor\frac{low+high}{2}\right\rfloor\n$$") == (
        "每轮计算\n$$\nmid=\\left\\lfloor\\frac{low+high}{2}\\right\\rfloor\n$$"
    )
    # 命令多了一个反斜杠；矩阵里的两个反斜杠是换行，不动
    assert tidy_text(r"$\\frac{a}{b}=\\frac{c}{d}$，各 $\\lambda_i\\ne0$") == (
        r"$\frac{a}{b}=\frac{c}{d}$，各 $\lambda_i\ne0$"
    )
    assert tidy_text(
        r"$\int g(t)\\,dt$，占 $37\\%$，$method\\ SP\\ target$，$f\\!\left(x\right)$"
    ) == (r"$\int g(t)\,dt$，占 $37\%$，$method\ SP\ target$，$f\!\left(x\right)$")
    for rows in (
        r"$\begin{vmatrix}i&j&k\\a_1&a_2&a_3\\BA&b_2&b_3\\ c_1&c_2&c_3\end{vmatrix}$",
        r"$\lim_{\substack{x\to x_0\\y\to y_0}}f(x,y)$",
        "$$\na=b\\\\\nc=d\n$$",  # 公式里两个反斜杠接着真正的换行：是换行
    ):
        assert tidy_text(rows) == rows
    # 连 \begin 都多了一个反斜杠：整个环境多转义了一层
    assert tidy_text(
        r"\\begin{pmatrix}\\lambda_1&&\\\\&\\lambda_2&\\\\\\lambda_3\\end{pmatrix}"
    ) == (r"\begin{pmatrix}\lambda_1&&\\&\lambda_2&\\\lambda_3\end{pmatrix}")
    assert tidy_text(r"\\begin{pmatrix}0&1\\1&0\\end{pmatrix}") == (
        r"\begin{pmatrix}0&1\\1&0\end{pmatrix}"
    )
    assert tidy_text(r"\\begin{cases}A,&EN=1\\\\Z,&EN=0\end{cases}") == (
        r"\begin{cases}A,&EN=1\\Z,&EN=0\end{cases}"
    )
    # 存成了控制字符的符号：箭头换回去；认不出是什么的（整个公式只有它）去掉
    assert tidy_text("保护现场$\x14$处理，内存$\x14DMA$") == r"保护现场$\to $处理，内存$\to DMA$"
    assert tidy_text("标记$\x7f$组号$\x7f$块内地址") == "标记 组号 块内地址"
    # 本来就对的不动；修过的再修一遍不变
    fine = "第一行\n第二行 $\\frac12$ 和 $a\\ne b$"
    assert tidy_text(fine) == fine
    once = tidy_text(r"a\n\nb $\\frac12$")
    assert once == "a\n\nb $\\frac12$" and tidy_text(once) == once


def test_old_curriculum_text_is_tidied_on_the_way_in() -> None:
    plain = document()
    plain["knowledge_items"][0]["content_md"] = r"第一段\n\n第二段 $\\frac12$"
    plain["methods"][0]["steps"] = [r"判断\n未定式"]
    units = convert_units(plain, SEGMENTS)
    assert units[0]["body"]["knowledge"][0]["body"] == "第一段\n\n第二段 $\\frac12$"
    assert "1. 判断\n未定式" in units[1]["body"]["method"][1]["body"]
    fields = practice_fields({"public_problem_md": r"计算：\n$$\\int_0^1 x\,dx$$"})
    assert fields is not None and fields["prompt"] == "计算：\n$$\\int_0^1 x\\,dx$$"


def test_report_groups_repeated_reasons() -> None:
    report = Report()
    report.counts["课时"] += 2
    for _ in range(3):
        report.skip("练习：没有搬")
    report.skip("视频：找不到")
    assert report.lines() == [
        "搬了：",
        "  课时 2",
        "跳过 4 项：",
        "  练习：没有搬（3 项）",
        "  视频：找不到",
    ]
