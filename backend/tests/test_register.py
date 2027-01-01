import csv
import io
from datetime import UTC, datetime, timedelta

import pytest
from openpyxl import load_workbook
from sqlalchemy import select

from app import demo, gold, jobs
from app.config import get_settings
from app.models import (
    Alert,
    AuditLog,
    Company,
    ContactPoint,
    ContactStatus,
    Job,
    JobStatus,
    Review,
    ReviewKind,
    Role,
    Sector,
)
from app.register import parse_list
from app.research import search
from app.routers.discover import candidate_name
from tests.sample import PAGES, profile
from tests.test_people import SITE, TEAM_FACTS


@pytest.fixture
def editor(sign_in):
    return sign_in(Role.ANALYST, "editor@example.org")


def names(client, **params):
    return [c["name"] for c in client.get("/api/companies", params=params).json()["items"]]


# --- List and filters -------------------------------------------------------


def test_filters(db, company, research, editor):
    research(pages=SITE, people=TEAM_FACTS)
    editor.post("/api/companies", json={"name": "Zed Films", "country": "GB"})
    healthcare = company.sectors[0].sector_id
    both = ["Acme Diagnostics", "Zed Films"]
    assert names(editor, sort="name") == both
    for params, expected in [
        ({"q": "vikram"}, both[:1]),  # by contact
        ({"q": "pune"}, both[:1]),  # by city
        ({"q": "zed"}, both[1:]),
        ({"sector_id": healthcare}, both[:1]),
        ({"country": "gb"}, both[1:]),
        ({"ai_adoption": "uses_ai"}, both[:1]),
        ({"freshness": "never"}, both[1:]),
        ({"freshness": "fresh"}, both[:1]),
        ({"reach": "person"}, both[:1]),
        ({"reach": "none"}, both[1:]),
        ({"reach": "verified"}, []),
        ({"needs_review": True}, []),
    ]:
        assert names(editor, sort="name", **params) == expected, params
    db.scalar(
        select(ContactPoint).where(ContactPoint.value == "vikram.shah@acme.test")
    ).status = ContactStatus.RISKY
    db.commit()
    items = editor.get("/api/companies", params={"sort": "name"}).json()["items"]
    assert items[0]["contact"] == {
        "name": "Vikram Shah",
        "title": "Head of International Business",
        "email": "vikram.shah@acme.test",
        "email_status": "risky",
    }
    assert items[1]["job_status"] == "queued"


def test_edit_is_recorded_and_survives_research(company, research, editor):
    research()
    url = f"/api/companies/{company.id}"
    body = editor.patch(url, json={"city": "Mumbai", "employee_range": None}).json()
    assert body["city"] == "Mumbai" and body["proofs"]["city"]["by_person"]
    research()
    body = editor.get(url).json()
    assert body["city"] == "Mumbai" and body["open_reviews"] == 1
    changes = editor.get(f"{url}/changes").json()
    assert ("city", "Pune", "Mumbai") in [
        (c["field"], c["old_value"], c["new_value"]) for c in changes
    ]
    for bad in ({"name": None}, {"linkedin_url": "javascript:alert(1)"}, {"role": "x"}):
        assert editor.patch(url, json=bad).status_code == 422


def test_choose_sector(db, company, editor):
    sector = db.scalar(select(Sector).limit(1))
    body = editor.put(f"/api/companies/{company.id}/sector", json={"sector_id": sector.id}).json()
    assert body["sectors"][0]["assigned_by"] == "human"
    assert body["proofs"]["primary_sector"]["by_person"]


def test_only_admins_delete(db, company, editor, sign_in):
    url = f"/api/companies/{company.id}?opted_out=true"
    assert editor.delete(url).status_code == 403
    assert sign_in(Role.ADMIN).delete(url).status_code == 204
    made = editor.post("/api/companies", json={"name": "Acme", "website": "acme.test"})
    assert made.status_code == 409


# --- Import -----------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "Company,Website,Country\nAcme,acme.test,IN",
        "Acme,acme.test,IN",
        "Website;Name;Country\nacme.test;Acme;IN",
        "\ufeffname\turl\tcountry\nAcme\tacme.test\tIN\n\n",
    ],
)
def test_lists_are_read_in_any_usual_form(text):
    rows = [(r.name, r.website, r.country) for r in parse_list(text)]
    assert rows == [("Acme", "acme.test", "IN")]


def test_import_keeps_good_rows(company, editor):
    text = "\n".join(
        [
            "Zed,zed.test,India",
            "Acme again,acme.test",
            "Bad,not a site",
            "X,x.test,Narnia",
            "yy.test",
        ]
    )
    body = editor.post("/api/companies/import", json={"text": text}).json()
    assert (body["added"], body["duplicates"]) == (2, 1)
    assert [p.split(":")[0] for p in body["problems"]] == ["Line 3", "Line 4"]
    assert names(editor, q="zed") == ["Zed"]


# --- Export -----------------------------------------------------------------


def test_export_labels_guesses_and_blocks_formulas(db, company, research, editor):
    research(pages=SITE, people=TEAM_FACTS)
    company.description = '=HYPERLINK("http://evil.test")'
    db.commit()
    r = editor.get("/api/export/companies.csv", params={"contacts": 2})
    lines = list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert [x["Contact name"] for x in lines] == ["Vikram Shah", "Asha Rao"]
    assert lines[0]["Email reliability"] == "GUESS - not verified"
    assert lines[1]["Email reliability"].startswith("Published")
    assert lines[0]["Description"].startswith("'=")
    assert lines[0]["Company phone"] == "+91 20 2612 3456"
    assert "https://acme.test/team" in lines[0]["Sources"]

    r = editor.get("/api/export/companies.xlsx", params={"q": "acme"})
    sheet = load_workbook(io.BytesIO(r.content)).active
    cells = {h.value: c for h, c in zip(sheet[1], sheet[2], strict=True)}
    assert cells["Company"].value == "Acme Diagnostics"
    assert cells["Description"].data_type == "s"
    log = db.scalars(select(AuditLog).where(AuditLog.action == "companies.exported")).all()
    assert len(log) == 2


# --- Overview, alerts and re-checks -----------------------------------------


def test_stats_and_system(company, research, editor):
    research(pages=SITE, people=TEAM_FACTS)
    body = editor.get("/api/stats").json()
    assert (body["companies"], body["with_contact"], body["with_verified_email"]) == (1, 1, 0)
    assert body["sectors"][0]["count"] == 1
    assert {f["id"]: f["count"] for f in body["freshness"]}["fresh"] == 1
    assert editor.get("/api/activity").json()[0]["company_name"] == "Acme Diagnostics"
    system = editor.get("/api/system").json()
    assert system["ai"] == [] and system["worker_seems_off"] is False


def test_alerts_can_be_resolved(db, company, editor):
    for severity in ("info", "warning"):
        db.add(Alert(company_id=company.id, severity=severity, message=severity))
    db.commit()
    items = editor.get("/api/alerts").json()["items"]
    assert [a["severity"] for a in items] == ["warning", "info"]
    assert editor.post("/api/alerts/resolve-info").status_code == 204
    assert editor.post(f"/api/alerts/{items[0]['id']}/resolve").status_code == 204
    assert editor.get("/api/alerts").json()["total"] == 0
    assert editor.get("/api/alerts", params={"resolved": True}).json()["total"] == 2


def test_stale_companies_are_rechecked_within_the_daily_limit(db, company, monkeypatch):
    old = datetime.now(UTC) - timedelta(days=100)
    company.last_enriched_at = old
    db.add(Company(name="B", name_normalized="b", last_enriched_at=old - timedelta(days=1)))
    db.add(Company(name="New", name_normalized="new", last_enriched_at=datetime.now(UTC)))
    db.commit()
    monkeypatch.setattr(get_settings(), "daily_rechecks", 1)
    assert jobs.enqueue_due(db) == 1
    job = db.scalars(select(Job)).one()
    assert db.get(Company, job.company_id).name == "B"  # the oldest first
    assert jobs.enqueue_due(db) == 0  # the limit for today
    monkeypatch.setattr(get_settings(), "daily_rechecks", 10)
    job.status = JobStatus.FAILED
    db.commit()
    assert jobs.enqueue_due(db) == 1  # only Acme; B failed recently


def test_research_many(company, research, editor):
    research(profile(), PAGES)
    body = editor.post("/api/companies/research", json={"company_ids": [str(company.id)]})
    assert body.json() == {"queued": 1}


# --- Discovery and scoring --------------------------------------------------


def test_discovery_offers_only_new_company_sites(company, editor, monkeypatch):
    body = {"query": "pathology labs", "place": "Pune"}
    r = editor.post("/api/discover", json=body)
    assert r.status_code == 503 and "Serper" in r.json()["detail"]
    found = [
        search.Result("Top 10 pathology companies in Pune", "https://blog.test/top", ""),
        search.Result("Acme | JustDial", "https://www.justdial.com/acme", ""),
        search.Result("Acme Diagnostics", "https://www.acme.test/x", ""),
        search.Result("Home | Zed Labs - Pathology", "https://zedlabs.in/", "Labs in Pune"),
    ]
    monkeypatch.setattr(search, "search", lambda *a, **k: found)
    items = editor.post("/api/discover", json=body).json()
    assert [(c["name"], c["known"]) for c in items] == [
        ("Acme Diagnostics", True),
        ("Zed Labs", False),
    ]
    assert editor.post("/api/discover", json={}).status_code == 422


def test_candidate_names_come_from_the_right_part_of_the_title():
    assert candidate_name("Pathology labs in Pune | Zed Labs", "zedlabs.in") == "Zed Labs"
    assert candidate_name("Welcome", "zedlabs.in") == "Zedlabs"


def test_scoring_against_the_test_set(db, company, research, tmp_path):
    research(pages=SITE, people=TEAM_FACTS)
    row = dict.fromkeys(gold.COLUMNS, "") | {
        "company": "Acme", "website": "acme.test", "country": "IN", "sector": "healthcare",
        "poc_name": "Vikram Shah", "poc_title": "Head, International Business",
        "checked_by": "A", "checked_on": "2027-01-01",
    }  # fmt: skip
    path = tmp_path / "gold.csv"
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, gold.COLUMNS)
        writer.writeheader()
        writer.writerows([row, row | {"checked_by": "", "checked_on": "", "sector": "legal"}])
    assert gold.score(db, path) == {
        "sector": (1, 1), "contact found": (1, 1), "contact title": (1, 1),
    }  # fmt: skip


def test_demo_companies_come_and_go(db, company):
    assert demo.load(db) == len(demo.COMPANIES) == demo.load(db)
    kinds = {r.kind for r in db.scalars(select(Review))}
    assert {ReviewKind.SECTOR, ReviewKind.DEPARTURE} <= kinds
    for c in db.scalars(select(Company).where(Company.id != company.id)):
        assert c.description and c.city and c.country == "IN", c.name
        assert c.website_domain.endswith(".example")
    assert demo.remove(db) == len(demo.COMPANIES)
    assert db.scalars(select(Company)).one().id == company.id
