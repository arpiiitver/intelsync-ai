"""Account operations shared by the API and the command line."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import AccountToken, AuditLog, Role, TokenPurpose, User, UserSession
from app.security import new_token


def audit(
    db: Session,
    actor: User | None,
    action: str,
    entity_type: str,
    entity_id: object,
    **details: Any,
) -> None:
    db.add(
        AuditLog(
            actor_id=actor.id if actor else None,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id),
            details=details,
        )
    )


def find_user(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email.strip().lower()))


def issue_link(
    db: Session,
    purpose: TokenPurpose,
    email: str,
    *,
    role: Role | None = None,
    actor: User | None = None,
) -> tuple[AccountToken, str]:
    """Create a single-use link, cancelling any earlier unused one for the same address."""
    settings = get_settings()
    email = email.strip().lower()
    db.execute(
        delete(AccountToken).where(
            AccountToken.email == email,
            AccountToken.purpose == purpose,
            AccountToken.used_at.is_(None),
        )
    )
    token, token_hash = new_token()
    is_invite = purpose is TokenPurpose.INVITE
    record = AccountToken(
        token_hash=token_hash,
        purpose=purpose,
        email=email,
        role=role,
        created_by=actor.id if actor else None,
        expires_at=datetime.now(UTC)
        + timedelta(hours=settings.invite_hours if is_invite else settings.reset_hours),
    )
    db.add(record)
    db.flush()
    audit(db, actor, f"{purpose}.created", "account_token", record.id, email=email, role=role)
    # The token sits after "#" so it is never sent to a server or written to an access log.
    path = "accept-invite" if is_invite else "reset-password"
    return record, f"{settings.frontend_url.rstrip('/')}/{path}#{token}"


def claim_token(db: Session, token_hash: str, purpose: TokenPurpose) -> AccountToken | None:
    """Mark a token used. The single UPDATE means two requests cannot both succeed."""
    now = datetime.now(UTC)
    return db.scalar(
        update(AccountToken)
        .where(
            AccountToken.token_hash == token_hash,
            AccountToken.purpose == purpose,
            AccountToken.used_at.is_(None),
            AccountToken.expires_at > now,
        )
        .values(used_at=now)
        .returning(AccountToken)
    )


def end_sessions(db: Session, user_id: UUID) -> None:
    db.execute(delete(UserSession).where(UserSession.user_id == user_id))
