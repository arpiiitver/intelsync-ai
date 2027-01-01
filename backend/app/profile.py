"""Gathering everything known about one company, with its proof."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.freshness import is_outdated
from app.models import Company, Evidence, Job, SubjectType
from app.research.store import HUMAN
from app.schemas import CompanyDetail, CompanyOut, JobOut, NoteOut, ProofOut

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
        job=JobOut.model_validate(job) if job else None,
    )  # fmt: skip
