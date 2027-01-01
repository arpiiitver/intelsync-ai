"""What happens when a person approves or rejects a proposed value."""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AssignedBy,
    Company,
    CompanyStatus,
    Person,
    Position,
    Review,
    ReviewKind,
    ReviewStatus,
    Sector,
    Severity,
    SubjectType,
    User,
)
from app.research.extract import Proof
from app.research.people import make_current, mark_left, rerank
from app.research.pipeline import set_primary_sector
from app.research.store import HUMAN, add_evidence, record_change

_NUMBERS = {"founded_year"}


class CannotApply(Exception):
    """The proposal no longer makes sense. The message is shown to users."""


def decide(db: Session, review: Review, user: User, *, approve: bool) -> None:
    if approve:
        _apply(db, review)
    elif review.kind is ReviewKind.DEPARTURE:
        _confirm(db, review)  # a person says they still work there
    review.status = ReviewStatus.APPROVED if approve else ReviewStatus.REJECTED
    review.decided_by = user.id
    review.decided_at = datetime.now(UTC)
    db.flush()


def _confirm(db: Session, review: Review) -> None:
    """Keep the original source, but note that a person has confirmed it."""
    e = review.evidence
    add_evidence(
        db, db.get_one(Company, review.company_id), Proof(e.source, e.quote), e.field, e.value,
        by=HUMAN, confidence=1, subject=(e.subject_type, e.subject_id),
    )  # fmt: skip


def _apply(db: Session, review: Review) -> None:
    company = db.get_one(Company, review.company_id)
    evidence = review.evidence
    if review.kind is ReviewKind.SECTOR:
        sector = db.scalar(select(Sector).where(Sector.slug == evidence.value))
        if sector is None:
            raise CannotApply("This sector no longer exists")
        old = next((s.sector.name for s in company.sectors if s.is_primary), None)
        set_primary_sector(db, company, sector, AssignedBy.HUMAN)
        if old and old != sector.name:
            subject = (SubjectType.COMPANY_SECTOR, company.id)
            record_change(db, company, evidence, subject, "primary_sector", old, sector.name)
    elif review.kind is ReviewKind.VALUE:
        _set_value(db, company, review)
    else:
        position = db.get(Position, evidence.subject_id)
        if position is None:
            raise CannotApply("This contact has been deleted")
        person = db.get_one(Person, position.person_id)
        if review.kind is ReviewKind.PERSON:
            make_current(db, company, position, person, evidence, tell=False)
            rerank(db, company)
        else:
            mark_left(db, company, position, person)
            return
    _confirm(db, review)


def _set_value(db: Session, company: Company, review: Review) -> None:
    field, value = review.evidence.field, review.evidence.value
    old = getattr(company, field)
    setattr(
        company,
        field,
        CompanyStatus(value) if field == "status" else int(value) if field in _NUMBERS else value,
    )
    alert = None
    if field == "status":
        alert = (Severity.CRITICAL, f"{company.name}: confirmed as {value}")
    subject = (SubjectType.COMPANY, company.id)
    record_change(
        db, company, review.evidence, subject, field,
        None if old is None else getattr(old, "value", old), value, alert,
    )  # fmt: skip
