"""Emails, phone numbers and LinkedIn pages."""

import re
from datetime import UTC, datetime, timedelta

import phonenumbers
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.freshness import days_for
from app.models import (
    Company,
    ContactKind,
    ContactPoint,
    ContactStatus,
    Evidence,
    Person,
    Severity,
    Source,
    SourceKind,
    SubjectType,
    SuppressionKind,
)
from app.normalize import normalize_person
from app.privacy import is_suppressed, suppress
from app.research import hunter
from app.research.extract import Proof
from app.research.people import company_positions, emails_of
from app.research.store import add_evidence, record_change, save_fact
from app.research.text import squash

_EMAIL = re.compile(r"(?<![\w.+-])[a-z0-9][\w.+-]{0,63}@(?:[a-z0-9-]+\.)+[a-z]{2,18}\b", re.I)
_COMPANY_LINKEDIN = re.compile(r"https?://(?:[a-z]{2,3}\.)?linkedin\.com/company/[\w%.-]+", re.I)
_PERSON_LINKEDIN = re.compile(r"https?://(?:[a-z]{2,3}\.)?linkedin\.com/in/([\w%.-]+)", re.I)
_FREE_MAIL = {"gmail.com", "yahoo.com", "yahoo.co.in", "hotmail.com", "outlook.com",
              "rediffmail.com"}  # fmt: skip
# Addresses nobody should write to about trade.
_SKIP = re.compile(
    r"^(no-?reply|do-?not-?reply|career|job|hr|recruit|resume|cv|talent|privacy|dpo|abuse|"
    r"webmaster|postmaster|unsubscribe|test|example|your|name|user|email)",
    re.I,
)
_ROLE = re.compile(
    r"^(info|contact|hello|enquir|inquir|sales|export|support|admin|office|mail|business|"
    r"marketing|help|care|customer|investor|media|press|partner|corporate|connect|global|team|"
    r"international|service|secretar|compliance|legal|accounts|finance|feedback|reach)",
    re.I,
)
MAX_PHONES = 3
MAX_EMAILS = 6


def add_contact(
    db: Session, company: Company, kind: ContactKind, value: str, status: ContactStatus,
    proof: Proof, *, by: str, person: Person | None = None, checked_with: str | None = None,
) -> ContactPoint | None:  # fmt: skip
    """Add or update a contact detail. Returns None if its owner opted out."""
    if is_suppressed(db, SuppressionKind(kind.value), value):
        return None
    contact = db.scalar(
        select(ContactPoint).where(
            ContactPoint.company_id == company.id,
            ContactPoint.kind == kind,
            ContactPoint.value == value,
        )
    )
    if contact is None:
        contact = ContactPoint(company_id=company.id, kind=kind, value=value, status=status)
        db.add(contact)
    if person is not None and contact.person_id is None:
        contact.person_id = person.id
    if checked_with:
        contact.status, contact.checked_with = status, checked_with
        contact.checked_at = datetime.now(UTC)
    elif contact.status is ContactStatus.GUESSED:
        contact.status = status  # a guess that turned out to be printed on a page
    db.flush()
    subject = (SubjectType.CONTACT_POINT, contact.id)
    add_evidence(db, company, proof, kind.value, value, by=by, subject=subject)
    return contact


def _near(text: str, value: str) -> str:
    """The value with a few words around it, but never someone else's email address."""
    at = text.find(value)
    before = text[max(0, at - 40) : at].split("\n")[-1]
    after = text[at + len(value) : at + len(value) + 40].split("\n")[0]
    if "@" in before or "@" in after:
        return value
    if at > 40 and " " in before and len(before) == 40:
        before = before.split(" ", 1)[1]
    if len(after) == 40:
        after = after.rsplit(" ", 1)[0]
    return squash(f"{before}{value}{after}")


def _website(sources: list[Source]) -> list[Source]:
    return [s for s in sources if s.kind is SourceKind.WEBSITE]


def patterns(name: str) -> dict[str, str]:
    """The usual ways to turn a name into the part before the @."""
    words = normalize_person(name).split()
    if len(words) < 2 or not all(w.isascii() for w in words):
        return {}
    first, last = words[0], words[-1]
    return {
        "first.last": f"{first}.{last}",
        "firstlast": f"{first}{last}",
        "first_last": f"{first}_{last}",
        "flast": f"{first[0]}{last}",
        "f.last": f"{first[0]}.{last}",
        "firstl": f"{first}{last[0]}",
        "first.l": f"{first}.{last[0]}",
        "last.first": f"{last}.{first}",
        "first": first,
    }


def save_published(db: Session, company: Company, sources: list[Source]) -> tuple[int, int]:
    """Save the emails, phones and LinkedIn pages printed on the website."""
    site = _website(sources)
    return _save_emails(db, company, site), _save_phones(db, company, site)


def _save_emails(db: Session, company: Company, site: list[Source]) -> int:
    domain = company.website_domain or ""
    own: dict[str, Source] = {}
    free: dict[str, Source] = {}
    for source in site:
        for match in _EMAIL.finditer(source.content):
            email = match.group().lower()
            host = email.split("@")[1]
            if _SKIP.match(email):
                continue
            if host == domain or host.endswith(f".{domain}") or domain.endswith(f".{host}"):
                own.setdefault(email, source)
            elif host in _FREE_MAIL:
                free.setdefault(email, source)
    people = [person for position, person in company_positions(db, company) if position.is_current]
    # Small firms sometimes print a Gmail address; use it only if there is nothing better.
    saved = 0
    general = 0
    for email, source in (own or free).items():
        local = email.split("@")[0]
        owners = [
            p for p in people
            if local in {v for k, v in patterns(p.full_name).items() if k != "first"}
        ]  # fmt: skip
        owner = owners[0] if len(owners) == 1 else None
        if owner is None:
            general += 1
            if general > MAX_EMAILS:
                continue
        position = source.content.lower().find(email)
        shown = source.content[position : position + len(email)]
        proof = Proof(source, _near(source.content, shown))
        added = add_contact(
            db, company, ContactKind.EMAIL, email, ContactStatus.PUBLISHED, proof,
            by="rule", person=owner,
        )  # fmt: skip
        saved += added is not None
    return saved


def _save_phones(db: Session, company: Company, site: list[Source]) -> int:
    found: dict[str, Proof] = {}
    region = company.country or "IN"
    for source in site:
        for match in phonenumbers.PhoneNumberMatcher(source.content, region):
            before = source.content[max(0, match.start - 14) : match.start].lower()
            number = phonenumbers.format_number(
                match.number, phonenumbers.PhoneNumberFormat.INTERNATIONAL
            )
            if "fax" not in before:
                found.setdefault(number, Proof(source, _near(source.content, match.raw_string)))
    saved = 0
    for number, proof in list(found.items())[:MAX_PHONES]:
        added = add_contact(
            db, company, ContactKind.PHONE, number, ContactStatus.PUBLISHED, proof, by="rule"
        )
        saved += added is not None
    return saved


def save_linkedin(db: Session, company: Company, sources: list[Source]) -> int:
    site = _website(sources)
    pages = {m.group().rstrip("/."): s for s in site for m in _COMPANY_LINKEDIN.finditer(s.content)}
    if len({url.lower().rsplit("/", 1)[-1] for url in pages}) == 1:
        url, source = next(iter(pages.items()))
        save_fact(db, company, "linkedin_url", url, Proof(source, url), by="rule")
    saved = 0
    for position, person in company_positions(db, company):
        words = normalize_person(person.full_name).split()
        if not position.is_current or person.linkedin_url or len(words) < 2:
            continue
        for source in sources:
            for match in _PERSON_LINKEDIN.finditer(f"{source.content}\n{source.url}"):
                slug = match.group(1).lower()
                # Only trust a profile whose address holds both of their names, and, in search
                # results, one that also mentions this company.
                about_company = source.kind is SourceKind.WEBSITE or (
                    company.name.casefold() in source.content.casefold()
                )
                if words[0] in slug and words[-1] in slug and about_company:
                    saved += _set_linkedin(db, company, person, source, match.group())
                    break
            if person.linkedin_url:
                break
    return saved


def _set_linkedin(db: Session, company: Company, person: Person, source: Source, url: str) -> bool:
    url = url.rstrip("/.")
    taken = db.scalar(select(Person.id).where(Person.linkedin_url == url))
    if taken or is_suppressed(db, SuppressionKind.LINKEDIN, url):
        return False
    person.linkedin_url = url
    quote = url if url in source.content else source.content.split("\n")[0]
    subject = (SubjectType.PERSON, person.id)
    add_evidence(db, company, Proof(source, quote), "linkedin_url", url, by="rule", subject=subject)
    return True


# --- Emails for the best contacts -------------------------------------------


def find_emails(
    db: Session, company: Company, add_source, *, lookups: int
) -> tuple[int, int, str | None]:
    """Returns how many emails were verified, how many were guessed, and any problem."""
    problem = None
    people = [p for position, p in company_positions(db, company) if position.is_current]
    verified = 0
    if lookups and company.website_domain:
        for person in people[: lookups * 2]:
            if lookups == 0:
                break
            emails = [c for c in emails_of(db, person) if c.status is not ContactStatus.INVALID]
            emails.sort(key=lambda c: c.status is ContactStatus.GUESSED)
            known = emails[0] if emails else None
            if known and _recently_checked(known):
                continue
            lookups -= 1
            try:
                if known and known.status is not ContactStatus.GUESSED:
                    found = hunter.verify(known.value)
                else:
                    found = hunter.find(company.website_domain, normalize_person(person.full_name))
            except hunter.OptedOut:
                if known:
                    suppress(db, SuppressionKind.EMAIL, known.value, reason="Opted out at Hunter")
                    db.delete(known)
                continue
            except hunter.HunterError as exc:
                problem = str(exc)  # keep the answers already paid for
                break
            if found is None:
                continue
            source = add_source(SourceKind.PROVIDER, "https://hunter.io", found.detail)
            was = known.status if known else None
            contact = add_contact(
                db, company, ContactKind.EMAIL, found.email, found.status,
                Proof(source, found.detail), by="hunter", person=person, checked_with="hunter",
            )  # fmt: skip
            if contact and found.status is ContactStatus.VERIFIED:
                verified += 1
            if was is ContactStatus.VERIFIED and found.status is ContactStatus.INVALID:
                message = f"{company.name}: the email for {person.full_name} no longer works"
                record_change(
                    db, company, None, (SubjectType.CONTACT_POINT, contact.id), "status",
                    was.value, found.status.value, (Severity.WARNING, message),
                )  # fmt: skip
    return verified, _guess(db, company, people[:3], people), problem


def _recently_checked(contact: ContactPoint) -> bool:
    return contact.checked_at is not None and datetime.now(UTC) - contact.checked_at < timedelta(
        days=days_for("email")
    )


def _guess(db: Session, company: Company, targets: list[Person], people: list[Person]) -> int:
    """Copy the naming pattern of a real address at this company. Always labelled as a guess."""
    domain = company.website_domain
    for owner in people:
        for email in emails_of(db, owner):
            local, _, host = email.value.partition("@")
            if email.status not in {ContactStatus.PUBLISHED, ContactStatus.VERIFIED}:
                continue
            if host != domain:
                continue
            pattern = next((k for k, v in patterns(owner.full_name).items() if v == local), None)
            proof = _evidence_of(db, email)
            if pattern is None or proof is None:
                continue
            count = 0
            for person in targets:
                guess = patterns(person.full_name).get(pattern)
                if guess and not emails_of(db, person):
                    added = add_contact(
                        db, company, ContactKind.EMAIL, f"{guess}@{domain}",
                        ContactStatus.GUESSED, proof, by="pattern", person=person,
                    )  # fmt: skip
                    count += added is not None
            return count
    return 0


def _evidence_of(db: Session, contact: ContactPoint) -> Proof | None:
    evidence = db.scalar(
        select(Evidence)
        .where(
            Evidence.subject_type == SubjectType.CONTACT_POINT,
            Evidence.subject_id == str(contact.id),
        )
        .order_by(Evidence.created_at.desc())
        .limit(1)
    )
    return Proof(evidence.source, evidence.quote) if evidence else None
