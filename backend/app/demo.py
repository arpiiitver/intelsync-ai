"""Made-up companies for trying the app without API keys.

Their pages and the AI's answers are written here, but everything after that is the real pipeline:
the same proof checks, ranking, reviews and alerts. Every address ends in ".example", which can
never be a real website.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.models import (
    Alert,
    Change,
    Company,
    ContactPoint,
    ContactStatus,
    Evidence,
    Job,
    JobStatus,
    Source,
)
from app.normalize import normalize_name, normalize_person
from app.research import pipeline
from app.research.extract import AiUse, Fact, Profile, SectorChoice
from app.research.people import People, PersonFact
from app.research.web import Crawler

NOTE = "This is a made-up company for demonstration."


@dataclass
class Demo:
    name: str
    sector: str
    city: str
    year: int
    staff: str
    does: str
    offers: tuple[str, str]
    people: tuple[tuple[str, str], ...]
    growth: str = ""
    abroad: str = ""
    ai: str = ""
    sure: float = 0.94
    age: int = 3  # days since it was "checked"
    verified: bool = False

    @property
    def domain(self) -> str:
        return f"{normalize_name(self.name).replace(' ', '')}.example"


# ruff: noqa: E501
COMPANIES = (
    Demo("Meridian Diagnostics", "healthcare", "Pune", 1999, "450",
         "runs pathology laboratories for hospitals and clinics",
         ("Hospital laboratory management", "Cancer biopsy reporting"),
         (("Kavita Menon", "Head of International Business"), ("Arun Deshpande", "Managing Director"),
          ("Sara Thomas", "Chief Medical Officer"), ("Nikhil Rao", "Head of Marketing")),
         "opened a new reference laboratory in Dubai", "serves 40 hospitals in the Gulf",
         "uses machine learning to flag unusual blood slides", verified=True),
    Demo("Lotus Bridge Hospitals", "healthcare", "Chennai", 2006, "2,100",
         "operates heart and kidney hospitals with a desk for patients from abroad",
         ("Heart surgery", "Kidney transplants"),
         (("Farida Khan", "Director, International Patient Services"), ("Mohan Iyer", "Chief Executive Officer")),
         abroad="treated patients from 31 countries last year", verified=True),
    Demo("Harbourline Freight", "transport-logistics", "Mumbai", 1988, "800",
         "arranges sea and air freight for exporters of medicines and textiles",
         ("Sea freight", "Customs clearance"),
         (("Joseph Pinto", "Vice President, Overseas Sales"), ("Leena Shah", "Founder and Chairperson")),
         "added weekly sailings to Mombasa", "has its own offices in Singapore and Rotterdam", age=12,
         verified=True),
    Demo("Teesta Cargo Networks", "transport-logistics", "Kolkata", 2011, "260",
         "moves goods by road and river between India, Nepal and Bangladesh",
         ("Cross-border trucking", "River barges"),
         (("Rupa Sen", "Business Development Manager"),), age=75),
    Demo("Quill & Banyan", "legal", "New Delhi", 1994, "120",
         "advises overseas investors on Indian company and tax law",
         ("Foreign investment advice", "Trade disputes"),
         (("Ishaan Kapoor", "Managing Partner"), ("Zoya Mirza", "Partner, International Trade")),
         abroad="acts for clients in Japan and Germany", verified=True),
    Demo("Parallax Learning", "education", "Bengaluru", 2015, "340",
         "builds online science courses for schools in Asia and Africa",
         ("Online science courses", "Teacher training"),
         (("Divya Hegde", "Head of Global Partnerships"), ("Samuel George", "Co-founder and CEO")),
         "signed a contract with 200 schools in Kenya", "sells courses in nine countries",
         "has an AI tutor that answers students in Hindi and Swahili"),
    Demo("Saffron Reel Studios", "entertainment", "Mumbai", 2003, "95",
         "produces animation and visual effects for film and television",
         ("Visual effects", "Animation"),
         (("Tara Bhatt", "Executive Producer and Founder"), ("Dev Malhotra", "Head of Sales")),
         "won an award for visual effects at a film festival in Busan", age=30),
    Demo("Northlight Animation", "entertainment", "Hyderabad", 2009, "180",
         "makes animated series for children",
         ("Animated series", "Character design"), (("Pooja Reddy", "Chief Executive Officer"),), age=140),
    Demo("Indus Ledger Partners", "accounting", "Ahmedabad", 1982, "210",
         "provides audit and bookkeeping for small exporters",
         ("Audit", "Outsourced bookkeeping"),
         (("Harsh Patel", "Senior Partner"), ("Maya Joshi", "Head of Client Relations")), age=20,
         abroad="keeps the books of 60 firms in the United Kingdom"),
    Demo("Granite & Grove Architects", "consultancy", "Jaipur", 1997, "70",
         "designs hotels and museums and restores old buildings",
         ("Hotel design", "Building restoration"), (("Anita Rathore", "Principal Architect"),), sure=0.55),
    Demo("Vantage Row Consulting", "consultancy", "Gurugram", 2012, "310",
         "advises food companies on entering new markets",
         ("Market entry studies", "Supplier audits"),
         (("Rahul Bedi", "Director, Business Development"), ("Elena Costa", "Managing Director")),
         "opened an office in Nairobi", "has worked in 14 countries", verified=True),
    Demo("Cobalt Kite Software", "it-ites", "Bengaluru", 2010, "1,400",
         "writes and runs booking software for airlines and hotels",
         ("Booking software", "Cloud support"),
         (("Preeti Nair", "Vice President, Global Sales"), ("Vivek Anand", "Chief Technology Officer"),
          ("Omar Siddiqui", "Founder and CEO")),
         "hired 300 engineers this year", "supports customers in 22 countries",
         "built an assistant that uses AI to rebook cancelled flights", verified=True),
    Demo("Fathom Grid AI", "it-ites", "Hyderabad", 2019, "85",
         "develops AI that reads engineering drawings",
         ("Drawing analysis", "Parts matching"),
         (("Neha Kulkarni", "Co-founder and CEO"), ("Ben Mathew", "Head of Partnerships")),
         "raised new funding from two investors", ai="*builds AI models for engineering firms"),
    Demo("Tamarind Trails", "tourism-hospitality", "Kochi", 2001, "60",
         "plans small group tours of Kerala and Sri Lanka",
         ("Group tours", "Wellness retreats"),
         (("Latha Varghese", "Owner"), ("Chris Fernandes", "Export Sales Manager")), age=95),
    Demo("Clearwell Environmental", "environmental", "Nagpur", 2004, "150",
         "treats waste water for factories and towns",
         ("Waste water treatment", "Water testing"), (("Sanjay Wankhede", "Managing Director"),),
         "completed a treatment plant in Muscat", age=5),
    Demo("Orchid Press", "printing-publishing", "Sivakasi", 1976, "520",
         "prints books and packaging for publishers abroad",
         ("Book printing", "Packaging"),
         (("Kumaran Selvam", "General Manager, Exports"), ("Revathi Selvam", "Managing Director")),
         abroad="ships books to 18 countries", age=8, verified=True),
    Demo("Signal & Sparrow", "advertising", "Mumbai", 2014, "75",
         "runs advertising campaigns for tourism boards",
         ("Campaigns", "Social media"), (("Alia Merchant", "Founder"),),
         ai="uses AI tools to test headlines", age=15),
    Demo("Beacon Street Surveys", "market-research-management", "New Delhi", 2008, "230",
         "carries out opinion polls and shopper surveys",
         ("Opinion polls", "Shopper surveys"),
         (("Gaurav Sethi", "Head of Business Development"),), age=40),
)  # fmt: skip


def _pages(d: Demo, people: tuple[tuple[str, str], ...]) -> dict[str, str]:
    year = datetime.now(UTC).year
    extra = "".join(
        f"<p>{text}</p>"
        for text in (
            f"Recently the company {d.growth}." if d.growth else "",
            f"It {d.abroad}." if d.abroad else "",
            f"{d.name} {d.ai.lstrip('*')}." if d.ai else "",
        )
    )
    team = "".join(f"<div><b>{name}</b><p>{title}</p></div>" for name, title in people)
    first = normalize_person(d.people[-1][0]).split()
    return {
        "/": f"""<title>{d.name}</title><p>{d.name} {d.does}.</p>
            <p>Founded in {d.year} in {d.city}. We employ {d.staff} people.</p>{extra}
            <p>Our services: {d.offers[0]}. {d.offers[1]}.</p>
            <a href="/team">Our team</a><a href="/contact">Contact</a>
            <footer>© {year} {d.name} Private Limited</footer>""",
        "/team": f"<h1>The people who lead {d.name}</h1>{team}<p>Meet us at trade fairs.</p>",
        "/contact": f"""<h1>Contact {d.name}</h1><p>4 Station Road, {d.city}, India</p>
            <p>Write to exports@{d.domain}</p>
            <p>Press: {first[0]}.{first[-1]}@{d.domain}</p>""",
    }


def _profile(d: Demo) -> Profile:
    def fact(value: str, quote: str, page: int = 1) -> Fact:
        return Fact(value=value, quote=quote, page=page)

    nothing = fact("", "", 0)
    does = f"{d.name} {d.does}"
    return Profile(
        website_belongs_to_company=True,
        mismatch_reason="",
        description=fact(f"{does}. {NOTE}", does),
        offerings=[fact(o, f"Our services: {d.offers[0]}. {d.offers[1]}.") for o in d.offers],
        primary_sector=SectorChoice(
            slug=d.sector, confidence=d.sure, reason=f"It {d.does}.", quote=does, page=1
        ),
        secondary_sectors=[],
        legal_name=fact(f"{d.name} Private Limited", f"{d.name} Private Limited"),
        founded_year=fact(str(d.year), f"Founded in {d.year} in {d.city}"),
        city=fact(d.city, f"Founded in {d.year} in {d.city}"),
        country_code=fact("IN", f"{d.city}, India", 3),
        address=fact(f"4 Station Road, {d.city}, India", f"4 Station Road, {d.city}, India", 3),
        employees=fact(d.staff, f"We employ {d.staff} people"),
        growth_signals=[fact(d.growth[0].upper() + d.growth[1:], d.growth)] if d.growth else [],
        positioning=nothing,
        export_relevance=fact(d.abroad[0].upper() + d.abroad[1:], d.abroad)
        if d.abroad
        else nothing,
        closed_or_acquired=nothing,
        ai_use=AiUse(
            level="ai_specialist" if d.ai[:1] == "*" else "uses_ai" if d.ai else "none_found",
            quote=d.ai.lstrip("*"),
            page=1 if d.ai else 0,
        ),
    )


def _run(db: Session, company: Company, d: Demo, people: tuple[tuple[str, str], ...]) -> None:
    pages = _pages(d, people)
    answers = {
        Profile: _profile(d),
        People: People(people=[PersonFact(name=n, title=t, page=1) for n, t in people]),
    }

    def reply(request: httpx.Request) -> httpx.Response:
        body = pages.get(request.url.path)
        return httpx.Response(200, html=body) if body else httpx.Response(404)

    job = Job(company_id=company.id, status=JobStatus.RUNNING, started_at=datetime.now(UTC), log=[])
    db.add(job)
    db.commit()
    client = httpx.Client(transport=httpx.MockTransport(reply), follow_redirects=True)
    with Crawler(client, delay=0) as crawler:
        pipeline.Research(
            db, job, company, crawler, ask=lambda model, *_, **__: (answers[model], "demo")
        ).run()


def load(db: Session) -> int:
    for d in COMPANIES:
        if db.scalar(select(Company.id).where(Company.website_domain == d.domain)):
            continue
        company = Company(
            name=d.name,
            name_normalized=normalize_name(d.name),
            website_url=f"https://{d.domain}/",
            website_domain=d.domain,
        )
        db.add(company)
        db.flush()
        _run(db, company, d, d.people)
        if d.name in {"Cobalt Kite Software", "Orchid Press"}:
            # A second look, after the last person left and someone else changed jobs.
            first, *rest = d.people
            moved = (first[0], first[1].replace("Vice President", "Senior Vice President"))
            _run(db, company, d, (moved, *rest[:-1]))
        if d.verified:
            best = db.scalars(
                select(ContactPoint).where(
                    ContactPoint.company_id == company.id, ContactPoint.person_id.is_not(None)
                )
            ).first()
            if best:
                best.status, best.checked_with = ContactStatus.VERIFIED, "demo"
                best.checked_at = datetime.now(UTC)
        then = datetime.now(UTC) - timedelta(days=d.age)
        company.last_enriched_at = then
        company.created_at = then
        db.execute(update(Source).where(Source.company_id == company.id).values(fetched_at=then))
        db.execute(
            update(Evidence).where(Evidence.company_id == company.id).values(created_at=then)
        )
        db.execute(update(Alert).where(Alert.company_id == company.id).values(created_at=then))
        db.execute(update(Change).where(Change.company_id == company.id).values(detected_at=then))
        db.execute(
            update(Job)
            .where(Job.company_id == company.id)
            .values(created_at=then, started_at=then, finished_at=then)
        )
        db.commit()
    return db.scalar(select(func.count()).where(_is_demo())) or 0


def _is_demo():
    return Company.website_domain.in_([d.domain for d in COMPANIES])


def remove(db: Session) -> int:
    removed = db.execute(delete(Company).where(_is_demo())).rowcount
    db.commit()
    return removed
