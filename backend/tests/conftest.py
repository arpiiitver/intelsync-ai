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
from sqlalchemy import create_engine, make_url, text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.db import get_db, get_engine  # noqa: E402
from app.main import CLIENT_HEADER, app  # noqa: E402
from app.models import Role, User  # noqa: E402
from app.security import hash_password  # noqa: E402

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
