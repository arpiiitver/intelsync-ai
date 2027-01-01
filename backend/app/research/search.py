"""Google results through Serper."""

from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx

from app.config import get_settings
from app.normalize import normalize_name, parse_website


class SearchError(Exception):
    """Search failed. The message is shown to users."""


@dataclass
class Result:
    title: str
    url: str
    snippet: str
    date: str = ""


# Directories, social networks and news sites: never a company's own website.
NOT_COMPANY_SITES = {
    "ambitionbox.com", "amazon.com", "amazon.in", "apollo.io", "bloomberg.com", "clutch.co",
    "crunchbase.com", "dnb.com", "economictimes.com", "facebook.com", "forbes.com", "g2.com",
    "glassdoor.co.in", "glassdoor.com", "google.com", "indeed.com", "indiamart.com",
    "indiatimes.com", "instagram.com", "justdial.com", "linkedin.com", "livemint.com",
    "medium.com", "moneycontrol.com", "naukri.com", "pitchbook.com", "quora.com", "reddit.com",
    "reuters.com", "rocketreach.co", "sulekha.com", "tofler.in", "tracxn.com", "tradeindia.com",
    "tripadvisor.com", "tripadvisor.in", "wikipedia.org", "x.com", "twitter.com", "yelp.com",
    "youtube.com", "zaubacorp.com", "zoominfo.com", "goodfirms.co", "themanifest.com",
    "wikidata.org", "statista.com", "yellowpages.com", "designrush.com", "sortlist.com",
}  # fmt: skip


def is_directory(domain: str) -> bool:
    return any(
        domain == d or domain.endswith(f".{d}") for d in NOT_COMPANY_SITES
    ) or domain.endswith((".gov", ".gov.in", ".nic.in", ".gov.uk"))


def search(
    query: str, *, kind: str = "search", country: str | None = None, num: int = 10,
    client: httpx.Client | None = None,
) -> list[Result]:  # fmt: skip
    key = get_settings().serper_api_key
    if not key:
        raise SearchError("Web search is not set up. Add a Serper key to the server settings.")
    body: dict[str, object] = {"q": query, "num": num}
    if country:
        body["gl"] = country.lower()
    try:
        with client or httpx.Client(timeout=20) as http:
            r = http.post(
                f"https://google.serper.dev/{kind}", json=body, headers={"X-API-KEY": key}
            )
            r.raise_for_status()
            rows = r.json().get("news" if kind == "news" else "organic", [])
    except (httpx.HTTPError, ValueError) as exc:
        raise SearchError("Web search failed. Check the Serper key and its credits.") from exc
    return [
        Result(
            title=str(row.get("title", "")),
            url=row["link"],
            snippet=str(row.get("snippet", "")),
            date=str(row.get("date", "")),
        )
        for row in rows
        if str(row.get("link", "")).startswith(("http://", "https://"))
    ]


def company_site(result: Result) -> str | None:
    """The domain of a result, if it could be a company's own website."""
    try:
        domain = parse_website(result.url)[1]
    except ValueError:
        return None
    return None if is_directory(domain) else domain


def find_website(name: str, country: str | None) -> str | None:
    """The best match for a company's website. The AI confirms it after reading the site."""
    words = normalize_name(name).split()
    joined = "".join(words)
    initials = "".join(w[0] for w in words)
    best: tuple[int, str] | None = None
    for position, result in enumerate(search(f'"{name}" official website', country=country)):
        domain = company_site(result)
        if not domain:
            continue
        label = domain.split(".")[0].replace("-", "")
        score = 0
        if joined in label or (len(label) >= 4 and label in joined):
            score = 6
        elif len(words) >= 3 and label == initials:
            score = 4
        elif normalize_name(name) in normalize_name(result.title):
            score = 3
        if score and urlsplit(result.url).path in {"", "/"}:
            score += 2
        score = score * 10 - position if score else 0
        if score and (best is None or score > best[0]):
            best = (score, domain)
    return f"https://{best[1]}/" if best else None
