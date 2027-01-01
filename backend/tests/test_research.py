import http.server
import json
import threading

import httpx
import pytest
from sqlalchemy import select

from app import jobs
from app.config import get_settings
from app.models import (
    AiAdoption,
    Alert,
    AssignedBy,
    Change,
    Company,
    CompanyStatus,
    Evidence,
    Job,
    JobStatus,
    Review,
    ReviewKind,
    Role,
    Sector,
    Source,
    SourceKind,
)
from app.normalize import normalize_name
from app.research import extract, llm, pipeline, search, store
from app.research.extract import AiUse, Fact, Profile, SectorChoice
from app.research.text import Page, excerpt, has_quote, parse_html
from app.research.web import Crawler, FetchError, choose_links, public_client

HOME = """<html><head><title>Acme Diagnostics</title></head><body>
<p>Acme Diagnostics runs pathology labs for hospitals across India and the Gulf.</p>
<p>Founded in 1999 in Pune. We have 450 employees.</p>
<p>We use machine learning to read blood slides faster.</p>
<p>In 2026 we opened a new laboratory in Dubai.</p>
<a href="/about">About us</a> <a href="/careers">Careers</a> <a href="https://else.test/about">x</a>
<footer>CIN: U85110PN1999PTC123456 <a href="mailto:hello@acme.test">Email</a> © 2026 Acme</footer>
</body></html>"""
ABOUT = (
    "<p>Acme Diagnostics Private Limited is registered at 4 Lab Road, Pune 411001, India.</p>" * 2
)

NONE = Fact(value="", quote="", page=0)


def profile(**changes) -> Profile:
    values = {
        "website_belongs_to_company": True,
        "mismatch_reason": "",
        "legal_name": Fact(
            value="Acme Diagnostics Private Limited",
            quote="Acme Diagnostics Private Limited is registered",
            page=2,
        ),
        "description": Fact(
            value="Runs pathology labs.", quote="runs pathology labs for hospitals", page=1
        ),
        "founded_year": Fact(value="1999", quote="Founded in 1999 in Pune", page=1),
        "city": Fact(value="Pune", quote="Founded in 1999 in Pune", page=1),
        "country_code": Fact(value="IN", quote="Pune 411001, India", page=2),
        "address": NONE,
        "employees": Fact(value="450", quote="We have 450 employees", page=1),
        "offerings": [Fact(value="Pathology", quote="runs pathology labs for hospitals", page=1)],
        "growth_signals": [
            Fact(value="New Dubai lab", quote="we opened a new laboratory in Dubai", page=1)
        ],
        "positioning": NONE,
        "export_relevance": NONE,
        "closed_or_acquired": NONE,
        "primary_sector": SectorChoice(
            slug="healthcare", confidence=0.95, reason="Runs labs",
            quote="runs pathology labs for hospitals", page=1,
        ),
        "secondary_sectors": [],
        "ai_use": AiUse(
            level="uses_ai", quote="We use machine learning to read blood slides", page=1
        ),
    }  # fmt: skip
    return Profile(**{**values, **changes})


@pytest.fixture(autouse=True)
def fast_crawl(monkeypatch):
    monkeypatch.setattr("app.research.web.DELAY_SECONDS", 0)


@pytest.fixture
def healthcare(db):
    """The slug the tests use, whatever the official sector list calls it."""
    sector = db.scalar(select(Sector).where(Sector.slug == "healthcare"))
    if sector is None:
        sector = Sector(slug="healthcare", name="Test healthcare", position=99)
        db.add(sector)
        db.commit()
    return sector


@pytest.fixture
def company(db):
    c = Company(
        name="Acme Diagnostics",
        name_normalized=normalize_name("Acme Diagnostics"),
        website_url="https://acme.test/",
        website_domain="acme.test",
    )
    db.add(c)
    db.commit()
    return c


PAGES = {"/": HOME, "/about": ABOUT, "/robots.txt": None}


def crawler(pages=PAGES) -> Crawler:
    def handle(request: httpx.Request) -> httpx.Response:
        body = pages.get(request.url.path)
        if isinstance(body, httpx.Response):
            return body
        return httpx.Response(200 if body else 404, html=body or "")

    transport = httpx.MockTransport(handle)
    return Crawler(httpx.Client(transport=transport, follow_redirects=True))


@pytest.fixture
def research(db, company, healthcare, monkeypatch):
    """Run research with a scripted AI answer and return the finished job."""

    def go(answer=None, pages=PAGES, who=company) -> Job:
        def ask(model, system, prompt, hard=False, client=None):
            if isinstance(answer, Exception):
                raise answer
            return answer or profile(), "test-model"

        monkeypatch.setattr(llm, "ask", ask)
        jobs.enqueue(db, who.id)
        job = jobs.claim(db)
        with crawler(pages) as c:
            pipeline.Research(db, job, who, c).run()
        return job

    return go


# --- Text and quotes --------------------------------------------------------


def test_page_text_keeps_addresses_that_only_exist_in_links():
    page = parse_html("https://acme.test/", HOME)
    assert "hello@acme.test" in page.text
    assert ("https://acme.test/about", "About us") in page.links


def test_quotes_ignore_typography_but_not_words():
    text = "We’re  the “best” lab – in Pune"
    assert has_quote(text, 'we\'re the "best" lab - in pune')
    assert not has_quote(text, "the worst lab in Pune")
    assert excerpt("one two three four", "three", 5) == "two three four"


def test_link_choice_stays_on_the_site_and_skips_noise():
    links = choose_links(parse_html("https://acme.test/", HOME), "acme.test", 5)
    assert links == ["https://acme.test/about"]


def test_ten_team_pages_do_not_crowd_out_contact():
    links = [(f"https://a.test/team/{i}-people", "") for i in range(10)]
    page = Page("https://a.test/", "", links=[*links, ("https://a.test/contact", "Contact")])
    assert "https://a.test/contact" in choose_links(page, "a.test", 5)


# --- Crawling ---------------------------------------------------------------


def test_private_addresses_are_unreachable():
    """Without this guard, a company's "website" could be used to read the server's network."""

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"secret")

        def log_message(self, *_):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/"
    try:
        assert httpx.get(url).text == "secret"
        for address in (url, url.replace("127.0.0.1", "localhost")):
            with public_client() as client, pytest.raises(httpx.ConnectError, match="not a public"):
                client.get(address)
    finally:
        server.shutdown()


def test_robots_rules_are_followed():
    pages = {**PAGES, "/robots.txt": httpx.Response(200, text="User-agent: *\nDisallow: /about")}
    with crawler(pages) as c:
        assert c.page("https://acme.test/").text
        with pytest.raises(FetchError, match="asks automated tools"):
            c.page("https://acme.test/about")


def test_refusals_are_respected():
    with crawler({"/": httpx.Response(403)}) as c, pytest.raises(FetchError, match="refuses"):
        c.page("https://acme.test/")


# --- AI providers -----------------------------------------------------------


def test_falls_back_to_the_next_provider(monkeypatch):
    monkeypatch.setattr(get_settings(), "gemini_api_key", "g")
    monkeypatch.setattr(get_settings(), "groq_api_key", "q")
    monkeypatch.setattr("time.sleep", lambda _: None)
    seen = []

    def handle(request):
        seen.append(request.url.host)
        if "groq" not in request.url.host:
            return httpx.Response(429)
        fact = {"value": "a", "quote": "b", "page": 1}
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(fact)}}]})

    client = httpx.Client(transport=httpx.MockTransport(handle))
    answer, model = llm.ask(Fact, "s", lambda n: "p", client=client)
    assert answer.value == "a" and model == get_settings().groq_model
    assert seen[-1] == "api.groq.com"


def test_no_provider_is_a_clear_error():
    with pytest.raises(llm.LlmError, match="No AI service is set up"):
        llm.ask(Fact, "s", lambda n: "p")


def test_schema_is_strict_and_has_no_references():
    schema = json.dumps(llm.json_schema(Profile))
    assert "$ref" not in schema
    assert set(llm.json_schema(Profile)["required"]) == set(Profile.model_fields)


def test_page_budget_is_shared():
    sources = [Source(kind=SourceKind.WEBSITE, url="u", content="x" * 9000) for _ in range(3)]
    block = extract.pages_block(sources, 6000)
    assert len(block) <= 6100 and block.count("=== PAGE") == 3


# --- Finding the website ----------------------------------------------------


def test_finds_the_company_and_not_a_directory(monkeypatch):
    rows = [
        search.Result("Acme Diagnostics | LinkedIn", "https://linkedin.com/company/acme", ""),
        search.Result("Acme Diagnostics", "https://acmediagnostics.in/", ""),
    ]
    monkeypatch.setattr(search, "search", lambda *a, **k: rows)
    assert search.find_website("Acme Diagnostics", "IN") == "https://acmediagnostics.in/"


# --- The pipeline -----------------------------------------------------------


def test_research_saves_facts_with_proof(db, company, research):
    job = research()
    assert job.status is JobStatus.SUCCEEDED, job.log
    assert company.legal_name == "Acme Diagnostics Private Limited"
    assert (company.founded_year, company.city, company.country) == (1999, "Pune", "IN")
    assert company.registration_number == "U85110PN1999PTC123456"
    assert company.ai_adoption is AiAdoption.USES_AI
    assert company.sectors[0].sector.slug == "healthcare"
    assert company.last_enriched_at
    for e in db.scalars(select(Evidence).where(Evidence.company_id == company.id)):
        assert has_quote(e.source.content, e.quote), e.field


def test_claims_without_a_real_quote_are_dropped(company, research):
    made_up = Fact(value="Runs hotels.", quote="the largest hotel chain in Asia", page=1)
    wrong_year = Fact(value="1950", quote="Founded in 1999 in Pune", page=1)
    research(profile(description=made_up, founded_year=wrong_year))
    assert company.description is None
    assert company.founded_year is None


def test_a_failed_run_keeps_everything(db, company, research):
    research()
    before = (company.description, company.last_enriched_at)
    count = len(db.scalars(select(Evidence)).all())
    for failure in (
        {"answer": llm.LlmError("down")},
        {"pages": {"/": httpx.Response(500)}},
        {"answer": profile(website_belongs_to_company=False, mismatch_reason="Gambling.")},
        {"answer": RuntimeError("bug")},
    ):
        job = research(**failure)
        assert job.status is JobStatus.FAILED and job.error
        assert (company.description, company.last_enriched_at) == before
        assert len(db.scalars(select(Evidence)).all()) == count


def test_missing_values_do_not_erase_known_ones(company, research):
    research()
    research(profile(description=NONE, city=NONE, founded_year=NONE, offerings=[]))
    assert company.description == "Runs pathology labs."
    assert company.city == "Pune"


def test_a_value_entered_by_a_person_goes_to_review(db, company, make_user, research):
    user = make_user("h@example.org")
    company.city = "Mumbai"
    store.add_manual(db, company, user, {"city": "Mumbai"})
    db.commit()
    research()
    research()  # asking again must not add a second question
    assert company.city == "Mumbai"
    reviews = db.scalars(select(Review)).all()
    assert [(r.kind, r.evidence.value) for r in reviews] == [(ReviewKind.VALUE, "Pune")]


def test_changes_are_recorded_and_alerted(db, company, research):
    research()
    new = Fact(value="Acme Labs Limited", quote="Acme Labs Limited is registered", page=2)
    about = ABOUT.replace("Acme Diagnostics Private Limited", "Acme Labs Limited")
    research(profile(legal_name=new), {**PAGES, "/about": about})
    change = db.scalar(select(Change).where(Change.field == "legal_name"))
    assert (change.old_value, change.new_value) == (
        "Acme Diagnostics Private Limited",
        "Acme Labs Limited",
    )
    assert "legal name changed" in db.scalar(select(Alert)).message


def test_an_acquisition_is_checked_by_a_person(db, company, research):
    fact = Fact(value="Acquired by Zed", quote="Acme was acquired by Zed Labs", page=1)
    home = HOME.replace("<footer>", "<p>Acme was acquired by Zed Labs.</p><footer>")
    research(profile(closed_or_acquired=fact), {**PAGES, "/": home})
    assert company.status is CompanyStatus.UNKNOWN
    assert db.scalar(select(Review)).evidence.value == "acquired"


def test_unsure_sector_goes_to_review(db, company, research):
    choice = profile().primary_sector.model_copy(update={"confidence": 0.4})
    research(profile(primary_sector=choice))
    assert company.sectors == []
    assert db.scalar(select(Review)).kind is ReviewKind.SECTOR


def test_a_persons_sector_choice_is_kept(db, company, research):
    other = db.scalar(select(Sector).where(Sector.slug != "healthcare").limit(1))
    pipeline.set_primary_sector(db, company, other, AssignedBy.HUMAN)
    db.commit()
    research()
    assert company.sectors[0].sector_id == other.id
    assert db.scalar(select(Review)).kind is ReviewKind.SECTOR


def test_redirect_to_another_companys_site_fails(db, company, research):
    db.add(Company(name="Zed", name_normalized="zed", website_domain="zed.test"))
    db.commit()
    moved = httpx.Response(301, headers={"location": "https://zed.test/home"})
    job = research(pages={"/": moved, "/home": HOME})
    assert job.status is JobStatus.FAILED and "Zed" in job.error
    assert company.website_domain == "acme.test"


def test_old_page_copies_are_removed(db, company, research):
    research()
    first = len(db.scalars(select(Source)).all())
    research()
    assert len(db.scalars(select(Source)).all()) == first


# --- The queue and API ------------------------------------------------------


def test_one_open_job_per_company(db, company):
    assert jobs.enqueue(db, company.id)
    assert jobs.enqueue(db, company.id) is None
    assert jobs.claim(db).status is JobStatus.RUNNING
    assert jobs.claim(db) is None


def test_stalled_jobs_are_retried_once(db, company):
    jobs.enqueue(db, company.id)
    for expected in (JobStatus.QUEUED, JobStatus.FAILED):
        job = jobs.claim(db)
        job.heartbeat_at -= 2 * jobs.STALLED_AFTER
        db.commit()
        jobs.recover_stalled(db)
        db.refresh(job)
        assert job.status is expected


def test_profile_shows_where_values_came_from(company, research, sign_in):
    research()
    c = sign_in(Role.VIEWER)
    body = c.get(f"/api/companies/{company.id}").json()
    assert body["proofs"]["city"]["quote"] == "Founded in 1999 in Pune"
    assert body["proofs"]["city"]["url"] == "https://acme.test/"
    assert body["proofs"]["primary_sector"]["source"] == "website"
    assert body["freshness"] == "fresh"
    assert {n["field"] for n in body["notes"]} == {"offering", "growth_signal"}
    assert body["job"]["status"] == "succeeded"


def test_only_editors_start_research(company, sign_in):
    url = f"/api/companies/{company.id}/research"
    assert sign_in(Role.VIEWER).post(url).status_code == 403
    c = sign_in(Role.ANALYST)
    first, again = c.post(url), c.post(url)
    assert (first.status_code, first.json()["id"]) == (202, again.json()["id"])


def test_new_companies_are_queued_with_their_entries_recorded(db, sign_in):
    c = sign_in(Role.ANALYST)
    made = c.post("/api/companies", json={"name": "Zed", "website": "zed.test", "country": "in"})
    body = c.get(f"/api/companies/{made.json()['id']}").json()
    assert body["job"]["status"] == "queued"
    assert body["proofs"]["country"]["by_person"] is True
