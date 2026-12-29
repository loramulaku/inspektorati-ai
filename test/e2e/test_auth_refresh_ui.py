"""Selenium (STEP 34): a missing access token never ends the session.

For every role: the access token is deleted from localStorage while the refresh cookie is still
valid. After a reload — or while staying on the page and doing something — the app asks
/auth/refresh ONCE, stores the new access token, gets a rotated cookie and the user stays on the
same page. In the database the login's token is revoked and replaced by the new one.

Also: two tabs that renew at the same moment send ONE refresh (no false theft); a copy of an old
cookie used by another client after the rotation still ends every session; the citizen pages
never call /auth/refresh. The e2e frontend runs on the Vite dev server, so React StrictMode runs
every effect twice: "exactly one refresh" covers that too.
"""

import json
import urllib.error
import urllib.request

import pytest
from selenium.webdriver.common.by import By

from app.core import config
from test_auth_tokens_ui import ACCESS_KEY, refresh_cookie, tokens_of

HOME = {"admin": "/admin", "drejtor": "/drejtor", "inspektor": "/inspektor"}
# a page of each role that loads data, and a sidebar link from it to another such page
PAGE = {"admin": ("/admin/perdoruesit", "/admin/titujt"),
        "drejtor": ("/drejtor/caktimi", "/drejtor/pushimet"),
        "inspektor": ("/inspektor/kerkesat", "/inspektor/pushimet")}
PUBLIC = ["/", "/kerkese", "/gjurmo", "/gjurmo/VU-2026-9999"]


def delete_access(app):
    app.driver.execute_script("window.localStorage.removeItem(arguments[0])", ACCESS_KEY)
    assert app.local_storage(ACCESS_KEY) is None


def settled(app, path):
    """The page is shown (its title) on `path`, not the login page, and nothing is loading."""
    app.wait(lambda d: d.find_elements(By.CSS_SELECTOR, "main h1"), f"the page {path}")
    app.wait_text_gone("Duke u ngarkuar")
    assert app.path == path


def refresh_calls(app):
    """The /auth/refresh requests this page made (the browser's resource timing)."""
    return app.driver.execute_script(
        "return performance.getEntriesByType('resource').map(e => e.name).filter(n => n.includes('/auth/refresh'))")


def assert_one_rotation(email, before, old_cookie, app):
    """Exactly one refresh: the login's token is revoked → replaced by the new one; the browser holds
    the new cookie; a new access token is stored. A page may show its title before its first request (the
    one that renews) has answered (the full run of STEP 37: /admin/titujt), so the refresh is waited for."""
    app.wait(lambda d: len(tokens_of(email)[1]) > len(before), "no refresh reached the server")
    app.wait(lambda d: app.local_storage(ACCESS_KEY), "no new access token stored")
    _, after = tokens_of(email)
    new_rows = after[len(before):]
    assert len(new_rows) == 1, f"{len(new_rows)} refreshes"
    old = next(r for r in after if r.id == before[-1].id)
    assert old.revoked and old.replaced_by_id == new_rows[0].id
    assert not new_rows[0].revoked
    cookie = refresh_cookie(app)
    assert cookie is not None and cookie["value"] != old_cookie["value"]  # still there, rotated
    access = app.local_storage(ACCESS_KEY)
    assert access and access.count(".") == 2


@pytest.mark.parametrize("role", ["admin", "drejtor", "inspektor"])
def test_a_deleted_access_token_is_renewed_on_reload(app, seed_users, role):
    user = seed_users[role]
    app.login(user["email"], user["password"], expect_path=HOME[role])
    path, _ = PAGE[role]
    app.open(path)
    settled(app, path)
    _, before = tokens_of(user["email"])
    cookie = refresh_cookie(app)
    old_access = app.local_storage(ACCESS_KEY)

    delete_access(app)
    app.driver.refresh()
    settled(app, path)  # the same page, no detour to the login page
    assert app.local_storage(ACCESS_KEY) not in (None, old_access)
    assert_one_rotation(user["email"], before, cookie, app)
    assert len(refresh_calls(app)) == 1


@pytest.mark.parametrize("role", ["admin", "drejtor", "inspektor"])
def test_a_deleted_access_token_is_renewed_while_using_the_page(app, seed_users, role):
    user = seed_users[role]
    app.login(user["email"], user["password"], expect_path=HOME[role])
    path, target = PAGE[role]
    # in-app navigation only: the page that logged in keeps running, with its in-memory copy of the
    # token (before STEP 34 that copy hid the deletion and no new token was ever stored)
    app.find(f"[data-testid=sidebar] a[data-nav='{path}']").click()
    app.wait_path(path)
    settled(app, path)
    _, before = tokens_of(user["email"])
    cookie = refresh_cookie(app)

    delete_access(app)
    app.find(f"[data-testid=sidebar] a[data-nav='{target}']").click()
    app.wait_path(target)
    settled(app, target)
    assert "Seanca ka skaduar" not in app.text()
    assert_one_rotation(user["email"], before, cookie, app)


def test_two_tabs_renewing_at_the_same_moment_send_one_refresh(app, seed_users):
    director = seed_users["drejtor"]
    app.login(director["email"], director["password"], expect_path="/drejtor")
    app.open("/drejtor/caktimi")
    settled(app, "/drejtor/caktimi")
    first = app.driver.current_window_handle
    app.driver.switch_to.new_window("tab")
    app.open("/drejtor/pushimet")
    settled(app, "/drejtor/pushimet")
    second = app.driver.current_window_handle
    _, before = tokens_of(director["email"])
    cookie = refresh_cookie(app)

    # the first tab reloads on a message: switching to it would make it visible, and a page made visible fetches
    # its list again (useLive) — with the token gone, that 401 starts a refresh of the old page right as it
    # unloads, which loses the rotated cookie (the known risk of a reload during a refresh, STEP 34), not what
    # this test is about
    app.driver.switch_to.window(first)
    app.driver.execute_script("new BroadcastChannel('e2e-reload').onmessage = () => location.reload()")
    app.driver.switch_to.window(second)
    delete_access(app)  # localStorage is shared: both tabs lost it
    # both tabs reload at once (each one's StrictMode runs its effects twice as well)
    app.driver.execute_script("new BroadcastChannel('e2e-reload').postMessage('now'); setTimeout(() => location.reload(), 0)")
    app.driver.switch_to.window(first)
    settled(app, "/drejtor/caktimi")
    app.driver.switch_to.window(second)
    settled(app, "/drejtor/pushimet")

    assert_one_rotation(director["email"], before, cookie, app)  # one refresh, so no "reuse"
    _, rows = tokens_of(director["email"])
    assert not rows[-1].revoked  # the session was not ended as stolen
    app.driver.switch_to.window(first)
    app.open("/drejtor/inspektore")  # both tabs keep working with the one new token
    settled(app, "/drejtor/inspektore")


def test_an_old_cookie_used_by_another_client_still_ends_every_session(app, servers, seed_users):
    inspector = seed_users["inspektor"]
    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
    copied = refresh_cookie(app)["value"]  # e.g. copied off this computer
    delete_access(app)
    app.driver.refresh()  # the app renews: the copied cookie is now rotated
    settled(app, "/inspektor")

    request = urllib.request.Request(servers["api"] + "/auth/refresh", data=b"", method="POST")
    request.add_header("Cookie", f"{config.REFRESH_COOKIE_NAME}={copied}")
    with pytest.raises(urllib.error.HTTPError) as refused:
        urllib.request.urlopen(request, timeout=10)
    assert refused.value.code == 401 and json.loads(refused.value.read())["code"] == "session_expired"
    _, rows = tokens_of(inspector["email"])
    assert rows and all(r.revoked for r in rows)  # every session ended, the app's too

    delete_access(app)
    app.driver.refresh()
    app.wait_path("/kycu")  # the app's cookie was revoked with the rest
    assert app.local_storage(ACCESS_KEY) is None


def test_the_citizen_pages_never_call_refresh(app, seed_users):
    """Even in a browser that holds a staff member's refresh cookie but no access token."""
    director = seed_users["drejtor"]
    app.login(director["email"], director["password"], expect_path="/drejtor")
    _, before = tokens_of(director["email"])
    cookie = refresh_cookie(app)
    delete_access(app)
    for path in PUBLIC:
        app.open(path)
        app.wait(lambda d: d.find_elements(By.TAG_NAME, "h1"), f"the page {path}")
        assert refresh_calls(app) == [], path
    _, after = tokens_of(director["email"])
    assert len(after) == len(before)  # nothing was rotated
    assert refresh_cookie(app)["value"] == cookie["value"]  # ... and the cookie is untouched
