"""Tests for /auth: login, refresh, logout, me, sektoret (no self-registration).

STEP 21 token flow: the access token is in the JSON; the refresh token travels
ONLY as an httpOnly cookie (Path=/auth), rotates on every refresh, and a reused
rotated token ends every session of the user.
"""

from datetime import datetime, timedelta, timezone

import jwt
import pytest
from sqlalchemy import select, text

from app.core import config
from app.core.security import ALGORITHM
from app.db.models import RefreshToken
from helpers import PASSWORD

NAME = config.REFRESH_COOKIE_NAME


def login_response(client, user):
    response = client.post("/auth/login", json={"email": user.email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return response


def cookie_from(response):
    """The refresh token the server set (only the test can see it; JS never can)."""
    return response.cookies.get(NAME)


def use_cookie(client, token):
    """Make the next calls carry exactly this refresh cookie (e.g. an old, rotated one)."""
    client.cookies.clear()
    if token is not None:
        client.cookies.set(NAME, token, path="/auth")


def rows(db):
    db.commit()
    db.expire_all()
    return db.scalars(select(RefreshToken).order_by(RefreshToken.id)).all()


# --- no self-registration ----------------------------------------------------

def test_there_is_no_register_endpoint(client):
    payload = {"emri": "A", "mbiemri": "B", "email": "a@example.com", "password": PASSWORD, "role": "inspektor"}
    response = client.post("/auth/register", json=payload)
    assert response.status_code == 404


# --- login ------------------------------------------------------------------

def test_login_returns_the_access_token_and_sets_an_httponly_refresh_cookie(client, make_user):
    user = make_user("inspektor")
    response = login_response(client, user)
    body = response.json()
    assert body["access_token"] and body["token_type"] == "bearer" and body["user"]["email"] == user.email
    assert "refresh_token" not in body and NAME not in response.text  # never in the JSON
    header = response.headers["set-cookie"]
    assert header.startswith(f"{NAME}=")
    flags = {part.strip().lower() for part in header.split(";")}
    assert "httponly" in flags and "path=/auth" in flags and "samesite=lax" in flags
    assert f"max-age={config.REFRESH_TOKEN_DAYS * 24 * 3600}" in flags
    assert "secure" not in flags  # development default (COOKIE_SECURE=false)
    assert cookie_from(response) != body["access_token"]


def test_production_cookie_is_secure(client, make_user, monkeypatch):
    monkeypatch.setattr(config, "COOKIE_SECURE", True)
    monkeypatch.setattr(config, "COOKIE_SAMESITE", "strict")
    flags = {p.strip().lower() for p in login_response(client, make_user("drejtor")).headers["set-cookie"].split(";")}
    assert "secure" in flags and "samesite=strict" in flags


def test_login_wrong_password(client, make_user):
    user = make_user("inspektor")
    response = client.post("/auth/login", json={"email": user.email, "password": "Gabim!12345"})
    assert response.status_code == 401
    assert response.json()["detail"] == "Email ose fjalëkalim i pasaktë"
    assert "set-cookie" not in response.headers


def test_login_unknown_email(client):
    response = client.post("/auth/login", json={"email": "askush@example.com", "password": PASSWORD})
    assert response.status_code == 401


def test_login_inactive_user(client, make_user):
    user = make_user("inspektor", aktiv=False)
    response = client.post("/auth/login", json={"email": user.email, "password": PASSWORD})
    assert response.status_code == 403


def test_login_stores_only_hash_of_refresh_token(client, make_user, db):
    user = make_user("inspektor")
    refresh_token = cookie_from(login_response(client, user))
    stored = db.execute(text("SELECT token FROM refresh_tokens")).scalars().all()
    assert len(stored) == 1
    assert stored[0] != refresh_token and len(stored[0]) == 64


# --- refresh: from the cookie only, with rotation ---------------------------------------------------

def test_refresh_uses_the_cookie_and_rotates_it(client, make_user, auth_header, db):
    user = make_user("inspektor")
    old = cookie_from(login_response(client, user))
    response = client.post("/auth/refresh")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"access_token", "token_type"}  # no refresh token in the body
    new = cookie_from(response)
    assert new and new != old  # a NEW refresh token, as a new cookie
    assert "httponly" in response.headers["set-cookie"].lower()
    assert client.get("/auth/me", headers=auth_header(body["access_token"])).status_code == 200
    first, second = rows(db)
    assert first.revoked and first.revoked_at is not None and first.replaced_by_id == second.id
    assert not second.revoked


def test_the_new_cookie_keeps_working(client, make_user):
    login_response(client, make_user("admin"))
    for _ in range(3):  # each refresh uses the cookie set by the previous one
        assert client.post("/auth/refresh").status_code == 200


def test_a_reused_rotated_token_is_rejected_and_ends_every_session(client, make_user, db):
    user = make_user("inspektor")
    old = cookie_from(login_response(client, user))
    other_device = cookie_from(login_response(client, user))
    use_cookie(client, old)
    newest = cookie_from(client.post("/auth/refresh"))

    use_cookie(client, old)  # the already rotated token, used again right away (a copy)
    response = client.post("/auth/refresh")
    assert response.status_code == 401 and response.json()["code"] == "session_expired"
    assert 'max-age=0' in response.headers["set-cookie"].lower()  # the cookie is cleared
    assert all(r.revoked for r in rows(db))  # every session of the user ended
    for token in (newest, other_device):
        use_cookie(client, token)
        assert client.post("/auth/refresh").status_code == 401


def test_two_refreshes_with_the_same_cookie_at_the_same_instant_cannot_both_rotate(client, make_user, db, monkeypatch):
    """STEP 34: the token row is locked while it is checked and rotated. Two calls with the same
    cookie at the same moment (a copied token used in parallel) are handled one after the other:
    the first rotates, the second sees the rotation → reuse → every session ends. Without the lock
    both read the row as unused and both get a new token, so the copy would go unnoticed. The
    rotation is slowed down here so the two calls really overlap."""
    import threading
    import time

    from fastapi.testclient import TestClient

    from app.api.routes import auth as auth_routes
    from app.main import app

    user = make_user("inspektor")
    cookie = cookie_from(login_response(client, user))
    original = auth_routes._issue_refresh

    def slow_issue(*args, **kwargs):
        time.sleep(0.4)  # the row has been read; the other call arrives meanwhile
        return original(*args, **kwargs)

    monkeypatch.setattr(auth_routes, "_issue_refresh", slow_issue)
    start = threading.Barrier(2)
    results = []

    def refresh():
        other = TestClient(app)
        other.cookies.set(NAME, cookie, path="/auth")
        start.wait()
        results.append(other.post("/auth/refresh").status_code)

    threads = [threading.Thread(target=refresh) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)

    assert sorted(results) == [200, 401]  # one rotation, the parallel copy is refused
    assert all(r.revoked for r in rows(db))  # ... and treated as reuse: every session ended


def test_reuse_by_another_client_after_a_rotation_still_ends_every_session(client, make_user, db):
    """STEP 34: the app's own single refresh is never theft, but a client that kept a copy of the
    old cookie and uses it after the rotation still ends every session (the rule is unchanged)."""
    from fastapi.testclient import TestClient

    from app.main import app

    user = make_user("drejtor")
    stolen = cookie_from(login_response(client, user))
    assert client.post("/auth/refresh").status_code == 200  # the app rotates (one call)
    assert client.post("/auth/refresh").status_code == 200  # ... and again, with its new cookie
    thief = TestClient(app)
    thief.cookies.set(NAME, stolen, path="/auth")
    response = thief.post("/auth/refresh")
    assert response.status_code == 401 and response.json()["code"] == "session_expired"
    assert all(r.revoked for r in rows(db))
    assert client.post("/auth/refresh").status_code == 401  # the app's session ended too


def test_a_rotated_token_is_rejected_even_after_logout(client, make_user, db):
    user = make_user("drejtor")
    old = cookie_from(login_response(client, user))
    assert client.post("/auth/refresh").status_code == 200
    assert client.post("/auth/logout").status_code == 204
    use_cookie(client, old)
    assert client.post("/auth/refresh").status_code == 401
    assert all(r.revoked for r in rows(db))


def test_refresh_without_a_cookie_is_401(client):
    response = client.post("/auth/refresh")
    assert response.status_code == 401 and response.json()["code"] == "session_expired"


def test_a_token_in_the_body_is_never_read(client, make_user):
    token = cookie_from(login_response(client, make_user("inspektor")))
    use_cookie(client, None)
    assert client.post("/auth/refresh", json={"refresh_token": token}).status_code == 401


@pytest.mark.parametrize("bad", ["not-a-token", "access", "expired"])
def test_invalid_cookies_are_rejected(client, make_user, bad):
    user = make_user("inspektor")
    access = login_response(client, user).json()["access_token"]
    past = datetime.now(timezone.utc) - timedelta(minutes=1)
    expired = jwt.encode({"sub": str(user.id), "type": "refresh", "exp": past, "jti": "x"}, config.JWT_SECRET,
                         algorithm=ALGORITHM)
    use_cookie(client, {"not-a-token": "not-a-token", "access": access, "expired": expired}[bad])
    assert client.post("/auth/refresh").status_code == 401


# --- logout ---------------------------------------------------------------------------------------

def test_logout_revokes_the_token_and_clears_the_cookie(client, make_user, db):
    user = make_user("inspektor")
    token = cookie_from(login_response(client, user))
    response = client.post("/auth/logout")
    assert response.status_code == 204
    header = response.headers["set-cookie"].lower()
    assert header.startswith(f"{NAME}=") and "max-age=0" in header and "path=/auth" in header
    assert rows(db)[0].revoked and rows(db)[0].revoked_at is not None
    use_cookie(client, token)
    assert client.post("/auth/refresh").status_code == 401
    assert client.post("/auth/logout").status_code == 204  # logging out again is harmless
    use_cookie(client, None)
    assert client.post("/auth/logout").status_code == 204  # and without any cookie


def test_logout_only_revokes_that_session(client, make_user):
    user = make_user("inspektor")
    first = cookie_from(login_response(client, user))
    second = cookie_from(login_response(client, user))
    use_cookie(client, first)
    client.post("/auth/logout")
    use_cookie(client, second)
    assert client.post("/auth/refresh").status_code == 200


# --- every role, the same flow ------------------------------------------------------------------

@pytest.mark.parametrize("role", ["admin", "drejtor", "inspektor"])
def test_the_whole_flow_for_every_role(client, make_user, auth_header, role):
    user = make_user(role)
    access = login_response(client, user).json()["access_token"]
    assert client.get("/auth/me", headers=auth_header(access)).json()["role"] == role
    refreshed = client.post("/auth/refresh")
    assert refreshed.status_code == 200 and NAME not in refreshed.text
    assert client.get("/auth/me", headers=auth_header(refreshed.json()["access_token"])).json()["role"] == role
    assert client.post("/auth/logout").status_code == 204
    assert client.post("/auth/refresh").status_code == 401


def test_cors_allows_credentials_for_the_frontend(client):
    origin = config.FRONTEND_ORIGINS[0]
    response = client.options("/auth/refresh", headers={
        "Origin": origin, "Access-Control-Request-Method": "POST"})
    assert response.headers["access-control-allow-origin"] == origin  # explicit, never "*"
    assert response.headers["access-control-allow-credentials"] == "true"
    other = client.options("/auth/refresh", headers={
        "Origin": "http://evil.example.com", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in other.headers


# --- me ---------------------------------------------------------------------

def test_me_with_valid_token(client, make_user, login, auth_header):
    user = make_user("drejtor")
    token = login(user.email)["access_token"]
    response = client.get("/auth/me", headers=auth_header(token))
    assert response.status_code == 200
    assert response.json()["email"] == user.email
    assert response.json()["role"] == "drejtor"


def test_me_without_token(client):
    assert client.get("/auth/me").status_code == 401


def test_me_with_expired_token(client, make_user, auth_header):
    user = make_user("inspektor")
    past = datetime.now(timezone.utc) - timedelta(minutes=5)
    expired = jwt.encode(
        {"sub": str(user.id), "type": "access", "role": "inspektor", "exp": past},
        config.JWT_SECRET,
        algorithm=ALGORITHM,
    )
    assert client.get("/auth/me", headers=auth_header(expired)).status_code == 401


def test_me_with_refresh_token_is_rejected(client, make_user, auth_header):
    user = make_user("inspektor")
    refresh_token = cookie_from(login_response(client, user))
    assert client.get("/auth/me", headers=auth_header(refresh_token)).status_code == 401


def test_me_with_wrong_signature(client, make_user, auth_header):
    user = make_user("inspektor")
    forged = jwt.encode(
        {"sub": str(user.id), "type": "access", "role": "admin",
         "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
        "a-different-secret-that-is-long-enough-123",
        algorithm=ALGORITHM,
    )
    assert client.get("/auth/me", headers=auth_header(forged)).status_code == 401


# --- sektoret ---------------------------------------------------------------

def test_sektoret_lists_only_the_top_level_sector(client, sector):
    # The 13 seeded subcategories are children, so only the sector is listed.
    response = client.get("/auth/sektoret")
    assert response.status_code == 200
    assert response.json() == [{"id": sector.id, "emri": "Shërbime Publike"}]
