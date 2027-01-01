"""Gathering everything known about one company, with its proof."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.freshness import is_outdated
from app.models import (
    Company,
    ContactPoint,
    ContactStatus,
    Evidence,
    Job,
    Review,
    ReviewStatus,
    SubjectType,
)
from app.research.people import company_positions
from app.research.store import HUMAN
from app.schemas import (
    CompanyDetail,
    CompanyOut,
    ContactOut,
    JobOut,
    NoteOut,
    PersonOut,
    ProofOut,
)

NOTE_FIELDS = ("offering", "growth_signal", "positioning", "export_relevance", "news")


def proof_out(evidence: Evidence) -> ProofOut:
    source = evidence.source
    return ProofOut(
        source=source.kind,
        url=source.url,
        quote=evidence.quote,
        checked_at=source.fetched_at,
        confidence=evidence.confidence,
        by_person=evidence.extracted_by == HUMAN,
        outdated=is_outdated(evidence.field, source.fetched_at),
    )


def latest_job(db: Session, company: Company) -> Job | None:
    return db.scalar(
        select(Job).where(Job.company_id == company.id).order_by(Job.created_at.desc()).limit(1)
    )


def company_detail(db: Session, company: Company) -> CompanyDetail:
    rows = db.scalars(
        select(Evidence)
        .where(
            Evidence.company_id == company.id,
            Evidence.subject_type.in_([SubjectType.COMPANY, SubjectType.COMPANY_SECTOR]),
        )
        .order_by(Evidence.created_at.desc())
    ).all()
    primary = next((s.sector.slug for s in company.sectors if s.is_primary), None)
    proofs: dict[str, ProofOut] = {}
    notes: list[NoteOut] = []
    for e in rows:
        if e.field in NOTE_FIELDS:
            notes.append(NoteOut(field=e.field, value=e.value, proof=proof_out(e)))
            continue
        # Only evidence for the value on display counts; rejected and older values do not.
        shown = primary if e.field == "primary_sector" else getattr(company, e.field, None)
        if shown is not None and str(shown).casefold() == e.value.casefold():
            proofs.setdefault(e.field, proof_out(e))
    notes.sort(key=lambda n: NOTE_FIELDS.index(n.field))
    job = latest_job(db, company)
    return CompanyDetail(
        **CompanyOut.model_validate(company).model_dump(exclude={"freshness"}),
        **{
            field: getattr(company, field)
            for field in (
                "legal_name", "registration_number", "address", "description", "founded_year",
                "employee_range", "linkedin_url",
            )
        },
        proofs=proofs,
        notes=notes,
        **_people(db, company),
        open_reviews=db.scalar(
            select(func.count()).where(
                Review.company_id == company.id, Review.status == ReviewStatus.PENDING
            )
        ),
        job=JobOut.model_validate(job) if job else None,
    )  # fmt: skip


# Most trustworthy first.
_CONTACT_ORDER = [
    ContactStatus.VERIFIED,
    ContactStatus.PUBLISHED,
    ContactStatus.RISKY,
    ContactStatus.GUESSED,
    ContactStatus.INVALID,
]


def _people(db: Session, company: Company) -> dict[str, list]:
    proofs: dict[tuple[str, str], ProofOut] = {}
    for e in db.scalars(
        select(Evidence)
        .where(
            Evidence.company_id == company.id,
            Evidence.subject_type.in_([SubjectType.POSITION, SubjectType.CONTACT_POINT]),
            Evidence.field.in_(["title", "email", "phone"]),
        )
        .order_by(Evidence.created_at.desc())
    ):
        proofs.setdefault((e.subject_type, e.subject_id), proof_out(e))

    by_person: dict[object, list[ContactOut]] = {}
    contacts = db.scalars(select(ContactPoint).where(ContactPoint.company_id == company.id)).all()
    for c in sorted(contacts, key=lambda c: (_CONTACT_ORDER.index(c.status), c.kind, c.value)):
        out = ContactOut.model_validate(c)
        out.proof = proofs.get((SubjectType.CONTACT_POINT, str(c.id)))
        by_person.setdefault(c.person_id, []).append(out)

    people = [
        PersonOut(
            position_id=position.id,
            name=person.full_name,
            title=position.title,
            rank=position.poc_rank,
            is_current=position.is_current,
            linkedin_url=person.linkedin_url,
            last_verified_at=position.last_verified_at,
            proof=proofs.get((SubjectType.POSITION, str(position.id))),
            contacts=by_person.get(person.id, []),
        )
        for position, person in company_positions(db, company)
        # A role that was never confirmed is only a proposal; it lives in the review queue.
        if position.is_current or position.last_verified_at
    ]
    return {
        "people": [p for p in people if p.is_current],
        "former_people": [p for p in people if not p.is_current],
        "contacts": by_person.get(None, []),
    }
