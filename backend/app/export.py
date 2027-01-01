"""Spreadsheets of the register. Every contact says how reliable it is."""

import csv
import io
import re
from collections.abc import Iterator
from uuid import UUID

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.catalogue import BestContact, contacts_for
from app.models import (
    AiAdoption,
    Company,
    ContactKind,
    ContactPoint,
    ContactStatus,
    Evidence,
    Source,
    SourceKind,
)

MAX_COMPANIES = 10_000

EMAIL_LABELS = {
    ContactStatus.VERIFIED: "Verified",
    ContactStatus.PUBLISHED: "Published on a web page, not tested",
    ContactStatus.RISKY: "Tested, result uncertain",
    ContactStatus.GUESSED: "GUESS - not verified",
}
AI_LABELS = {
    AiAdoption.UNKNOWN: "Not checked",
    AiAdoption.NONE_FOUND: "No sign found",
    AiAdoption.USES_AI: "Uses AI",
    AiAdoption.AI_SPECIALIST: "AI specialist",
}

COLUMNS = (
    ("Company", 32), ("Website", 28), ("Main sector", 30), ("Service code", 12),
    ("Other sectors", 28), ("Country", 9), ("City", 16), ("Status", 11), ("AI use", 16),
    ("Employees", 12), ("Founded", 9), ("Registration number", 24), ("Contact order", 9),
    ("Contact name", 24), ("Job title", 34), ("Email", 32), ("Email reliability", 30),
    ("Contact phone", 20), ("LinkedIn", 36), ("Company email", 28), ("Company phone", 20),
    ("Description", 60), ("Last checked", 13), ("Sources", 50),
)  # fmt: skip


def rows(db: Session, query: Select[tuple[Company]], per_company: int) -> Iterator[list[object]]:
    offset = 0
    while offset < MAX_COMPANIES:
        batch = list(db.scalars(query.offset(offset).limit(200)))
        if not batch:
            return
        offset += len(batch)
        ids = [c.id for c in batch]
        people = contacts_for(db, ids, per_company)
        general = _general_contacts(db, ids)
        sources = _source_urls(db, ids)
        for company in batch:
            for order, person in enumerate(people.get(company.id) or [None], 1):
                yield _row(
                    company, order, person, general.get(company.id, {}), sources.get(company.id, [])
                )


def _row(
    c: Company, order: int, p: BestContact | None, general: dict[ContactKind, str],
    sources: list[str],
) -> list[object]:  # fmt: skip
    main = next((s.sector for s in c.sectors if s.is_primary), None)
    return [
        c.name,
        c.website_url,
        main.name if main else None,
        main.service_code if main else None,
        "; ".join(s.sector.name for s in c.sectors if not s.is_primary),
        c.country,
        c.city,
        c.status.value.capitalize(),
        AI_LABELS[c.ai_adoption],
        c.employee_range,
        c.founded_year,
        c.registration_number,
        order if p else None,
        p.name if p else None,
        p.title if p else None,
        p.email if p else None,
        EMAIL_LABELS[p.email_status] if p and p.email_status else None,
        p.phone if p else None,
        p.linkedin_url if p else None,
        general.get(ContactKind.EMAIL),
        general.get(ContactKind.PHONE),
        c.description,
        c.last_enriched_at.date().isoformat() if c.last_enriched_at else "Never",
        "\n".join(sources[:5]),
    ]


def _general_contacts(db: Session, ids: list[UUID]) -> dict[UUID, dict[ContactKind, str]]:
    found: dict[UUID, dict[ContactKind, str]] = {}
    for c in db.scalars(
        select(ContactPoint)
        .where(
            ContactPoint.company_id.in_(ids),
            ContactPoint.person_id.is_(None),
            ContactPoint.status.in_([ContactStatus.VERIFIED, ContactStatus.PUBLISHED]),
        )
        .order_by(ContactPoint.created_at, ContactPoint.value)
    ):
        found.setdefault(c.company_id, {}).setdefault(c.kind, c.value)
    return found


def _source_urls(db: Session, ids: list[UUID]) -> dict[UUID, list[str]]:
    found: dict[UUID, list[str]] = {}
    for company_id, url in db.execute(
        select(Source.company_id, Source.url)
        .join(Evidence, Evidence.source_id == Source.id)
        .where(Source.company_id.in_(ids), Source.kind != SourceKind.PROVIDER, Source.url != None)  # noqa: E711
        .distinct()
        .order_by(Source.company_id, Source.url)
    ):
        found.setdefault(company_id, []).append(url)
    return found


_PHONE = re.compile(r"\+[\d\s()./-]+")


def _safe(value: object) -> object:
    """Stop spreadsheets from running text such as "=HYPERLINK(...)" that a website supplied."""
    if isinstance(value, str) and value[:1] in "=+-@\t\r" and not _PHONE.fullmatch(value):
        return f"'{value}"
    return value


def to_csv(lines: Iterator[list[object]]) -> bytes:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(name for name, _ in COLUMNS)
    for line in lines:
        writer.writerow("" if v is None else _safe(v) for v in line)
    return out.getvalue().encode("utf-8-sig")  # the mark makes Excel read it as UTF-8


_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def to_xlsx(lines: Iterator[list[object]]) -> bytes:
    book = Workbook(write_only=True)
    sheet = book.create_sheet("Companies")
    sheet.freeze_panes = "B2"
    for index, (_, width) in enumerate(COLUMNS, 1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    header = []
    for name, _ in COLUMNS:
        cell = WriteOnlyCell(sheet, value=name)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", start_color="0B2A4A")
        header.append(cell)
    sheet.append(header)
    count = 1
    for line in lines:
        cells = []
        for value in line:
            text = _CONTROL.sub("", value) if isinstance(value, str) else value
            cell = WriteOnlyCell(sheet, value=text)
            if isinstance(text, str):
                cell.data_type = "s"  # always text, never a formula
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            cells.append(cell)
        sheet.append(cells)
        count += 1
    sheet.auto_filter.ref = f"A1:{get_column_letter(len(COLUMNS))}{count}"
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
