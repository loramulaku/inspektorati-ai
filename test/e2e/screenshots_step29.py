"""Screenshots of the leave calendar (STEP 29) — opt-in, NOT part of the suite.

Runs on the e2e test stack (test database, fictional inspectors). Skipped unless SCREENSHOTS_DIR is
set; the file name does not start with "test_", so a normal run never collects it:

    set SCREENSHOTS_DIR=docs\\29-screenshots
    backend\\venv\\Scripts\\python.exe -m pytest test/e2e/screenshots_step29.py -q

Desktop 1440 px wide, phone 390 px.
"""

import os
import uuid
from datetime import date, timedelta
from pathlib import Path

import pytest
from selenium.webdriver.common.by import By

from leave_calendar import add_leave, open_calendar, open_leave

OUT = os.getenv("SCREENSHOTS_DIR")
pytestmark = pytest.mark.skipif(not OUT, reason="set SCREENSHOTS_DIR to take the screenshots")
TODAY = date.today()
PASSWORD = "Inspektor!2026"
NAMES = [("Bedredin", "Mulaku"), ("Arta", "Berisha"), ("Driton", "Hoxha"), ("Genta", "Krasniqi"),
         ("Fatos", "Shala"), ("Blerta", "Gashi"), ("Ilir", "Morina")]


def shot(app, name):
    app.driver.execute_script("window.scrollTo(0, 0)")
    path = Path(OUT) / f"{name}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    app.driver.save_screenshot(str(path))


def switch_user(app, user, path):
    """Log in as someone else without the sidebar's "Dil" (hidden on a phone, covered by a drawer)."""
    app.driver.delete_all_cookies()
    app.driver.execute_script("window.localStorage.clear()")
    app.login(user["email"], user["password"], expect_path=path)


def inspector(api, emri, mbiemri):
    email = f"{emri.lower()}.{uuid.uuid4().hex[:4]}@vushtrri.rks-gov.net"
    status, body = api._call("POST", "/admin/users", {"emri": emri, "mbiemri": mbiemri, "email": email,
                                                       "password": PASSWORD, "role": "inspektor"}, token=api.admin_token())
    assert status == 201, body
    return {**body, "password": PASSWORD}


def test_screenshots(app, api, seed_users):
    people = [inspector(api, *name) for name in NAMES]
    status, me = api._call("GET", "/auth/me", token=api.token(seed_users["drejtor"]))
    by = me["id"]
    d = lambda days: TODAY + timedelta(days=days)  # noqa: E731
    late = add_leave(people[0]["id"], d(-12), d(-6), actual=d(-4), ne_kohe=False, verejtje="Kthim me vonesë: 2 ditë", by=by)
    add_leave(people[1]["id"], d(-3), d(4), by=by)                                     # on leave
    add_leave(people[2]["id"], d(-9), d(-2), by=by)                                    # return expected, overdue
    add_leave(people[3]["id"], d(-14), d(-9), actual=d(-9), ne_kohe=True, by=by)        # back on time
    add_leave(people[4]["id"], d(6), d(11), lloji="mjekesor", by=by)                   # planned
    for person in people[5:]:
        add_leave(person["id"], d(-3), d(2), by=by)                                    # a crowded week: "+N"
    add_leave(people[0]["id"], d(-2), d(3), by=by)

    login = seed_users["drejtor"]
    app.login(login["email"], login["password"], expect_path="/drejtor")
    app.open("/drejtor/pushimet")
    app.wait_text("Cakto pushim")
    shot(app, "01-pushimet-desktop")

    open_calendar(app)
    app.find("[data-testid=pushim-bar]")
    shot(app, "02-kalendari-desktop")
    more = app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=me-shume]")
    if more:
        more[0].click()
        app.find("[data-testid=dita-lista]")
        shot(app, "03-dita-plot-desktop")
        app.find("[data-testid=dita-lista] [data-testid=mbyll]").click()
    open_calendar(app, d(-7).strftime("%Y-%m"), people[0]["id"])
    open_leave(app, late)
    shot(app, "04-detajet-desktop")
    open_calendar(app, inspector_id=people[2]["id"])
    overdue_bar = app.find("[data-testid=pushim-bar]")
    overdue_bar.click()
    app.find("[data-testid=pushimi-detajet] [data-testid=kthimi]")
    shot(app, "05-regjistro-kthimin-desktop")

    switch_user(app, people[0], "/inspektor")
    app.open("/inspektor/pushimet")
    app.find("[data-testid=pushim-bar]")
    shot(app, "06-pushimet-e-mia-desktop")

    app.driver.execute_cdp_cmd("Emulation.setDeviceMetricsOverride",
                               {"width": 390, "height": 844, "deviceScaleFactor": 1, "mobile": True})
    app.open("/inspektor/pushimet")
    app.find("[data-testid=agjenda]")
    shot(app, "07-pushimet-e-mia-telefon")
    switch_user(app, login, "/drejtor")
    open_calendar(app)
    app.find("[data-testid=agjenda-pushim]")
    shot(app, "08-kalendari-telefon")
    app.find("[data-testid=agjenda-pushim]").click()
    app.find("[data-testid=pushimi-detajet]")
    shot(app, "09-detajet-telefon")
