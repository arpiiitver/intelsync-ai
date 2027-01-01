import httpx
import pytest
from sqlalchemy import func, select

from app.config import get_settings
from app.models import (
    Alert,
    Change,
    ContactPoint,
    ContactStatus,
    Evidence,
    Person,
    Review,
    ReviewKind,
    Role,
    Source,
    SuppressionKind,
)
from app.privacy import is_suppressed
from app.research import hunter, people, search
from app.research.extract import Fact
from app.research.people import PersonFact, prove_person, same_person, title_rank
from tests.sample import HOME, PAGES, profile

TEAM = """<h1>Our leadership</h1>
<div><b>Asha Rao</b><p>Managing Director</p><a href="https://in.linkedin.com/in/asha-rao-1a">in</a></div>
<div><b>Vikram Shah</b><p>Head of International Business</p></div>
<div><b>Neel Gupta</b><p>Independent Director</p></div>
<p>Write to asha.rao@acme.test or exports@acme.test.</p>
<p>Call +91 20 2612 3456. Fax +91 20 2612 3457.</p>
<a href="https://www.linkedin.com/company/acme-diagnostics/">LinkedIn</a>"""
SITE = {
    **PAGES,
    "/": HOME.replace("About us</a>", 'About</a><a href="/team">Team</a>'),
    "/team": TEAM,
}


def fact(name, title, page=2) -> PersonFact:
    return PersonFact(name=name, title=title, page=page)


ASHA = fact("Asha Rao", "Managing Director")
VIKRAM = fact("Vikram Shah", "Head of International Business")
NEEL = fact("Neel Gupta", "Independent Director")
TEAM_FACTS = (ASHA, NEEL, VIKRAM)


@pytest.fixture
def detail(sign_in, company):
    c = sign_in(Role.VIEWER, "detail@example.org")
    return lambda: c.get(f"/api/companies/{company.id}").json()


# --- Proof and ranking ------------------------------------------------------


@pytest.mark.parametrize(
    ("title", "rank"),
    [
        ("VP – International Business", 1),
        ("Head of Exports", 1),
        ("Director, Business Development", 2),
        ("Vice President Sales", 2),
        ("Founder & CEO", 3),
        ("Chairman and Managing Director", 3),
        ("Chief Technology Officer", 4),
        ("Vice President, Engineering", 5),
        ("Marketing Manager", 6),
        ("Radiologist", 7),
        ("Independent Director", 8),
        ("Non – Executive Director -Chairman", 8),
        ("Chief People Officer", 8),
    ],
)
def test_title_ranking(title, rank):
    assert title_rank(title) == rank


def test_a_title_must_belong_to_the_name():
    text = "Asha Rao\nVikram Shah\nManaging  Director\nRead more\nNeel Gupta\nVP – Sales"
    page = Source(kind="website", url="u", content=text)
    names = ["Asha Rao", "Vikram Shah", "Neel Gupta"]

    def quote(name, title):
        proof = prove_person([page], fact(name, title, 1), names)
        return proof and proof.quote

    assert quote("Vikram Shah", "managing director") == "Vikram Shah\nManaging  Director"
    assert quote("Neel Gupta", "VP - Sales") == "Neel Gupta\nVP – Sales"
    assert quote("Asha Rao", "Managing Director") is None  # Vikram's
    assert quote("Asha Rao", "Chief Executive") is None  # not on the page
    assert quote("Asha", "Managing Director") is None  # half a name


def test_names_match_with_or_without_middle_names():
    assert same_person("Dr. Priya R. Sharma", "Priya Sharma")
    assert not same_person("Priya Sharma", "Priya Shah")


# --- Research ---------------------------------------------------------------


def test_people_are_found_ranked_and_proven(company, research, detail):
    research(pages=SITE, people=TEAM_FACTS)
    body = detail()
    assert [(p["name"], p["rank"]) for p in body["people"]] == [
        ("Vikram Shah", 1), ("Asha Rao", 2), ("Neel Gupta", 3),
    ]  # fmt: skip
    asha = body["people"][1]
    assert asha["proof"]["quote"] == "Asha Rao\nManaging Director"
    assert asha["linkedin_url"] == "https://in.linkedin.com/in/asha-rao-1a"
    assert [(c["value"], c["status"]) for c in asha["contacts"]] == [
        ("asha.rao@acme.test", "published")
    ]
    general = {(c["kind"], c["value"]) for c in body["contacts"]}
    assert ("email", "exports@acme.test") in general
    assert ("phone", "+91 20 2612 3456") in general
    assert ("phone", "+91 20 2612 3457") not in general  # a fax
    assert body["linkedin_url"] == "https://www.linkedin.com/company/acme-diagnostics"


def test_guesses_follow_a_real_pattern_and_are_labelled(company, research, detail):
    research(pages=SITE, people=TEAM_FACTS)
    vikram = detail()["people"][0]
    assert [(c["value"], c["status"]) for c in vikram["contacts"]] == [
        ("vikram.shah@acme.test", "guessed")
    ]


def test_no_guess_without_a_pattern(company, research, detail):
    pages = {**SITE, "/team": TEAM.replace("asha.rao@acme.test", "info@acme.test")}
    research(pages=pages, people=TEAM_FACTS)
    assert all(not p["contacts"] for p in detail()["people"])


def test_new_title_and_new_person_raise_alerts(db, company, research, detail):
    research(pages=SITE, people=(ASHA,))
    assert db.scalar(select(func.count()).select_from(Alert)) == 0  # a first look is not news
    pages = {**SITE, "/team": TEAM.replace("<p>Managing Director", "<p>Chairperson")}
    research(pages=pages, people=(fact("Asha Rao", "Chairperson"), VIKRAM))
    messages = " ".join(db.scalars(select(Alert.message)))
    assert "Asha Rao is now Chairperson (was Managing Director)" in messages
    assert "new contact Vikram Shah" in messages
    assert [p["title"] for p in detail()["former_people"]] == ["Managing Director"]


def test_someone_missing_from_the_page_goes_to_review(db, company, research, sign_in, detail):
    research(pages=SITE, people=TEAM_FACTS)
    gone = {**SITE, "/team": TEAM.replace("<b>Neel Gupta</b><p>Independent Director</p>", "")}
    research(pages=gone, people=(ASHA, VIKRAM))
    research(pages=gone, people=(ASHA, VIKRAM))
    review = db.scalars(select(Review)).one()
    assert review.kind is ReviewKind.DEPARTURE
    assert len(detail()["people"]) == 3  # nothing changes until a person agrees
    c = sign_in(Role.ANALYST)
    assert c.post(f"/api/reviews/{review.id}/approve").status_code == 204
    assert [p["name"] for p in detail()["former_people"]] == ["Neel Gupta"]
    assert c.post(f"/api/reviews/{review.id}/approve").status_code == 409


def test_people_the_ai_forgot_stay_if_the_page_still_lists_them(db, company, research, detail):
    research(pages=SITE, people=TEAM_FACTS)
    research(pages=SITE, people=())
    assert len(detail()["people"]) == 3
    assert db.scalars(select(Review)).all() == []


def test_people_from_search_need_approval(db, company, research, monkeypatch, sign_in, detail):
    monkeypatch.setattr(get_settings(), "serper_api_key", "s")
    title = "Ravi Iyer - Export Manager - Acme Diagnostics"

    def fake(query, **kw):
        if kw.get("kind") == "news":
            return [search.Result("Acme Diagnostics wins award", "https://news.test/a", "Won.")]
        return [search.Result(title, "https://in.linkedin.com/in/ravi-iyer", "Pune")]

    monkeypatch.setattr(search, "search", fake)
    ravi = PersonFact(name="Ravi Iyer", title="Export Manager", page=3)
    research(pages=SITE, people=(ravi,))
    body = detail()
    assert body["people"] == [] and body["open_reviews"] == 1
    assert "news" in {n["field"] for n in body["notes"]}
    c = sign_in(Role.ANALYST)
    item = c.get("/api/reviews").json()["items"][0]
    assert (item["person_name"], item["proposed"]) == ("Ravi Iyer", "Export Manager")
    assert c.post(f"/api/reviews/{item['id']}/approve").status_code == 204
    assert detail()["people"][0]["name"] == "Ravi Iyer"


def test_a_rejected_person_is_not_proposed_again(db, company, research, monkeypatch, sign_in):
    test = sign_in(Role.ANALYST)
    monkeypatch.setattr(people, "_question", lambda *a: "Check")
    research(pages=SITE, people=(ASHA,))
    review = db.scalars(select(Review)).one()
    assert test.post(f"/api/reviews/{review.id}/reject").status_code == 204
    research(pages=SITE, people=(ASHA,))
    assert len(db.scalars(select(Review)).all()) == 1


def test_sector_and_value_reviews_apply(db, company, research, sign_in, detail):
    choice = profile().primary_sector.model_copy(update={"confidence": 0.4})
    closed = Fact(value="Closed down", quote="Acme Diagnostics runs pathology labs", page=1)
    research(profile(primary_sector=choice, closed_or_acquired=closed))
    c = sign_in(Role.ANALYST)
    for item in c.get("/api/reviews").json()["items"]:
        assert c.post(f"/api/reviews/{item['id']}/approve").status_code == 204
    body = detail()
    assert body["sectors"][0]["sector"]["slug"] == "healthcare"
    assert body["sectors"][0]["assigned_by"] == "human"
    assert body["status"] == "inactive"
    assert body["proofs"]["status"]["by_person"] is True


# --- Email checks -----------------------------------------------------------


def answer(code=200, **data):
    transport = httpx.MockTransport(lambda r: httpx.Response(code, json={"data": data}))
    return httpx.Client(transport=transport)


def test_only_a_clear_yes_counts_as_verified():
    for said, status in [
        ("valid", ContactStatus.VERIFIED),
        ("accept_all", ContactStatus.RISKY),
        ("unknown", ContactStatus.RISKY),
        ("invalid", ContactStatus.INVALID),
    ]:
        assert hunter.verify("a@acme.test", answer(status=said)).status is status


def test_an_answer_for_another_domain_is_ignored():
    found = answer(email="a@other.test", verification={"status": "valid"})
    assert hunter.find("acme.test", "asha rao", found) is None


def test_service_errors_are_explained():
    with pytest.raises(hunter.HunterError, match="credits"):
        hunter.verify("a@acme.test", answer(402))
    with pytest.raises(hunter.OptedOut):
        hunter.verify("a@acme.test", answer(451))


@pytest.fixture
def with_hunter(monkeypatch):
    monkeypatch.setattr(get_settings(), "hunter_api_key", "h")
    calls = []

    def verify(email, client=None):
        calls.append(email)
        return hunter.Found(email, ContactStatus.VERIFIED, f"{email}: valid, score 99")

    def find(domain, name, client=None):
        calls.append(name)
        return verify(f"{name.split()[0]}@{domain}")

    monkeypatch.setattr(hunter, "verify", verify)
    monkeypatch.setattr(hunter, "find", find)
    return calls


def test_best_contacts_are_checked_once(db, company, research, detail, with_hunter):
    research(pages=SITE, people=TEAM_FACTS)
    body = detail()
    assert body["people"][0]["contacts"][0]["status"] == "verified"
    assert body["people"][1]["contacts"][0] | {"id": 0, "checked_at": 0, "proof": 0} == {
        "id": 0, "kind": "email", "value": "asha.rao@acme.test", "status": "verified",
        "checked_at": 0, "proof": 0,
    }  # fmt: skip
    spent = len(with_hunter)
    research(pages=SITE, people=TEAM_FACTS)
    assert "vikram shah" not in with_hunter[spent:]  # checked recently, so no credit is used


def test_running_out_of_credits_keeps_the_rest(company, research, detail, monkeypatch, with_hunter):
    def broke(*a, **k):
        raise hunter.HunterError("The Hunter plan has run out of credits")

    monkeypatch.setattr(hunter, "find", broke)
    job = research(pages=SITE, people=TEAM_FACTS)
    assert job.status == "partial" and "credits" in job.log[-1]["message"]
    assert len(detail()["people"]) == 3


# --- People's own changes and opt-outs --------------------------------------


def test_add_and_mark_left(company, sign_in, detail):
    c = sign_in(Role.ANALYST)
    body = {"name": "Meera Nair", "title": "Export Head", "email": "Meera@acme-labs.in"}
    made = c.post(f"/api/companies/{company.id}/people", json=body)
    assert made.status_code == 201, made.text
    shown = detail()["people"][0]
    assert shown["proof"]["by_person"] and shown["contacts"][0]["value"] == "meera@acme-labs.in"
    assert c.post(f"/api/positions/{made.json()['id']}/left").status_code == 204
    assert detail()["people"] == []
    bad = c.post(f"/api/companies/{company.id}/people", json={**body, "name": "Meera"})
    assert bad.status_code == 422


def test_erasing_removes_every_trace_and_lasts(db, company, research, sign_in, detail):
    signal = Fact(value="Asha Rao opened a lab", quote="we opened a new laboratory", page=1)
    research(profile(growth_signals=[signal]), pages=SITE, people=TEAM_FACTS)
    c = sign_in(Role.ANALYST)
    asha = next(p for p in detail()["people"] if p["name"] == "Asha Rao")
    url = f"/api/positions/{asha['position_id']}/erase"
    assert c.post(url, json={"reason": "Asked by email"}).status_code == 204
    named = Fact(value="Led by Asha Rao", quote="Asha Rao\nManaging Director", page=2)
    research(profile(growth_signals=[named]), pages=SITE, people=TEAM_FACTS)

    assert is_suppressed(db, SuppressionKind.EMAIL, "asha.rao@acme.test")
    for column in (Person.full_name, ContactPoint.value, Evidence.quote, Evidence.value,
                   Source.content, Alert.message, Change.new_value):  # fmt: skip
        for value in db.scalars(select(column)):
            assert "asha" not in (value or "").lower(), column


def test_opted_out_company_cannot_be_added(sign_in):
    c = sign_in(Role.ANALYST)
    body = {"kind": "domain", "value": "zed.test", "reason": "Asked"}
    assert c.post("/api/suppressions", json=body).status_code == 204
    made = c.post("/api/companies", json={"name": "Zed", "website": "www.zed.test"})
    assert made.status_code == 409
    assert "zed" not in c.get("/api/suppressions").text


def test_viewers_cannot_decide(company, sign_in):
    c = sign_in(Role.VIEWER)
    some = "00000000-0000-0000-0000-000000000000"
    for path in (f"reviews/{some}/approve", f"positions/{some}/left", "suppressions"):
        assert c.post(f"/api/{path}", json={}).status_code == 403
