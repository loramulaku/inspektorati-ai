"""Screenshots of the main pages (STEP 27 before/after comparison) — opt-in, NOT part of the suite.

Runs on the e2e test stack (test database, fake AI, fictional cases). Skipped unless SCREENSHOTS_DIR
is set; the file name does not start with "test_", so a normal run never collects it:

    set SCREENSHOTS_DIR=docs\\27-screenshots\\before
    backend\\venv\\Scripts\\python.exe -m pytest test/e2e/screenshots_step27.py -q

Desktop 1440 px wide, plus two phone views (390 px).
"""

import os
from pathlib import Path

import pytest
from selenium.common.exceptions import NoAlertPresentException
from selenium.webdriver.common.by import By

OUT = os.getenv("SCREENSHOTS_DIR")
pytestmark = pytest.mark.skipif(not OUT, reason="set SCREENSHOTS_DIR to take the screenshots")

CASES = [
    "Tubacioni i ujësjellësit në rrugën Hasan Prishtina ka plasaritje dhe uji rrjedh në trotuar prej pesë ditësh.",
    "Kontejnerët e mbeturinave pas shkollës në lagjen Dardania nuk janë zbrazur prej dy javësh.",
    "Gjashtë shtylla të ndriçimit publik në rrugën Adem Jashari nuk punojnë prej një muaji.",
]


def shot(app, name, settle="body"):
    try:  # a native confirm dialog cannot be photographed: close it, no screenshot
        app.driver.switch_to.alert.dismiss()
        return
    except NoAlertPresentException:
        pass
    app.find(settle)
    app.driver.execute_script("window.scrollTo(0, 0)")
    path = Path(OUT) / f"{name}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    app.driver.save_screenshot(str(path))


def wait_loaded(app):
    app.wait(lambda d: "Duke u ngarkuar" not in d.find_element(By.TAG_NAME, "body").text, "loading")


def test_screenshots(app, api, seed_users):
    driver = app.driver
    driver.set_window_size(1440, 1100)
    inspector, director, admin = seed_users["inspektor"], seed_users["drejtor"], seed_users["admin"]
    ids = [api.create_kerkesa(text, lokacioni="Vushtrri") for text in CASES]
    insp_token = api.token(inspector)
    for kerkesa_id in ids:
        api._call("POST", f"/kerkesa/{kerkesa_id}/analyze", {}, token=insp_token)
    main_id = ids[0]
    api.assign(main_id, seed_users, inspector_id=api._call("GET", "/auth/me", token=insp_token)[1]["id"])
    status, nenet = api._call("GET", f"/kerkesa/{main_id}/nenet", token=insp_token)
    if status == 200 and nenet["rezultatet"]:
        api._call("PUT", f"/kerkesa/{main_id}/nenet/konfirmuara", {"nenet": [nenet["rezultatet"][0]["nr"]]},
                  token=insp_token)
    status, pv = api._call("POST", f"/kerkesa/{main_id}/procesverbal", {}, token=insp_token)
    pv_id = pv["id"] if status in (200, 201) else pv.get("procesverbal_id")
    with __import__("app.db.session", fromlist=["SessionLocal"]).SessionLocal() as db:
        from app.db.models import Kerkese
        numri = db.get(Kerkese, main_id).numri_gjurmimit

    # --- citizen portal ---
    app.open("/")
    shot(app, "01-landing")
    app.open("/kerkese")
    app.wait_text("Paraqit kërkesë ose ankesë")
    shot(app, "02-kerkese-formulari")
    app.open(f"/gjurmo/{numri}")
    app.wait_text(numri)
    shot(app, "03-gjurmo")
    app.open("/kycu")
    shot(app, "04-kycu", "#email")

    # --- inspector ---
    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
    wait_loaded(app)
    shot(app, "05-inspektor-paneli")
    app.open("/inspektor/rastet")
    wait_loaded(app)
    shot(app, "06-rastet-e-mia")
    app.open(f"/kerkesat/{main_id}/kategorizim")
    app.find("[data-testid=teksti-origjinal]")
    wait_loaded(app)
    shot(app, "07-kerkesa")
    app.open(f"/procesverbal/{pv_id}")
    app.find("#pv-vendimi_detaje")
    shot(app, "08-procesverbal")
    driver.set_window_size(390, 844)
    app.open(f"/kerkesat/{main_id}/kategorizim")
    app.find("[data-testid=teksti-origjinal]")
    wait_loaded(app)
    shot(app, "18-telefon-kerkesa")
    driver.set_window_size(1440, 1100)
    app.logout()

    # --- director ---
    app.login(director["email"], director["password"], expect_path="/drejtor")
    wait_loaded(app)
    shot(app, "09-drejtor-paneli")
    app.open("/drejtor/caktimi")
    wait_loaded(app)
    shot(app, "10-caktimi")
    app.open("/evidenca")
    app.find("[data-testid=evidenca-table]")
    shot(app, "11-evidenca")
    app.open("/raporti")
    app.find("[data-testid=raporti]")
    shot(app, "12-raporti")
    app.logout()

    # --- admin ---
    app.login(admin["email"], admin["password"], expect_path="/admin")
    wait_loaded(app)
    shot(app, "13-admin-paneli")
    app.open("/admin/perdoruesit")
    wait_loaded(app)
    shot(app, "14-perdoruesit")
    app.open("/admin/audit")
    app.find("[data-testid=audit]")
    shot(app, "15-auditimi")
    app.open("/admin/llojet-mostrave")
    wait_loaded(app)
    shot(app, "16-lista-mostrave")
    # the delete confirmation (before STEP 27: the browser's native dialog, which cannot be photographed)
    app.open("/admin/perdoruesit")
    wait_loaded(app)
    buttons = driver.find_elements(By.XPATH, "//tr[@data-email]//button[normalize-space()='Fshi']")
    if buttons:
        buttons[-1].click()
        shot(app, "17-konfirmo-fshirjen")
        for cancel in driver.find_elements(By.CSS_SELECTOR, "[data-testid=confirm-cancel]"):
            cancel.click()
    app.logout()

    driver.set_window_size(390, 844)
    app.open("/kerkese")
    app.wait_text("Paraqit kërkesë ose ankesë")
    shot(app, "19-telefon-formulari")
