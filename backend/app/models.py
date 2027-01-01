"""Database schema.

The rule the whole product rests on: a researched value is only as good as its
proof. `Source` is a page or API response we fetched, and `Evidence` ties one
value of one record to the exact quote in that source.
"""

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def _enum(cls: type[enum.StrEnum]) -> Enum:
    """Store enum values as text with a CHECK, which is easier to migrate than a PG enum."""
    return Enum(
        cls,
        native_enum=False,
        create_constraint=True,
        length=32,
        values_callable=lambda members: [m.value for m in members],
        name=cls.__name__.lower(),
    )


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(primary_key=True, default=uuid.uuid4)


def _now() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


def _company_fk(**kw: Any) -> Mapped[uuid.UUID]:
    return mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True, **kw)


def _user_fk() -> Mapped[uuid.UUID | None]:
    return mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


# --- People who use the app -------------------------------------------------


class Role(enum.StrEnum):
    ADMIN = "admin"  # manages users and sectors
    ANALYST = "analyst"  # also adds company data
    VIEWER = "viewer"  # reads and exports


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = _uuid_pk()
    email: Mapped[str] = mapped_column(String(320), unique=True)  # always stored lower case
    name: Mapped[str] = mapped_column(String(200))
    designation: Mapped[str | None] = mapped_column(String(200))
    role: Mapped[Role] = mapped_column(_enum(Role))
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    created_at: Mapped[datetime] = _now()
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (CheckConstraint("email = lower(email)", name="email_lowercase"),)


class UserSession(Base):
    __tablename__ = "user_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = _now()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)

    user: Mapped[User] = relationship()


class TokenPurpose(enum.StrEnum):
    INVITE = "invite"
    RESET = "reset"


class AccountToken(Base):
    """A single-use link: an invitation to join, or a password reset."""

    __tablename__ = "account_tokens"

    id: Mapped[uuid.UUID] = _uuid_pk()
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    purpose: Mapped[TokenPurpose] = mapped_column(_enum(TokenPurpose))
    email: Mapped[str] = mapped_column(String(320), index=True)
    role: Mapped[Role | None] = mapped_column(_enum(Role))  # invitations only
    created_by: Mapped[uuid.UUID | None] = _user_fk()
    created_at: Mapped[datetime] = _now()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint("(purpose = 'invite') = (role IS NOT NULL)", name="role_for_invites"),
    )


class LoginFailure(Base):
    __tablename__ = "login_failures"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    email: Mapped[str] = mapped_column(String(320))
    ip: Mapped[str] = mapped_column(String(64))
    at: Mapped[datetime] = _now()

    __table_args__ = (Index(None, "email", "at"), Index(None, "ip", "at"))


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    actor_id: Mapped[uuid.UUID | None] = _user_fk()  # null for the command line and the worker
    action: Mapped[str] = mapped_column(String(64))
    entity_type: Mapped[str] = mapped_column(String(32))
    entity_id: Mapped[str] = mapped_column(String(64))
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )

    __table_args__ = (Index(None, "entity_type", "entity_id"),)


# --- Companies and sectors --------------------------------------------------


class Sector(Base):
    """SEPC's service sectors. Rows, not code, so SEPC can change the list."""

    __tablename__ = "sectors"

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    service_code: Mapped[str | None] = mapped_column(String(16))  # SEPC "main service code"
    description: Mapped[str] = mapped_column(Text, server_default="")
    position: Mapped[int] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))


class CompanyStatus(enum.StrEnum):
    UNKNOWN = "unknown"
    ACTIVE = "active"
    INACTIVE = "inactive"
    ACQUIRED = "acquired"


class AiAdoption(enum.StrEnum):
    UNKNOWN = "unknown"
    NONE_FOUND = "none_found"
    USES_AI = "uses_ai"
    AI_SPECIALIST = "ai_specialist"


class Company(Base):
    __tablename__ = "companies"

    id: Mapped[uuid.UUID] = _uuid_pk()
    name: Mapped[str] = mapped_column(String(300))
    name_normalized: Mapped[str] = mapped_column(String(300))
    legal_name: Mapped[str | None] = mapped_column(String(300))
    # Host name without "www."; the strongest key we have against duplicates.
    website_domain: Mapped[str | None] = mapped_column(String(253), unique=True)
    website_url: Mapped[str | None] = mapped_column(Text)
    linkedin_url: Mapped[str | None] = mapped_column(Text)
    registration_number: Mapped[str | None] = mapped_column(String(64), unique=True)  # e.g. CIN
    country: Mapped[str | None] = mapped_column(String(2))  # ISO 3166-1 alpha-2
    city: Mapped[str | None] = mapped_column(String(200))
    address: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    founded_year: Mapped[int | None] = mapped_column(Integer)
    employee_range: Mapped[str | None] = mapped_column(String(32))
    status: Mapped[CompanyStatus] = mapped_column(_enum(CompanyStatus), server_default="unknown")
    ai_adoption: Mapped[AiAdoption] = mapped_column(_enum(AiAdoption), server_default="unknown")
    last_enriched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID | None] = _user_fk()
    created_at: Mapped[datetime] = _now()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    sectors: Mapped[list["CompanySector"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin", passive_deletes=True
    )

    __table_args__ = (
        Index(
            "ix_companies_name_trgm",
            "name_normalized",
            postgresql_using="gin",
            postgresql_ops={"name_normalized": "gin_trgm_ops"},
        ),
        CheckConstraint("country = upper(country)", name="country_uppercase"),
    )


class AssignedBy(enum.StrEnum):
    AI = "ai"
    HUMAN = "human"


class CompanySector(Base):
    __tablename__ = "company_sectors"

    company_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), primary_key=True
    )
    sector_id: Mapped[int] = mapped_column(
        ForeignKey("sectors.id", ondelete="RESTRICT"), primary_key=True, index=True
    )
    is_primary: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    assigned_by: Mapped[AssignedBy] = mapped_column(_enum(AssignedBy))
    confidence: Mapped[float | None] = mapped_column(Numeric(3, 2, asdecimal=False))
    reason: Mapped[str | None] = mapped_column(Text)

    sector: Mapped[Sector] = relationship(lazy="joined")

    __table_args__ = (
        Index(
            "uq_company_sectors_one_primary",
            "company_id",
            unique=True,
            postgresql_where=text("is_primary"),
        ),
        CheckConstraint("confidence BETWEEN 0 AND 1", name="confidence_range"),
    )


# --- Points of contact ------------------------------------------------------


class Person(Base):
    __tablename__ = "people"

    id: Mapped[uuid.UUID] = _uuid_pk()
    full_name: Mapped[str] = mapped_column(String(200))
    name_normalized: Mapped[str] = mapped_column(String(200), index=True)
    linkedin_url: Mapped[str | None] = mapped_column(Text, unique=True)
    created_at: Mapped[datetime] = _now()


class Position(Base):
    """A person's role at a company. Old roles are kept, so changes stay visible."""

    __tablename__ = "positions"

    id: Mapped[uuid.UUID] = _uuid_pk()
    person_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("people.id", ondelete="CASCADE"), index=True
    )
    company_id: Mapped[uuid.UUID] = _company_fk()
    title: Mapped[str] = mapped_column(String(200))
    poc_rank: Mapped[int | None] = mapped_column(Integer)  # 1 is the best person to contact
    is_current: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    first_seen_at: Mapped[datetime] = _now()
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (UniqueConstraint("person_id", "company_id", "title"),)


class ContactKind(enum.StrEnum):
    EMAIL = "email"
    PHONE = "phone"


class ContactStatus(enum.StrEnum):
    PUBLISHED = "published"  # printed on a page we fetched
    VERIFIED = "verified"  # confirmed deliverable
    RISKY = "risky"  # the verifier could not be sure
    GUESSED = "guessed"  # built from a naming pattern; never exported as verified
    INVALID = "invalid"


class ContactPoint(Base):
    __tablename__ = "contact_points"

    id: Mapped[uuid.UUID] = _uuid_pk()
    company_id: Mapped[uuid.UUID] = _company_fk()
    person_id: Mapped[uuid.UUID | None] = mapped_column(  # null for info@ style addresses
        ForeignKey("people.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[ContactKind] = mapped_column(_enum(ContactKind))
    value: Mapped[str] = mapped_column(String(320))
    status: Mapped[ContactStatus] = mapped_column(_enum(ContactStatus))
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    checked_with: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = _now()

    __table_args__ = (
        UniqueConstraint("company_id", "kind", "value"),
        CheckConstraint(
            "status <> 'verified' OR (checked_at IS NOT NULL AND checked_with IS NOT NULL)",
            name="verified_needs_check",
        ),
    )


# --- Proof ------------------------------------------------------------------


class SourceKind(enum.StrEnum):
    WEBSITE = "website"
    REGISTRY = "registry"
    NEWS = "news"
    SEARCH = "search"
    PROVIDER = "provider"
    MANUAL = "manual"


class Source(Base):
    __tablename__ = "sources"

    id: Mapped[uuid.UUID] = _uuid_pk()
    company_id: Mapped[uuid.UUID] = _company_fk()
    kind: Mapped[SourceKind] = mapped_column(_enum(SourceKind))
    url: Mapped[str | None] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64))
    fetched_at: Mapped[datetime] = _now()

    __table_args__ = (
        CheckConstraint("kind = 'manual' OR url IS NOT NULL", name="url_unless_manual"),
    )


class SubjectType(enum.StrEnum):
    COMPANY = "company"
    COMPANY_SECTOR = "company_sector"
    PERSON = "person"
    POSITION = "position"
    CONTACT_POINT = "contact_point"


class Evidence(Base):
    __tablename__ = "evidence"

    id: Mapped[uuid.UUID] = _uuid_pk()
    company_id: Mapped[uuid.UUID] = _company_fk()
    source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sources.id", ondelete="CASCADE"), index=True
    )
    subject_type: Mapped[SubjectType] = mapped_column(_enum(SubjectType))
    subject_id: Mapped[str] = mapped_column(String(64))
    field: Mapped[str] = mapped_column(String(64))
    value: Mapped[str] = mapped_column(Text)
    quote: Mapped[str] = mapped_column(Text)
    confidence: Mapped[float] = mapped_column(Numeric(3, 2, asdecimal=False))
    extracted_by: Mapped[str] = mapped_column(String(64))  # model name, provider or "human"
    created_at: Mapped[datetime] = _now()

    source: Mapped[Source] = relationship(lazy="joined")

    __table_args__ = (
        Index(None, "subject_type", "subject_id", "field"),
        CheckConstraint("length(btrim(quote)) > 0", name="quote_not_blank"),
        CheckConstraint("confidence BETWEEN 0 AND 1", name="confidence_range"),
    )


# --- Work, changes and review -----------------------------------------------


class JobStatus(enum.StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    PARTIAL = "partial"  # some stages failed; existing data was left alone
    FAILED = "failed"


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[uuid.UUID] = _uuid_pk()
    company_id: Mapped[uuid.UUID] = _company_fk()
    status: Mapped[JobStatus] = mapped_column(_enum(JobStatus), server_default="queued")
    stage: Mapped[str | None] = mapped_column(String(32))
    error: Mapped[str | None] = mapped_column(Text)
    log: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    attempts: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    requested_by: Mapped[uuid.UUID | None] = _user_fk()
    created_at: Mapped[datetime] = _now()
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        Index(
            "uq_jobs_one_open_per_company",
            "company_id",
            unique=True,
            postgresql_where=text("status IN ('queued', 'running')"),
        ),
    )


class Change(Base):
    """One value that differed between two checks."""

    __tablename__ = "changes"

    id: Mapped[uuid.UUID] = _uuid_pk()
    company_id: Mapped[uuid.UUID] = _company_fk()
    subject_type: Mapped[SubjectType] = mapped_column(_enum(SubjectType))
    subject_id: Mapped[str] = mapped_column(String(64))
    field: Mapped[str] = mapped_column(String(64))
    old_value: Mapped[str | None] = mapped_column(Text)
    new_value: Mapped[str | None] = mapped_column(Text)
    evidence_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("evidence.id", ondelete="SET NULL")
    )
    detected_at: Mapped[datetime] = _now()


class Severity(enum.StrEnum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[uuid.UUID] = _uuid_pk()
    company_id: Mapped[uuid.UUID] = _company_fk()
    change_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("changes.id", ondelete="CASCADE")
    )
    severity: Mapped[Severity] = mapped_column(_enum(Severity))
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = _now()
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_by: Mapped[uuid.UUID | None] = _user_fk()


class ReviewKind(enum.StrEnum):
    SECTOR = "sector"  # the AI was unsure, or disagrees with a person
    VALUE = "value"  # a new value conflicts with one a person entered
    PERSON = "person"  # found somewhere other than the company's own website
    DEPARTURE = "departure"  # no longer on the page where we found them


class ReviewStatus(enum.StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class Review(Base):
    """A proposed value that is too uncertain to publish without a person checking it."""

    __tablename__ = "reviews"

    id: Mapped[uuid.UUID] = _uuid_pk()
    company_id: Mapped[uuid.UUID] = _company_fk()
    evidence_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("evidence.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[ReviewKind] = mapped_column(_enum(ReviewKind))
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[ReviewStatus] = mapped_column(_enum(ReviewStatus), server_default="pending")
    created_at: Mapped[datetime] = _now()
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by: Mapped[uuid.UUID | None] = _user_fk()

    evidence: Mapped[Evidence] = relationship(lazy="joined")


class SuppressionKind(enum.StrEnum):
    EMAIL = "email"
    PHONE = "phone"
    LINKEDIN = "linkedin"
    DOMAIN = "domain"
    PERSON = "person"  # a name at one company


class Suppression(Base):
    """Opt-outs. Only a hash is kept, so honouring one does not mean storing the data."""

    __tablename__ = "suppression_list"

    id: Mapped[uuid.UUID] = _uuid_pk()
    kind: Mapped[SuppressionKind] = mapped_column(_enum(SuppressionKind))
    value_hash: Mapped[str] = mapped_column(String(64))
    reason: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = _user_fk()
    created_at: Mapped[datetime] = _now()

    __table_args__ = (UniqueConstraint("kind", "value_hash"),)
