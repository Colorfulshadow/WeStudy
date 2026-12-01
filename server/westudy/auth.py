"""登录、会话、首次创建管理员、平台邀请。"""

from __future__ import annotations

import hashlib
import re
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta
from typing import Annotated, Literal

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .db import get_db, utcnow
from .errors import ApiError, conflict, forbidden, invalid, not_found
from .models import Invite, LoginSession, User

router = APIRouter(tags=["账号"])

COOKIE = "westudy_session"
# 常用就不掉线：每次使用都把到期时间推到 15 天以后；连续 15 天没用过才要重新登录
SESSION_LIFETIME = timedelta(days=15)
SESSION_RENEW_EVERY = timedelta(hours=1)  # 往后推这件事最多一小时做一次，不用每个请求都写数据库
INVITE_LIFETIME = timedelta(days=7)
MIN_PASSWORD = 8
MAX_PASSWORD = 256

# 登录失败限速：同一账号 15 分钟内 5 次，同一来源 50 次
THROTTLE_WINDOW = 15 * 60
MAX_FAILURES_PER_ACCOUNT = 5
MAX_FAILURES_PER_CLIENT = 50

_EMAIL = re.compile(r"[^@\s]+@[^@\s]+")
_hasher = PasswordHasher()
_failures: dict[str, deque[float]] = defaultdict(deque)
_failures_lock = threading.Lock()


# ---------- 密码与令牌 ----------


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(stored: str, password: str) -> bool:
    try:
        return _hasher.verify(stored, password)
    except (VerificationError, InvalidHashError):
        return False


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def normalize_email(email: str) -> str:
    value = email.strip().lower()
    if not _EMAIL.fullmatch(value) or len(value) > 254:
        raise invalid("bad_email", "邮箱格式不对")
    return value


def check_password(password: str, email: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise invalid("weak_password", f"密码至少 {MIN_PASSWORD} 个字符")
    if len(password) > MAX_PASSWORD:
        raise invalid("weak_password", f"密码不能超过 {MAX_PASSWORD} 个字符")
    if password.strip().lower() == email:
        raise invalid("weak_password", "密码不能和邮箱相同")


def _throttle_check(keys: list[tuple[str, int]]) -> None:
    now = time.monotonic()
    with _failures_lock:
        for key, limit in keys:
            recent = _failures[key]
            while recent and now - recent[0] > THROTTLE_WINDOW:
                recent.popleft()
            if len(recent) >= limit:
                minutes = max(1, int((THROTTLE_WINDOW - (now - recent[0])) // 60) + 1)
                raise ApiError(429, "too_many_attempts", f"尝试次数太多，约 {minutes} 分钟后再试")


def _throttle_fail(keys: list[tuple[str, int]]) -> None:
    now = time.monotonic()
    with _failures_lock:
        for key, _ in keys:
            _failures[key].append(now)


# ---------- 会话 ----------


def set_session_cookie(response: Response, token: str, request: Request) -> None:
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(SESSION_LIFETIME.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
        path="/",
    )


def _start_session(db: Session, user: User, request: Request, response: Response) -> None:
    token = secrets.token_urlsafe(32)
    db.add(
        LoginSession(
            token_hash=token_digest(token),
            user_id=user.id,
            expires_at=utcnow() + SESSION_LIFETIME,
        )
    )
    set_session_cookie(response, token, request)


def current_user(request: Request, db: Annotated[Session, Depends(get_db)]) -> User:
    token = request.cookies.get(COOKIE)
    if token:
        row = db.execute(
            select(LoginSession, User)
            .join(User, User.id == LoginSession.user_id)
            .where(LoginSession.token_hash == token_digest(token))
        ).first()
        if row is not None:
            session, user = row
            now = utcnow()
            if session.expires_at > now and not user.disabled:
                if session.expires_at - now < SESSION_LIFETIME - SESSION_RENEW_EVERY:
                    # 在用：到期时间往后推。浏览器里的 cookie 由 app.py 的中间件跟着续上
                    # （在这里续不了：接口直接返回视频、图片这类响应时，这里设的头带不出去）
                    session.expires_at = now + SESSION_LIFETIME
                    db.commit()
                    request.state.renewed_session = token
                return user
    raise ApiError(401, "not_logged_in", "请先登录")


def require_admin(user: Annotated[User, Depends(current_user)]) -> User:
    if user.role != "admin":
        raise forbidden("只有管理员能做这个操作")
    return user


CurrentUser = Annotated[User, Depends(current_user)]
AdminUser = Annotated[User, Depends(require_admin)]
Db = Annotated[Session, Depends(get_db)]


# ---------- 接口：账号 ----------


class Me(BaseModel):
    id: int
    name: str
    email: str
    role: Literal["admin", "member"]


class SetupIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: str
    password: str


class LoginIn(BaseModel):
    email: str
    password: str


class MePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    current_password: str | None = None
    new_password: str | None = None


def _me(user: User) -> Me:
    return Me(id=user.id, name=user.name, email=user.email, role=user.role)


def has_users(db: Session) -> bool:
    return db.scalar(select(func.count()).select_from(User)) != 0


@router.post("/setup", response_model=Me)
def setup(body: SetupIn, request: Request, response: Response, db: Db) -> Me:
    """系统里还没有任何账号时，创建管理员并登录。"""
    if has_users(db):
        raise conflict("already_set_up", "已经有管理员账号了，请直接登录")
    email = normalize_email(body.email)
    check_password(body.password, email)
    user = User(
        name=body.name.strip(),
        email=email,
        password_hash=hash_password(body.password),
        role="admin",
    )
    db.add(user)
    db.flush()
    _start_session(db, user, request, response)
    db.commit()
    return _me(user)


@router.post("/login", response_model=Me)
def login(body: LoginIn, request: Request, response: Response, db: Db) -> Me:
    email = body.email.strip().lower()
    client = request.client.host if request.client else "unknown"
    keys = [
        (f"account:{email}", MAX_FAILURES_PER_ACCOUNT),
        (f"client:{client}", MAX_FAILURES_PER_CLIENT),
    ]
    _throttle_check(keys)
    user = db.scalar(select(User).where(User.email == email))
    ok = (
        user is not None
        and len(body.password) <= MAX_PASSWORD
        and verify_password(user.password_hash, body.password)
    )
    if not ok or user is None:
        _throttle_fail(keys)
        raise ApiError(401, "invalid_credentials", "邮箱或密码不对")
    if user.disabled:
        raise ApiError(403, "account_disabled", "这个账号已被停用")
    if _hasher.check_needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
    _start_session(db, user, request, response)
    db.commit()
    return _me(user)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Db) -> None:
    token = request.cookies.get(COOKIE)
    if token:
        db.execute(delete(LoginSession).where(LoginSession.token_hash == token_digest(token)))
        db.commit()
    response.delete_cookie(COOKIE, path="/")


@router.get("/me", response_model=Me)
def get_me(user: CurrentUser) -> Me:
    return _me(user)


@router.patch("/me", response_model=Me)
def patch_me(body: MePatch, request: Request, user: CurrentUser, db: Db) -> Me:
    if body.name is not None:
        user.name = body.name.strip()
    if body.new_password is not None:
        if not body.current_password or not verify_password(
            user.password_hash, body.current_password
        ):
            raise invalid("wrong_password", "当前密码不对")
        check_password(body.new_password, user.email)
        user.password_hash = hash_password(body.new_password)
        # 改密码后，其他设备上的登录全部失效
        keep = token_digest(request.cookies.get(COOKIE, ""))
        db.execute(
            delete(LoginSession).where(
                LoginSession.user_id == user.id, LoginSession.token_hash != keep
            )
        )
    db.commit()
    return _me(user)


# ---------- 接口：接受邀请 ----------


class InviteInfo(BaseModel):
    inviter_name: str


class AcceptIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: str
    password: str


def _pending_invite(db: Session, token: str) -> Invite:
    invite = db.scalar(select(Invite).where(Invite.token_hash == token_digest(token)))
    if (
        invite is None
        or invite.used_at is not None
        or invite.revoked_at is not None
        or invite.expires_at <= utcnow()
    ):
        raise ApiError(404, "invite_invalid", "邀请链接无效、已使用或已过期，请联系管理员重新邀请")
    return invite


@router.get("/invites/{token}", response_model=InviteInfo)
def inspect_invite(token: str, db: Db) -> InviteInfo:
    invite = _pending_invite(db, token)
    inviter = db.get(User, invite.created_by)
    return InviteInfo(inviter_name=inviter.name if inviter else "")


@router.post("/invites/{token}/accept", response_model=Me)
def accept_invite(token: str, body: AcceptIn, request: Request, response: Response, db: Db) -> Me:
    invite = _pending_invite(db, token)
    email = normalize_email(body.email)
    check_password(body.password, email)
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise conflict("email_taken", "这个邮箱已经注册过了")
    user = User(
        name=body.name.strip(),
        email=email,
        password_hash=hash_password(body.password),
        role="member",
    )
    db.add(user)
    db.flush()
    invite.used_by = user.id
    invite.used_at = utcnow()
    _start_session(db, user, request, response)
    db.commit()
    return _me(user)


# ---------- 接口：管理 ----------


class InviteRow(BaseModel):
    id: int
    created_at: datetime
    expires_at: datetime
    status: Literal["pending", "used", "expired", "revoked"]
    used_by_name: str | None


class InviteCreated(InviteRow):
    token: str  # 只在创建时返回一次，库里只存哈希


class UserRow(BaseModel):
    id: int
    name: str
    email: str
    role: Literal["admin", "member"]
    disabled: bool
    created_at: datetime


class UserPatch(BaseModel):
    role: Literal["admin", "member"] | None = None
    disabled: bool | None = None


def _invite_row(invite: Invite, used_by_name: str | None) -> InviteRow:
    status: Literal["pending", "used", "expired", "revoked"]
    if invite.used_at is not None:
        status = "used"
    elif invite.revoked_at is not None:
        status = "revoked"
    elif invite.expires_at <= utcnow():
        status = "expired"
    else:
        status = "pending"
    return InviteRow(
        id=invite.id,
        created_at=invite.created_at,
        expires_at=invite.expires_at,
        status=status,
        used_by_name=used_by_name,
    )


@router.get("/admin/invites", response_model=list[InviteRow], tags=["管理"])
def list_invites(_: AdminUser, db: Db) -> list[InviteRow]:
    rows = db.execute(
        select(Invite, User.name)
        .outerjoin(User, User.id == Invite.used_by)
        .order_by(Invite.created_at.desc())
        .limit(100)
    ).all()
    return [_invite_row(invite, name) for invite, name in rows]


@router.post("/admin/invites", response_model=InviteCreated, tags=["管理"])
def create_invite(admin: AdminUser, db: Db) -> InviteCreated:
    token = secrets.token_urlsafe(32)
    invite = Invite(
        token_hash=token_digest(token),
        created_by=admin.id,
        expires_at=utcnow() + INVITE_LIFETIME,
    )
    db.add(invite)
    db.commit()
    return InviteCreated(**_invite_row(invite, None).model_dump(), token=token)


@router.delete("/admin/invites/{invite_id}", status_code=204, tags=["管理"])
def revoke_invite(invite_id: int, _: AdminUser, db: Db) -> None:
    invite = db.get(Invite, invite_id)
    if invite is None:
        raise not_found()
    if invite.used_at is not None:
        raise conflict("invite_used", "这个邀请已经被使用，不能撤销")
    if invite.revoked_at is None:
        invite.revoked_at = utcnow()
        db.commit()


def _user_row(user: User) -> UserRow:
    return UserRow(
        id=user.id,
        name=user.name,
        email=user.email,
        role=user.role,
        disabled=user.disabled,
        created_at=user.created_at,
    )


@router.get("/admin/users", response_model=list[UserRow], tags=["管理"])
def list_users(_: AdminUser, db: Db) -> list[UserRow]:
    return [_user_row(u) for u in db.scalars(select(User).order_by(User.created_at))]


@router.patch("/admin/users/{user_id}", response_model=UserRow, tags=["管理"])
def patch_user(user_id: int, body: UserPatch, admin: AdminUser, db: Db) -> UserRow:
    user = db.get(User, user_id)
    if user is None:
        raise not_found()
    demoting = body.role == "member" and user.role == "admin"
    disabling = body.disabled is True and not user.disabled
    if (demoting or disabling) and user.role == "admin":
        others = db.scalar(
            select(func.count())
            .select_from(User)
            .where(User.role == "admin", User.disabled.is_(False), User.id != user.id)
        )
        if not others:
            raise conflict("last_admin", "至少要保留一个可用的管理员")
    if user.id == admin.id and disabling:
        raise conflict("self_disable", "不能停用自己的账号")
    if body.role is not None:
        user.role = body.role
    if body.disabled is not None:
        user.disabled = body.disabled
        if body.disabled:
            db.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
    db.commit()
    return _user_row(user)
