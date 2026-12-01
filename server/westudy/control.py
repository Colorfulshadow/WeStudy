"""跑服务，并让它能自己重新监听：切换“允许局域网访问”后要换监听地址，服务自己重启一下。

serve_forever() 一轮一轮地跑 uvicorn；设置接口保存好配置后调用 request_restart()，
当前这一轮退出，按新配置再起一轮。后台任务不受影响（不停、不重跑）。

服务退出时最多等 GRACE_SECONDS 秒：别的标签页里放到一半的视频、浏览器留着的连接会一直占着，
不设上限的话服务就停不下来（uvicorn 的 timeout_graceful_shutdown）。
"""

from __future__ import annotations

import faulthandler
import logging
import sys
import threading
from collections.abc import Callable
from typing import Any

from .config import Config, get_config, reset_config_cache

log = logging.getLogger("westudy.control")

GRACE_SECONDS = 2

_server: Any = None
_restart = False
_stopped = False


def server_config(config: Config) -> Any:
    import uvicorn

    from .app import create_app

    return uvicorn.Config(
        create_app(),
        host=config.host,
        port=config.port,
        log_level="warning",
        timeout_graceful_shutdown=GRACE_SECONDS,
        # 前面有 HTTPS 反向代理时：只信 config.toml 里列出的代理带来的 X-Forwarded-For / -Proto
        # （这样登录限速按真实来源算，cookie 也会标成只走 https）。没列就只信本机
        proxy_headers=True,
        forwarded_allow_ips=list(config.proxies) or "127.0.0.1",
    )


def serve_forever(announce: Callable[[Config], None] | None = None) -> None:
    """跑到退出为止。每一轮开始监听前调用 announce（命令行用它打印地址）。"""
    import uvicorn

    global _server, _restart
    # 退出时还有放到一半的视频流：到点就不等了，这不是需要用户知道的错误
    logging.getLogger("uvicorn.error").addFilter(
        lambda record: "timeout graceful shutdown exceeded" not in record.getMessage()
    )
    while not _stopped:
        reset_config_cache()
        config = get_config()
        if announce is not None:
            announce(config)
        server = uvicorn.Server(server_config(config))
        _server, _restart = server, False
        if _stopped:  # 还没开始监听就点了“退出”
            return
        server.run()
        if not _restart:
            return


def restart_pending() -> bool:
    return _restart


def stop() -> None:
    """让服务退出（托盘菜单里点了“退出”）。"""
    global _restart, _stopped
    _restart, _stopped = False, True
    if _server is not None:
        _server.should_exit = True


def request_restart(delay: float = 0.6) -> bool:
    """稍后重启（先让当前这个请求回完）。不是用 `westudy serve` 启动的就做不到，返回 False。"""
    global _restart
    server = _server
    if server is None:
        return False
    _restart = True

    def stuck() -> None:
        if _server is server:  # 这么久了还是原来那一轮：把各线程在干什么记下来，方便排查
            log.warning("重新监听卡住了，线程堆栈如下")
            faulthandler.dump_traceback(file=sys.stderr, all_threads=True)

    def stop() -> None:
        log.info("按新的设置重新监听")
        server.should_exit = True
        threading.Timer(GRACE_SECONDS + 15, stuck).start()

    threading.Timer(delay, stop).start()
    return True
