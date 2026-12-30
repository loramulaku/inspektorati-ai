"""STEP 44: JWT access + refresh, the three cases in the browser.

1. the access token EXPIRES: the next request renews it through the refresh cookie, the page carries on;
2. the access token is DELETED from localStorage: the same, with no visible interruption (same page, no login);
3. BOTH are gone (or the refresh token is invalid): the user is signed out cleanly to the login page, with a short
   message "Seanca juaj përfundoi…".
"""

from selenium.webdriver.common.by import By

from conftest import API_URL
from test_auth_refresh_ui import PAGE, delete_access, settled
from test_auth_tokens_ui import ACCESS_KEY, expired_access_token, refresh_cookie, set_access, tokens_of

MESSAGE = "Seanca juaj përfundoi. Kyçuni përsëri."


def login(app, user, panel):
    app.login(user["email"], user["password"], expect_path=panel)


def no_login_page(app):
    assert app.path != "/kycu" and not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=seanca-perfundoi]")


def test_an_expired_access_token_is_renewed_without_interruption(app, seed_users):
    user = seed_users["drejtor"]
    login(app, user, "/drejtor")
    page, other = PAGE["drejtor"]
    app.open(page)
    settled(app, page)
    user_id, before = tokens_of(user["email"])
    set_access(app, expired_access_token(user_id, "drejtor"))
    app.find(f"aside a[href='{other}']").click()  # a request with the expired token → renewed → answered
    settled(app, other)
    app.wait(lambda d: len(tokens_of(user["email"])[1]) > len(before), "no refresh")
    assert app.local_storage(ACCESS_KEY) != expired_access_token(user_id, "drejtor")
    no_login_page(app)
    app.logout()


def test_a_deleted_access_token_is_renewed_without_interruption(app, seed_users):
    user = seed_users["inspektor"]
    login(app, user, "/inspektor")
    page, _ = PAGE["inspektor"]
    app.open(page)
    settled(app, page)
    delete_access(app)
    app.driver.refresh()
    settled(app, page)  # the same page, no login
    app.wait(lambda d: app.local_storage(ACCESS_KEY), "no new access token")
    no_login_page(app)
    app.logout()


def test_both_tokens_gone_signs_out_cleanly_with_a_message(app, seed_users):
    user = seed_users["admin"]
    login(app, user, "/admin")
    page, other = PAGE["admin"]
    app.open(page)
    settled(app, page)
    # both deleted, then a reload
    delete_access(app)
    app.driver.execute_cdp_cmd("Network.deleteCookies", {"name": refresh_cookie(app)["name"], "url": API_URL})
    assert refresh_cookie(app) is None
    app.driver.refresh()
    app.wait_path("/kycu")
    assert app.find("[data-testid=seanca-perfundoi]").text == MESSAGE
    # signing in again: the message goes, the app works
    login(app, user, "/admin")
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=seanca-perfundoi]")

    # an invalid refresh token while using the page (the access token deleted too): the same clean sign-out
    app.open(page)
    settled(app, page)
    cookie = refresh_cookie(app)
    app.driver.execute_cdp_cmd("Network.setCookie", {**{k: cookie[k] for k in ("name", "domain", "path", "httpOnly", "secure")},
                                                     "value": "pavlefshme"})
    delete_access(app)
    app.find(f"aside a[href='{other}']").click()
    app.wait_path("/kycu")
    assert app.find("[data-testid=seanca-perfundoi]").text == MESSAGE
    # a manual logout shows no such message
    login(app, user, "/admin")
    app.logout()
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=seanca-perfundoi]")
