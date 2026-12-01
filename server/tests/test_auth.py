from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from westudy.app import create_app
from westudy.auth import COOKIE, SESSION_LIFETIME
from westudy.db import session_scope, utcnow
from westudy.models import LoginSession


def test_first_run_creates_admin_then_login(client: TestClient) -> None:
    assert client.get("/api/health").json()["needs_setup"] is True
    assert client.get("/api/me").status_code == 401

    body = {"name": "林知远", "email": "Admin@Example.com", "password": "correct-horse"}
    created = client.post("/api/setup", json=body)
    assert created.status_code == 200
    assert created.json() == {
        "id": 1,
        "name": "林知远",
        "email": "admin@example.com",
        "role": "admin",
    }
    assert client.get("/api/health").json()["needs_setup"] is False
    assert client.get("/api/me").json()["role"] == "admin"

    # 第二次创建管理员被拒绝
    assert client.post("/api/setup", json=body).status_code == 409

    assert client.post("/api/logout").status_code == 204
    assert client.get("/api/me").status_code == 401

    wrong = client.post("/api/login", json={"email": "admin@example.com", "password": "nope"})
    assert wrong.status_code == 401
    assert wrong.json()["code"] == "invalid_credentials"

    ok = client.post("/api/login", json={"email": "admin@example.com", "password": "correct-horse"})
    assert ok.status_code == 200
    assert client.get("/api/me").status_code == 200


def test_password_rules(client: TestClient) -> None:
    short = client.post("/api/setup", json={"name": "a", "email": "a@b.c", "password": "1234567"})
    assert short.status_code == 422
    assert short.json()["code"] == "weak_password"
    same = client.post("/api/setup", json={"name": "a", "email": "a@b.cn", "password": "A@B.cn "})
    assert same.status_code == 422


def test_login_throttled_after_five_failures(admin: TestClient) -> None:
    admin.post("/api/logout")
    for _ in range(5):
        r = admin.post("/api/login", json={"email": "admin@example.com", "password": "wrong-one"})
        assert r.status_code == 401
    blocked = admin.post(
        "/api/login", json={"email": "admin@example.com", "password": "correct-horse"}
    )
    assert blocked.status_code == 429


def test_cross_site_write_is_rejected(admin: TestClient) -> None:
    r = admin.post("/api/logout", headers={"origin": "http://evil.example"})
    assert r.status_code == 403
    assert admin.get("/api/me").status_code == 200


def test_login_stays_while_used(admin: TestClient, sample: int) -> None:
    """常用就不掉线；连续 15 天没用才要重新登录。"""
    credentials = {"email": "admin@example.com", "password": "correct-horse"}
    fresh = admin.post("/api/login", json=credentials)
    assert "Max-Age=1296000" in fresh.headers["set-cookie"]  # 15 天
    token = admin.cookies[COOKIE]

    def expires() -> datetime:
        with session_scope() as db:
            rows = db.scalars(select(LoginSession).order_by(LoginSession.id)).all()
            return rows[-1].expires_at

    def last_used(days_ago: float) -> None:
        """把这次登录改成“上一次使用是这么多天以前”。"""
        with session_scope() as db:
            rows = db.scalars(select(LoginSession).order_by(LoginSession.id)).all()
            rows[-1].expires_at = utcnow() + SESSION_LIFETIME - timedelta(days=days_ago)

    # 刚用过：不用每个请求都往后推
    first = expires()
    quiet = admin.get("/api/me")
    assert quiet.status_code == 200 and "set-cookie" not in quiet.headers
    assert expires() == first

    # 5 天后再用：到期时间推到从现在起 15 天，浏览器里的 cookie 一起续上（还是同一个）
    last_used(5)
    used = admin.get("/api/me")
    assert used.status_code == 200
    assert f"{COOKIE}={token}" in used.headers["set-cookie"]
    assert "Max-Age=1296000" in used.headers["set-cookie"]
    assert timedelta(days=14, hours=23) < expires() - utcnow() <= timedelta(days=15)

    # 看视频也算在用（这个接口直接返回文件，不是 JSON）
    last_used(14)
    video = admin.get(f"/api/lessons/{sample}/video", headers={"range": "bytes=0-9"})
    assert video.status_code == 206
    assert "Max-Age=1296000" in video.headers["set-cookie"]
    assert expires() - utcnow() > timedelta(days=14, hours=23)

    # 连续 15 天没用：重新登录
    last_used(15.01)
    assert admin.get("/api/me").status_code == 401
    assert admin.post("/api/login", json=credentials).status_code == 200
    assert admin.get("/api/me").status_code == 200


def test_invite_flow(admin: TestClient) -> None:
    created = admin.post("/api/admin/invites").json()
    token = created["token"]
    assert created["status"] == "pending"

    with TestClient(create_app(), headers={"origin": "http://testserver"}) as guest:
        assert guest.get(f"/api/invites/{token}").json() == {"inviter_name": "林知远"}
        accepted = guest.post(
            f"/api/invites/{token}/accept",
            json={"name": "周老师", "email": "zhou@example.com", "password": "another-pass"},
        )
        assert accepted.status_code == 200
        assert accepted.json()["role"] == "member"
        # 链接只能用一次
        assert guest.get(f"/api/invites/{token}").status_code == 404
        # 普通成员进不了管理接口
        assert guest.get("/api/admin/users").status_code == 403

    rows = admin.get("/api/admin/invites").json()
    assert rows[0]["status"] == "used"
    assert rows[0]["used_by_name"] == "周老师"

    # 撤销另一条没用过的邀请
    other = admin.post("/api/admin/invites").json()
    assert admin.delete(f"/api/admin/invites/{other['id']}").status_code == 204
    assert admin.get(f"/api/invites/{other['token']}").status_code == 404


def test_last_admin_cannot_be_demoted(admin: TestClient) -> None:
    r = admin.patch("/api/admin/users/1", json={"role": "member"})
    assert r.status_code == 409
    assert r.json()["code"] == "last_admin"


def test_change_password(admin: TestClient) -> None:
    bad = admin.patch("/api/me", json={"current_password": "x", "new_password": "new-password-1"})
    assert bad.status_code == 422
    ok = admin.patch(
        "/api/me", json={"current_password": "correct-horse", "new_password": "new-password-1"}
    )
    assert ok.status_code == 200
    admin.post("/api/logout")
    r = admin.post("/api/login", json={"email": "admin@example.com", "password": "new-password-1"})
    assert r.status_code == 200


def test_behind_a_reverse_proxy(data_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """前面有 HTTPS 反向代理：只有 config.toml 里列出的代理说的“真实来源、是 https”才算数。"""
    from westudy import auth, control
    from westudy.config import get_config, load_config, reset_config_cache, save_config

    body = {"name": "林知远", "email": "admin@example.com", "password": "correct-horse"}
    forwarded = {"x-forwarded-proto": "https", "x-forwarded-for": "203.0.113.9"}
    origin = {"origin": "https://study.example.com", "host": "study.example.com"}

    def served() -> TestClient:
        reset_config_cache()
        settings = control.server_config(get_config())
        settings.load()  # uvicorn 在这里把“信任代理”这一层包到应用外面
        return TestClient(settings.loaded_app)

    # 没有列出代理：它带的头不算数，cookie 不会标成只走 https
    auth._failures.clear()
    with served() as client:
        created = client.post("/api/setup", json=body, headers={**forwarded, **origin})
        assert created.status_code == 200
        assert "secure" not in created.headers["set-cookie"].lower()

    # 列出来以后（测试客户端的来源名字是 testclient）：cookie 只走 https，限速按真实来源记
    (data_dir / "config.toml").write_text(
        'lan = true\nproxies = ["testclient"]\n', encoding="utf-8"
    )
    with served() as client:
        wrong = {"email": body["email"], "password": "不对的密码"}
        assert (
            client.post("/api/login", json=wrong, headers={**forwarded, **origin}).status_code
            == 401
        )
        assert any("203.0.113.9" in key for key in auth._failures)
        logged = client.post("/api/login", json=body, headers={**forwarded, **origin})
        assert logged.status_code == 200 and "secure" in logged.headers["set-cookie"].lower()
        # 代理没有把 Host 换成域名的话，改数据的请求会被当成别的网站发来的
        refused = client.post("/api/logout", headers={**forwarded, "origin": origin["origin"]})
        assert refused.status_code == 403

    # 在设置页改别的项，手写的 proxies 要原样留着
    config = load_config(data_dir)
    assert config.proxies == ("testclient",) and config.lan is True
    save_config(config)
    assert load_config(data_dir).proxies == ("testclient",)
    # 服务启动以后才手写进文件的也一样：保存时照文件里的留着，不用内存里那份旧的
    (data_dir / "config.toml").write_text('proxies = ["10.0.0.1"]\n', encoding="utf-8")
    save_config(config)
    assert load_config(data_dir).proxies == ("10.0.0.1",)
    reset_config_cache()
