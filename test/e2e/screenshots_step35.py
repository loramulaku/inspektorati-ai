"""Screenshots of STEP 35 — opt-in, NOT part of the suite: for each scenario (A, B, C, D) of the fine
decision, the editor (the form and the live preview) and both printed pages (the print media, exactly
what "Printo" sends to the printer), plus the button on the procesverbal, the list and the admin
template page.

Runs on the e2e test stack (test database, the fake Gemini, fictional people). Skipped unless
SCREENSHOTS_DIR is set:

    set SCREENSHOTS_DIR=docs\\35-screenshots
    backend\\venv\\Scripts\\python.exe -m pytest test/e2e/screenshots_step35.py -q
"""

import os
import time
from datetime import date, timedelta
from pathlib import Path

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select

from test_vendim_gjobe_spec_ui import capture
from test_vendim_gjobe_ui import confirmed_procesverbal, field, fill, generate, issue

OUT = os.getenv("SCREENSHOTS_DIR")
pytestmark = pytest.mark.skipif(not OUT, reason="set SCREENSHOTS_DIR to take the screenshots")

FIELDS = {
    "A": [("shuma", "100"), ("pala.nr_personal", "1006543229"), ("pala.vendbanimi", "Vushtrri"), ("nr_fatures", "1201")],
    "B": [("pala.forma", "SHPK"), ("pala.nrb", "811000111"), ("pala.adresa_selise", "Rr. Adem Jashari"),
          ("automjeti.lloji", "Kamion"), ("automjeti.marka", "MAN"), ("automjeti.ngjyra", "e bardhë"),
          ("automjeti.vin", "WMAN18ZZ0XY123456"), ("automjeti.targat", "01-456-KS")],
    "C": [("pala.vendbanimi", "Pantinë"), ("automjeti.lloji", "Veturë"), ("automjeti.marka", "VW Golf"),
          ("automjeti.ngjyra", "e zezë"), ("automjeti.targat", "01-123-AB"), ("automjeti.vin", "WVWZZZ1JZXW000001"),
          ("automjeti.regjistrim_deri", "2027-03-15")],
    "D": [("pala.forma", "SHPK"), ("pala.nrb", "811234567"), ("pala.rruga", "Dëshmorët"), ("pala.seli", "Vushtrri"),
          ("pala.nr_personal", "1006543229"), ("pala.urdhresa", "largimin e mallrave nga trotuari"),
          ("d_pershkrimi", "mallrat janë larguar vetëm pjesërisht"), ("pv_meparshem_nr", "PV-2026-0002"),
          ("pv_meparshem_data", (date.today() - timedelta(days=20)).isoformat())],
}


def shot(app, name, wait=0.8):
    time.sleep(wait)
    path = Path(OUT) / f"{name}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    app.driver.save_screenshot(str(path))


def printed_pages(app, prefix):
    """The print media (as "Printo" prints it): each Letter page saved on its own."""
    app.driver.execute_cdp_cmd("Emulation.setEmulatedMedia", {"media": "print"})
    try:
        time.sleep(0.6)
        pages = app.driver.find_elements(By.CSS_SELECTOR, ".vendim-print .vendim-faqe")
        assert len(pages) == 2, len(pages)
        for number, page in enumerate(pages, start=1):
            capture(app.driver, page, Path(OUT) / f"{prefix}-faqja-{number}.png")
    finally:
        app.driver.execute_cdp_cmd("Emulation.setEmulatedMedia", {"media": ""})


def test_screenshots(app, api, seed_users):
    app.driver.set_window_size(1600, 1100)
    for index, scenario in enumerate("ABCD", start=1):
        subject = "Transporti Dardania" if scenario == "B" else "Kafe Bar Dardania"
        inspector, _, pv_id = confirmed_procesverbal(api, seed_users, subjekti=subject)
        app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
        if scenario == "A":
            app.open(f"/procesverbal/{pv_id}")
            app.find("[data-testid=gjenero-vendim]")
            shot(app, "00-butoni-ne-procesverbal")
        generate(app, pv_id, scenario)
        shot(app, f"{index:02d}{scenario.lower()}-editori-draft")
        if scenario == "D":
            Select(field(app, "d_veprimi")).select_by_value("pjeserisht")
        for path, value in FIELDS[scenario]:
            fill(app, path, value)
        issue(app)
        app.driver.execute_script("window.scrollTo(0, 0)")
        shot(app, f"{index:02d}{scenario.lower()}-editori-leshuar")
        printed_pages(app, f"{index:02d}{scenario.lower()}")
        app.logout()

    director = seed_users["drejtor"]
    app.login(director["email"], director["password"], expect_path="/drejtor")
    app.open("/vendimet-gjobe")
    app.find("[data-testid=vendimet-gjobe] li")
    shot(app, "05-lista-drejtori")
    app.logout()
    admin = seed_users["admin"]
    app.login(admin["email"], admin["password"], expect_path="/admin")
    app.open("/admin/shablloni-vendimit")
    app.find("[data-testid=shablloni]")
    shot(app, "06-shablloni-admin")
