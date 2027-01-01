from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.accounts import audit, end_sessions, find_user, issue_link
from app.deps import Admin, Db
from app.models import AccountToken, Role, TokenPurpose, User
from app.schemas import InviteIn, InviteOut, LinkOut, UserOut, UserUpdate

router = APIRouter(tags=["users"])


@router.get("/users", response_model=list[UserOut])
def list_users(db: Db, _: Admin) -> list[User]:
    return list(db.scalars(select(User).order_by(User.created_at)))


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: UUID, body: UserUpdate, db: Db, admin: Admin) -> User:
    # Locking every admin row stops two admins from removing each other at the same moment.
    admins = db.scalars(
        select(User)
        .where(User.role == Role.ADMIN, User.is_active)
        .order_by(User.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    if admin not in admins:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this")
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    if user.id == admin.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "You cannot change your own access")
    changes = body.model_dump(exclude_none=True)
    for field, value in changes.items():
        setattr(user, field, value)
    if body.is_active is False:
        end_sessions(db, user.id)
    audit(db, admin, "user.updated", "user", user.id, **changes)
    db.commit()
    return user


@router.post("/users/{user_id}/reset-link", response_model=LinkOut)
def create_reset_link(user_id: UUID, db: Db, admin: Admin) -> LinkOut:
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Active user not found")
    record, link = issue_link(db, TokenPurpose.RESET, user.email, actor=admin)
    db.commit()
    return LinkOut(link=link, expires_at=record.expires_at)


@router.get("/invites", response_model=list[InviteOut])
def list_invites(db: Db, _: Admin) -> list[AccountToken]:
    return list(
        db.scalars(
            select(AccountToken)
            .where(
                AccountToken.purpose == TokenPurpose.INVITE,
                AccountToken.used_at.is_(None),
                AccountToken.expires_at > datetime.now(UTC),
            )
            .order_by(AccountToken.created_at.desc())
        )
    )


@router.post("/invites", response_model=LinkOut, status_code=status.HTTP_201_CREATED)
def create_invite(body: InviteIn, db: Db, admin: Admin) -> LinkOut:
    if find_user(db, body.email):
        raise HTTPException(status.HTTP_409_CONFLICT, "This person already has an account")
    record, link = issue_link(db, TokenPurpose.INVITE, body.email, role=body.role, actor=admin)
    db.commit()
    return LinkOut(link=link, expires_at=record.expires_at)


@router.delete("/invites/{invite_id}", status_code=status.HTTP_204_NO_CONTENT)
def cancel_invite(invite_id: UUID, db: Db, admin: Admin) -> None:
    invite = db.get(AccountToken, invite_id)
    if invite is None or invite.purpose is not TokenPurpose.INVITE or invite.used_at:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Invitation not found")
    audit(db, admin, "invite.cancelled", "account_token", invite.id, email=invite.email)
    db.delete(invite)
    db.commit()
