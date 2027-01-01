"""Researching one company, stage by stage.

Each stage saves its own results. If one fails, the others still count, and whatever was known
before stays as it was.
"""

import contextlib
import hashlib
import logging
import re
from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import (
    AiAdoption,
    AssignedBy,
    Company,
    CompanySector,
    CompanyStatus,
    Job,
    JobStatus,
    ReviewKind,
    Sector,
    Severity,
    Source,
    SourceKind,
    SubjectType,
    SuppressionKind,
)
from app.normalize import parse_website
from app.privacy import is_suppressed, sweep
from app.research import contacts, extract, llm, people, search
from app.research.extract import MIN_SECTOR_CONFIDENCE, Profile, Proof
from app.research.store import (
    add_evidence,
    open_review,
    prune,
    record_change,
    replace_notes,
    save_fact,
)
from app.research.web import Crawler, FetchError, choose_links

log = logging.getLogger(__name__)


class StageFailed(Exception):
    """Stops the job. The message is shown to users."""


class Research:
    def __init__(
        self, db: Session, job: Job, company: Company, crawler: Crawler, ask: Callable = llm.ask
    ) -> None:
        self.db = db
        self.job = job
        self.company = company
        self.crawler = crawler
        self.ask = ask
        self.sources: list[Source] = []
        self.problem: str | None = None  # set by a stage that failed part way, but saved some work
        self.url = company.website_url or ""  # the address being read

    # --- Running ------------------------------------------------------------

    def run(self) -> None:
        stages: list[tuple[str, Callable[[], str], bool]] = [
            ("website", self.find_website, True),
            ("reading", self.read_pages, True),
            ("news", self.read_news, False),
            ("facts", self.extract_profile, True),
            ("people", self.find_people, False),
            ("contacts", self.find_contacts, False),
            ("emails", self.check_emails, False),
        ]
        failures = 0
        for name, stage, required in stages:
            self.job.stage = name
            self.db.commit()
            sources = list(self.sources)
            try:
                with self.db.begin_nested():
                    message = stage()
                if not self.problem:
                    self._log(name, "done", message)
                    continue
                message, self.problem = self.problem, None
                failures += 1
                self._log(name, "failed", message)
                continue
            except (StageFailed, FetchError, llm.LlmError, search.SearchError) as exc:
                message = str(exc)
            except Exception:
                log.exception("Stage %s crashed for company %s", name, self.company.id)
                message = "Unexpected error. The server log has the details."
            # The stage's own writes were rolled back, so forget its sources too.
            self.sources = sources
            failures += 1
            self._log(name, "failed", message)
            if required:
                self._finish(JobStatus.FAILED, message)
                return
        self.company.last_enriched_at = datetime.now(UTC)
        self._finish(JobStatus.PARTIAL if failures else JobStatus.SUCCEEDED, None)

    def _log(self, stage: str, state: str, message: str) -> None:
        self.job.log = [*self.job.log, {"stage": stage, "state": state, "message": message}]
        self.db.commit()

    def _finish(self, status: JobStatus, error: str | None) -> None:
        sweep(self.db, self.company)
        prune(self.db, self.company)
        self.job.status = status
        self.job.error = error
        self.job.stage = None
        self.job.finished_at = datetime.now(UTC)
        self.db.commit()

    def _add_source(self, kind: SourceKind, url: str, content: str) -> Source:
        source = Source(
            company_id=self.company.id,
            kind=kind,
            url=url,
            content=content,
            content_hash=hashlib.sha256(content.encode()).hexdigest(),
            fetched_at=datetime.now(UTC),
        )
        self.db.add(source)
        self.db.flush()
        self.sources.append(source)
        return source

    # --- Stages -------------------------------------------------------------

    def find_website(self) -> str:
        if self.url:
            return f"Using {self.company.website_domain}"
        found = search.find_website(self.company.name, self.company.country)
        if not found:
            raise StageFailed("Could not find the company's website. Add it and try again.")
        self.url, domain = parse_website(found)
        self._check_not_taken(domain)
        return f"Found {domain}"

    def _check_not_taken(self, domain: str) -> None:
        other = self.db.scalar(
            select(Company.name).where(
                Company.website_domain == domain, Company.id != self.company.id
            )
        )
        if other:
            raise StageFailed(f"{domain} already belongs to {other} in the register.")
        if is_suppressed(self.db, SuppressionKind.DOMAIN, domain):
            raise StageFailed(f"{domain} asked not to be listed.")

    def read_pages(self) -> str:
        home = self.crawler.page(self.url)
        _, domain = parse_website(home.url)
        if domain != parse_website(self.url)[1]:
            self._check_not_taken(domain)
            self.url = home.url
        if len(home.text) < 100:
            raise StageFailed("The website has almost no readable text.")
        first = self._add_source(SourceKind.WEBSITE, home.url, home.text)
        seen = {first.content_hash}
        for url in choose_links(home, domain, get_settings().max_pages_per_company - 1):
            try:
                page = self.crawler.page(url)
            except FetchError as exc:
                log.info("Skipped %s: %s", url, exc)
                continue
            digest = hashlib.sha256(page.text.encode()).hexdigest()
            if len(page.text) >= 100 and digest not in seen:
                seen.add(digest)
                self._add_source(SourceKind.WEBSITE, page.url, page.text)
        count = len(self.sources)
        return f"Read {count} page{'s' if count != 1 else ''}"

    def read_news(self) -> str:
        if not get_settings().serper_api_key:
            return "Skipped: web search is not set up"
        results = search.search(f'"{self.company.name}"', kind="news", country=self.company.country)
        name = self.company.name.casefold()
        items = [r for r in results if name in f"{r.title} {r.snippet}".casefold()][:6]
        if items:
            replace_notes(self.db, self.company, "news")
        for r in items:
            text = "\n".join(part for part in (r.title, r.snippet, r.date) if part)
            source = self._add_source(SourceKind.NEWS, r.url, text)
            title = f"{r.title} ({r.date})" if r.date else r.title
            proof = Proof(source, r.snippet or r.title)
            add_evidence(self.db, self.company, proof, "news", title, by="serper")
        return f"Found {len(items)} news item{'s' if len(items) != 1 else ''}"

    def find_people(self) -> str:
        sources = list(self.sources)
        if get_settings().serper_api_key:
            sources += self._search_people()
        sources = people.people_sources(sources)
        prompt = people.people_prompt(self.company, sources)
        answer, model = self.ask(people.People, people.PEOPLE_SYSTEM, prompt)
        published, proposed = people.save_people(
            self.db, self.company, sources, answer.people, model
        )
        waiting = f", {proposed} to review" if proposed else ""
        return f"Found {published} {'person' if published == 1 else 'people'}{waiting}"

    def _search_people(self) -> list[Source]:
        """What the search engine shows of public LinkedIn profiles. LinkedIn is not visited."""
        name = self.company.name
        query = (
            f'site:linkedin.com/in "{name}" '
            '("international business" OR "business development" OR exports OR CEO OR founder)'
        )
        try:
            results = search.search(query, country=self.company.country)
        except search.SearchError as exc:
            self.problem = str(exc)
            return []
        return [
            self._add_source(SourceKind.SEARCH, r.url, f"{r.title}\n{r.snippet}")
            for r in results
            if name.casefold() in f"{r.title} {r.snippet}".casefold() and "/in/" in r.url
        ][:6]

    def find_contacts(self) -> str:
        emails, phones = contacts.save_published(self.db, self.company, self.sources)
        contacts.save_linkedin(self.db, self.company, self.sources)
        return f"Found {emails} published email{'s' if emails != 1 else ''}, {phones} phone" + (
            "s" if phones != 1 else ""
        )

    def check_emails(self) -> str:
        s = get_settings()
        lookups = s.hunter_lookups_per_company if s.hunter_api_key else 0
        verified, guessed, self.problem = contacts.find_emails(
            self.db, self.company, self._add_source, lookups=lookups
        )
        off = "" if s.hunter_api_key else " (email checking is not set up)"
        return f"Verified {verified}, guessed {guessed}{off}"

    def extract_profile(self) -> str:
        sectors = list(
            self.db.scalars(select(Sector).where(Sector.is_active).order_by(Sector.position))
        )
        prompt = extract.profile_prompt(self.company, self.url, sectors, self.sources)
        profile, model = self.ask(Profile, extract.PROFILE_SYSTEM, prompt)
        unsure = profile.primary_sector.confidence < MIN_SECTOR_CONFIDENCE
        if unsure and llm.providers(hard=True)[:1] != llm.providers()[:1]:
            # Ask the stronger model, but keep the first answer if that fails.
            with contextlib.suppress(llm.LlmError):
                profile, model = self.ask(Profile, extract.PROFILE_SYSTEM, prompt, hard=True)
        if not profile.website_belongs_to_company:
            domain = parse_website(self.url)[1]
            message = f"{domain} does not look like this company's website."
            raise StageFailed(f"{message} {profile.mismatch_reason}".strip()[:400])
        # Someone may have edited the company while the AI was reading. Take their version.
        self.db.refresh(self.company, with_for_update=True)
        self._save_website()
        kept, dropped = self._save_profile(profile, model)
        self._save_sectors(profile, sectors, model)
        note = f", dropped {dropped} without proof" if dropped else ""
        return f"Saved {kept} facts{note}"

    def _save_website(self) -> None:
        """Only called once the AI has confirmed that the site is the company's."""
        url, domain = parse_website(self.url)
        old = self.company.website_domain
        if domain == old:
            return
        self.company.website_url, self.company.website_domain = url, domain
        self.db.flush()
        if old:
            message = f"{self.company.name}: website moved from {old} to {domain}"
            subject = (SubjectType.COMPANY, self.company.id)
            record_change(
                self.db, self.company, None, subject, "website_domain", old, domain,
                (Severity.INFO, message),
            )  # fmt: skip

    def _save_profile(self, p: Profile, model: str) -> tuple[int, int]:
        kept = dropped = 0

        def save(field: str, value: object, proof: Proof | None, by: str = model) -> None:
            nonlocal kept, dropped
            if proof is None or value is None:
                dropped += 1
                return
            save_fact(self.db, self.company, field, value, proof, by=by)
            kept += 1

        src = self.sources
        # Who the company is comes from its own site. News only says what it has been doing.
        site = [s for s in src if s.kind is SourceKind.WEBSITE]
        for field, fact, literal, limit in (
            ("legal_name", p.legal_name, True, 300),
            ("city", p.city, True, 200),
            ("address", p.address, False, 1000),
            ("description", p.description, False, 2000),
            ("employee_range", p.employees, True, 32),
        ):
            if fact.value.strip():
                value = fact.value.strip()
                proof = extract.prove_fact(site, fact, literal=literal)
                save(field, value if len(value) <= limit else None, proof)
        if p.founded_year.value.strip():
            year = p.founded_year.value.strip()
            valid = re.fullmatch(r"1[6-9]\d\d|20\d\d", year) and int(year) <= datetime.now().year
            proof = extract.prove_fact(site, p.founded_year, literal=True)
            save("founded_year", int(year) if valid else None, proof)
        if p.country_code.value.strip():
            code = p.country_code.value.strip().upper()
            save(
                "country",
                code if re.fullmatch(r"[A-Z]{2}", code) else None,
                extract.prove_fact(site, p.country_code, shortest=5),
            )
        if found := extract.find_registration_number(src):
            number, proof = found
            taken = self.db.scalar(
                select(Company.id).where(
                    Company.registration_number == number, Company.id != self.company.id
                )
            )
            if not taken:
                save("registration_number", number, proof, "rule")
        self._save_status(p, save)
        if p.ai_use.level != "none_found":
            save("ai_adoption", AiAdoption(p.ai_use.level),
                 extract.prove(src, p.ai_use.quote, p.ai_use.page))  # fmt: skip
        elif self.company.ai_adoption is AiAdoption.UNKNOWN:
            self.company.ai_adoption = AiAdoption.NONE_FOUND

        for field, facts in (
            ("offering", p.offerings[:5]),
            ("growth_signal", p.growth_signals[:4]),
            ("positioning", [p.positioning]),
            ("export_relevance", [p.export_relevance]),
        ):
            facts = [f for f in facts if f.value.strip()]
            proven = [(f, pr) for f in facts if (pr := extract.prove_fact(src, f))]
            dropped += len(facts) - len(proven)
            kept += len(proven)
            if proven:
                replace_notes(self.db, self.company, field)
            for fact, proof in proven:
                add_evidence(self.db, self.company, proof, field, fact.value.strip(), by=model)
        return kept, dropped

    def _save_status(self, p: Profile, save: Callable[..., None]) -> None:
        ended = extract.prove_fact(self.sources, p.closed_or_acquired)
        if ended is None:
            if active := extract.find_activity(self.sources):
                save("status", CompanyStatus.ACTIVE, active, "rule")
            return
        # Serious, and easy to misread ("we acquired..."), so a person always decides.
        words = f"{p.closed_or_acquired.value} {ended.quote}".lower()
        acquired = any(w in words for w in ("acqui", "merge", "bought", "takeover"))
        status = CompanyStatus.ACQUIRED if acquired else CompanyStatus.INACTIVE
        if self.company.status is not status:
            evidence = add_evidence(
                self.db, self.company, ended, "status", status.value, by="ai", confidence=0.6
            )
            open_review(
                self.db, self.company, ReviewKind.VALUE, evidence,
                f"The company may have {'been acquired' if acquired else 'closed'}.",
            )  # fmt: skip

    def _save_sectors(self, p: Profile, sectors: list[Sector], model: str) -> None:
        by_slug = {s.slug: s for s in sectors}
        current = next((s for s in self.company.sectors if s.is_primary), None)
        choice = p.primary_sector
        proof = extract.prove(self.sources, choice.quote, choice.page)
        sector = by_slug.get(choice.slug)
        if sector is None or proof is None:
            return
        evidence = add_evidence(
            self.db, self.company, proof, "primary_sector", sector.slug, by=model,
            confidence=choice.confidence,
            subject=(SubjectType.COMPANY_SECTOR, self.company.id),
        )  # fmt: skip
        if current and current.sector_id == sector.id:
            if current.assigned_by is AssignedBy.AI:
                current.confidence = max(0.0, min(1.0, choice.confidence))
                current.reason = choice.reason
        elif current and current.assigned_by is AssignedBy.HUMAN:
            reason = f"A person chose {current.sector.name}; research suggests {sector.name}."
            open_review(self.db, self.company, ReviewKind.SECTOR, evidence, reason)
            return
        elif choice.confidence < MIN_SECTOR_CONFIDENCE:
            reason = f"Research is unsure. Best guess: {sector.name}. {choice.reason}"
            open_review(self.db, self.company, ReviewKind.SECTOR, evidence, reason)
            return
        else:
            set_primary_sector(
                self.db, self.company, sector, AssignedBy.AI, choice.confidence, choice.reason
            )
            if current:
                record_change(
                    self.db, self.company, evidence,
                    (SubjectType.COMPANY_SECTOR, self.company.id), "primary_sector",
                    current.sector.name, sector.name,
                    (Severity.INFO, f"{self.company.name}: sector changed to {sector.name}"),
                )  # fmt: skip
        self._save_secondary(p, by_slug)

    def _save_secondary(self, p: Profile, by_slug: dict[str, Sector]) -> None:
        for link in list(self.company.sectors):
            if not link.is_primary and link.assigned_by is AssignedBy.AI:
                self.company.sectors.remove(link)
        self.db.flush()
        for extra in p.secondary_sectors[:2]:
            sector = by_slug.get(extra.slug)
            held = {s.sector_id for s in self.company.sectors}
            if (
                sector
                and sector.id not in held
                and extra.confidence >= 0.8  # an extra label should be obvious
                and extract.prove(self.sources, extra.quote, extra.page)
            ):
                self.company.sectors.append(
                    CompanySector(
                        sector=sector,
                        sector_id=sector.id,
                        is_primary=False,
                        assigned_by=AssignedBy.AI,
                        confidence=min(1.0, extra.confidence),
                        reason=extra.reason,
                    )
                )
        self.db.flush()


def set_primary_sector(
    db: Session, company: Company, sector: Sector, by: AssignedBy,
    confidence: float | None = None, reason: str | None = None,
) -> None:  # fmt: skip
    """Replace the primary sector. The database allows only one, so clear the old one first."""
    for link in list(company.sectors):
        if link.is_primary or link.sector_id == sector.id:
            company.sectors.remove(link)
    db.flush()
    company.sectors.append(
        CompanySector(
            sector=sector,
            sector_id=sector.id,
            is_primary=True,
            assigned_by=by,
            confidence=min(1.0, confidence) if confidence is not None else None,
            reason=reason,
        )
    )
    db.flush()
