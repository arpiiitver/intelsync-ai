"""Adding companies, one at a time or in bulk."""

import csv
import io
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.jobs import enqueue
from app.models import (
    AssignedBy,
    Company,
    CompanySector,
    Sector,
    SubjectType,
    SuppressionKind,
    User,
)
from app.normalize import normalize_name, parse_website
from app.privacy import is_suppressed
from app.research.store import add_manual


class NotAdded(Exception):
    """The company was refused. The message is shown to users."""


class Duplicate(NotAdded):
    pass


def register(
    db: Session, user: User, *, name: str, website: str | None = None, country: str | None = None,
    sector: Sector | None = None,
) -> Company:  # fmt: skip
    url, domain = parse_website(website) if website else (None, None)
    normalized = normalize_name(name)
    if domain is None:
        # Without a website the name and country are all we have to spot a duplicate.
        clash = db.scalar(
            select(Company.id)
            .where(
                Company.name_normalized == normalized,
                Company.country.is_not_distinct_from(country),
            )
            .limit(1)
        )
        if clash:
            raise Duplicate(
                "A company with this name already exists. Add a website to tell them apart."
            )
    elif is_suppressed(db, SuppressionKind.DOMAIN, domain):
        raise NotAdded("This company asked not to be listed")
    company = Company(
        name=name,
        name_normalized=normalized,
        website_url=url,
        website_domain=domain,
        country=country,
        created_by=user.id,
    )
    if sector is not None:
        company.sectors.append(
            CompanySector(sector_id=sector.id, is_primary=True, assigned_by=AssignedBy.HUMAN)
        )
    try:
        with db.begin_nested():
            db.add(company)
    except IntegrityError as exc:
        raise Duplicate("A company with this website already exists") from exc
    if sector is not None:
        subject = (SubjectType.COMPANY_SECTOR, company.id)
        add_manual(db, company, user, {"primary_sector": sector.slug}, subject)
    entered = {"website_domain": domain, "country": country}
    if entered := {key: value for key, value in entered.items() if value}:
        add_manual(db, company, user, entered)
    enqueue(db, company.id, user.id)
    return company


# --- Lists ------------------------------------------------------------------


@dataclass
class Row:
    line: int
    name: str
    website: str | None = None
    country: str | None = None
    sector: str | None = None


@dataclass
class Outcome:
    added: int = 0
    duplicates: int = 0
    problems: list[str] = field(default_factory=list)


_HEADINGS = {
    "name": {"name", "company", "company name", "organisation", "organization"},
    "website": {"website", "url", "domain", "web", "site", "company website"},
    "country": {"country", "country code"},
    "sector": {"sector", "industry", "service sector"},
}
MAX_ROWS = 500


def parse_list(text: str) -> list[Row]:
    """Read a pasted list or a CSV file, with or without headings."""
    text = text.lstrip("\ufeff").strip()
    first = text.split("\n", 1)[0]
    delimiter = "\t" if "\t" in first else ";" if first.count(";") > first.count(",") else ","
    lines = [
        (number, [cell.strip() for cell in cells])
        for number, cells in enumerate(csv.reader(io.StringIO(text), delimiter=delimiter), 1)
        if any(cell.strip() for cell in cells)
    ]
    if not lines:
        return []
    columns: dict[str, int] = {}
    for index, heading in enumerate(lines[0][1]):
        for key, names in _HEADINGS.items():
            if heading.casefold() in names:
                columns.setdefault(key, index)
    if "name" in columns or "website" in columns:
        lines = lines[1:]
    else:
        columns = {"name": 0, "website": 1, "country": 2, "sector": 3}
    rows = []
    for number, cells in lines:
        row = {k: cells[i] if i < len(cells) and cells[i] else None for k, i in columns.items()}
        name, website = row.get("name"), row.get("website")
        if name and not website and " " not in name and "." in name:
            website = name  # a list of bare web addresses
        rows.append(
            Row(number, name or website or "", website, row.get("country"), row.get("sector"))
        )
    return rows


def import_rows(db: Session, user: User, rows: list[Row], default: Sector | None) -> Outcome:
    outcome = Outcome()
    sectors = {
        key: s
        for s in db.scalars(select(Sector).where(Sector.is_active))
        for key in (s.slug, normalize_name(s.name))
    }
    for row in rows:
        try:
            country = (row.country or "").upper() or None
            if country == "INDIA":
                country = "IN"
            if country and not (len(country) == 2 and country.isascii() and country.isalpha()):
                raise NotAdded("use a two-letter country code, such as IN")
            if not normalize_name(row.name) or len(row.name) > 300:
                raise NotAdded("a company name is needed")
            sector = default
            if row.sector:
                sector = sectors.get(row.sector.lower()) or sectors.get(normalize_name(row.sector))
                if sector is None:
                    raise NotAdded(f'"{row.sector[:60]}" is not a listed sector')
            register(db, user, name=row.name, website=row.website, country=country, sector=sector)
            outcome.added += 1
        except Duplicate:
            outcome.duplicates += 1
        except (NotAdded, ValueError) as exc:
            outcome.problems.append(f"Line {row.line}: {exc}")
    return outcome
