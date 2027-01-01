"""The hand-checked test set that accuracy is measured against.

A row counts only once a person has filled in `checked_by` and `checked_on`.
Nothing in this project may fill those two columns automatically.
"""

import csv
import json
from datetime import date
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.jobs import enqueue
from app.models import Company, Person, Position
from app.normalize import normalize_name, parse_website
from app.research.people import same_person, title_rank

ROOT = Path(__file__).resolve().parent
GOLD_FILE = ROOT.parent / "eval" / "gold_companies.csv"
SECTORS_FILE = ROOT.parent / "migrations" / "data" / "sectors.json"
TARGET = 100

COLUMNS = [
    "company", "website", "country", "sector", "poc_name", "poc_title", "poc_source_url",
    "checked_by", "checked_on", "notes",
]  # fmt: skip


def sector_slugs() -> set[str]:
    return {slug for slug, _, _ in json.loads(SECTORS_FILE.read_text(encoding="utf-8"))}


def validate(path: Path = GOLD_FILE) -> tuple[list[str], int, int]:
    """Return (problems, total rows, rows checked by a person)."""
    problems: list[str] = []
    domains: dict[str, int] = {}
    slugs = sector_slugs()
    total = checked = 0
    # utf-8-sig: Excel adds a byte order mark when it saves CSV files as UTF-8.
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != COLUMNS:
            return [f"The header must be: {','.join(COLUMNS)}"], 0, 0
        for line, raw in enumerate(reader, start=2):
            if None in raw or None in raw.values():
                problems.append(f"line {line}: wrong number of columns")
                continue
            row = {key: value.strip() for key, value in raw.items()}
            total += 1
            if not row["company"]:
                problems.append(f"line {line}: company is empty")
            if row["sector"] not in slugs:
                problems.append(f"line {line}: unknown sector {row['sector']!r}")
            if len(row["country"]) != 2 or not row["country"].isupper():
                problems.append(f"line {line}: country must be a two-letter code such as IN")
            try:
                domain = parse_website(row["website"])[1]
            except ValueError:
                problems.append(f"line {line}: invalid website {row['website']!r}")
            else:
                if domain in domains:
                    problems.append(f"line {line}: same website as line {domains[domain]}")
                domains.setdefault(domain, line)
            poc = [row["poc_name"], row["poc_title"], row["poc_source_url"]]
            if any(poc) and not all(poc):
                problems.append(f"line {line}: fill in the POC name, title and source, or none")
            if bool(row["checked_by"]) != bool(row["checked_on"]):
                problems.append(f"line {line}: fill in both checked_by and checked_on")
            elif row["checked_by"]:
                try:
                    date.fromisoformat(row["checked_on"])
                except ValueError:
                    problems.append(f"line {line}: checked_on must look like 2027-01-31")
                else:
                    checked += 1
    return problems, total, checked


def report() -> int:
    problems, total, checked = validate()
    print("\n".join(problems) or "No formatting problems.")
    print(f"{total} companies listed, {checked} of {TARGET} checked by a person.")
    return 1 if problems else 0


def checked_rows(path: Path = GOLD_FILE) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = [{k: v.strip() for k, v in row.items()} for row in csv.DictReader(handle)]
    return [row for row in rows if row["checked_by"] and row["checked_on"]]


def _find(db: Session, row: dict[str, str]) -> Company | None:
    domain = parse_website(row["website"])[1]
    return db.scalar(select(Company).where(Company.website_domain == domain))


def load(db: Session, path: Path = GOLD_FILE) -> int:
    """Queue research for every checked company, without giving away the answers."""
    for row in checked_rows(path):
        company = _find(db, row)
        if company is None:
            url, domain = parse_website(row["website"])
            company = Company(
                name=row["company"],
                name_normalized=normalize_name(row["company"]),
                website_url=url,
                website_domain=domain,
            )
            db.add(company)
            db.flush()
        enqueue(db, company.id)
    db.commit()
    return len(checked_rows(path))


def score(db: Session, path: Path = GOLD_FILE) -> dict[str, tuple[int, int]]:
    """Compare research with the checked answers. Returns {measure: (right, out of)}."""
    tally = {"sector": [0, 0], "contact found": [0, 0], "contact title": [0, 0]}

    def mark(measure: str, right: bool) -> None:
        tally[measure][0] += right
        tally[measure][1] += 1

    for row in checked_rows(path):
        company = _find(db, row)
        if company is None or company.last_enriched_at is None:
            continue
        primary = next((s for s in company.sectors if s.is_primary), None)
        # A sector that a person chose says nothing about the AI.
        if primary is None or primary.assigned_by == "ai":
            mark("sector", primary is not None and primary.sector.slug == row["sector"])
        if row["poc_name"]:
            people = db.execute(
                select(Person.full_name, Position.title)
                .join(Position, Position.person_id == Person.id)
                .where(Position.company_id == company.id, Position.is_current)
            ).all()
            title = next((t for name, t in people if same_person(name, row["poc_name"])), None)
            mark("contact found", title is not None)
            if title is not None:
                same = normalize_name(title) == normalize_name(row["poc_title"])
                mark("contact title", same or title_rank(title) == title_rank(row["poc_title"]))
    return {name: (right, total) for name, (right, total) in tally.items()}


def report_score(db: Session) -> int:
    results = score(db)
    if not any(total for _, total in results.values()):
        print("Nothing to score. Check some rows, run load-gold, and let the worker finish.")
        return 1
    for name, (right, total) in results.items():
        share = f"{right / total:.0%}" if total else "no data"
        print(f"{name}: {right} of {total} ({share})")
    return 0
