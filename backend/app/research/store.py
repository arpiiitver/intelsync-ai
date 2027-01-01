"""Saving researched values without losing what is already known.

Three rules hold everywhere: nothing is saved without evidence, a value is never replaced by
nothing, and a person's entry is never overwritten by the AI (it goes to review instead).
"""

import hashlib
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

from app.models import (
    Alert,
    Change,
    Company,
    Evidence,
    Review,
    ReviewKind,
    Severity,
    Source,
    SourceKind,
    SubjectType,
    User,
)
from app.research.extract import Proof
from app.research.text import comparable

HUMAN = "human"


def add_evidence(
    db: Session,
    company: Company,
    proof: Proof,
    field: str,
    value: object,
    *,
    by: str,
    confidence: float = 0.9,
    subject: tuple[SubjectType, object] | None = None,
) -> Evidence:
    kind, subject_id = subject or (SubjectType.COMPANY, company.id)
    evidence = Evidence(
        company_id=company.id,
        source_id=proof.source.id,
        subject_type=kind,
        subject_id=str(subject_id),
        field=field,
        value=str(value),
        quote=proof.quote,
        confidence=max(0.0, min(1.0, confidence)),
        extracted_by=by[:64],
        created_at=datetime.now(UTC),  # not the transaction's time, so order within a run is kept
    )
    db.add(evidence)
    db.flush()
    return evidence


def add_manual(
    db: Session,
    company: Company,
    user: User,
    values: dict[str, object],
    subject: tuple[SubjectType, object] | None = None,
) -> Evidence:
    """Record that a person entered these values. Returns the last piece of evidence."""
    content = "\n".join(f"{field}: {value}" for field, value in values.items())
    source = Source(
        company_id=company.id,
        kind=SourceKind.MANUAL,
        content=content,
        content_hash=hashlib.sha256(content.encode()).hexdigest(),
    )
    db.add(source)
    db.flush()
    for field, value in values.items():
        proof = Proof(source, f"Entered by {user.name}")
        evidence = add_evidence(
            db, company, proof, field, value, by=HUMAN, confidence=1, subject=subject
        )
    return evidence


def entered_by_person(
    db: Session, kind: SubjectType, subject_id: object, field: str, value: object
) -> bool:
    """Whether a person, rather than research, chose this exact value."""
    found = db.scalar(
        select(Evidence.id)
        .where(
            Evidence.subject_type == kind,
            Evidence.subject_id == str(subject_id),
            Evidence.field == field,
            Evidence.value == str(value),
            Evidence.extracted_by == HUMAN,
        )
        .limit(1)
    )
    return found is not None


def open_review(
    db: Session, company: Company, kind: ReviewKind, evidence: Evidence, reason: str
) -> bool:
    """Ask a person to decide, unless they already decided, or are deciding, the same thing."""
    same = db.scalar(
        select(Review.id)
        .join(Evidence, Evidence.id == Review.evidence_id)
        .where(
            Review.company_id == company.id,
            Review.kind == kind,
            Evidence.subject_type == evidence.subject_type,
            Evidence.subject_id == evidence.subject_id,
            Evidence.field == evidence.field,
            Evidence.value == evidence.value,
        )
        .limit(1)
    )
    if same is None:
        db.add(Review(company_id=company.id, evidence_id=evidence.id, kind=kind, reason=reason))
        db.flush()
    return same is None


def record_change(
    db: Session,
    company: Company,
    evidence: Evidence | None,
    subject: tuple[SubjectType, object],
    field: str,
    old: object,
    new: object,
    alert: tuple[Severity, str] | None = None,
) -> None:
    change = Change(
        company_id=company.id,
        subject_type=subject[0],
        subject_id=str(subject[1]),
        field=field,
        old_value=None if old is None else str(old),
        new_value=None if new is None else str(new),
        evidence_id=evidence.id if evidence else None,
    )
    db.add(change)
    db.flush()
    if alert:
        severity, message = alert
        db.add(
            Alert(company_id=company.id, change_id=change.id, severity=severity, message=message)
        )


# Wording differs between runs, so a new version of these is not news.
_REWORDED = {"description", "address", "employee_range", "city"}
_ALERTS = {
    "legal_name": Severity.WARNING,
    "registration_number": Severity.WARNING,
    "status": Severity.CRITICAL,
    "website_domain": Severity.INFO,
}


def _plain(value: Any) -> str:
    return comparable(str(getattr(value, "value", value)))


def save_fact(
    db: Session, company: Company, field: str, value: Any, proof: Proof, *, by: str,
    confidence: float = 0.9,
) -> None:  # fmt: skip
    """Set one company field from research."""
    old = getattr(company, field)
    unknown = old is None or _plain(old) == "unknown"
    evidence = add_evidence(
        db, company, proof, field, getattr(value, "value", value), by=by, confidence=confidence
    )
    if not unknown and _plain(old) == _plain(value):
        return
    if not unknown and entered_by_person(db, SubjectType.COMPANY, company.id, field, old):
        label = field.replace("_", " ")
        open_review(
            db, company, ReviewKind.VALUE, evidence,
            f"Research found a different {label} from the one a person entered ({old}).",
        )  # fmt: skip
        return
    setattr(company, field, value)
    if not unknown and field not in _REWORDED:
        severity = _ALERTS.get(field)
        new = getattr(value, "value", value)
        message = f"{company.name}: {field.replace('_', ' ')} changed from {old} to {new}"
        record_change(
            db, company, evidence, (SubjectType.COMPANY, company.id), field, old, new,
            (severity, message) if severity else None,
        )  # fmt: skip


def replace_notes(db: Session, company: Company, field: str) -> None:
    """Remove the AI's earlier notes of one kind, such as growth signals, before adding new ones."""
    db.execute(
        delete(Evidence).where(
            Evidence.subject_type == SubjectType.COMPANY,
            Evidence.subject_id == str(company.id),
            Evidence.field == field,
            Evidence.extracted_by != HUMAN,
        )
    )


def prune(db: Session, company: Company) -> None:
    """Keep the newest proof of each value, and only the quoted parts of pages.

    Whole pages hold personal data that nobody asked for, so they are not kept after a run.
    """
    in_use = select(Review.evidence_id).where(Review.company_id == company.id)
    in_change = select(Change.evidence_id).where(
        Change.company_id == company.id, Change.evidence_id.is_not(None)
    )
    newest = (
        select(Evidence.id)
        .where(Evidence.company_id == company.id)
        .ext(
            distinct_on(Evidence.subject_type, Evidence.subject_id, Evidence.field, Evidence.value)
        )
        .order_by(
            Evidence.subject_type,
            Evidence.subject_id,
            Evidence.field,
            Evidence.value,
            Evidence.created_at.desc(),
        )
    )
    db.execute(
        delete(Evidence).where(
            Evidence.company_id == company.id,
            Evidence.extracted_by != HUMAN,
            Evidence.id.not_in(newest),
            Evidence.id.not_in(in_use),
            Evidence.id.not_in(in_change),
        )
    )
    db.execute(
        delete(Source).where(
            Source.company_id == company.id,
            Source.id.not_in(select(Evidence.source_id).where(Evidence.company_id == company.id)),
        )
    )
    for source in db.scalars(
        select(Source).where(Source.company_id == company.id, Source.kind != SourceKind.MANUAL)
    ):
        quotes = db.scalars(select(Evidence.quote).where(Evidence.source_id == source.id))
        source.content = "\n".join(sorted(set(quotes)))
    db.flush()
