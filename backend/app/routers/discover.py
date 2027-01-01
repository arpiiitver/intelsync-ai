"""Finding companies that are not in the register yet."""

import re

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.deps import Db, Editor
from app.models import Company, Sector, SuppressionKind
from app.normalize import normalize_name
from app.privacy import is_suppressed
from app.research import search
from app.routers.companies import active_sector
from app.schemas import CandidateOut, DiscoverIn

router = APIRouter(tags=["discover"])

_LISTICLE = re.compile(r"\b(top|best|leading|list of)\b.*\b(companies|firms|agencies|\d+)\b|^\d+ ",
                       re.I)  # fmt: skip


def candidate_name(title: str, domain: str) -> str:
    """ "Home | Acme Labs - Pathology" from acmelabs.in -> "Acme Labs"."""
    parts = [p.strip() for p in re.split(r"\s[|\-–—:•]\s|\s?\|\s?|: ", title) if p.strip()]
    label = domain.split(".")[0].replace("-", "")
    for part in parts:
        joined = normalize_name(part).replace(" ", "")
        if joined and len(part) <= 60 and (joined in label or label in joined):
            return part
    return label.capitalize()


@router.post("/discover", response_model=list[CandidateOut])
def discover(body: DiscoverIn, db: Db, _: Editor) -> list[CandidateOut]:
    """Search the web for companies. Nothing is saved; a person picks which ones to add."""
    sector: Sector | None = active_sector(db, body.sector_id)
    what = body.query or (f"{sector.name} companies" if sector else "")
    if not what:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Choose a sector or describe the companies"
        )
    where = f" in {body.place}" if body.place else ""
    found: dict[str, CandidateOut] = {}
    try:
        for query in (f"{what}{where}", f"{what}{where} exporter official website"):
            for result in search.search(query, country=body.country, num=20):
                domain = search.company_site(result)
                if not domain or domain in found or _LISTICLE.search(result.title):
                    continue
                if is_suppressed(db, SuppressionKind.DOMAIN, domain):
                    continue
                found[domain] = CandidateOut(
                    name=candidate_name(result.title, domain),
                    domain=domain,
                    snippet=result.snippet[:300],
                    known=False,
                )
    except search.SearchError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    for domain in db.scalars(
        select(Company.website_domain).where(Company.website_domain.in_(list(found)))
    ):
        found[domain].known = True
    return list(found.values())
