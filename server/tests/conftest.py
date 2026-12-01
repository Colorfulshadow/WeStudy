from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fake_llm import FakeLlm
from fastapi.testclient import TestClient

from westudy.config import reset_config_cache
from westudy.db import reset_engine
from westudy.pipeline.media import run_ffmpeg

ORIGIN = {"origin": "http://testserver"}


@pytest.fixture
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    monkeypatch.setenv("WESTUDY_DATA", str(tmp_path))
    monkeypatch.delenv("WESTUDY_PORT", raising=False)
    monkeypatch.delenv("WESTUDY_LAN", raising=False)
    reset_config_cache()
    reset_engine()
    yield tmp_path
    reset_engine()
    reset_config_cache()


@pytest.fixture
def client(data_dir: Path) -> Iterator[TestClient]:
    from westudy import auth
    from westudy.app import create_app

    auth._failures.clear()
    with TestClient(create_app(), headers=ORIGIN) as c:
        yield c


@pytest.fixture
def admin(client: TestClient) -> TestClient:
    """已创建管理员并登录的客户端。"""
    response = client.post(
        "/api/setup",
        json={"name": "林知远", "email": "admin@example.com", "password": "correct-horse"},
    )
    assert response.status_code == 200, response.text
    return client


@pytest.fixture
def join(admin: TestClient) -> Callable[[str, str], TestClient]:
    """管理员生成邀请，返回一个以新成员身份登录的客户端。"""
    from westudy.app import create_app

    def _join(name: str = "周老师", email: str = "zhou@example.com") -> TestClient:
        token = admin.post("/api/admin/invites").json()["token"]
        guest = TestClient(create_app(), headers=ORIGIN)
        accepted = guest.post(
            f"/api/invites/{token}/accept",
            json={"name": name, "email": email, "password": "another-pass"},
        )
        assert accepted.status_code == 200, accepted.text
        return guest

    return _join


@pytest.fixture(scope="session")
def tiny_video(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """两秒钟的小视频，代替示例课里那段 3 小时的占位视频。"""
    path = tmp_path_factory.mktemp("media") / "tiny.mp4"
    args: list[str | Path] = ["-f", "lavfi", "-i", "testsrc=s=320x180:r=5"]
    args += ["-f", "lavfi", "-i", "sine=f=440:r=16000", "-t", "2"]
    args += ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac"]
    args += ["-movflags", "+faststart", path]
    run_ffmpeg(args)
    return path


def _import_sample(video: Path, prepared: bool) -> int:
    from sqlalchemy import select

    from westudy.db import session_scope
    from westudy.models import User
    from westudy.sample import import_sample

    with session_scope() as db:
        user = db.scalars(select(User).order_by(User.id)).first()
        assert user is not None
        return import_sample(db, user, video, prepared=prepared).id


@pytest.fixture
def sample(admin: TestClient, tiny_video: Path) -> int:
    """示例课已导入到管理员名下；返回课时 id。"""
    return _import_sample(tiny_video, prepared=True)


@pytest.fixture
def raw_sample(admin: TestClient, tiny_video: Path) -> int:
    """只有视频和字幕、还没整理的示例课；返回课时 id。"""
    return _import_sample(tiny_video, prepared=False)


@pytest.fixture
def fake_llm() -> Iterator[FakeLlm]:
    """假的模型服务（两种协议都会说）。"""
    server = FakeLlm().start()
    yield server
    server.stop()


def wait_until(check: Callable[[], object], timeout: float = 30.0) -> None:
    """后台任务是异步跑的：等到条件成立。"""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if check():
            return
        time.sleep(0.05)
    raise AssertionError("等了太久，条件一直没有成立")
