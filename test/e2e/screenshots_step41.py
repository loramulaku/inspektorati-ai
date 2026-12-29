"""Screenshots of STEP 41 — opt-in, NOT part of the suite: the pages it changes, before and after, on the
tests' own database (never the real one):

    set SCREENSHOTS_DIR=docs\\41-screenshots\\pas
    backend\\venv\\Scripts\\python.exe -m pytest test/e2e/screenshots_step41.py -q

The request page (the "Kompetenca & shkallëzimi" card and the articles) for the director and the inspector,
"Gjej nenin" on the legal search for a request, and the lists whose cards got the outline.
"""

import os
import time
import uuid
from pathlib import Path

import pytest
from selenium.webdriver.common.by import By

OUT = os.getenv("SCREENSHOTS_DIR")
pytestmark = pytest.mark.skipif(not OUT, reason="set SCREENSHOTS_DIR to take the screenshots")

from test_vendim_gjobe_ui import confirmed_procesverbal  # noqa: E402

WIDE, TALL = 1366, 768


def shot(app, name, height=TALL):
    app.driver.set_window_size(WIDE, height)
    folder = Path(OUT)
    folder.mkdir(parents=True, exist_ok=True)
    app.driver.save_screenshot(str(folder / f"{name}.png"))


def settle(app):
    time.sleep(1.5)  # the page starts loading after the route renders
    app.wait(lambda d: "Duke u ngarkuar" not in d.find_element(By.TAG_NAME, "body").text, "still loading")


def test_the_pages_of_step_41(app, api, seed_users):
    inspector, kerkesa_id, pv_id = confirmed_procesverbal(api, seed_users, subjekti="Kafe Bar Dardania")
    token = api.token(inspector)
    api._call("POST", f"/kerkesa/{kerkesa_id}/analyze", token=token)
    status, v = api._call("POST", f"/procesverbal/{pv_id}/vendim-gjobe", {"skenari": "A"}, token=token)
    assert status == 201, v
    api._call("PATCH", f"/vendim-gjobe/{v['id']}", {"pala": {"nr_personal": "1006543229", "vendbanimi": "Vushtrri"}}, token=token)
    api._call("POST", f"/vendim-gjobe/{v['id']}/lesho", token=token)
    # a second request of the same inspector, with no article yet, analysed by the AI
    other = api.create_kerkesa(f"Mbeturina pranë shkollës (rasti {uuid.uuid4().hex[:6]}).", lokacioni="Rruga Dëshmorët")
    api._call("POST", f"/kerkesa/{other}/analyze", token=api.token(seed_users["inspektor"]))
    api.assign(other, seed_users, inspector_id=inspector["id"])
    # a third with a cancellation request, for the director's "Kërkesa për anulim"
    third = api.create_kerkesa(f"Ankesë e dyfishtë (rasti {uuid.uuid4().hex[:6]}).")
    api.assign(third, seed_users, inspector_id=inspector["id"])
    api._call("POST", f"/kerkesa/{third}/kerko-anulim", {"arsyeja": "Dublikatë"}, token=token)

    app.login(seed_users["drejtor"]["email"], seed_users["drejtor"]["password"], expect_path="/drejtor")
    for path, name, height in [
        (f"/kerkesat/{other}/kategorizim", "01-drejtori-kerkesa", 2500),
        (f"/baza-ligjore?kerkesa={other}", "02-drejtori-baza-ligjore-per-kerkesen", 900),
        ("/drejtor/caktimi?tab=requests", "03-drejtori-caktimi-kerkesa-per-anulim", TALL),
        ("/drejtor/caktimi?tab=assigned", "04-drejtori-caktimi-te-caktuara", TALL),
        ("/drejtor/procesverbalet", "05-drejtori-procesverbalet", TALL),
        ("/drejtor/vendimet", "06-drejtori-vendimet", TALL),
    ]:
        app.driver.set_window_size(WIDE, height)
        app.open(path)
        settle(app)
        shot(app, name, height)
    app.driver.execute_script("localStorage.setItem('tema', 'dark')")  # before the page loads: it reads it then
    app.open("/drejtor/caktimi?tab=assigned")
    settle(app)
    shot(app, "07-drejtori-caktimi-erret", TALL)
    app.driver.execute_script("localStorage.setItem('tema', 'light')")
    app.logout()

    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
    for path, name, height in [
        (f"/kerkesat/{other}/kategorizim", "08-inspektori-kerkesa", 2500),
        ("/inspektor/kerkesat", "09-inspektori-kerkesat-e-mia", TALL),
        ("/inspektor/procesverbalet?tab=perfunduar", "10-inspektori-procesverbalet", TALL),
        ("/inspektor/vendimet?tab=leshuar", "11-inspektori-vendimet", TALL),
    ]:
        app.driver.set_window_size(WIDE, height)
        app.open(path)
        settle(app)
        shot(app, name, height)
    app.driver.execute_script("localStorage.setItem('tema', 'dark')")
    app.open("/inspektor/kerkesat")
    settle(app)
    shot(app, "12-inspektori-kerkesat-erret", TALL)
    app.driver.execute_script("localStorage.setItem('tema', 'light')")
