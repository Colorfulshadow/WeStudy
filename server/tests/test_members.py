"""成员协作：课程邀请、角色、局域网访问开关。"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from westudy.config import reset_config_cache


def test_share_a_course(admin: TestClient, sample: int, join: Callable[..., TestClient]) -> None:
    course_id = admin.get(f"/api/lessons/{sample}").json()["course"]["id"]
    zhou = join("周老师", "zhou@example.com")
    wang = join("王同学", "wang@example.com")
    zhou_id = zhou.get("/api/me").json()["id"]
    wang_id = wang.get("/api/me").json()["id"]

    # 搜已注册的人：按名字或邮箱，不包括已经是成员的（自己）
    found = admin.get(f"/api/courses/{course_id}/members/candidates?q=example.com").json()
    assert {c["name"] for c in found} == {"周老师", "王同学"}
    assert [
        c["id"] for c in admin.get(f"/api/courses/{course_id}/members/candidates?q=周").json()
    ] == [zhou_id]

    # 邀请：周老师做协作者，王同学做学员。对方接受之前还不是成员
    for user_id, role in ((zhou_id, "editor"), (wang_id, "viewer")):
        invited = admin.post(
            f"/api/courses/{course_id}/members", json={"user_id": user_id, "role": role}
        )
        assert invited.status_code == 200, invited.text
    listing = admin.get(f"/api/courses/{course_id}/members").json()
    assert [m["role"] for m in listing["members"]] == ["owner"]
    assert {p["name"]: p["role"] for p in listing["pending"]} == {
        "周老师": "editor",
        "王同学": "viewer",
    }
    assert zhou.get(f"/api/courses/{course_id}").status_code == 404

    # 对方的课程库顶部出现邀请：谁邀请、哪门课
    [invite] = zhou.get("/api/course-invites").json()
    assert (invite["course_name"], invite["inviter_name"], invite["role"]) == (
        "高等数学·基础（示例）",
        "林知远",
        "editor",
    )
    assert zhou.post(f"/api/course-invites/{invite['id']}/accept").status_code == 204
    assert zhou.get("/api/course-invites").json() == []
    assert [c["role"] for c in zhou.get("/api/courses").json()] == ["editor"]
    # 别人的邀请动不了
    [other] = wang.get("/api/course-invites").json()
    assert zhou.post(f"/api/course-invites/{other['id']}/accept").status_code == 404
    assert wang.post(f"/api/course-invites/{other['id']}/accept").status_code == 204

    # 协作者能改课时，学员不能；成员看得到成员名单，但看不到还没接受的邀请
    assert (
        zhou.patch(f"/api/lessons/{sample}", json={"title": "第12讲：换元与分部"}).status_code
        == 200
    )
    assert wang.patch(f"/api/lessons/{sample}", json={"title": "乱改"}).status_code == 403
    assert wang.get(f"/api/lessons/{sample}").status_code == 200
    names = [m["name"] for m in wang.get(f"/api/courses/{course_id}/members").json()["members"]]
    assert names == ["林知远", "周老师", "王同学"]
    assert wang.get(f"/api/courses/{course_id}/members/candidates?q=a").status_code == 403

    # 每个人的进度只属于自己
    wang.put(f"/api/lessons/{sample}/progress", json={"unit_idx": 3, "learned_idx": 1})
    assert wang.get(f"/api/lessons/{sample}").json()["progress"]["unit_idx"] == 3
    assert admin.get(f"/api/lessons/{sample}").json()["progress"]["unit_idx"] == 1

    # 所有者改角色、移出成员；所有者自己不能被移出；成员可以自己退出
    changed = admin.patch(f"/api/courses/{course_id}/members/{wang_id}", json={"role": "editor"})
    assert {m["name"]: m["role"] for m in changed.json()["members"]}["王同学"] == "editor"
    assert zhou.delete(f"/api/courses/{course_id}/members/{wang_id}").status_code == 403
    admin_id = admin.get("/api/me").json()["id"]
    assert admin.delete(f"/api/courses/{course_id}/members/{admin_id}").status_code == 422
    assert admin.delete(f"/api/courses/{course_id}/members/{wang_id}").status_code == 204
    assert wang.get(f"/api/courses/{course_id}").status_code == 404
    assert zhou.delete(f"/api/courses/{course_id}/members/{zhou_id}").status_code == 204
    assert zhou.get("/api/courses").json() == []


def test_decline_and_withdraw_invites(
    admin: TestClient, sample: int, join: Callable[..., TestClient]
) -> None:
    course_id = admin.get(f"/api/lessons/{sample}").json()["course"]["id"]
    zhou = join()
    zhou_id = zhou.get("/api/me").json()["id"]
    body = {"user_id": zhou_id, "role": "viewer"}
    admin.post(f"/api/courses/{course_id}/members", json=body)
    [invite] = zhou.get("/api/course-invites").json()
    assert zhou.post(f"/api/course-invites/{invite['id']}/decline").status_code == 204
    assert admin.get(f"/api/courses/{course_id}/members").json()["pending"] == []
    # 再邀请一次，然后所有者撤回
    admin.post(f"/api/courses/{course_id}/members", json=body)
    assert admin.delete(f"/api/courses/{course_id}/members/{zhou_id}").status_code == 204
    assert zhou.get("/api/course-invites").json() == []


def test_lan_switch(admin: TestClient, data_dir: Path, join: Callable[..., TestClient]) -> None:
    network = admin.get("/api/settings/network").json()
    assert network["lan"] is False and network["port"] == 9378
    assert all(address.endswith(":9378") for address in network["addresses"])

    changed = admin.put("/api/settings/network", json={"lan": True}).json()
    # 测试里没有真的起服务，所以不会自己重启；配置已经写下来了
    assert changed["lan"] is True and changed["restarting"] is False
    assert "lan = true" in (data_dir / "config.toml").read_text(encoding="utf-8")
    assert join().put("/api/settings/network", json={"lan": False}).status_code == 403


def test_lan_fixed_by_environment(
    admin: TestClient, data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Docker 镜像用 WESTUDY_LAN=1 启动：访问范围靠端口映射，设置页里的开关改不了。"""
    monkeypatch.setenv("WESTUDY_LAN", "1")
    reset_config_cache()
    network = admin.get("/api/settings/network").json()
    assert network["lan"] is True and network["fixed"] is True
    assert network["addresses"] == []  # 容器自己的地址别人用不了，不列
    refused = admin.put("/api/settings/network", json={"lan": False})
    assert refused.status_code == 409 and refused.json()["code"] == "fixed"
    assert not (data_dir / "config.toml").exists()
    # 和现在一样：不算改动
    assert admin.put("/api/settings/network", json={"lan": True}).status_code == 200
