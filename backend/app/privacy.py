"""Opt-outs and erasure.

Only a hash of each opted-out value is kept, so honouring a request does not mean storing it.
"""

import hashlib

from sqlalchemy import String, and_, cast, delete, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import (
    Alert,
    Change,
    Company,
    ContactPoint,
    ContactStatus,
    Evidence,
    Person,
    Position,
    SubjectType,
    Suppression,
    SuppressionKind,
    User,
)
from app.normalize import normalize_name, normalize_person
from app.research.store import prune


def person_key(name: str, company: Company) -> str:
    return f"{normalize_person(name)}|{company.id}"


def _hash(kind: SuppressionKind, value: str) -> str:
    return hashlib.sha256(f"{kind}:{value.strip().lower().rstrip('/')}".encode()).hexdigest()


def is_suppressed(db: Session, kind: SuppressionKind, value: str) -> bool:
    found = db.scalar(
        select(Suppression.id).where(
            Suppression.kind == kind, Suppression.value_hash == _hash(kind, value)
        )
    )
    return found is not None


def suppress(
    db: Session,
    kind: SuppressionKind,
    value: str,
    *,
    reason: str | None = None,
    user: User | None = None,
) -> None:
    db.execute(
        insert(Suppression)
        .values(
            kind=kind,
            value_hash=_hash(kind, value),
            reason=reason,
            created_by=user.id if user else None,
        )
        .on_conflict_do_nothing()
    )


def erase_person(db: Session, company: Company, person: Person, user: User, reason: str) -> None:
    """Delete a person and everything that names them here, and stop them being found again."""
    contacts = db.scalars(select(ContactPoint).where(ContactPoint.person_id == person.id)).all()
    positions = db.scalars(select(Position.id).where(Position.person_id == person.id)).all()
    suppress(db, SuppressionKind.PERSON, person_key(person.full_name, company), user=user,
             reason=reason)  # fmt: skip
    if person.linkedin_url:
        suppress(db, SuppressionKind.LINKEDIN, person.linkedin_url, user=user, reason=reason)
    for contact in contacts:
        suppress(db, SuppressionKind(contact.kind.value), contact.value, user=user, reason=reason)

    subjects = [(SubjectType.PERSON, [person.id]), (SubjectType.POSITION, positions),
                (SubjectType.CONTACT_POINT, [c.id for c in contacts])]  # fmt: skip
    words = [person.full_name, *(c.value for c in contacts)]
    for table in (Change, Evidence):
        db.execute(
            delete(table).where(
                table.company_id == company.id,
                or_(
                    *(
                        and_(table.subject_type == kind, table.subject_id.in_(map(str, ids)))
                        for kind, ids in subjects
                    )
                ),
            )
        )
    db.execute(
        delete(Evidence).where(
            Evidence.company_id == company.id,
            or_(
                *(Evidence.quote.icontains(w, autoescape=True) for w in words),
                *(Evidence.value.icontains(w, autoescape=True) for w in words),
            ),
        )
    )
    # Guesses that copied this person's address have just lost their proof.
    db.execute(
        delete(ContactPoint).where(
            ContactPoint.company_id == company.id,
            ContactPoint.status == ContactStatus.GUESSED,
            cast(ContactPoint.id, String).not_in(
                select(Evidence.subject_id).where(
                    Evidence.subject_type == SubjectType.CONTACT_POINT
                )
            ),
        )
    )
    db.execute(
        delete(Alert).where(
            Alert.company_id == company.id, Alert.message.icontains(words[0], autoescape=True)
        )
    )
    db.delete(person)
    db.flush()
    prune(db, company)


def sweep(db: Session, company: Company) -> None:
    """Drop new findings that mention someone who was erased earlier.

    Their name is not stored, so each run of two to four words is hashed and looked up.
    """
    hashes = set(
        db.scalars(select(Suppression.value_hash).where(Suppression.kind == SuppressionKind.PERSON))
    )
    if not hashes:
        return
    for evidence in db.scalars(select(Evidence).where(Evidence.company_id == company.id)).all():
        for text in (evidence.quote, evidence.value):
            words = normalize_name(text).split()
            runs = (" ".join(words[i : i + size]) for size in (2, 3, 4) for i in range(len(words)))
            if any(_hash(SuppressionKind.PERSON, person_key(r, company)) in hashes for r in runs):
                db.delete(evidence)
                break
    db.flush()
