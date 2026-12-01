"""按 models.py 自动生成一份迁移。

用法（在 server/ 下）：
    uv run python scripts/migration.py "说明"            在现有迁移之后加一份
    uv run python scripts/migration.py --initial          发布前：重新生成唯一的初始迁移
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

from alembic import command
from alembic.config import Config

ROOT = Path(__file__).resolve().parent.parent
VERSIONS = ROOT / "westudy" / "migrations" / "versions"


def main() -> int:
    initial = "--initial" in sys.argv
    message = "initial" if initial else next((a for a in sys.argv[1:] if not a.startswith("-")), "")
    if not message:
        print(__doc__)
        return 2
    VERSIONS.mkdir(exist_ok=True)
    if initial:
        for old in VERSIONS.glob("*.py"):
            old.unlink()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        os.environ["WESTUDY_DATA"] = tmp
        from westudy.db import reset_engine

        cfg = Config()
        cfg.set_main_option("script_location", str(ROOT / "westudy" / "migrations"))
        command.upgrade(cfg, "head")
        existing = sorted(p.stem for p in VERSIONS.glob("*.py"))
        rev_id = f"{len(existing) + 1:04d}"
        command.revision(cfg, message=message, autogenerate=True, rev_id=rev_id)
        reset_engine()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
