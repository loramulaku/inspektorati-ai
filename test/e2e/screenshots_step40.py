"""Screenshots of STEP 40 — opt-in, NOT part of the suite: one image per step of the main flow, from the
complaint to the printed decision, taken on the tests' own database (never the real one), into
docs/40-screenshots:

    set SCREENSHOTS_DIR=docs\\40-screenshots
    backend\\venv\\Scripts\\python.exe -m pytest test/e2e/screenshots_step40.py -q

Two browsers, as in test_step40_flow_ui: the director's and the inspector's (the citizen's form is filled in
the inspector's before they log in).
"""

import os
from pathlib import Path

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select

OUT = os.getenv("SCREENSHOTS_DIR")
pytestmark = pytest.mark.skipif(not OUT, reason="set SCREENSHOTS_DIR to take the screenshots")

from test_step40_flow_ui import (  # noqa: E402
    SCENARIOS, analysed, assign_in_ui, browser, confirm_procesverbal, fill_procesverbal, login, new_inspector,
    open_assignment, open_requests, pick_article, pv_row, request_row, tag, wait_request)
from test_vendim_gjobe_ui import field, fill, issue, wait_saved  # noqa: E402

SIZE = (1366, 768)


def shot(app, name, element=None):
    folder = Path(OUT)
    folder.mkdir(parents=True, exist_ok=True)
    if element is not None:
        app.driver.execute_script("arguments[0].scrollIntoView({block: 'center'})", element)
    app.driver.save_screenshot(str(folder / f"{name}.png"))


def test_the_main_flow_step_by_step(app, api, seed_users):
    app.driver.set_window_size(*SIZE)
    spec = SCENARIOS["A"]
    inspector = new_inspector(api, "Blerim")
    insp = browser(app)
    insp.driver.set_window_size(*SIZE)
    try:
        # 1) the citizen
        insp.open("/kerkese")
        insp.wait_text("Paraqit kërkesë ose ankesë")
        insp.by_text("Ankesë", "span").click()
        for css, value in [("#emri", "Arben"), ("#mbiemri", "Krasniqi"), ("#numri_personal", "1234567890"),
                           ("#email", "arben@example.com"), ("#telefoni", "+383 44 123 456"),
                           ("#adresa", "Rruga Skënderbeu 12, Vushtrri"), ("#lokacioni", "Rruga Dëshmorët"),
                           ("#pershkrimi", f"Dikush hedh mbeturina në lumë pranë urës çdo natë (rasti {tag()}).")]:
            insp.type(css, value)
        shot(insp, "01-qytetari-kerkesa", insp.find("#pershkrimi"))
        insp.by_text("Pajtohem me deklaratën e mësipërme dhe konfirmoj saktësinë e të dhënave.", "span").click()
        insp.by_text("Konfirmo dhe dërgo", "button").click()
        insp.wait(lambda d: "/kerkese/konfirmim/" in d.current_url, "no confirmation page")
        numri = insp.find("[data-testid=numri-gjurmimit]").text
        shot(insp, "02-qytetari-konfirmimi")
        from sqlalchemy import select

        from app.db.models import Kerkese
        from app.db.session import SessionLocal
        with SessionLocal() as db:
            kerkesa_id = db.scalar(select(Kerkese.id).where(Kerkese.numri_gjurmimit == numri))
        analysed(api, seed_users, kerkesa_id)

        # 2) the director assigns
        login(app, seed_users["drejtor"], "/drejtor")
        open_assignment(app)
        shot(app, "03-drejtori-per-caktim", app.find(f"[data-testid=kerkesa-caktim][data-id='{kerkesa_id}']"))
        row = assign_in_ui(app, kerkesa_id, inspector)
        shot(app, "04-drejtori-te-caktuarat", row)

        # 3) the inspector: "Kërkesat e mia", "Gjej nenin", "Krijo procesverbal"
        login(insp, inspector, "/inspektor")
        open_requests(insp)
        wait_request(insp, kerkesa_id)
        shot(insp, "05-inspektori-kerkesat-e-mia")
        request_row(insp, kerkesa_id).find_element(By.CSS_SELECTOR, "[data-testid=krijo-procesverbal]").click()
        insp.find("[data-testid=pa-nen-dialog]")
        shot(insp, "06-kujtesa-gjej-nenin-me-pare")
        insp.find("[data-testid=pa-nen-gjej]").click()
        dialog = insp.find("[data-testid=gjej-nenin-dialog][data-loaded=true]")
        dialog.find_element(By.CSS_SELECTOR, "[data-testid=neni-propozuar][data-nr='241'] [data-testid=neni-zgjidh]").click()
        shot(insp, "07-gjej-nenin")
        dialog.find_element(By.CSS_SELECTOR, "[data-testid=neni-propozuar][data-nr='241'] [data-testid=neni-zgjidh]").click()
        pick_article(insp)
        insp.wait(lambda d: request_row(insp, kerkesa_id).get_attribute("data-step") == "procesverbal", "no article")
        shot(insp, "08-kerkesat-e-mia-me-nenin")
        request_row(insp, kerkesa_id).find_element(By.CSS_SELECTOR, "[data-testid=krijo-procesverbal]").click()
        insp.wait(lambda d: "/procesverbal/" in d.current_url, "the procesverbal never opened")
        pv_id = int(insp.path.rsplit("/", 1)[1])
        insp.find("[data-testid=nenet-pv] li[data-nr='241']")
        shot(insp, "09-procesverbali-i-plotesuar-nga-kerkesa")
        shot(insp, "10-procesverbali-nenet", insp.find("[data-testid=nenet-pv]"))
        fill_procesverbal(insp, spec["subjekti"])
        confirm_procesverbal(insp)
        shot(insp, "11-procesverbali-i-konfirmuar")

        # 4) "Procesverbalet" → "Krijo vendim"
        insp.open("/inspektor/procesverbalet?tab=perfunduar")
        row = pv_row(insp, pv_id)
        shot(insp, "12-procesverbalet-krijo-vendim", row)
        row.find_element(By.CSS_SELECTOR, "[data-testid=gjenero-vendim]").click()
        dialog = insp.find("[data-testid=dialog-gjenero]")
        Select(dialog.find_element(By.ID, "gj-skenari")).select_by_value("A")
        shot(insp, "13-krijo-vendim-skenari")
        dialog.find_element(By.CSS_SELECTOR, "[data-testid=gjenero-po]").click()
        insp.wait(lambda d: "/vendim-gjobe/" in d.current_url, "the editor never opened")
        vendim_id = int(insp.path.rsplit("/", 1)[1])
        insp.find("[data-testid=vendim-form]")
        shot(insp, "14-vendimi-draft")
        for path, value in spec["fields"]:
            fill(insp, path, value)
        wait_saved(insp)
        assert field(insp, "shuma").get_attribute("value") == "100"
        issue(insp)
        shot(insp, "15-vendimi-i-leshuar")
        insp.open("/inspektor/vendimet?tab=leshuar")
        insp.find(f"[data-testid=vendim-rresht][data-id='{vendim_id}']")
        shot(insp, "16-inspektori-vendimet")

        # 6) the director: the finished work
        app.open("/drejtor/procesverbalet")
        pv_row(app, pv_id)
        shot(app, "17-drejtori-procesverbalet-e-perfunduara")
        app.open("/drejtor/vendimet")
        row = app.find(f"[data-testid=vendim-rresht][data-id='{vendim_id}']")
        shot(app, "18-drejtori-vendimet-e-perfunduara")
        row.find_element(By.CSS_SELECTOR, "[data-testid=printo-rresht]").click()
        app.wait(lambda d: d.find_element(By.CSS_SELECTOR, "[data-testid=printo]").is_enabled(), "the PDF did not load")
        shot(app, "19-drejtori-printo-vendimin")
        app.find("[data-testid=mbyll-pdf]").click()
        app.open("/drejtor/caktimi?tab=assigned")
        app.find(f"[data-testid=rast-caktuar][data-id='{kerkesa_id}']")
        shot(app, "20-drejtori-caktimi-pas")
    finally:
        insp.driver.quit()
