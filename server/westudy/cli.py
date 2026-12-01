"""命令行：serve、desktop、import、course-intake、reset-password、backup。

开发用的还有 openapi、sample。
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import threading
import webbrowser
from pathlib import Path
from typing import Any


def _use_data_dir(path: str | None) -> None:
    if path:
        os.environ["WESTUDY_DATA"] = str(Path(path).resolve())


def cmd_serve(args: argparse.Namespace) -> int:
    from . import control
    from .config import Config

    _use_data_dir(args.data)
    if args.port:
        os.environ["WESTUDY_PORT"] = str(args.port)
    opened = False

    def announce(config: Config) -> None:
        # 切换“允许局域网访问”后会再来一次，按新的配置重新监听
        nonlocal opened
        url = f"http://127.0.0.1:{config.port}"
        where = "这台电脑和局域网" if config.lan else "只有这台电脑"
        print(f"WeStudy 正在运行：{url}（{where}能访问；数据目录 {config.data_dir}）", flush=True)
        if args.open and not opened:
            opened = True
            threading.Timer(1.0, webbrowser.open, args=(url,)).start()

    control.serve_forever(announce)
    return 0


def cmd_desktop(args: argparse.Namespace) -> int:
    """托盘图标（macOS 是菜单栏图标）+ 后台服务。安装版双击启动的就是它。"""
    from . import desktop

    _use_data_dir(args.data)
    return desktop.run(quiet=args.quiet)


def cmd_openapi(_args: argparse.Namespace) -> int:
    """输出接口描述，前端用它生成类型。"""
    from .app import create_app

    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    json.dump(create_app().openapi(), sys.stdout, ensure_ascii=False, indent=2)
    return 0


def cmd_sample(args: argparse.Namespace) -> int:
    """导入一节示例课（不用上传视频、不用配置模型就能试学习流程）。"""
    from sqlalchemy import select

    from .app import upgrade_db
    from .db import session_scope
    from .models import User
    from .sample import import_sample

    _use_data_dir(args.data)
    upgrade_db()
    with session_scope() as db:
        query = select(User).order_by(User.id)
        if args.email:
            query = query.where(User.email == args.email.strip().lower())
        user = db.scalars(query).first()
        if user is None:
            print("没有找到账号：先打开 WeStudy 创建管理员，或用 --email 指定已有账号", flush=True)
            return 1
        video = Path(args.video) if args.video else None
        lesson = import_sample(db, user, video, prepared=not args.unprepared)
        print(f"已把示例课导入到 {user.email} 名下：/lessons/{lesson.id}", flush=True)
    return 0


def _find_user(db: Any, email: str | None) -> Any:
    """--email 指定的账号；不指定就是第一个管理员。"""
    from sqlalchemy import select

    from .models import User

    query = select(User).order_by(User.id)
    if email:
        query = query.where(User.email == email.strip().lower())
    else:
        query = query.where(User.role == "admin")
    return db.scalars(query).first()


def cmd_import(args: argparse.Namespace) -> int:
    """批量导入一个文件夹里的视频（标题和排序规则与网页相同）。"""
    from .app import upgrade_db
    from .db import session_scope
    from .importer import import_folder

    _use_data_dir(args.data)
    folder = Path(args.folder).resolve()
    if not folder.exists():
        print(f"没有找到“{folder}”", flush=True)
        return 1
    upgrade_db()
    with session_scope() as db:
        user = _find_user(db, args.email)
        if user is None:
            print("没有找到账号：先打开 WeStudy 创建管理员，或用 --email 指定已有账号", flush=True)
            return 1
        try:
            result = import_folder(
                db,
                user,
                folder,
                args.course or "",
                args.subject or "",
                args.category or "",
                report=lambda line: print(line, flush=True),
            )
        except ValueError as exc:
            print(str(exc), flush=True)
            return 1
        course = f"「{result.course.name}」" + ("（新建）" if result.created else "")
        print(f"导入了 {len(result.imported)} 个课时到{course}", flush=True)
        for lesson in sorted(result.imported, key=lambda item: item.position):
            print(f"  {lesson.position:>3}  {lesson.title}", flush=True)
        if result.skipped:
            print(f"跳过 {len(result.skipped)} 个内容相同、已经导入过的文件", flush=True)
    print("WeStudy 正在运行的话已经开始处理视频；没在运行的话，下次启动时开始。", flush=True)
    return 0


def cmd_course_intake(args: argparse.Namespace) -> int:
    """把课程管理器处理完的新课时导入对应课程（每天由课程管理器的计划任务调用）。"""
    from .app import upgrade_db
    from .db import session_scope
    from .importer import intake_course_manager

    _use_data_dir(args.data)
    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"没有找到“{root}”", flush=True)
        return 1
    upgrade_db()
    with session_scope() as db:
        user = _find_user(db, args.email)
        if user is None:
            print("没有找到账号：先打开 WeStudy 创建管理员，或用 --email 指定已有账号", flush=True)
            return 1
        try:
            result = intake_course_manager(
                db, user, root, args.dry_run, report=lambda line: print(line, flush=True)
            )
        except ValueError as exc:
            print(str(exc), flush=True)
            return 1
        verb = "要导入" if args.dry_run else "导入了"
        print(f"{verb} {len(result.items)} 个课时", flush=True)
        for item in result.items:
            where = f"{item.subject}/{item.category}"
            print(f"  {where}  {item.title}  ← {item.video.name}", flush=True)
        if result.moved:
            verb = "要换到另一门课" if args.dry_run else "换到了另一门课"
            print(f"{verb}：{len(result.moved)} 个课时", flush=True)
            for move in result.moved:
                target = (
                    move.target.name if move.target else f"{move.source.subject}/{move.category}"
                )
                why = "补上了老师的小科" if move.refile else "按内容"
                print(f"  「{move.from_name}」→「{target}」{move.title}（{why}）", flush=True)
        for course in result.created:
            print(f"新建了课程「{course.name}」", flush=True)
        if result.waiting:
            print(f"{len(result.waiting)} 个课时课程管理器还没处理完，下次再导入", flush=True)
    return 0


def cmd_reset_password(args: argparse.Namespace) -> int:
    """忘了密码：在这台电脑上直接重设。其他设备上的登录全部失效。"""
    import getpass

    from sqlalchemy import delete

    from .app import upgrade_db
    from .auth import check_password, hash_password
    from .db import session_scope
    from .errors import ApiError
    from .models import LoginSession

    _use_data_dir(args.data)
    upgrade_db()
    with session_scope() as db:
        user = _find_user(db, args.email)
        if user is None:
            print("没有找到这个账号", flush=True)
            return 1
        if args.password_stdin:
            password = sys.stdin.readline().rstrip("\r\n")
        else:
            password = getpass.getpass(f"给 {user.email} 设一个新密码：")
            if getpass.getpass("再输入一次：") != password:
                print("两次输入的不一样", flush=True)
                return 1
        try:
            check_password(password, user.email)
        except ApiError as exc:
            print(exc.message, flush=True)
            return 1
        user.password_hash = hash_password(password)
        db.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
        print(f"{user.email} 的密码已经重设，请用新密码登录", flush=True)
    return 0


# 备份时一起复制的小文件和目录；视频很大，要加 --videos 才复制
BACKUP_FILES = ("secret.key", "config.toml")
BACKUP_DIRS = ("answers", "documents", "subjects")


def _copy_tree(source: Path, target: Path) -> tuple[int, int]:
    """把一个目录复制过去，大小和修改时间都没变的文件跳过。返回（复制了几个，一共多少字节）。"""
    copied = total = 0
    for path in source.rglob("*"):
        if not path.is_file():
            continue
        destination = target / path.relative_to(source)
        stat = path.stat()
        if destination.is_file():
            there = destination.stat()
            if there.st_size == stat.st_size and int(there.st_mtime) >= int(stat.st_mtime):
                continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, destination)
        copied += 1
        total += stat.st_size
    return copied, total


def cmd_backup(args: argparse.Namespace) -> int:
    """备份到另一个文件夹。服务运行着也可以做：数据库用 SQLite 自带的在线备份。"""
    import sqlite3

    from .config import get_config

    _use_data_dir(args.data)
    config = get_config()
    target = Path(args.target).resolve()
    if target == config.data_dir or config.data_dir in target.parents:
        print("备份的目标不能在数据目录里面", flush=True)
        return 1
    if not config.db_path.is_file():
        print(f"数据目录 {config.data_dir} 里还没有数据", flush=True)
        return 1
    target.mkdir(parents=True, exist_ok=True)

    staging = target / "westudy.db.tmp"
    source = sqlite3.connect(config.db_path)
    try:
        destination = sqlite3.connect(staging)
        try:
            source.backup(destination)
        finally:
            destination.close()
    finally:
        source.close()
    staging.replace(target / "westudy.db")
    print(f"数据库 → {target / 'westudy.db'}", flush=True)

    for name in BACKUP_FILES:
        if (config.data_dir / name).is_file():
            shutil.copy2(config.data_dir / name, target / name)
    folders = [*BACKUP_DIRS, "videos"] if args.videos else list(BACKUP_DIRS)
    for name in folders:
        if not (config.data_dir / name).is_dir():
            continue
        copied, size = _copy_tree(config.data_dir / name, target / name)
        if copied:
            print(f"{name}/：复制了 {copied} 个文件（{size / 1e6:.1f} MB）", flush=True)
    if not args.videos:
        print("没有复制视频（很大）。要一起备份，加上 --videos。", flush=True)
    print("本地模型和运行环境没有备份：换电脑后在 设置 → 本地模型 里重新下载。", flush=True)
    return 0


def _same_volume(a: Path, b: Path) -> bool:
    """两个位置在不在同一个盘上（在的话能用硬链接，不多占空间）。"""
    if sys.platform == "win32":
        return a.resolve().anchor.lower() == b.resolve().anchor.lower()
    return a.stat().st_dev == b.stat().st_dev


def cmd_migrate_v1(args: argparse.Namespace) -> int:
    """一次性：把旧系统的数据搬进一个空的新数据目录。只读旧系统。"""
    import psycopg

    from .app import upgrade_db
    from .config import get_config
    from .db import session_scope
    from .migrate_v1 import Options, VideoMode, migrate, read_old_env

    _use_data_dir(args.data)
    old_root = Path(args.old_root).resolve() if args.old_root else None
    env = read_old_env(old_root) if old_root else {}
    url = args.source or env.get("WESTUDY_DATABASE_URL", "")
    if args.old_data:
        old_data = Path(args.old_data).resolve()
    elif old_root:
        old_data = (old_root / env.get("WESTUDY_STORAGE_ROOT", "data")).resolve()
    else:
        old_data = Path()
    if not url or not old_data.is_dir():
        print("要说明旧系统在哪：--old-root 旧项目的文件夹（里面有 .env 和 data）,", flush=True)
        print("或者 --from postgresql://… 加 --old-data 旧数据目录", flush=True)
        return 1
    config = get_config()
    videos: VideoMode = args.videos or (
        "link" if _same_volume(old_data, config.data_dir) else "copy"
    )
    how = {
        "link": "硬链接（不多占空间）",
        "copy": "复制（要占和旧视频一样大的空间）",
        "skip": "不搬",
    }
    print(f"旧数据目录：{old_data}", flush=True)
    print(f"新数据目录：{config.data_dir}", flush=True)
    print(f"视频：{how[videos]}", flush=True)
    upgrade_db()
    options = Options(
        old_url=url,
        old_data=old_data,
        master_key=args.master_key or env.get("WESTUDY_MASTER_KEY", ""),
        videos=videos,
        verify=not args.no_verify,
        courses=tuple(args.course or ()),
    )
    try:
        with session_scope() as db:
            report = migrate(db, options, say=lambda line: print(line, flush=True))
    except ValueError as exc:
        print(str(exc), flush=True)
        return 1
    except psycopg.OperationalError as exc:
        print(f"连不上旧数据库（迁移时旧系统的 PostgreSQL 要开着）：{exc}", flush=True)
        return 1
    print("\n".join(report.lines()), flush=True)
    print(f"这份报告也存在 {config.data_dir / 'migration-report.txt'}", flush=True)
    print("接下来：用这个数据目录启动 WeStudy，到 设置 → 模型 点一次“测试并保存”。", flush=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    from .config import use_bundled_tools

    use_bundled_tools()
    parser = argparse.ArgumentParser(prog="westudy", description="WeStudy 服务与工具")
    sub = parser.add_subparsers(dest="command", required=True)

    serve = sub.add_parser("serve", help="启动服务")
    serve.add_argument("--data", help="数据目录")
    serve.add_argument("--port", type=int, help="端口（默认 9378）")
    serve.add_argument("--open", action="store_true", help="启动后打开浏览器")
    serve.set_defaults(func=cmd_serve)

    desktop = sub.add_parser("desktop", help="托盘图标 + 后台服务（安装版双击启动的就是它）")
    desktop.add_argument("--data", help="数据目录")
    desktop.add_argument("--quiet", action="store_true", help="启动时不打开浏览器")
    desktop.set_defaults(func=cmd_desktop)

    openapi = sub.add_parser("openapi", help="输出接口描述（JSON）")
    openapi.set_defaults(func=cmd_openapi)

    sample = sub.add_parser("sample", help="导入一节示例课")
    sample.add_argument("--data", help="数据目录")
    sample.add_argument("--email", help="导入到哪个账号（默认第一个账号）")
    sample.add_argument("--video", help="用这个视频文件，不现场合成")
    sample.add_argument(
        "--unprepared", action="store_true", help="只导入视频和字幕，单元交给已配置的模型去整理"
    )
    sample.set_defaults(func=cmd_sample)

    importer = sub.add_parser("import", help="批量导入一个文件夹里的视频")
    importer.add_argument("folder", help="放视频的文件夹（也可以是单个视频文件）")
    importer.add_argument("--course", help="课程名称（默认用文件夹名）；已有同名课程就加到里面")
    importer.add_argument("--subject", help="新建课程时的科目，例如 数学")
    importer.add_argument("--category", help="新建课程时的分类，例如 基础")
    importer.add_argument("--email", help="导入到哪个账号（默认第一个管理员）")
    importer.add_argument("--data", help="数据目录")
    importer.set_defaults(func=cmd_import)

    intake = sub.add_parser("course-intake", help="导入课程管理器处理完的新课时")
    intake.add_argument("root", help="课程管理器的课程目录（科目/分类/视频）")
    intake.add_argument("--email", help="导入到哪个账号（默认第一个管理员）")
    intake.add_argument("--dry-run", action="store_true", help="只列出要导入的课时")
    intake.add_argument("--data", help="数据目录")
    intake.set_defaults(func=cmd_course_intake)

    reset = sub.add_parser("reset-password", help="重设一个账号的密码")
    reset.add_argument("--email", help="哪个账号（默认第一个管理员）")
    reset.add_argument("--password-stdin", action="store_true", help="从标准输入读新密码")
    reset.add_argument("--data", help="数据目录")
    reset.set_defaults(func=cmd_reset_password)

    backup = sub.add_parser("backup", help="备份数据（服务运行着也可以）")
    backup.add_argument("target", help="备份到哪个文件夹")
    backup.add_argument("--videos", action="store_true", help="连视频一起备份（很大）")
    backup.add_argument("--data", help="数据目录")
    backup.set_defaults(func=cmd_backup)

    # 只在第一个正式版本里提供，之后删除
    old = sub.add_parser("migrate-v1", help="一次性：把旧系统的数据搬进一个空的新数据目录")
    old.add_argument(
        "--old-root", help="旧项目的文件夹（从里面的 .env 读数据库地址、数据目录、主密钥）"
    )
    old.add_argument(
        "--from", dest="source", help="旧数据库地址 postgresql://…（不用 --old-root 时）"
    )
    old.add_argument("--old-data", help="旧数据目录（不用 --old-root 时）")
    old.add_argument("--master-key", help="旧系统的主密钥，用来解开模型密钥（不用 --old-root 时）")
    old.add_argument("--data", help="新数据目录（必须是空的）")
    old.add_argument(
        "--videos",
        choices=["link", "copy", "skip"],
        help="视频怎么搬：link 硬链接、copy 复制、skip 不搬（默认：同一个盘用硬链接，否则复制）",
    )
    old.add_argument(
        "--no-verify",
        action="store_true",
        help="不核对视频文件的 SHA-256（快，但不检查文件是否完好）",
    )
    old.add_argument("--course", action="append", help="只搬这门课（可以写多次）；不写就全搬")
    old.set_defaults(func=cmd_migrate_v1)

    args = parser.parse_args(argv)
    result: int = args.func(args)
    return result


if __name__ == "__main__":
    raise SystemExit(main())
