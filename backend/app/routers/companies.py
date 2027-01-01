from math import ceil
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.accounts import audit
from app.catalogue import Filters, contacts_for, filtered, open_jobs
from app.deps import Admin, CurrentUser, Db, Editor
from app.jobs import enqueue
from app.models import (
    AssignedBy,
    Change,
    Company,
    Job,
    Sector,
    SubjectType,
    SuppressionKind,
)
from app.normalize import normalize_name, parse_website
from app.privacy import suppress
from app.profile import company_detail, latest_job
from app.register import MAX_ROWS, NotAdded, import_rows, parse_list, register
from app.research.pipeline import set_primary_sector
from app.research.store import add_manual, record_change
from app.schemas import (
    ChangeOut,
    CompanyDetail,
    CompanyIn,
    CompanyListItem,
    CompanyOut,
    CompanyPage,
    CompanyUpdate,
    ImportIn,
    ImportOut,
    JobOut,
    ResearchIn,
    SectorChoiceIn,
)

router = APIRouter(prefix="/companies", tags=["companies"])

CompanyFilters = Annotated[Filters, Depends()]


def active_sector(db: Db, sector_id: int | None) -> Sector | None:
    if sector_id is None:
        return None
    sector = db.get(Sector, sector_id)
    if sector is None or not sector.is_active:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Choose a listed sector")
    return sector


@router.get("", response_model=CompanyPage)
def list_companies(
    db: Db,
    _: CurrentUser,
    filters: CompanyFilters,
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> CompanyPage:
    query = filtered(filters)
    total = db.scalar(select(func.count()).select_from(query.order_by(None).subquery())) or 0
    rows = list(db.scalars(query.offset((page - 1) * page_size).limit(page_size)))
    ids = [c.id for c in rows]
    people, jobs = contacts_for(db, ids), open_jobs(db, ids)
    return CompanyPage(
        items=[
            CompanyListItem(
                **CompanyOut.model_validate(c).model_dump(exclude={"freshness"}),
                contact=(people.get(c.id) or [None])[0],
                job_status=jobs.get(c.id),
            )
            for c in rows
        ],
        total=total,
        page=page,
        pages=max(1, ceil(total / page_size)),
    )


@router.post("", response_model=CompanyOut, status_code=status.HTTP_201_CREATED)
def create_company(body: CompanyIn, db: Db, user: Editor) -> Company:
    sector = active_sector(db, body.sector_id)
    try:
        company = register(
            db, user, name=body.name, website=body.website, country=body.country, sector=sector
        )
    except NotAdded as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    audit(db, user, "company.created", "company", company.id, name=company.name)
    db.commit()
    db.refresh(company)
    return company


@router.post("/import", response_model=ImportOut)
def import_companies(body: ImportIn, db: Db, user: Editor) -> ImportOut:
    """Add many companies from pasted text or a CSV file. Good rows are kept if others fail."""
    sector = active_sector(db, body.sector_id)
    rows = parse_list(body.text)
    if len(rows) > MAX_ROWS:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, f"Import at most {MAX_ROWS} companies at a time"
        )
    outcome = import_rows(db, user, rows, sector)
    audit(db, user, "company.imported", "company", "many", added=outcome.added)
    db.commit()
    return ImportOut(
        added=outcome.added, duplicates=outcome.duplicates, problems=outcome.problems[:50]
    )


@router.post("/research", status_code=202)
def research_many(body: ResearchIn, db: Db, user: Editor) -> dict[str, int]:
    found = db.scalars(select(Company.id).where(Company.id.in_(body.company_ids))).all()
    queued = sum(enqueue(db, company_id, user.id) is not None for company_id in found)
    audit(db, user, "company.research_requested", "company", "many", count=queued)
    db.commit()
    return {"queued": queued}


def find_company(company_id: UUID, db: Db) -> Company:
    company = db.get(Company, company_id)
    if company is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Company not found")
    return company


FoundCompany = Annotated[Company, Depends(find_company)]


@router.get("/{company_id}", response_model=CompanyDetail)
def get_company(_: CurrentUser, company: FoundCompany, db: Db) -> CompanyDetail:
    return company_detail(db, company)


@router.patch("/{company_id}", response_model=CompanyDetail)
def update_company(
    body: CompanyUpdate, user: Editor, company: FoundCompany, db: Db
) -> CompanyDetail:
    """Correct details by hand. Research will not overwrite what a person entered."""
    values = body.model_dump(exclude_unset=True)
    if "website" in values:
        website = values.pop("website")
        url, domain = parse_website(website) if website else (None, None)
        if domain != company.website_domain:
            values["website_domain"] = domain
        company.website_url = url
    entered = {}
    for field, value in values.items():
        old = getattr(company, field)
        if old == value:
            continue
        setattr(company, field, value)
        shown = getattr(value, "value", value)
        record_change(
            db, company, None, (SubjectType.COMPANY, company.id), field,
            getattr(old, "value", old), shown,
        )  # fmt: skip
        if value is not None and field != "name":
            entered[field] = shown
    company.name_normalized = normalize_name(company.name)
    try:
        db.flush()
    except IntegrityError as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Another company has this website or registration number"
        ) from exc
    if entered:
        add_manual(db, company, user, entered)
    audit(db, user, "company.updated", "company", company.id, fields=sorted(values))
    db.commit()
    return company_detail(db, company)


@router.put("/{company_id}/sector", response_model=CompanyDetail)
def choose_sector(
    body: SectorChoiceIn, user: Editor, company: FoundCompany, db: Db
) -> CompanyDetail:
    sector = active_sector(db, body.sector_id)
    old = next((s.sector.name for s in company.sectors if s.is_primary), None)
    set_primary_sector(db, company, sector, AssignedBy.HUMAN)
    subject = (SubjectType.COMPANY_SECTOR, company.id)
    evidence = add_manual(db, company, user, {"primary_sector": sector.slug}, subject)
    if old != sector.name:
        record_change(db, company, evidence, subject, "primary_sector", old, sector.name)
    audit(db, user, "company.sector_chosen", "company", company.id, sector=sector.slug)
    db.commit()
    return company_detail(db, company)


@router.delete("/{company_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_company(user: Admin, company: FoundCompany, db: Db, opted_out: bool = False) -> None:
    """Delete a company. `opted_out` also stops it from being added again."""
    if opted_out and company.website_domain:
        suppress(db, SuppressionKind.DOMAIN, company.website_domain, user=user, reason="Opted out")
    audit(
        db, user, "company.deleted", "company", company.id,
        **({} if opted_out else {"name": company.name}),
    )  # fmt: skip
    db.delete(company)
    db.commit()


@router.post("/{company_id}/research", response_model=JobOut, status_code=202)
def research_company(user: Editor, company: FoundCompany, db: Db) -> Job:
    """Queue research. If some is already under way, return that instead."""
    if enqueue(db, company.id, user.id):
        audit(db, user, "company.research_requested", "company", company.id)
        db.commit()
    return latest_job(db, company)


@router.get("/{company_id}/changes", response_model=list[ChangeOut])
def company_changes(_: CurrentUser, company: FoundCompany, db: Db) -> list[Change]:
    return list(
        db.scalars(
            select(Change)
            .where(Change.company_id == company.id)
            .order_by(Change.detected_at.desc())
            .limit(100)
        )
    )
