"""A made-up company website and the AI's answers about it."""

import httpx

from app.research.extract import AiUse, Fact, Profile, SectorChoice
from app.research.web import Crawler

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


PAGES = {"/": HOME, "/about": ABOUT, "/robots.txt": None}


def crawler(pages=PAGES) -> Crawler:
    def handle(request: httpx.Request) -> httpx.Response:
        body = pages.get(request.url.path)
        if isinstance(body, httpx.Response):
            return body
        return httpx.Response(200 if body else 404, html=body or "")

    transport = httpx.MockTransport(handle)
    return Crawler(httpx.Client(transport=transport, follow_redirects=True), delay=0)
