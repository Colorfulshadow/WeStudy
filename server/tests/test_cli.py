"""命令行：批量导入、重设密码、备份。"""

from __future__ import annotations

import io
import shutil
import sqlite3
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from conftest import wait_until
from fastapi.testclient import TestClient

from westudy.cli import main
from westudy.importer import nfo_title


def _lessons(admin: TestClient, name: str) -> list[dict[str, Any]]:
    course = next(c for c in admin.get("/api/courses").json() if c["name"] == name)
    rows: list[dict[str, Any]] = admin.get(f"/api/courses/{course['id']}").json()["lessons"]
    return rows


def test_import_folder(
    admin: TestClient, data_dir: Path, tiny_video: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    folder = tmp_path_factory.mktemp("线代强化")
    for index, name in enumerate(["线代强化 02 矩阵.mp4", "线代强化 01 行列式.mp4", "答疑.mp4"]):
        target = folder / name
        shutil.copyfile(tiny_video, target)
        with target.open("ab") as stream:  # 每个文件的内容不一样
            stream.write(bytes([index]) * 16)
    (folder / "线代强化 02 矩阵.nfo").write_text(
        "<episodedetails><title>第2讲：矩阵及其运算</title></episodedetails>", encoding="utf-8"
    )
    args = [
        "import",
        str(folder),
        "--course",
        "线代强化",
        "--subject",
        "数学",
        "--data",
        str(data_dir),
    ]
    assert main(args) == 0

    # 顺序和标题跟网页上传一样；旁边有 .nfo 的用里面的标题
    rows = _lessons(admin, "线代强化")
    assert [row["title"] for row in rows] == ["第1讲：行列式", "第2讲：矩阵及其运算", "答疑"]
    # 服务的后台任务接着处理视频（测试环境没装语音识别，停在等模型）
    wait_until(lambda: all(row["video_ready"] for row in _lessons(admin, "线代强化")))
    assert {row["interrupt_reason"] for row in _lessons(admin, "线代强化")} == {"no_stt_model"}
    assert folder.joinpath("答疑.mp4").is_file()  # 原文件不动

    # 再导入一次：内容相同的不重复导入；新加的文件插到它的位置
    extra = folder / "线代强化 03 向量.mp4"
    shutil.copyfile(tiny_video, extra)
    with extra.open("ab") as stream:
        stream.write(b"\x09" * 16)
    assert main(args) == 0
    titles = [row["title"] for row in _lessons(admin, "线代强化")]
    assert titles == ["第1讲：行列式", "第2讲：矩阵及其运算", "第3讲：向量", "答疑"]

    assert main(["import", str(folder / "不存在"), "--data", str(data_dir)]) == 1


def _course_manager_lesson(
    root: Path,
    where: str,
    name: str,
    video: Path,
    season: str | None,
    finished: bool = True,
    plot: str = "",
    teacher: str = "",
) -> None:
    """课程管理器的一节课：视频，处理完的旁边有字幕和 .nfo（<title> 是 AI 标题，<plot> 是简介）。"""
    folder = root / where
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / name
    if not target.exists():
        shutil.copyfile(video, target)
        with target.open("ab") as stream:
            stream.write(name.encode())
    if not finished:
        return
    stem = name.removesuffix(".mp4")
    (folder / f"{stem}.default.zh.srt").write_text("1\n", encoding="utf-8")
    lecture = name.split("_")[-2].split(" ")[-1].split("）")[-1]
    title = f"{where.split('/')[1]} {lecture} 标题{name[:10]}"
    season_tag = f"<season>{season}</season>" if season else ""
    plot_tag = f"<plot>{plot}</plot><tag>{where.split('/')[1]}</tag>" if plot else ""
    actor = f"<actor>\n<name>{teacher}</name>\n<role>讲师</role></actor>" if teacher else ""
    (folder / f"{stem}.nfo").write_text(
        f"<episodedetails><title>{title}</title>{season_tag}{plot_tag}{actor}</episodedetails>",
        encoding="utf-8",
    )


def test_course_intake(admin: TestClient, data_dir: Path, tiny_video: Path, tmp_path: Path) -> None:
    root = tmp_path / "course"
    lesson = _course_manager_lesson
    lesson(
        root,
        "数学/高数",
        "2026-09-25_1400_无忧计划（27考研_强化）第39讲_605422143.mp4",
        tiny_video,
        "2",
    )
    lesson(root, "数学/高数", "2026-09-08_1900_数二专题（二） 第1讲_605912158.mp4", tiny_video, "4")
    lesson(
        root,
        "数学/高数",
        "2026-08-01_0830_无忧计划（27考研_基础）第3讲_605400001.mp4",
        tiny_video,
        "1",
    )
    lesson(
        root, "408计算机/数据结构", "2026-08-02_0830_408基础 第5讲_604545450.mp4", tiny_video, None
    )
    args = ["course-intake", str(root), "--data", str(data_dir)]

    assert main([*args, "--dry-run"]) == 0
    assert admin.get("/api/courses").json() == []  # 只列出，不导入
    assert main(args) == 0

    # 没有“科目/分类”相同的课程就新建；标题加阶段前缀，按阶段和上课时间排
    assert [row["title"] for row in _lessons(admin, "数学·高数")] == [
        "【基础】高数 第3讲：标题2026-08-01",
        "【强化】高数 第39讲：标题2026-09-25",
        "【数二专题（二）】高数 第1讲：标题2026-09-08",
    ]
    assert [row["title"] for row in _lessons(admin, "408计算机·数据结构")] == [
        "数据结构 第5讲：标题2026-08-02"
    ]

    # 课程改了名也认得（按科目和分类）；合并后的文件含已导入的教室 ID，不重复导入；
    # 没处理完的等下次；新来的冲刺课插在强化之后、专题之前
    course = next(c for c in admin.get("/api/courses").json() if c["name"] == "数学·高数")
    admin.patch(f"/api/courses/{course['id']}", json={"name": "高等数学"})
    lesson(
        root,
        "数学/高数",
        "2026-09-25_1400-1810_无忧计划（27考研_强化）第39-40讲_605422143+605422041.mp4",
        tiny_video,
        "2",
    )
    lesson(
        root,
        "数学/高数",
        "2026-10-03_1400_无忧计划（27考研_冲刺）第1讲_605422046.mp4",
        tiny_video,
        "3",
    )
    lesson(
        root,
        "数学/高数",
        "2026-10-05_1400_无忧计划（27考研_冲刺）第3讲_605422100.mp4",
        tiny_video,
        "3",
        finished=False,
    )
    assert main(args) == 0
    assert [row["title"] for row in _lessons(admin, "高等数学")] == [
        "【基础】高数 第3讲：标题2026-08-01",
        "【强化】高数 第39讲：标题2026-09-25",
        "【冲刺】高数 第1讲：标题2026-10-03",
        "【数二专题（二）】高数 第1讲：标题2026-09-08",
    ]
    # 服务的后台任务接着处理视频（测试环境没装语音识别，停在等模型）
    wait_until(lambda: all(row["video_ready"] for row in _lessons(admin, "高等数学")))
    assert main(["course-intake", str(root / "没有"), "--data", str(data_dir)]) == 1


OS_PLOT = (
    "进程与线程、处理机调度、信号量 PV 操作、死锁与银行家算法、页表与分页、虚拟内存、文件系统。"
)
DS_PLOT = "快速排序、堆排序、归并排序，链表、二叉树的遍历，最短路径。"


def test_course_intake_sorts_by_content(
    admin: TestClient, data_dir: Path, tiny_video: Path, tmp_path: Path
) -> None:
    """数据结构老师也讲操作系统：课程管理器按老师放进“数据结构”目录，按 .nfo 的内容分出来。"""
    from sqlalchemy import select

    from westudy.db import session_scope
    from westudy.models import Lesson, PracticeItem, Unit

    root = tmp_path / "course"
    where = "408计算机/数据结构"
    sort = "2026-08-12_0830_408基础 第19讲_604545477.mp4"
    process = "2026-08-26_1400_408基础 第29讲_604545417.mp4"
    _course_manager_lesson(root, where, sort, tiny_video, None, plot=DS_PLOT)
    # 简介里看不出是哪门课（以前的 .nfo）：先按目录进了数据结构
    _course_manager_lesson(root, where, process, tiny_video, None, plot="课程导入和复习方法。")
    args = ["course-intake", str(root), "--data", str(data_dir)]
    assert main(args) == 0
    assert [row["title"] for row in _lessons(admin, "408计算机·数据结构")] == [
        "数据结构 第19讲：标题2026-08-12",
        "数据结构 第29讲：标题2026-08-26",
    ]
    wrong = _lessons(admin, "408计算机·数据结构")[1]["id"]
    with session_scope() as db:  # 这节课已经有了练习题
        lesson = db.get(Lesson, wrong)
        assert lesson is not None
        unit = Unit(lesson_id=wrong, version=1, idx=1, title="进程", start_ms=0, end_ms=1000)
        db.add(unit)
        db.flush()
        db.add(PracticeItem(unit_id=unit.id, lesson_id=wrong, course_id=lesson.course_id))

    # 课程管理器重新整理过，简介说清楚了讲的是操作系统；用户把数据结构课改了名
    _course_manager_lesson(root, where, process, tiny_video, None, plot=OS_PLOT)
    course = next(c for c in admin.get("/api/courses").json() if c["name"] == "408计算机·数据结构")
    admin.patch(f"/api/courses/{course['id']}", json={"name": "数据结构"})
    assert main([*args, "--dry-run"]) == 0
    assert [row["id"] for row in _lessons(admin, "数据结构")][1:] == [wrong]  # 只列出，不移动
    assert main(args) == 0

    # 移到新建的“操作系统”（同科目的课程都用分类当名字，新课程也这样叫），标题跟着换，练习题跟着走
    assert [row["title"] for row in _lessons(admin, "数据结构")] == [
        "数据结构 第19讲：标题2026-08-12"
    ]
    moved = _lessons(admin, "操作系统")
    assert [(row["id"], row["title"]) for row in moved] == [
        (wrong, "操作系统 第29讲：标题2026-08-26")
    ]
    target = next(c for c in admin.get("/api/courses").json() if c["name"] == "操作系统")
    assert target["subject"] == "408计算机" and target["category"] == "操作系统"
    with session_scope() as db:
        items = db.scalars(select(PracticeItem).where(PracticeItem.lesson_id == wrong)).all()
        assert [item.course_id for item in items] == [target["id"]]

    # 新来的操作系统课直接进“操作系统”；再跑一次什么都不变
    new = "2026-09-02_1400_408基础 第33讲_604545423.mp4"
    _course_manager_lesson(root, where, new, tiny_video, None, plot=OS_PLOT)
    assert main(args) == 0
    assert [row["title"] for row in _lessons(admin, "操作系统")] == [
        "操作系统 第29讲：标题2026-08-26",
        "操作系统 第33讲：标题2026-09-02",
    ]
    assert main(args) == 0
    assert len(_lessons(admin, "操作系统")) == 2
    assert len(_lessons(admin, "数据结构")) == 1


def test_course_intake_follows_teacher_mapping(
    admin: TestClient,
    data_dir: Path,
    tiny_video: Path,
    tmp_path: Path,
    join: Callable[..., TestClient],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """新老师没配小科：课程管理器按老师名建了分类；补上映射、换了目录以后，整门课跟着换分类。

    线上出过（2026-11-07）：政治冲刺第 15-16 讲是郑朦朦老师讲的时政，进了“政治·郑朦朦”，
    其他政治课都给了旁听的人看不到这门。
    """
    from westudy.db import session_scope
    from westudy.models import CourseMember

    root = tmp_path / "course"
    lesson = _course_manager_lesson
    lesson(
        root, "政治/马原", "2026-07-04_0830_政治（27考研_基础）第1讲_605400101.mp4", tiny_video, "1"
    )
    lesson(
        root, "政治/史纲", "2026-07-05_0830_政治（27考研_基础）第2讲_605400102.mp4", tiny_video, "1"
    )
    args = ["course-intake", str(root), "--data", str(data_dir)]
    assert main(args) == 0
    o, p = join("o", "o@example.com"), join("p", "p@example.com")
    with session_scope() as db:  # o 旁听每门政治课，p 只旁听马原
        courses = {c["name"]: c["id"] for c in admin.get("/api/courses").json()}
        for user, names in ((o, ("政治·马原", "政治·史纲")), (p, ("政治·马原",))):
            uid = user.get("/api/me").json()["id"]
            for name in names:
                db.add(CourseMember(course_id=courses[name], user_id=uid, role="viewer"))

    sprint = "2026-11-07_1400-1810_政治（27考研_冲刺）第15-16讲_605421866+605421774.mp4"
    lesson(root, "政治/郑朦朦", sprint, tiny_video, "3", teacher="郑朦朦")
    capsys.readouterr()
    assert main(args) == 0
    assert "“郑朦朦”是老师的名字" in capsys.readouterr().out  # 日志里提示去配映射
    teacher_course = next(c for c in admin.get("/api/courses").json() if c["name"] == "政治·郑朦朦")
    assert [row["title"] for row in _lessons(admin, "政治·郑朦朦")] == [
        "【冲刺】郑朦朦 第15-16讲：标题2026-11-07"
    ]
    # 新建的课程带上同科目每门课都有的成员
    assert "政治·郑朦朦" in {c["name"] for c in o.get("/api/courses").json()}
    assert "政治·郑朦朦" not in {c["name"] for c in p.get("/api/courses").json()}

    # 课程管理器补上“郑朦朦 → 时政”：视频和旁边的文件挪到“政治/时政”
    old, new = root / "政治" / "郑朦朦", root / "政治" / "时政"
    new.mkdir()
    for path in old.iterdir():
        path.rename(new / path.name)
    assert main([*args, "--dry-run"]) == 0
    assert "补上了老师的小科" in capsys.readouterr().out
    assert _lessons(admin, "政治·郑朦朦")  # 只列出，不动
    assert main(args) == 0

    # 整门课换分类：还是那门课（成员不变），名字照规则换，标题里的老师名换成新分类
    course = next(c for c in admin.get("/api/courses").json() if c["id"] == teacher_course["id"])
    assert (course["name"], course["subject"], course["category"]) == ("政治·时政", "政治", "时政")
    assert [row["title"] for row in _lessons(admin, "政治·时政")] == [
        "【冲刺】时政 第15-16讲：标题2026-11-07"
    ]
    assert "政治·时政" in {c["name"] for c in o.get("/api/courses").json()}

    # 以后的时政课直接进这门；再跑一次什么都不变
    later = "2026-11-14_1400_政治（27考研_冲刺）第17讲_605421900.mp4"
    lesson(root, "政治/时政", later, tiny_video, "3", teacher="郑朦朦")
    assert main(args) == 0
    assert main(args) == 0
    assert [row["title"] for row in _lessons(admin, "政治·时政")] == [
        "【冲刺】时政 第15-16讲：标题2026-11-07",
        "【冲刺】时政 第17讲：标题2026-11-14",
    ]
    assert len(admin.get("/api/courses").json()) == 3


def test_course_intake_copies_outside_write_lock(
    admin: TestClient,
    data_dir: Path,
    tiny_video: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """复制几 GB 的视频期间不占数据库的写锁，服务那边的任务照常能写。

    线上出过：复制时服务的转码任务报 database is locked 失败，课时停在“处理中”。
    """
    from westudy import importer

    root = tmp_path / "course"
    for name in [
        "2026-10-03_1400_冲刺 第1讲_605422046.mp4",
        "2026-10-04_1400_冲刺 第2讲_605422047.mp4",
    ]:
        _course_manager_lesson(root, "数学/高数", name, tiny_video, "3")
    copy = importer._copy_with_sha256

    def copy_while_server_writes(source: Path, target: Path) -> str:
        other = sqlite3.connect(data_dir / "westudy.db", timeout=0.1)
        other.execute("BEGIN IMMEDIATE")  # 拿不到写锁会抛 database is locked
        other.rollback()
        other.close()
        return copy(source, target)

    monkeypatch.setattr(importer, "_copy_with_sha256", copy_while_server_writes)
    assert main(["course-intake", str(root), "--data", str(data_dir)]) == 0
    assert len(_lessons(admin, "数学·高数")) == 2
    assert not list((data_dir / "videos").glob(".intake-*"))  # 暂存文件都移走了


def test_nfo_title(tmp_path: Path) -> None:
    video = tmp_path / "a.mp4"
    video.write_bytes(b"x")
    assert nfo_title(video) == ""
    (tmp_path / "a.nfo").write_text(
        "<?xml version='1.0'?><movie><title><![CDATA[导数 &amp; 微分]]></title></movie>",
        encoding="utf-8",
    )
    assert nfo_title(video) == "导数 & 微分"


def test_reset_password(admin: TestClient, data_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO("brand-new-password\n"))
    args = [
        "reset-password",
        "--email",
        "admin@example.com",
        "--password-stdin",
        "--data",
        str(data_dir),
    ]
    assert main(args) == 0
    assert admin.get("/api/me").status_code == 401  # 原来的登录失效
    old = admin.post("/api/login", json={"email": "admin@example.com", "password": "correct-horse"})
    assert old.status_code == 401
    new = admin.post(
        "/api/login", json={"email": "admin@example.com", "password": "brand-new-password"}
    )
    assert new.status_code == 200

    monkeypatch.setattr("sys.stdin", io.StringIO("short\n"))
    assert main(args) == 1  # 不合规则的密码不收
    assert main(["reset-password", "--email", "nobody@example.com", "--data", str(data_dir)]) == 1


def test_backup_while_running(
    admin: TestClient, sample: int, data_dir: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    target = tmp_path_factory.mktemp("backup")
    (data_dir / "answers" / "1_1.png").write_bytes(b"png")
    assert main(["backup", str(target), "--data", str(data_dir)]) == 0
    copy = sqlite3.connect(target / "westudy.db")
    try:
        assert copy.execute("select email from users").fetchall() == [("admin@example.com",)]
        assert copy.execute("select count(*) from units").fetchone() == (8,)
    finally:
        copy.close()
    assert (target / "answers" / "1_1.png").read_bytes() == b"png"
    assert not (target / "videos").exists()  # 视频要加 --videos 才备份
    assert main(["backup", str(target), "--videos", "--data", str(data_dir)]) == 0
    assert (target / "videos" / str(sample) / "video.mp4").is_file()
    # 目标不能放在数据目录里面
    assert main(["backup", str(data_dir / "backup"), "--data", str(data_dir)]) == 1
