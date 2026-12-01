from typing import Any, Literal

from alembic import context

from westudy import models  # noqa: F401  让全部表注册到 Base.metadata
from westudy.db import Base, UtcDateTime, get_engine


def render_item(type_: str, obj: Any, _autogen_context: Any) -> str | Literal[False]:
    # 迁移文件里不引用应用代码：UtcDateTime 在库里就是普通的 DateTime
    if type_ == "type" and isinstance(obj, UtcDateTime):
        return "sa.DateTime()"
    return False


with get_engine().connect() as connection:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        render_as_batch=True,  # SQLite 改表要整表重建
        render_item=render_item,
    )
    with context.begin_transaction():
        context.run_migrations()
