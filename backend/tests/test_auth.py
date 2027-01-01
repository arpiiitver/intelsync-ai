from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.main import CLIENT_HEADER
from app.models import AccountToken, AuditLog, Role, User, UserSession
from tests.conftest import PASSWORD

NEW_PASSWORD = "another long password"


def login(client, email, password=PASSWORD):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def token_from(response) -> str:
    return response.json()["link"].split("#")[1]


def invite(admin, email="new@servicesepc.org", role="analyst"):
    r = admin.post("/api/invites", json={"email": email, "role": role})
    assert r.status_code == 201, r.text
    return token_from(r)


def accept(client, token, **extra):
    body = {"token": token, "name": "New Person", "password": PASSWORD} | extra
    return client.post("/api/auth/accept-invite", json=body)


def test_login_sets_a_protected_cookie_and_logout_ends_the_session(client, make_user, db):
    make_user("a@example.org")
    r = login(client, "A@Example.org")
    assert r.status_code == 200
    assert "password" not in r.text
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "secure" in cookie and "samesite=lax" in cookie
    token = client.cookies["intelsync_session"]
    assert db.scalar(select(UserSession.token_hash)) != token
    assert client.get("/api/auth/me").json()["email"] == "a@example.org"

    assert client.post("/api/auth/logout").status_code == 204
    client.cookies.set("intelsync_session", token)
    assert client.get("/api/auth/me").status_code == 401


def test_wrong_password_and_unknown_account_look_the_same(client, make_user):
    make_user("a@example.org")
    wrong, unknown = login(client, "a@example.org", "nope"), login(client, "b@example.org", "nope")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_repeated_failures_are_blocked_for_that_account_only(client, make_user):
    make_user("a@example.org")
    make_user("b@example.org")
    for _ in range(5):
        assert login(client, "a@example.org", "nope").status_code == 401
    assert login(client, "a@example.org").status_code == 429
    assert login(client, "b@example.org").status_code == 200


def test_expired_session_is_rejected(sign_in, db):
    client = sign_in(Role.VIEWER)
    db.execute(update(UserSession).values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))
    db.commit()
    assert client.get("/api/auth/me").status_code == 401


def test_writes_without_the_client_header_are_blocked(client, make_user):
    make_user("a@example.org")
    del client.headers[CLIENT_HEADER]
    assert login(client, "a@example.org").status_code == 403


def test_nobody_can_register_or_choose_their_own_role(client, sign_in):
    assert client.post("/api/auth/register", json={}).status_code == 404
    token = invite(sign_in(Role.ADMIN), role="viewer")
    assert accept(client, token, role="admin").status_code == 422
    assert accept(client, token).json()["role"] == "viewer"


def test_invite_works_once_and_signs_the_person_in(client, sign_in, db):
    admin = sign_in(Role.ADMIN)
    token = invite(admin)
    details = client.post("/api/auth/invite-details", json={"token": token})
    assert details.json() == {"email": "new@servicesepc.org", "role": "analyst"}
    assert accept(client, token, password="short").status_code == 422
    assert accept(client, token).status_code == 201
    assert client.get("/api/auth/me").json()["role"] == "analyst"
    assert accept(client, token).status_code == 400
    assert admin.get("/api/invites").json() == []
    actions = set(db.scalars(select(AuditLog.action)))
    assert {"invite.created", "user.joined"} <= actions


def test_expired_cancelled_and_replaced_invites_fail(client, sign_in, db):
    admin = sign_in(Role.ADMIN)
    replaced = invite(admin)
    cancelled = invite(admin)
    assert accept(client, replaced).status_code == 400
    invite_id = admin.get("/api/invites").json()[0]["id"]
    assert admin.delete(f"/api/invites/{invite_id}").status_code == 204
    assert accept(client, cancelled).status_code == 400
    expired = invite(admin)
    db.execute(update(AccountToken).values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))
    db.commit()
    assert accept(client, expired).status_code == 400


def test_reset_link_changes_password_and_ends_sessions(client, sign_in, db):
    admin, person = sign_in(Role.ADMIN), sign_in(Role.VIEWER)
    user_id = person.get("/api/auth/me").json()["id"]
    token = token_from(admin.post(f"/api/users/{user_id}/reset-link"))
    assert accept(client, token).status_code == 400  # a reset link is not an invitation
    body = {"token": token, "password": NEW_PASSWORD}
    assert client.post("/api/auth/reset-password", json=body).status_code == 204
    assert client.post("/api/auth/reset-password", json=body).status_code == 400
    assert person.get("/api/auth/me").status_code == 401
    assert login(client, "viewer@example.org").status_code == 401
    assert login(client, "viewer@example.org", NEW_PASSWORD).status_code == 200


def test_deactivated_user_is_locked_out_at_once(client, sign_in):
    admin, person = sign_in(Role.ADMIN), sign_in(Role.VIEWER)
    user_id = person.get("/api/auth/me").json()["id"]
    r = admin.patch(f"/api/users/{user_id}", json={"is_active": False})
    assert r.status_code == 200
    assert person.get("/api/auth/me").status_code == 401
    assert login(client, "viewer@example.org").status_code == 401


def test_admin_cannot_remove_their_own_access(sign_in, db):
    admin = sign_in(Role.ADMIN)
    user_id = db.scalar(select(User.id))
    assert admin.patch(f"/api/users/{user_id}", json={"role": "viewer"}).status_code == 409


@pytest.mark.parametrize("role", [Role.ANALYST, Role.VIEWER])
def test_only_admins_manage_people(sign_in, role):
    client = sign_in(role)
    assert client.get("/api/users").status_code == 403
    assert client.get("/api/invites").status_code == 403
    r = client.post("/api/invites", json={"email": "x@example.org", "role": "admin"})
    assert r.status_code == 403
