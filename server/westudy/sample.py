"""示例课：不用上传视频、不用配置模型，就能把学习流程走一遍。

`westudy sample` 把它导入到指定账号下：一门课、一个课时、8 个单元（知识点、例题、方法、练习），
外加一段用 FFmpeg 合成的占位视频和几十句示例字幕。
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from .config import get_config
from .courses import CourseIn, create_course
from .models import Lesson, PracticeItem, Transcript, Unit, User
from .pipeline.flow import advance
from .pipeline.media import run_ffmpeg

COURSE = CourseIn(name="高等数学·基础（示例）", subject="数学", category="基础")
RAW_COURSE = CourseIn(name="高等数学·强化（示例）", subject="数学", category="强化")
LESSON_TITLE = "第12讲：定积分的换元法与分部积分法"
DURATION_MS = (3 * 3600 + 42 * 60 + 10) * 1000


def _t(text: str) -> int:
    """'1:12:04' → 毫秒"""
    parts = [int(p) for p in text.split(":")]
    while len(parts) < 3:
        parts.insert(0, 0)
    return (parts[0] * 3600 + parts[1] * 60 + parts[2]) * 1000


UNITS: list[dict[str, Any]] = [
    {
        "title": "换元的前提",
        "goal": "定积分换元时，什么条件下可以直接换，上下限怎么跟着变",
        "method": "定积分换元法",
        "range": ("0:04:20", "0:31:05"),
        "keywords": ["换元", "上下限", "单调", "连续可导"],
        "knowledge": [
            {
                "title": "换元必换限",
                "body": "设 $x=\\varphi(t)$ 在 $[\\alpha,\\beta]$ 上单调且有连续导数，"
                "$\\varphi(\\alpha)=a$，$\\varphi(\\beta)=b$，则\n\n"
                "$$\\int_a^b f(x)\\,dx=\\int_\\alpha^\\beta f(\\varphi(t))\\,\\varphi'(t)\\,dt$$\n\n"
                "换了变量，上下限必须同时换成新变量的取值，算完不用再代回 $x$。",
                "source": "0:05:10",
            },
            {
                "title": "凑微分时不换限",
                "body": "只是把 $g'(x)\\,dx$ 看成 $d\\,g(x)$、没有引入新字母时，上下限保持不变。",
                "source": "0:14:30",
            },
        ],
        "examples": [
            {
                "title": "计算 $\\int_0^4 \\dfrac{x+2}{\\sqrt{2x+1}}\\,dx$",
                "steps": [
                    ("换元", "令 $t=\\sqrt{2x+1}$，则 $x=\\dfrac{t^2-1}{2}$，$dx=t\\,dt$。"),
                    ("换限", "$x=0$ 时 $t=1$；$x=4$ 时 $t=3$。"),
                    (
                        "计算",
                        "原式 $=\\int_1^3 \\dfrac{t^2+3}{2}\\,dt"
                        "=\\left[\\dfrac{t^3}{6}+\\dfrac{3t}{2}\\right]_1^3=\\dfrac{22}{3}$。",
                    ),
                ],
                "source": "0:18:45",
            }
        ],
        "method_points": [
            ("什么时候用", "被积函数里有根式、复合函数，直接找不到原函数。"),
            ("怎么做", "设新变量 → 求 $dx$ → 换上下限 → 在新变量下算到底。"),
            ("常见错误", "换了变量却忘了换上下限；代换函数不单调。"),
        ],
        "practice": {
            "prompt": "计算 $\\int_0^1 x\\sqrt{1-x^2}\\,dx$",
            "solution": "令 $u=1-x^2$，$du=-2x\\,dx$；$x=0$ 时 $u=1$，$x=1$ 时 $u=0$。\n\n"
            "原式 $=-\\dfrac12\\int_1^0\\sqrt u\\,du=\\dfrac12\\int_0^1 u^{1/2}\\,du=\\dfrac13$。",
            "rubric": "1. 选对代换或凑微分；2. 上下限随变量正确变化（或凑微分不换限）；"
            "3. 结果为 1/3。",
            "hints": [
                "根号里的 $1-x^2$ 求导正好出现 $x$，可以整体看成一个新变量。",
                "令 $u=1-x^2$，注意 $x$ 从 0 到 1 时 $u$ 从 1 到 0。",
            ],
        },
    },
    {
        "title": "三角代换",
        "goal": "被积函数含 $\\sqrt{a^2-x^2}$ 这类根式时，用三角函数把根号消掉",
        "method": "三角代换",
        "range": ("0:33:40", "1:02:15"),
        "keywords": ["三角代换", "根式", "sin", "tan"],
        "knowledge": [
            {
                "title": "三种根式对应三种代换",
                "body": "- $\\sqrt{a^2-x^2}$：令 $x=a\\sin t$\n"
                "- $\\sqrt{a^2+x^2}$：令 $x=a\\tan t$\n"
                "- $\\sqrt{x^2-a^2}$：令 $x=a\\sec t$\n\n"
                "目的都是利用平方关系把根号去掉。",
                "source": "0:34:20",
            },
            {
                "title": "定积分里直接换限，不必画三角形回代",
                "body": "不定积分最后要借助直角三角形把 $t$ 换回 $x$；"
                "定积分换了上下限以后直接算出数值即可。",
                "source": "0:47:05",
                "tag": "standard",
            },
        ],
        "examples": [
            {
                "title": "计算 $\\int_0^a \\sqrt{a^2-x^2}\\,dx\\ (a>0)$",
                "steps": [
                    ("换元", "令 $x=a\\sin t$，$dx=a\\cos t\\,dt$；$t$ 从 $0$ 到 $\\dfrac\\pi2$。"),
                    (
                        "计算",
                        "原式 $=a^2\\int_0^{\\pi/2}\\cos^2 t\\,dt=\\dfrac{\\pi a^2}{4}$。",
                    ),
                    ("检验", "这正是半径为 $a$ 的四分之一圆的面积。"),
                ],
                "source": "0:38:50",
            }
        ],
        "method_points": [
            ("什么时候用", "出现 $a^2-x^2$、$a^2+x^2$、$x^2-a^2$ 的平方根。"),
            ("怎么做", "按根式选代换 → 换限 → 用倍角公式降幂。"),
            ("常见错误", "$t$ 的范围选错，开方时丢了绝对值。"),
        ],
        "practice": {
            "prompt": "计算 $\\int_0^1 \\dfrac{dx}{(1+x^2)^{3/2}}$",
            "solution": "令 $x=\\tan t$，$dx=\\sec^2 t\\,dt$，$t$ 从 $0$ 到 $\\dfrac\\pi4$。\n\n"
            "原式 $=\\int_0^{\\pi/4}\\cos t\\,dt=\\dfrac{\\sqrt2}{2}$。",
            "rubric": "1. 选 x = tan t；2. 上下限换成 0 到 π/4；3. 化简为 cos t 并得到 √2/2。",
            "hints": [
                "分母里是 $1+x^2$ 的幂，对应哪一种三角代换？",
                "令 $x=\\tan t$ 后，$1+x^2=\\sec^2 t$。",
            ],
        },
    },
    {
        "title": "分部积分法",
        "goal": "被积函数是两类函数的乘积时，怎么拆成好积的部分",
        "method": "分部积分法",
        "range": ("1:11:50", "1:52:15"),
        "keywords": ["分部积分", "反对幂指三", "乘积"],
        "knowledge": [
            {
                "title": "分部积分公式",
                "body": "把乘积里的一部分看成 $u$，另一部分连同 $dx$ 看成 $dv$。"
                "求导让 $u$ 变简单、积分让 $dv$ 不变复杂，原积分就换成一个更好算的积分。\n\n"
                "$$\\int u\\,dv=uv-\\int v\\,du$$\n\n"
                "定积分同样成立，$uv$ 代入上下限即可。",
                "source": "1:12:04",
            },
            {
                "title": "选 u 的顺序：反对幂指三",
                "body": "反三角、对数、幂、指数、三角函数，越靠前越优先作 $u$。"
                "$x\\,e^x$ 取 $u=x$；$x\\ln x$ 取 $u=\\ln x$。",
                "source": "1:15:40",
                "tag": "standard",
            },
        ],
        "examples": [
            {
                "title": "计算 $\\int_0^1 x\\,e^x\\,dx$",
                "steps": [
                    ("识别", "幂函数 $x$ 乘指数函数 $e^x$，两类函数相乘。"),
                    ("选 u", "幂在指前，取 $u=x$，$dv=e^x\\,dx$。"),
                    ("计算", "原式 $=\\left[x\\,e^x\\right]_0^1-\\int_0^1 e^x\\,dx=e-(e-1)=1$。"),
                ],
                "source": "1:18:22",
            },
            {
                "title": "计算 $\\int e^x\\sin x\\,dx$",
                "body": "分部积分两次后原积分再次出现，移项解出："
                "原式 $=\\dfrac12 e^x(\\sin x-\\cos x)+C$。",
                "tag": "ai",
            },
        ],
        "method_points": [
            ("什么时候用", "两类不同的函数相乘，单靠换元消不掉。"),
            ("怎么选 u", "反、对、幂、指、三，越靠前越优先。"),
            ("常见错误", "选反了 $u$，$\\int v\\,du$ 比原式更难；不定积分漏写 $+C$。"),
        ],
        "practice": {
            "prompt": "计算 $\\int x\\ln x\\,dx$",
            "solution": "取 $u=\\ln x$，$dv=x\\,dx$，则 $du=\\dfrac{dx}{x}$，$v=\\dfrac{x^2}{2}$。\n\n"
            "原式 $=\\dfrac{x^2}{2}\\ln x-\\int\\dfrac{x}{2}\\,dx"
            "=\\dfrac{x^2}{2}\\ln x-\\dfrac{x^2}{4}+C$。",
            "rubric": "1. 取 u = ln x、dv = x dx；2. 正确求出 du、v 并代入公式；"
            "3. 结果含 x²/2·ln x − x²/4；4. 带 +C。",
            "hints": [
                "被积函数是幂函数乘对数函数，按“反对幂指三”，对数优先作 $u$。",
                "取 $u=\\ln x$，$dv=x\\,dx$，先求出 $du$ 和 $v$。",
            ],
        },
    },
    {
        "title": "区间再现",
        "goal": "上下限之和是常数时，用 $x=a+b-t$ 把积分变成更容易的形式",
        "method": "区间再现公式",
        "range": ("1:55:30", "2:21:40"),
        "keywords": ["区间再现", "对称", "a+b-x"],
        "knowledge": [
            {
                "title": "区间再现公式",
                "body": "$$\\int_a^b f(x)\\,dx=\\int_a^b f(a+b-x)\\,dx$$\n\n"
                "令 $x=a+b-t$ 即得。积分区间不变，被积函数换了一个样子。",
                "source": "1:56:15",
            },
            {
                "title": "两式相加除以 2",
                "body": "把原式和再现后的式子相加，被积函数常常化成常数或简单函数，"
                "再除以 2 就是原积分。",
                "source": "2:03:40",
            },
        ],
        "examples": [
            {
                "title": "计算 $\\int_0^{\\pi/2}\\dfrac{\\sin x}{\\sin x+\\cos x}\\,dx$",
                "steps": [
                    (
                        "再现",
                        "记原式为 $I$。令 $x=\\dfrac\\pi2-t$，"
                        "得 $I=\\int_0^{\\pi/2}\\dfrac{\\cos x}{\\sin x+\\cos x}\\,dx$。",
                    ),
                    ("相加", "$2I=\\int_0^{\\pi/2}1\\,dx=\\dfrac\\pi2$，所以 $I=\\dfrac\\pi4$。"),
                ],
                "source": "2:06:10",
            }
        ],
        "method_points": [
            ("什么时候用", "被积函数在 $x\\to a+b-x$ 下变成“互补”的形式。"),
            ("怎么做", "写出再现后的积分 → 与原式相加 → 除以 2。"),
            ("常见错误", "代换后忘了 $dx=-dt$ 和上下限对调正好抵消。"),
        ],
        "practice": {
            "prompt": "计算 $\\int_0^{\\pi}\\dfrac{x\\sin x}{1+\\cos^2 x}\\,dx$",
            "solution": "记原式为 $I$，令 $x=\\pi-t$，得 "
            "$I=\\int_0^\\pi\\dfrac{(\\pi-x)\\sin x}{1+\\cos^2x}\\,dx$。\n\n"
            "相加：$2I=\\pi\\int_0^\\pi\\dfrac{\\sin x}{1+\\cos^2x}\\,dx"
            "=\\pi\\left[-\\arctan(\\cos x)\\right]_0^\\pi=\\dfrac{\\pi^2}{2}$，"
            "所以 $I=\\dfrac{\\pi^2}{4}$。",
            "rubric": "1. 使用 x = π − t 的区间再现；2. 两式相加消去 x；3. 结果 π²/4。",
            "hints": [
                "被积函数里单独的 $x$ 很碍事，$x\\to\\pi-x$ 以后 $\\sin x$ 和 $\\cos^2x$ 都不变。",
                "两式相加后只剩 $\\pi\\int_0^\\pi\\dfrac{\\sin x}{1+\\cos^2x}\\,dx$。",
            ],
        },
    },
    {
        "title": "奇偶性与周期性",
        "goal": "对称区间上先看奇偶，周期函数的积分只和区间长度有关",
        "method": "对称区间上的奇偶性",
        "range": ("2:24:10", "2:47:55"),
        "keywords": ["奇函数", "偶函数", "对称区间", "周期"],
        "knowledge": [
            {
                "title": "对称区间上的积分",
                "body": "$f$ 在 $[-a,a]$ 上连续：\n\n"
                "- $f$ 是奇函数：$\\int_{-a}^a f(x)\\,dx=0$\n"
                "- $f$ 是偶函数：$\\int_{-a}^a f(x)\\,dx=2\\int_0^a f(x)\\,dx$",
                "source": "2:25:00",
            },
            {
                "title": "周期函数",
                "body": "$f$ 以 $T$ 为周期，则 $\\int_a^{a+T}f(x)\\,dx=\\int_0^T f(x)\\,dx$，"
                "和起点 $a$ 无关。",
                "source": "2:38:20",
            },
        ],
        "examples": [
            {
                "title": "计算 $\\int_{-1}^{1}\\left(x^3\\cos x+x^2\\right)dx$",
                "steps": [
                    ("拆开", "$x^3\\cos x$ 是奇函数，积分为 $0$。"),
                    ("计算", "$x^2$ 是偶函数，原式 $=2\\int_0^1x^2\\,dx=\\dfrac23$。"),
                ],
                "source": "2:29:30",
            }
        ],
        "method_points": [
            ("什么时候用", "积分区间关于原点对称，或被积函数有周期。"),
            ("怎么做", "先拆项，逐项判断奇偶；奇的直接为 0，偶的折半。"),
            ("常见错误", "没拆项就整体判断奇偶；非奇非偶的项也当成 0。"),
        ],
        "practice": {
            "prompt": "计算 $\\int_{-\\pi/2}^{\\pi/2}\\left(\\sin^3x+\\cos x\\right)dx$",
            "solution": "$\\sin^3x$ 是奇函数，积分为 $0$；$\\cos x$ 是偶函数。\n\n"
            "原式 $=2\\int_0^{\\pi/2}\\cos x\\,dx=2$。",
            "rubric": "1. 拆成两项并判断奇偶；2. 奇函数项为 0；3. 结果为 2。",
            "hints": [
                "区间关于原点对称，先分别看两项的奇偶性。",
                "$\\sin^3x$ 是奇函数，只需要算 $2\\int_0^{\\pi/2}\\cos x\\,dx$。",
            ],
        },
    },
    {
        "title": "华里士公式",
        "goal": "$\\sin^n x$、$\\cos^n x$ 在 $[0,\\pi/2]$ 上的积分可以直接写出结果",
        "method": "华里士公式",
        "range": ("2:50:20", "3:05:35"),
        "keywords": ["华里士", "Wallis", "点火公式", "sin^n"],
        "knowledge": [
            {
                "title": "华里士公式（点火公式）",
                "body": "$$\\int_0^{\\pi/2}\\sin^nx\\,dx=\\int_0^{\\pi/2}\\cos^nx\\,dx="
                "\\begin{cases}\\dfrac{n-1}{n}\\cdot\\dfrac{n-3}{n-2}\\cdots\\dfrac12\\cdot"
                "\\dfrac\\pi2,&n\\text{ 为偶数}\\\\[2ex]"
                "\\dfrac{n-1}{n}\\cdot\\dfrac{n-3}{n-2}\\cdots\\dfrac23,&n\\text{ 为奇数}"
                "\\end{cases}$$",
                "source": "2:51:05",
            }
        ],
        "examples": [
            {
                "title": "计算 $\\int_0^{\\pi/2}\\sin^4x\\,dx$",
                "body": "$n=4$ 为偶数：原式 $=\\dfrac34\\cdot\\dfrac12\\cdot\\dfrac\\pi2"
                "=\\dfrac{3\\pi}{16}$。",
                "source": "2:57:40",
            }
        ],
        "method_points": [
            ("什么时候用", "积分区间是 $[0,\\pi/2]$，被积函数是 $\\sin$ 或 $\\cos$ 的正整数次幂。"),
            ("怎么做", "从 $\\dfrac{n-1}{n}$ 开始每次减 2 往下乘；偶数次最后乘 $\\dfrac\\pi2$。"),
            ("常见错误", "奇数次也乘了 $\\dfrac\\pi2$；区间不是 $[0,\\pi/2]$ 时直接套用。"),
        ],
        "practice": {
            "prompt": "计算 $\\int_0^{\\pi/2}\\cos^5x\\,dx$",
            "solution": "$n=5$ 为奇数：原式 $=\\dfrac45\\cdot\\dfrac23=\\dfrac{8}{15}$。",
            "rubric": "1. 识别为华里士公式的奇数次情形；2. 结果 8/15，不乘 π/2。",
            "hints": [
                "区间是 $[0,\\pi/2]$，被积函数是 $\\cos$ 的 5 次幂。",
                "奇数次：$\\dfrac45\\cdot\\dfrac23$，最后不乘 $\\dfrac\\pi2$。",
            ],
        },
    },
    {
        "title": "定积分的几何应用",
        "goal": "用定积分求平面图形的面积和旋转体的体积",
        "method": "微元法求面积与体积",
        "range": ("3:08:00", "3:26:45"),
        "keywords": ["面积", "旋转体", "体积", "微元法"],
        "knowledge": [
            {
                "title": "平面图形的面积",
                "body": "由 $y=f(x)$、$y=g(x)$ 和 $x=a$、$x=b$ 围成的面积：\n\n"
                "$$S=\\int_a^b\\left|f(x)-g(x)\\right|dx$$",
                "source": "3:08:40",
            },
            {
                "title": "旋转体的体积",
                "body": "$y=f(x)$ 绕 $x$ 轴旋转一周：$V=\\pi\\int_a^b f^2(x)\\,dx$。",
                "source": "3:17:10",
                "tag": "outline",
            },
        ],
        "examples": [
            {
                "title": "求 $y=x^2$ 与 $y=x$ 围成图形的面积",
                "steps": [
                    ("交点", "$x^2=x$，得 $x=0$ 和 $x=1$。"),
                    (
                        "计算",
                        "在 $[0,1]$ 上 $x\\ge x^2$，"
                        "$S=\\int_0^1(x-x^2)\\,dx=\\dfrac12-\\dfrac13=\\dfrac16$。",
                    ),
                ],
                "source": "3:11:25",
            }
        ],
        "method_points": [
            ("什么时候用", "求曲线围成的面积、旋转体体积。"),
            ("怎么做", "画草图 → 求交点定上下限 → 写出“上减下”或 $\\pi f^2$ 的微元 → 积分。"),
            ("常见错误", "没判断谁在上面，面积算成负的；体积漏了 $\\pi$。"),
        ],
        "practice": {
            "prompt": "求 $y=\\sqrt x$、$x=4$ 和 $x$ 轴围成的图形绕 $x$ 轴旋转一周所得旋转体的体积。",
            "solution": "$V=\\pi\\int_0^4(\\sqrt x)^2\\,dx=\\pi\\int_0^4x\\,dx=8\\pi$。",
            "rubric": "1. 写出 V = π∫f²dx；2. 上下限 0 到 4；3. 结果 8π。",
            "hints": [
                "绕 $x$ 轴旋转：截面是半径为 $\\sqrt x$ 的圆。",
                "$V=\\pi\\int_0^4(\\sqrt x)^2\\,dx$。",
            ],
        },
    },
    {
        "title": "反常积分初步",
        "goal": "积分区间无限时，先当成普通定积分算，再取极限",
        "method": "无穷区间上的反常积分",
        "range": ("3:28:10", "3:39:30"),
        "keywords": ["反常积分", "无穷限", "收敛", "发散"],
        "knowledge": [
            {
                "title": "无穷限的反常积分",
                "body": "$$\\int_a^{+\\infty}f(x)\\,dx=\\lim_{b\\to+\\infty}\\int_a^bf(x)\\,dx$$\n\n"
                "极限存在叫收敛，不存在叫发散。",
                "source": "3:28:50",
            },
            {
                "title": "p 积分",
                "body": "$\\int_1^{+\\infty}\\dfrac{dx}{x^p}$ 当 $p>1$ 时收敛，$p\\le1$ 时发散。",
                "source": "3:34:15",
                "tag": "standard",
            },
        ],
        "examples": [
            {
                "title": "计算 $\\int_0^{+\\infty}e^{-x}\\,dx$",
                "body": "原式 $=\\lim\\limits_{b\\to+\\infty}\\left[-e^{-x}\\right]_0^b"
                "=\\lim\\limits_{b\\to+\\infty}(1-e^{-b})=1$。",
                "source": "3:31:20",
            }
        ],
        "method_points": [
            ("什么时候用", "积分上限或下限是无穷大。"),
            ("怎么做", "把无穷换成 $b$ 算定积分 → 令 $b\\to\\infty$ 取极限。"),
            ("常见错误", "没取极限直接代“无穷”；发散的积分硬算出一个数。"),
        ],
        "practice": {
            "prompt": "计算 $\\int_1^{+\\infty}\\dfrac{dx}{x^2}$",
            "solution": "原式 $=\\lim\\limits_{b\\to+\\infty}\\left[-\\dfrac1x\\right]_1^b"
            "=\\lim\\limits_{b\\to+\\infty}\\left(1-\\dfrac1b\\right)=1$。",
            "rubric": "1. 写成极限形式；2. 原函数 −1/x；3. 结果为 1。",
            "hints": [
                "先把上限换成 $b$，求 $\\int_1^b\\dfrac{dx}{x^2}$。",
                "$\\dfrac1{x^2}$ 的原函数是 $-\\dfrac1x$，再令 $b\\to+\\infty$。",
            ],
        },
    },
]

# 单元之间的几句闲话（不属于任何单元）
SMALL_TALK = [
    ("0:00:30", "好，同学们，我们开始上课，先说两句上次作业的情况。"),
    ("0:32:00", "大家喝口水，我们休息一分钟。"),
    ("1:03:10", "有同学问考试会不会考到这么难，我说一下我的看法。"),
    ("1:53:20", "这部分讲完了，我先回答一下弹幕里的问题。"),
    ("2:22:30", "顺便说一下后面几周的安排。"),
    ("3:06:20", "好，再坚持一下，还有最后两块内容。"),
    ("3:40:10", "今天就到这里，作业我发在群里。"),
]


def _unit_body(spec: dict[str, Any]) -> dict[str, Any]:
    return {
        "knowledge": [
            {
                "title": k["title"],
                "body": k["body"],
                "source_ms": _t(k["source"]) if "source" in k else None,
                "tag": k.get("tag", ""),
            }
            for k in spec["knowledge"]
        ],
        "examples": [
            {
                "title": e["title"],
                "body": e.get("body", ""),
                "steps": [{"label": la, "body": b} for la, b in e.get("steps", [])],
                "source_ms": _t(e["source"]) if "source" in e else None,
                "tag": e.get("tag", ""),
            }
            for e in spec["examples"]
        ],
        "method": [{"label": la, "body": b} for la, b in spec["method_points"]],
    }


def _sentences() -> list[dict[str, Any]]:
    marks: list[tuple[int, str]] = [(_t(at), text) for at, text in SMALL_TALK]
    for number, spec in enumerate(UNITS, start=1):
        start = _t(spec["range"][0])
        marks.append((start, f"下面我们看第 {number} 部分，{spec['title']}。"))
        for point in spec["knowledge"]:
            if "source" in point:
                marks.append((_t(point["source"]), f"{point['title']}，这个要记住。"))
        for example in spec["examples"]:
            if "source" in example:
                marks.append((_t(example["source"]), "我们来看一道例题。"))
        marks.append((_t(spec["range"][1]) - 20_000, f"{spec['title']}就讲到这里。"))
    marks.sort()
    return [{"s": at, "e": at + 6000, "t": text} for at, text in marks]


def make_video(target: Path) -> None:
    """合成一段和示例课一样长的占位视频（测试图样 + 静音），约 20 MB。"""
    target.parent.mkdir(parents=True, exist_ok=True)
    args: list[str | Path] = ["-f", "lavfi", "-i", "testsrc=s=640x360:r=1"]
    args += ["-f", "lavfi", "-i", "anullsrc=r=8000:cl=mono", "-t", str(DURATION_MS // 1000)]
    args += ["-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage", "-crf", "32"]
    args += ["-g", "10", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "8k"]
    args += ["-movflags", "+faststart", target]
    run_ffmpeg(args)


def import_sample(
    db: Session, user: User, video: Path | None = None, *, prepared: bool = True
) -> Lesson:
    """导入示例课。video 给了就用它（测试时复用同一个文件），否则现场合成。

    prepared=False：只导入视频和字幕，单元留给模型去整理（没配置模型时停在“还没配置模型”）。
    """
    course = create_course(db, user, COURSE if prepared else RAW_COURSE)
    course.review_enabled = True
    lesson = Lesson(
        course_id=course.id,
        title=LESSON_TITLE,
        position=1,
        seq=12,
        status="ready",
        duration_ms=DURATION_MS,
        has_transcript=True,
        content_version=1 if prepared else 0,
        created_by=user.id,
    )
    db.add(lesson)
    db.flush()

    relative = Path("videos") / str(lesson.id) / "video.mp4"
    target = get_config().data_dir / relative
    if video is not None:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(video, target)
    else:
        make_video(target)
    lesson.video_path = relative.as_posix()
    lesson.video_ready = True

    db.add(Transcript(lesson_id=lesson.id, sentences=_sentences()))
    if not prepared:
        db.flush()
        advance(db, lesson)
        return lesson
    for number, spec in enumerate(UNITS, start=1):
        unit = Unit(
            lesson_id=lesson.id,
            version=1,
            idx=number,
            title=spec["title"],
            goal=spec["goal"],
            method=spec["method"],
            start_ms=_t(spec["range"][0]),
            end_ms=_t(spec["range"][1]),
            keywords=spec["keywords"],
            body=_unit_body(spec),
        )
        db.add(unit)
        db.flush()
        practice = spec["practice"]
        db.add(
            PracticeItem(
                unit_id=unit.id,
                lesson_id=lesson.id,
                course_id=course.id,
                method=spec["method"],
                prompt=practice["prompt"],
                solution=practice["solution"],
                rubric=practice["rubric"],
                hints=practice["hints"],
            )
        )
    return lesson
