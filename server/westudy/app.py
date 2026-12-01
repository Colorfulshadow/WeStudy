"""创建 FastAPI 应用；启动时升级数据库、开后台任务循环。"""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from alembic import command
from alembic.config import Config as AlembicConfig
from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from . import (
    __version__,
    asking,
    auth,
    control,
    courses,
    documents,
    lessons,
    local_models,
    members,
    practice,
    review,
    search,
    settings,
    subjects,
    uploads,
)
from . import grading as _grading  # noqa: F401  登记后台任务的处理函数
from .config import get_config
from .db import get_engine, session_scope
from .errors import ApiError
from .jobs import runner
from .pipeline import media as _media  # noqa: F401
from .pipeline import pdf as _pdf  # noqa: F401
from .pipeline import prepare as _prepare  # noqa: F401
from .pipeline import stt as _stt  # noqa: F401

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def upgrade_db() -> None:
    get_engine()
    cfg = AlembicConfig()
    cfg.set_main_option("script_location", str(Path(__file__).parent / "migrations"))
    command.upgrade(cfg, "head")


def web_dir() -> Path | None:
    """网页文件的位置：安装包里和程序放在一起；开发时是仓库里的 web/dist。"""
    env = os.environ.get("WESTUDY_WEB")
    candidates = [Path(env)] if env else []
    here = Path(__file__).resolve().parent
    candidates += [here / "web", here.parent.parent / "web" / "dist"]
    for path in candidates:
        if (path / "index.html").exists():
            return path
    return None


class Health(BaseModel):
    status: str
    version: str
    needs_setup: bool  # 系统里还没有任何账号：登录页变成“创建管理员”
    instance: str  # 数据目录的记号，见 Config.instance


def setup_logging() -> None:
    """日志写到数据目录的 logs/westudy.log（按大小轮换），同时打到终端。"""
    root = logging.getLogger("westudy")
    if root.handlers:
        return
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
    file = RotatingFileHandler(
        get_config().dir("logs") / "westudy.log",
        maxBytes=2_000_000,
        backupCount=3,
        encoding="utf-8",
    )
    for handler in (file, logging.StreamHandler()):
        handler.setFormatter(formatter)
        root.addHandler(handler)
    root.setLevel(logging.INFO)


def _quiet_connection_resets(loop: asyncio.AbstractEventLoop, context: dict[str, Any]) -> None:
    # Windows 上，浏览器拖动视频进度时会中断正在传的请求，asyncio 把它当成异常打印一大段；这不是错误
    if isinstance(context.get("exception"), ConnectionResetError):
        return
    loop.default_exception_handler(context)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    asyncio.get_running_loop().set_exception_handler(_quiet_connection_resets)
    setup_logging()
    upgrade_db()
    local_models.forget_missing()
    runner.start()
    try:
        yield
    finally:
        # 只是换个监听地址重启时，后台任务照常跑，不停
        if not control.restart_pending():
            runner.stop()


def create_app() -> FastAPI:
    app = FastAPI(
        title="WeStudy",
        version=__version__,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )

    @app.exception_handler(ApiError)
    async def _api_error(_request: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse({"code": exc.code, "message": exc.message}, status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_request: Request, _exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            {"code": "invalid_request", "message": "提交的内容不完整或格式不对"}, status_code=422
        )

    @app.middleware("http")
    async def _login_state(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        # 改数据的请求必须来自本站页面，防止别的网站借用登录状态
        if request.method not in SAFE_METHODS and request.url.path.startswith("/api/"):
            origin = request.headers.get("origin")
            if origin and urlsplit(origin).netloc != request.headers.get("host"):
                return JSONResponse(
                    {"code": "cross_site", "message": "请求来源不对"}, status_code=403
                )
        response = await call_next(request)
        # 这次请求把登录的到期时间往后推了（auth.current_user）：浏览器里的 cookie 一起续上
        renewed = getattr(request.state, "renewed_session", None)
        if renewed:
            auth.set_session_cookie(response, renewed, request)
        return response

    api = APIRouter(prefix="/api")

    @api.get("/health", response_model=Health, tags=["健康"])
    def health() -> Health:
        with session_scope() as db:
            needs_setup = not auth.has_users(db)
        return Health(
            status="ok",
            version=__version__,
            needs_setup=needs_setup,
            instance=get_config().instance,
        )

    modules = (
        auth,
        courses,
        members,
        lessons,
        uploads,
        practice,
        review,
        asking,
        documents,
        search,
    )
    for module in (*modules, subjects, settings, local_models):
        api.include_router(module.router)
    app.include_router(api)

    @app.api_route(
        "/api/{rest:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        include_in_schema=False,
    )
    def _unknown_api(rest: str) -> JSONResponse:
        return JSONResponse({"code": "not_found", "message": "没有这个接口"}, status_code=404)

    web = web_dir()
    if web is not None:
        _mount_web(app, web)
    return app


def _mount_web(app: FastAPI, web: Path) -> None:
    index = web / "index.html"

    @app.get("/{path:path}", include_in_schema=False)
    def _web(path: str) -> FileResponse:
        target = (web / path).resolve()
        if path and target.is_file() and web in target.parents:
            headers = (
                {"Cache-Control": "public, max-age=31536000, immutable"}
                if path.startswith("assets/")
                else None
            )
            return FileResponse(target, headers=headers)
        # 单页应用：其余地址都交给前端路由
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
