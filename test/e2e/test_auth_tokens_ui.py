"""Selenium (STEP 21): the token flow in a real browser, for every role.

- Login: the access token is in localStorage; the refresh token is an httpOnly
  cookie (Path=/auth) that JavaScript cannot read and localStorage never holds.
- An expired access token is renewed through the cookie without the user noticing
  (one rotation in the database), also when several requests fail together.
- Logout: the cookie is gone, the token is revoked, the pages need a login again.
"""

from datetime import datetime, timedelta, timezone

import jwt
import pytest
from selenium.webdriver.common.by import By
from sqlalchemy import select

from app.core import config
from app.core.security import ALGORITHM
from app.db.models import Perdorues, RefreshToken
from app.db.session import SessionLocal

ACCESS_KEY = "inspektorati.accessToken"
HOME = {"admin": "/admin", "drejtor": "/drejtor", "inspektor": "/inspektor"}
# a page of each role that calls the API (two parallel calls for the director)
PAGE = {"admin": ("/admin/perdoruesit", "Përdoruesit & rolet"),
        "drejtor": ("/drejtor/caktimi", "Caktimi i kërkesave"),
        "inspektor": ("/inspektor/kerkesat", "Kërkesat e mia")}


def refresh_cookie(app):
    """The refresh cookie as the browser holds it (CDP sees httpOnly cookies; JS cannot)."""
    cookies = app.driver.execute_cdp_cmd("Network.getAllCookies", {})["cookies"]
    return next((c for c in cookies if c["name"] == config.REFRESH_COOKIE_NAME), None)


def expired_access_token(user_id, role):
    past = datetime.now(timezone.utc) - timedelta(minutes=1)
    return jwt.encode({"sub": str(user_id), "type": "access", "role": role, "exp": past, "jti": "expired"},
                      config.JWT_SECRET, algorithm=ALGORITHM)


def tokens_of(email):
    with SessionLocal() as db:
        user = db.scalar(select(Perdorues).where(Perdorues.email == email))
        return user.id, db.scalars(select(RefreshToken).where(RefreshToken.perdoruesi_id == user.id)
                                   .order_by(RefreshToken.id)).all()


def set_access(app, token):
    app.driver.execute_script("window.localStorage.setItem(arguments[0], arguments[1])", ACCESS_KEY, token)


def wait_heading(app, title):
    app.wait(lambda d: any(h.text == title for h in d.find_elements(By.TAG_NAME, "h1")), f"heading {title}")


@pytest.mark.parametrize("role", ["admin", "drejtor", "inspektor"])
def test_login_cookie_silent_refresh_and_logout(app, seed_users, role):
    user = seed_users[role]
    app.login(user["email"], user["password"], expect_path=HOME[role])
    user_id, before = tokens_of(user["email"])

    # login: access token in localStorage, refresh token ONLY as an httpOnly cookie
    access = app.local_storage(ACCESS_KEY)
    assert access and access.count(".") == 2  # a JWT
    assert app.local_storage("inspektorati.refreshToken") is None
    keys = app.driver.execute_script("return Object.keys(window.localStorage)")
    assert ACCESS_KEY in keys and not any("refresh" in k.lower() for k in keys)
    assert config.REFRESH_COOKIE_NAME not in app.driver.execute_script("return document.cookie")
    cookie = refresh_cookie(app)
    assert cookie and cookie["httpOnly"] and cookie["path"] == "/auth" and cookie["sameSite"] == "Lax"
    assert cookie["value"] != access

    # the access token expires → reloading a page that calls the API renews it through the cookie
    set_access(app, expired_access_token(user_id, role))
    path, title = PAGE[role]
    app.open(path)
    wait_heading(app, title)
    assert app.path == path  # no detour to the login page
    renewed = app.local_storage(ACCESS_KEY)
    assert renewed and renewed != access and jwt.decode(renewed, config.JWT_SECRET, algorithms=[ALGORITHM])["exp"]
    _, after = tokens_of(user["email"])
    new_rows = after[len(before):]
    assert len(new_rows) == 1  # exactly one refresh (one rotation)
    rotated = next(r for r in after if r.replaced_by_id == new_rows[0].id)
    assert rotated.revoked and not new_rows[0].revoked
    assert refresh_cookie(app)["value"] != cookie["value"]  # the browser got the new cookie

    # logout: the cookie is cleared, the token revoked, the pages need a login again
    app.logout()
    assert refresh_cookie(app) is None
    assert app.local_storage(ACCESS_KEY) is None
    _, final = tokens_of(user["email"])
    current = next(r for r in final if r.id == new_rows[0].id)
    assert current.revoked and current.revoked_at is not None  # this session's token (other sessions stay)
    app.open(HOME[role])
    app.wait_path("/kycu")


def test_parallel_expired_requests_cause_one_refresh(app, seed_users):
    """The director's "Caktimi" page loads two lists at once; both get 401 → ONE refresh."""
    director = seed_users["drejtor"]
    app.login(director["email"], director["password"], expect_path="/drejtor")
    user_id, before = tokens_of(director["email"])
    set_access(app, expired_access_token(user_id, "drejtor"))
    app.find("[data-testid=sidebar] a[data-nav='/drejtor/caktimi']").click()  # in-app navigation, no reload
    wait_heading(app, "Caktimi i kërkesave")
    app.wait(lambda d: d.find_elements(By.CSS_SELECTOR, "[role=tab][data-tab='waiting']"))
    app.wait_text_gone("Duke u ngarkuar")
    _, after = tokens_of(director["email"])
    assert len(after) - len(before) == 1  # one refresh for both requests
    assert "Seanca ka skaduar" not in app.text()


def test_a_revoked_refresh_cookie_sends_the_user_to_login(app, seed_users):
    inspector = seed_users["inspektor"]
    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
    user_id, _ = tokens_of(inspector["email"])
    with SessionLocal() as db:  # e.g. the admin deactivated / the session was revoked elsewhere
        for row in db.scalars(select(RefreshToken).where(RefreshToken.perdoruesi_id == user_id)):
            row.revoked = True
        db.commit()
    set_access(app, expired_access_token(user_id, "inspektor"))
    app.open("/inspektor/kerkesat")
    app.wait_path("/kycu")
    assert app.local_storage(ACCESS_KEY) is None
