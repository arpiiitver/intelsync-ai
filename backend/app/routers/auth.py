from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Cookie, HTTPException, Request, Response, status
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from app.accounts import audit, claim_token, end_sessions, find_user
from app.config import get_settings
from app.deps import SESSION_COOKIE, CurrentUser, Db
from app.models import AccountToken, LoginFailure, TokenPurpose, User, UserSession
from app.schemas import (
    AcceptInviteIn,
    InviteDetails,
    LoginIn,
    ResetPasswordIn,
    TokenIn,
    UserOut,
)
from app.security import hash_password, hash_token, new_token, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])

BAD_LINK = "This link is invalid, already used or expired. Ask an administrator for a new one."


def _start_session(db: Db, response: Response, user: User) -> None:
    settings = get_settings()
    lifetime = timedelta(hours=settings.session_hours)
    now = datetime.now(UTC)
    token, token_hash = new_token()
    db.execute(delete(UserSession).where(UserSession.expires_at < now))
    db.add(UserSession(token_hash=token_hash, user_id=user.id, expires_at=now + lifetime))
    user.last_login_at = now
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(lifetime.total_seconds()),
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/api",
    )


def _check_login_rate(db: Db, email: str, ip: str) -> None:
    """Limit guesses per account from one address, and across all accounts from one address."""
    settings = get_settings()
    since = datetime.now(UTC) - timedelta(minutes=settings.login_window_minutes)
    db.execute(delete(LoginFailure).where(LoginFailure.at < since))
    for_ip, for_account = db.execute(
        select(func.count(), func.count().filter(LoginFailure.email == email)).where(
            LoginFailure.ip == ip
        )
    ).one()
    if (
        for_account >= settings.login_max_failures_per_account
        or for_ip >= settings.login_max_failures_per_ip
    ):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Too many attempts. Try again in {settings.login_window_minutes} minutes.",
            headers={"Retry-After": str(settings.login_window_minutes * 60)},
        )


@router.post("/login", response_model=UserOut)
def login(body: LoginIn, request: Request, response: Response, db: Db) -> User:
    ip = request.client.host if request.client else "unknown"
    _check_login_rate(db, body.email, ip)
    user = find_user(db, body.email)
    password_ok = verify_password(body.password, user.password_hash if user else None)
    if user is None or not password_ok or not user.is_active:
        db.add(LoginFailure(email=body.email, ip=ip))
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    db.execute(delete(LoginFailure).where(LoginFailure.email == body.email, LoginFailure.ip == ip))
    _start_session(db, response, user)
    db.commit()
    return user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response,
    db: Db,
    intelsync_session: Annotated[str | None, Cookie(include_in_schema=False)] = None,
) -> None:
    if intelsync_session:
        db.execute(
            delete(UserSession).where(UserSession.token_hash == hash_token(intelsync_session))
        )
        db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/api")


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> User:
    return user


@router.post("/invite-details", response_model=InviteDetails)
def invite_details(body: TokenIn, db: Db) -> AccountToken:
    """Let the invited person see which address the invitation is for. Does not use it up."""
    invite = db.scalar(
        select(AccountToken).where(
            AccountToken.token_hash == hash_token(body.token),
            AccountToken.purpose == TokenPurpose.INVITE,
            AccountToken.used_at.is_(None),
            AccountToken.expires_at > datetime.now(UTC),
        )
    )
    if invite is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, BAD_LINK)
    return invite


@router.post("/accept-invite", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def accept_invite(body: AcceptInviteIn, response: Response, db: Db) -> User:
    invite = claim_token(db, hash_token(body.token), TokenPurpose.INVITE)
    if invite is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, BAD_LINK)
    user = User(
        email=invite.email,
        name=body.name,
        designation=body.designation,
        role=invite.role,
        password_hash=hash_password(body.password),
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "This account already exists") from exc
    audit(db, user, "user.joined", "user", user.id, role=user.role)
    _start_session(db, response, user)
    db.commit()
    return user


@router.post("/reset-password", status_code=status.HTTP_204_NO_CONTENT)
def reset_password(body: ResetPasswordIn, db: Db) -> None:
    reset = claim_token(db, hash_token(body.token), TokenPurpose.RESET)
    user = find_user(db, reset.email) if reset else None
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, BAD_LINK)
    user.password_hash = hash_password(body.password)
    end_sessions(db, user.id)
    db.execute(delete(LoginFailure).where(LoginFailure.email == user.email))
    audit(db, user, "user.password_reset", "user", user.id)
    db.commit()
