from math import ceil
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from app.accounts import audit
from app.deps import CurrentUser, Db, Editor
from app.jobs import enqueue
from app.models import AssignedBy, Company, CompanySector, Job, Sector, SubjectType, SuppressionKind
from app.normalize import normalize_name, parse_website
from app.privacy import is_suppressed
from app.profile import company_detail, latest_job
from app.research.store import add_manual
from app.schemas import CompanyDetail, CompanyIn, CompanyOut, CompanyPage, JobOut

router = APIRouter(prefix="/companies", tags=["companies"])

DUPLICATE = "A company with this website already exists"


@router.get("", response_model=CompanyPage)
def list_companies(
    db: Db,
    _: CurrentUser,
    q: Annotated[str, Query(max_length=300)] = "",
    sector_id: int | None = None,
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> CompanyPage:
    query = select(Company)
    if q.strip():
        query = query.where(
            or_(
                Company.name_normalized.contains(normalize_name(q) or q.strip(), autoescape=True),
                Company.website_domain.contains(q.strip().lower(), autoescape=True),
            )
        )
    if sector_id is not None:
        query = query.where(Company.sectors.any(CompanySector.sector_id == sector_id))
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(
        query.order_by(Company.created_at.desc(), Company.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return CompanyPage(
        items=[CompanyOut.model_validate(c) for c in rows],
        total=total,
        page=page,
        pages=max(1, ceil(total / page_size)),
    )


def find_company(company_id: UUID, db: Db) -> Company:
    company = db.get(Company, company_id)
    if company is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Company not found")
    return company


FoundCompany = Annotated[Company, Depends(find_company)]


@router.get("/{company_id}", response_model=CompanyDetail)
def get_company(_: CurrentUser, company: FoundCompany, db: Db) -> CompanyDetail:
    return company_detail(db, company)


@router.post("/{company_id}/research", response_model=JobOut, status_code=202)
def research_company(user: Editor, company: FoundCompany, db: Db) -> Job:
    """Queue research. If some is already under way, return that instead."""
    if enqueue(db, company.id, user.id):
        audit(db, user, "company.research_requested", "company", company.id)
        db.commit()
    return latest_job(db, company)


@router.post("", response_model=CompanyOut, status_code=status.HTTP_201_CREATED)
def create_company(body: CompanyIn, db: Db, user: Editor) -> Company:
    url, domain = parse_website(body.website) if body.website else (None, None)
    normalized = normalize_name(body.name)
    if domain is None:
        # Without a website the name and country are all we have to spot a duplicate.
        clash = db.scalar(
            select(Company.id)
            .where(
                Company.name_normalized == normalized,
                Company.country.is_not_distinct_from(body.country),
            )
            .limit(1)
        )
        if clash:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "A company with this name already exists. Add a website to tell them apart.",
            )
    if domain and is_suppressed(db, SuppressionKind.DOMAIN, domain):
        raise HTTPException(status.HTTP_409_CONFLICT, "This company asked not to be listed")
    company = Company(
        name=body.name,
        name_normalized=normalized,
        website_url=url,
        website_domain=domain,
        country=body.country,
        created_by=user.id,
    )
    if body.sector_id is not None:
        sector = db.get(Sector, body.sector_id)
        if sector is None or not sector.is_active:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Choose a listed sector")
        company.sectors.append(
            CompanySector(sector_id=sector.id, is_primary=True, assigned_by=AssignedBy.HUMAN)
        )
    db.add(company)
    try:
        db.flush()
    except IntegrityError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, DUPLICATE) from exc
    entered = {"website_domain": domain, "country": body.country}
    if body.sector_id is not None:
        add_manual(
            db, company, user, {"primary_sector": sector.slug},
            (SubjectType.COMPANY_SECTOR, company.id),
        )  # fmt: skip
    if entered := {field: value for field, value in entered.items() if value}:
        add_manual(db, company, user, entered)
    enqueue(db, company.id, user.id)
    audit(db, user, "company.created", "company", company.id, name=company.name)
    db.commit()
    db.refresh(company)
    return company
