"""The hand-checked test set that accuracy is measured against.

A row counts only once a person has filled in `checked_by` and `checked_on`.
Nothing in this project may fill those two columns automatically.
"""

import csv
import json
from datetime import date
from pathlib import Path

from app.normalize import parse_website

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
