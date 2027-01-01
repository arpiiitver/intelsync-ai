from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Role, User, UserSession
from app.security import hash_token

SESSION_COOKIE = "intelsync_session"

Db = Annotated[Session, Depends(get_db)]


def current_user(
    db: Db, intelsync_session: Annotated[str | None, Cookie(include_in_schema=False)] = None
) -> User:
    user = None
    if intelsync_session:
        user = db.scalar(
            select(User)
            .join(UserSession, UserSession.user_id == User.id)
            .where(
                UserSession.token_hash == hash_token(intelsync_session),
                UserSession.expires_at > datetime.now(UTC),
                User.is_active,
            )
        )
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Please sign in")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def require(*roles: Role) -> Callable[[User], User]:
    def check(user: CurrentUser) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this")
        return user

    return check


Admin = Annotated[User, Depends(require(Role.ADMIN))]
Editor = Annotated[User, Depends(require(Role.ADMIN, Role.ANALYST))]
