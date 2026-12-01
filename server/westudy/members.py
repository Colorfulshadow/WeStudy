"""课程成员和课程邀请。

课程所有者搜已注册的人、选角色（协作者：能上传和整理课时；学员：只学习）发出邀请；
对方在课程库顶部看到邀请，接受后成为成员。每个人的作答、错题、进度只属于自己。
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from .auth import CurrentUser, Db
from .courses import Role, require_course
from .errors import conflict, invalid, not_found
from .models import Course, CourseInvite, CourseMember, User

router = APIRouter(tags=["成员"])

InviteRole = Literal["editor", "viewer"]
_ORDER = {"owner": 0, "editor": 1, "viewer": 2}


class MemberRow(BaseModel):
    user_id: int
    name: str
    email: str
    role: Role
    me: bool


class PendingRow(BaseModel):
    """已经邀请、对方还没接受的。"""

    invite_id: int
    user_id: int
    name: str
    email: str
    role: InviteRole


class MembersOut(BaseModel):
    members: list[MemberRow]
    pending: list[PendingRow]  # 只有所有者能看到


class Candidate(BaseModel):
    id: int
    name: str
    email: str


class InviteMemberIn(BaseModel):
    user_id: int
    role: InviteRole


class MemberPatch(BaseModel):
    role: InviteRole


class CourseInviteOut(BaseModel):
    id: int
    course_id: int
    course_name: str
    inviter_name: str
    role: InviteRole


def _members(db: Session, user: User, course_id: int, with_pending: bool) -> MembersOut:
    rows = db.execute(
        select(CourseMember.role, User)
        .join(User, User.id == CourseMember.user_id)
        .where(CourseMember.course_id == course_id)
    ).all()
    members = [
        MemberRow(user_id=u.id, name=u.name, email=u.email, role=role, me=u.id == user.id)
        for role, u in rows
    ]
    members.sort(key=lambda member: (_ORDER[member.role], member.name))
    pending: list[PendingRow] = []
    if with_pending:
        invited = db.execute(
            select(CourseInvite, User)
            .join(User, User.id == CourseInvite.invitee_id)
            .where(CourseInvite.course_id == course_id)
            .order_by(CourseInvite.created_at)
        ).all()
        pending = [
            PendingRow(invite_id=i.id, user_id=u.id, name=u.name, email=u.email, role=i.role)
            for i, u in invited
        ]
    return MembersOut(members=members, pending=pending)


# ---------- 课程成员 ----------


@router.get("/courses/{course_id}/members", response_model=MembersOut)
def list_members(course_id: int, user: CurrentUser, db: Db) -> MembersOut:
    course = require_course(db, user, course_id)
    owner = db.get(CourseMember, (course.id, user.id))
    return _members(db, user, course_id, with_pending=bool(owner and owner.role == "owner"))


@router.get("/courses/{course_id}/members/candidates", response_model=list[Candidate])
def search_candidates(
    course_id: int, user: CurrentUser, db: Db, q: str = Query(min_length=1, max_length=80)
) -> list[Candidate]:
    """搜已注册的人（按名字或邮箱），不包括已经是成员的。"""
    require_course(db, user, course_id, "owner")
    text = q.strip()
    if not text:
        return []
    like = "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    members = select(CourseMember.user_id).where(CourseMember.course_id == course_id)
    users = db.scalars(
        select(User)
        .where(
            User.disabled.is_(False),
            User.id.not_in(members),
            or_(User.name.like(like, escape="\\"), User.email.like(like, escape="\\")),
        )
        .order_by(User.name)
        .limit(8)
    )
    return [Candidate(id=u.id, name=u.name, email=u.email) for u in users]


@router.post("/courses/{course_id}/members", response_model=MembersOut)
def invite_member(course_id: int, body: InviteMemberIn, user: CurrentUser, db: Db) -> MembersOut:
    """邀请一个已注册的人加入这门课（对方接受后才成为成员）。"""
    require_course(db, user, course_id, "owner")
    invitee = db.get(User, body.user_id)
    if invitee is None or invitee.disabled:
        raise not_found("没有找到这个人")
    if db.get(CourseMember, (course_id, invitee.id)) is not None:
        raise conflict("already_member", "这个人已经是课程成员")
    invite = db.scalar(
        select(CourseInvite).where(
            CourseInvite.course_id == course_id, CourseInvite.invitee_id == invitee.id
        )
    )
    if invite is None:
        db.add(
            CourseInvite(
                course_id=course_id, inviter_id=user.id, invitee_id=invitee.id, role=body.role
            )
        )
    else:
        invite.role = body.role
    db.commit()
    return _members(db, user, course_id, with_pending=True)


@router.patch("/courses/{course_id}/members/{user_id}", response_model=MembersOut)
def change_role(
    course_id: int, user_id: int, body: MemberPatch, user: CurrentUser, db: Db
) -> MembersOut:
    require_course(db, user, course_id, "owner")
    member = db.get(CourseMember, (course_id, user_id))
    if member is None:
        raise not_found("这个人不是课程成员")
    if member.role == "owner":
        raise invalid("owner_role", "所有者的角色不能改")
    member.role = body.role
    db.commit()
    return _members(db, user, course_id, with_pending=True)


@router.delete("/courses/{course_id}/members/{user_id}", status_code=204)
def remove_member(course_id: int, user_id: int, user: CurrentUser, db: Db) -> None:
    """所有者把人移出课程（或撤回还没接受的邀请）；成员也可以自己退出。"""
    require_course(db, user, course_id, "viewer" if user_id == user.id else "owner")
    member = db.get(CourseMember, (course_id, user_id))
    if member is not None and member.role == "owner":
        raise invalid("owner_leave", "所有者不能退出自己的课程，可以删除课程")
    if member is not None:
        db.delete(member)
    db.execute(
        delete(CourseInvite).where(
            CourseInvite.course_id == course_id, CourseInvite.invitee_id == user_id
        )
    )
    db.commit()


# ---------- 我收到的课程邀请 ----------


@router.get("/course-invites", response_model=list[CourseInviteOut])
def my_invites(user: CurrentUser, db: Db) -> list[CourseInviteOut]:
    rows = db.execute(
        select(CourseInvite, Course.name, User.name)
        .join(Course, Course.id == CourseInvite.course_id)
        .join(User, User.id == CourseInvite.inviter_id)
        .where(CourseInvite.invitee_id == user.id)
        .order_by(CourseInvite.created_at)
    ).all()
    return [
        CourseInviteOut(
            id=invite.id,
            course_id=invite.course_id,
            course_name=course_name,
            inviter_name=inviter_name,
            role=invite.role,
        )
        for invite, course_name, inviter_name in rows
    ]


def _my_invite(db: Session, user: User, invite_id: int) -> CourseInvite:
    invite = db.get(CourseInvite, invite_id)
    if invite is None or invite.invitee_id != user.id:
        raise not_found("这个邀请已经不在了")
    return invite


@router.post("/course-invites/{invite_id}/accept", status_code=204)
def accept_invite(invite_id: int, user: CurrentUser, db: Db) -> None:
    invite = _my_invite(db, user, invite_id)
    if db.get(CourseMember, (invite.course_id, user.id)) is None:
        db.add(CourseMember(course_id=invite.course_id, user_id=user.id, role=invite.role))
    db.delete(invite)
    db.commit()


@router.post("/course-invites/{invite_id}/decline", status_code=204)
def decline_invite(invite_id: int, user: CurrentUser, db: Db) -> None:
    db.delete(_my_invite(db, user, invite_id))
    db.commit()
