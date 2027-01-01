"""Filtering the register. The list, the export and the map of results all share this."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Annotated
from uuid import UUID

from fastapi import Query
from sqlalchemy import Select, and_, exists, or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.freshness import Freshness
from app.models import (
    AiAdoption,
    Company,
    CompanySector,
    CompanyStatus,
    ContactKind,
    ContactPoint,
    ContactStatus,
    Job,
    JobStatus,
    Person,
    Position,
    Review,
    ReviewStatus,
)
from app.normalize import normalize_name


class Sort(StrEnum):
    NEWEST = "newest"
    NAME = "name"
    CHECKED = "checked"  # longest since the last check first


class Reach(StrEnum):
    """How a company can be contacted."""

    PERSON = "person"  # a named contact
    VERIFIED = "verified"  # a named contact with a verified email
    NONE = "none"  # no named contact yet


@dataclass
class Filters:
    q: Annotated[str, Query(max_length=300)] = ""
    sector_id: int | None = None
    country: Annotated[str | None, Query(pattern="^[A-Za-z]{2}$")] = None
    status: CompanyStatus | None = None
    ai_adoption: AiAdoption | None = None
    freshness: Freshness | None = None
    reach: Reach | None = None
    needs_review: bool = False
    sort: Sort = Sort.NEWEST


def _has_person(*also) -> exists:
    return exists().where(Position.company_id == Company.id, Position.is_current, *also)


def filtered(f: Filters) -> Select[tuple[Company]]:
    query = select(Company)
    text = f.q.strip()
    if text:
        name = normalize_name(text) or text
        query = query.where(
            or_(
                Company.name_normalized.contains(name, autoescape=True),
                Company.website_domain.contains(text.lower(), autoescape=True),
                Company.city.icontains(text, autoescape=True),
                _has_person(
                    Position.person_id.in_(
                        select(Person.id).where(
                            Person.name_normalized.contains(name, autoescape=True)
                        )
                    )
                ),
            )
        )
    if f.sector_id is not None:
        query = query.where(Company.sectors.any(CompanySector.sector_id == f.sector_id))
    if f.country:
        query = query.where(Company.country == f.country.upper())
    if f.status:
        query = query.where(Company.status == f.status)
    if f.ai_adoption:
        query = query.where(Company.ai_adoption == f.ai_adoption)
    if f.freshness:
        query = query.where(_freshness(f.freshness))
    if f.reach is Reach.PERSON:
        query = query.where(_has_person())
    elif f.reach is Reach.NONE:
        query = query.where(~_has_person())
    elif f.reach is Reach.VERIFIED:
        query = query.where(
            _has_person(
                exists().where(
                    ContactPoint.person_id == Position.person_id,
                    ContactPoint.kind == ContactKind.EMAIL,
                    ContactPoint.status == ContactStatus.VERIFIED,
                )
            )
        )
    if f.needs_review:
        query = query.where(
            exists().where(Review.company_id == Company.id, Review.status == ReviewStatus.PENDING)
        )
    order = {
        Sort.NEWEST: (Company.created_at.desc(),),
        Sort.NAME: (Company.name_normalized,),
        Sort.CHECKED: (Company.last_enriched_at.asc().nulls_first(),),
    }[f.sort]
    return query.order_by(*order, Company.id)


def _freshness(wanted: Freshness):
    now = datetime.now(UTC)
    due = timedelta(days=get_settings().recheck_days)
    at = Company.last_enriched_at
    return {
        Freshness.NEVER: at.is_(None),
        Freshness.FRESH: at > now - due,
        Freshness.DUE: and_(at <= now - due, at > now - 2 * due),
        Freshness.STALE: at <= now - 2 * due,
    }[wanted]


@dataclass
class BestContact:
    name: str
    title: str
    linkedin_url: str | None = None
    email: str | None = None
    email_status: ContactStatus | None = None
    phone: str | None = None


_BEST_FIRST = [ContactStatus.VERIFIED, ContactStatus.PUBLISHED, ContactStatus.RISKY,
               ContactStatus.GUESSED]  # fmt: skip


def contacts_for(
    db: Session, company_ids: list[UUID], per_company: int = 1
) -> dict[UUID, list[BestContact]]:
    """The best people to contact at each company, with their most reliable email."""
    rows = db.execute(
        select(Position.company_id, Position.title, Person)
        .join(Person, Person.id == Position.person_id)
        .where(
            Position.company_id.in_(company_ids),
            Position.is_current,
            Position.poc_rank <= per_company,
        )
        .order_by(Position.company_id, Position.poc_rank)
    ).all()
    points: dict[UUID, list[ContactPoint]] = {}
    for c in db.scalars(
        select(ContactPoint).where(
            ContactPoint.person_id.in_([person.id for _, _, person in rows]),
            ContactPoint.status != ContactStatus.INVALID,
        )
    ):
        points.setdefault(c.person_id, []).append(c)
    found: dict[UUID, list[BestContact]] = {}
    for company_id, title, person in rows:
        mine = sorted(points.get(person.id, []), key=lambda c: _BEST_FIRST.index(c.status))
        email = next((c for c in mine if c.kind is ContactKind.EMAIL), None)
        phone = next((c for c in mine if c.kind is ContactKind.PHONE), None)
        found.setdefault(company_id, []).append(
            BestContact(
                name=person.full_name,
                title=title,
                linkedin_url=person.linkedin_url,
                email=email.value if email else None,
                email_status=email.status if email else None,
                phone=phone.value if phone else None,
            )
        )
    return found


def open_jobs(db: Session, company_ids: list[UUID]) -> dict[UUID, JobStatus]:
    rows = db.execute(
        select(Job.company_id, Job.status).where(
            Job.company_id.in_(company_ids),
            Job.status.in_([JobStatus.QUEUED, JobStatus.RUNNING]),
        )
    )
    return {company_id: status for company_id, status in rows}
