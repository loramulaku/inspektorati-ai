"""Screenshots of STEP 42 — opt-in, NOT part of the suite: the pages it changes, before and after, on the
tests' own database (never the real one):

    set SCREENSHOTS_DIR=docs\\42-screenshots\\pas
    backend\\venv\\Scripts\\python.exe -m pytest test/e2e/screenshots_step42.py -q

The citizen portal's header, the director's request lists, "Shto inspektor" on a request, /evidenca, /raporti,
the leave calendar with many inspectors away, the photos of a request, "Lloji dhe miratimi" and the decisions
(the inspector's and the director's view).
"""

import os
import time
from pathlib import Path

import pytest
from selenium.webdriver.common.by import By

OUT = os.getenv("SCREENSHOTS_DIR")
pytestmark = pytest.mark.skipif(not OUT, reason="set SCREENSHOTS_DIR to take the screenshots")

from leave_calendar import CALENDAR  # noqa: E402
from step42_data import create_kerkesa_with_files, make_files, many_on_leave  # noqa: E402
from test_vendim_gjobe_ui import confirmed_procesverbal  # noqa: E402

WIDE, TALL = 1366, 768


def shot(app, name, width=WIDE, height=TALL):
    app.driver.set_window_size(width, height)
    folder = Path(OUT)
    folder.mkdir(parents=True, exist_ok=True)
    time.sleep(0.4)
    app.driver.save_screenshot(str(folder / f"{name}.png"))


def settle(app):
    time.sleep(1.5)  # the page starts loading after the route renders
    app.wait(lambda d: "Duke u ngarkuar" not in d.find_element(By.TAG_NAME, "body").text, "still loading")


def visit(app, path, name, width=WIDE, height=TALL):
    app.driver.set_window_size(width, height)
    app.open(path)
    settle(app)
    shot(app, name, width, height)


def click_if(app, css):
    found = app.driver.find_elements(By.CSS_SELECTOR, css)
    if found:
        app.driver.execute_script("arguments[0].scrollIntoView({block: 'center'})", found[0])
        found[0].click()
        time.sleep(0.8)
    return bool(found)


def test_the_pages_of_step_42(app, api, seed_users, tmp_path):
    # data: a fine case up to an issued decision, a request with photos, many inspectors away today
    inspector, kerkesa_id, pv_id = confirmed_procesverbal(api, seed_users, subjekti="Kafe Bar Dardania")
    token = api.token(inspector)
    status, v = api._call("POST", f"/procesverbal/{pv_id}/vendim-gjobe", {"skenari": "A"}, token=token)
    assert status == 201, v
    api._call("PATCH", f"/vendim-gjobe/{v['id']}", {"pala": {"nr_personal": "1006543229", "vendbanimi": "Vushtrri"}}, token=token)
    api._call("POST", f"/vendim-gjobe/{v['id']}/lesho", token=token)
    with_photos = create_kerkesa_with_files(api, make_files(tmp_path / "foto"))
    api.assign(with_photos, seed_users, inspector_id=inspector["id"])
    draft_inspector, _, draft_pv = confirmed_procesverbal(api, seed_users, subjekti="Market Vushtrria", confirm=False, emri="Drita")
    many_on_leave(api, count=8)

    # 1) the citizen portal
    for path, name in [("/kerkese", "01-portali-paraqit"), ("/gjurmo", "02-portali-gjurmo")]:
        visit(app, path, name)
    visit(app, "/kerkese", "03-portali-telefon", width=390, height=844)

    app.login(seed_users["drejtor"]["email"], seed_users["drejtor"]["password"], expect_path="/drejtor")
    visit(app, "/drejtor/caktimi?tab=waiting", "04-drejtori-per-caktim")
    visit(app, "/drejtor/caktimi?tab=assigned", "05-drejtori-te-caktuara")
    visit(app, f"/kerkesat/{with_photos}/kategorizim", "06-drejtori-kerkesa-me-foto", height=1400)
    visit(app, "/drejtor/caktimi?tab=assigned", "05-drejtori-te-caktuara")
    if click_if(app, f"[data-testid=rast-caktuar][data-id='{with_photos}'] [data-testid=shto-ne-ekip]"):
        app.find("[data-testid=shto-ne-ekip-dialog]")
        shot(app, "07-drejtori-shto-inspektor")
    visit(app, "/evidenca", "08-drejtori-evidenca")
    visit(app, "/raporti", "09-drejtori-raporti")
    visit(app, CALENDAR, "10-drejtori-kalendari")
    visit(app, CALENDAR, "11-drejtori-kalendari-1920", width=1920, height=1080)
    visit(app, f"/procesverbal/{pv_id}", "12-drejtori-procesverbali", height=1400)
    visit(app, f"/vendim-gjobe/{v['id']}", "13-drejtori-vendimi")
    visit(app, "/drejtor/vendimet", "14-drejtori-vendimet")
    app.logout()

    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
    visit(app, f"/kerkesat/{with_photos}/kategorizim", "15-inspektori-kerkesa-me-foto", height=1400)
    app.driver.set_window_size(WIDE, TALL)
    if click_if(app, "[data-testid=foto-miniature]"):
        shot(app, "16-inspektori-foto-e-plote")
    visit(app, "/inspektor/procesverbalet?tab=perfunduar", "17-inspektori-procesverbalet")
    visit(app, "/inspektor/vendimet", "18-inspektori-vendimet")
    app.logout()

    app.login(draft_inspector["email"], draft_inspector["password"], expect_path="/inspektor")
    app.driver.set_window_size(WIDE, 1000)
    app.open(f"/procesverbal/{draft_pv}")
    settle(app)
    section = app.find("[data-testid=seksioni-lloji]")
    app.driver.execute_script("window.scrollTo(0, arguments[0].getBoundingClientRect().top + window.scrollY - 140)", section)
    shot(app, "19-inspektori-lloji-dhe-miratimi", height=1000)
    app.driver.execute_script("localStorage.setItem('tema', 'dark')")
    app.open(f"/procesverbal/{draft_pv}")
    settle(app)
    section = app.find("[data-testid=seksioni-lloji]")
    app.driver.execute_script("window.scrollTo(0, arguments[0].getBoundingClientRect().top + window.scrollY - 140)", section)
    shot(app, "20-inspektori-lloji-erret", height=1000)
    app.driver.execute_script("localStorage.setItem('tema', 'light')")
