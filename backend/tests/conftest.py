import os

# Set before the app is imported. Tests use their own database, never the development one.
TEST_URL = os.environ.get(
    "INTELSYNC_TEST_DATABASE_URL",
    "postgresql+psycopg://intelsync:intelsync@localhost:5432/intelsync_test",
)
os.environ["INTELSYNC_DATABASE_URL"] = TEST_URL
os.environ["INTELSYNC_COOKIE_SECURE"] = "true"

from pathlib import Path  # noqa: E402

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, make_url, select, text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app import jobs  # noqa: E402
from app.db import get_db, get_engine  # noqa: E402
from app.main import CLIENT_HEADER, app  # noqa: E402
from app.models import Company, Job, Role, Sector, User  # noqa: E402  # noqa: E402
from app.normalize import normalize_name  # noqa: E402
from app.research import llm, pipeline  # noqa: E402
from app.research.people import People  # noqa: E402
from app.security import hash_password  # noqa: E402
from tests.sample import PAGES, crawler, profile  # noqa: E402

PASSWORD = "correct horse battery"
PASSWORD_HASH = hash_password(PASSWORD)  # hashed once because hashing is slow on purpose
ALEMBIC = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))


@pytest.fixture(scope="session")
def engine():
    url = make_url(TEST_URL)
    assert url.database.endswith("_test"), "refusing to wipe a database not named *_test"
    server = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with server.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{url.database}" WITH (FORCE)'))
        conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    server.dispose()
    command.upgrade(ALEMBIC, "head")
    yield get_engine()
    get_engine().dispose()


@pytest.fixture
def connection(engine):
    """Everything a test writes, including what the API commits, is rolled back after it."""
    with engine.connect() as conn:
        outer = conn.begin()
        yield conn
        outer.rollback()


def _session(conn) -> Session:
    return Session(conn, join_transaction_mode="create_savepoint", expire_on_commit=False)


@pytest.fixture
def db(connection):
    with _session(connection) as session:
        yield session


@pytest.fixture
def new_client(connection):
    def override():
        with _session(connection) as session:
            yield session

    app.dependency_overrides[get_db] = override
    yield lambda: TestClient(app, base_url="https://testserver", headers={CLIENT_HEADER: "test"})
    app.dependency_overrides.clear()


@pytest.fixture
def client(new_client):
    return new_client()


@pytest.fixture
def make_user(db):
    def make(email: str, role: Role = Role.VIEWER, **extra) -> User:
        user = User(email=email, name="Test", role=role, password_hash=PASSWORD_HASH, **extra)
        db.add(user)
        db.commit()
        return user

    return make


@pytest.fixture
def sign_in(new_client, make_user):
    """Return a client signed in as a new user with the given role."""

    def go(role: Role, email: str | None = None) -> TestClient:
        email = email or f"{role}@example.org"
        make_user(email, role)
        c = new_client()
        r = c.post("/api/auth/login", json={"email": email, "password": PASSWORD})
        assert r.status_code == 200, r.text
        return c

    return go


# --- Research ------------------------------------------------------------------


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


@pytest.fixture
def research(db, company, healthcare, monkeypatch):
    """Run research with a scripted AI answer and return the finished job."""

    def go(answer=None, pages=PAGES, who=company, people=()) -> Job:
        def ask(model, system, prompt, hard=False, client=None):
            if isinstance(answer, Exception):
                raise answer
            if model is People:
                return People(people=list(people)), "test-model"
            return answer or profile(), "test-model"

        monkeypatch.setattr(llm, "ask", ask)
        jobs.enqueue(db, who.id)
        job = jobs.claim(db)
        with crawler(pages) as c:
            pipeline.Research(db, job, who, c).run()
        return job

    return go
