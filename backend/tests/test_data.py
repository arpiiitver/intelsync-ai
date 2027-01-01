import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from app.main import app
from app.models import Base, Company, CompanySector, Role
from app.normalize import normalize_name, parse_website


def test_every_route_except_sign_in_needs_an_account(client):
    public = {
        "/api/health",
        "/api/auth/login",
        "/api/auth/logout",
        "/api/auth/invite-details",
        "/api/auth/accept-invite",
        "/api/auth/reset-password",
    }
    checked = 0
    for path, methods in app.openapi()["paths"].items():
        if path in public:
            continue
        for method in methods:
            url = path.replace("{sector_id}", "1")
            for name in ("user_id", "invite_id", "company_id"):
                url = url.replace(f"{{{name}}}", "00000000-0000-0000-0000-000000000000")
            assert client.request(method, url, json={}).status_code == 401, f"{method} {path}"
            checked += 1
    assert checked >= 12


def test_sectors_are_seeded_in_sepc_order(sign_in):
    sectors = sign_in(Role.VIEWER).get("/api/sectors").json()
    assert len(sectors) == 21
    assert sectors[0]["slug"] == "healthcare" and sectors[0]["service_code"] == "93"


def test_only_admins_edit_sectors(sign_in):
    admin, analyst = sign_in(Role.ADMIN), sign_in(Role.ANALYST)
    assert analyst.post("/api/sectors", json={"name": "Space"}).status_code == 403
    created = admin.post("/api/sectors", json={"name": "Space Services"})
    assert created.status_code == 201
    assert created.json()["position"] == 22
    assert admin.post("/api/sectors", json={"name": "Space Services"}).status_code == 409
    url = f"/api/sectors/{created.json()['id']}"
    assert admin.patch(url, json={"name": "Legal Services"}).status_code == 409
    assert admin.patch(url, json={"name": None}).status_code == 422
    assert admin.patch(url, json={"is_active": False}).json()["is_active"] is False


def test_company_create_search_and_count(sign_in):
    analyst = sign_in(Role.ANALYST)
    sector = analyst.get("/api/sectors").json()[0]
    body = {
        "name": " Apollo Hospitals Pvt. Ltd. ",
        "website": "www.ApolloHospitals.com/about?x=1",
        "country": "in",
        "sector_id": sector["id"],
    }
    r = analyst.post("/api/companies", json=body)
    assert r.status_code == 201, r.text
    company = r.json()
    assert company["name"] == "Apollo Hospitals Pvt. Ltd."
    assert company["website_domain"] == "apollohospitals.com"
    assert company["country"] == "IN"
    assert company["sectors"][0]["assigned_by"] == "human"
    assert company.items() <= analyst.get(f"/api/companies/{company['id']}").json().items()

    for query, total in [("APOLLO hosp", 1), ("apollohospitals.com", 1), ("%", 0), ("_", 0)]:
        page = analyst.get("/api/companies", params={"q": query}).json()
        assert page["total"] == total, query
    params = {"sector_id": sector["id"]}
    assert analyst.get("/api/companies", params=params).json()["total"] == 1
    assert analyst.get("/api/sectors").json()[0]["company_count"] == 1


def test_duplicate_companies_are_refused(sign_in):
    c = sign_in(Role.ANALYST)
    add = lambda **body: c.post("/api/companies", json=body).status_code  # noqa: E731
    assert add(name="Acme", website="https://acme.com") == 201
    assert add(name="Other", website="http://www.acme.com/contact") == 409
    assert add(name="Zenith Ltd", country="IN") == 201
    assert add(name="ZENITH", country="IN") == 409
    assert add(name="Zenith", country="GB") == 201
    assert add(name="Zenith", website="zenith.example.com", country="IN") == 201


def test_bad_company_input_is_refused(sign_in):
    c = sign_in(Role.ANALYST)
    for body in [
        {"name": "  "},
        {"name": "!!!"},
        {"name": "A", "website": "javascript://x"},
        {"name": "A", "website": "http://localhost"},
        {"name": "A", "country": "India"},
        {"name": "A", "sector_id": 9999},
        {"name": "A", "status": "active"},
    ]:
        assert c.post("/api/companies", json=body).status_code == 422, body


def test_viewers_cannot_add_companies(sign_in):
    assert sign_in(Role.VIEWER).post("/api/companies", json={"name": "A"}).status_code == 403


def test_database_allows_one_primary_sector(db):
    company = Company(name="A", name_normalized="a")
    company.sectors = [
        CompanySector(sector_id=i, is_primary=True, assigned_by="human") for i in (1, 2)
    ]
    db.add(company)
    with pytest.raises(IntegrityError, match="one_primary"):
        db.flush()


def test_database_refuses_evidence_without_a_quote(db):
    company = Company(name="A", name_normalized="a")
    db.add(company)
    db.flush()
    ids = {"c": company.id}
    db.execute(
        text(
            "INSERT INTO sources (id, company_id, kind, url, content, content_hash) "
            "VALUES (gen_random_uuid(), :c, 'website', 'https://a.com', 'x', 'h')"
        ),
        ids,
    )
    with pytest.raises(IntegrityError, match="quote_not_blank"):
        db.execute(
            text(
                "INSERT INTO evidence (id, company_id, source_id, subject_type, subject_id, "
                "field, value, quote, confidence, extracted_by) SELECT gen_random_uuid(), :c, "
                "id, 'company', 'x', 'city', 'Pune', '  ', 1, 'test' FROM sources"
            ),
            ids,
        )


def test_migrations_match_the_models(connection):
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []
    assert "suppression_list" in inspect(connection).get_table_names()


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Apollo Hospitals Pvt. Ltd.", "apollo hospitals"),
        ("Ernst & Young LLP", "ernst and young"),
        ("Limited", "limited"),
        ("टाटा मोटर्स", "टाटा मोटर्स"),
    ],
)
def test_normalize_name(raw, expected):
    assert normalize_name(raw) == expected


@pytest.mark.parametrize(
    ("raw", "domain"),
    [
        ("Example.com", "example.com"),
        ("http://www.example.co.in:80/a?b#c", "example.co.in"),
        ("https://bücher.example", "xn--bcher-kva.example"),
    ],
)
def test_parse_website(raw, domain):
    assert parse_website(raw)[1] == domain


@pytest.mark.parametrize(
    "raw",
    ["", "localhost", "127.0.0.1", "http://[::1]/", "https://u:p@a.com", "ftp://a.com", "a..com",
     "a.com:8080", "a b.com", "a.com:99999"],
)  # fmt: skip
def test_parse_website_refuses(raw):
    with pytest.raises(ValueError):
        parse_website(raw)
