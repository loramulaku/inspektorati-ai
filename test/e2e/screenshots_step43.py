"""Screenshots of STEP 43 — opt-in, NOT part of the suite: the procesverbal's "Lloji dhe miratimi" box with its
"Rrethanat e inspektimit", before and after, on the tests' own database (never the real one):

    set SCREENSHOTS_DIR=docs\\43-screenshots\\pas
    backend\\venv\\Scripts\\python.exe -m pytest test/e2e/screenshots_step43.py -q
"""

import os
import time
from pathlib import Path

import pytest
from selenium.webdriver.common.by import By

OUT = os.getenv("SCREENSHOTS_DIR")
pytestmark = pytest.mark.skipif(not OUT, reason="set SCREENSHOTS_DIR to take the screenshots")

from test_vendim_gjobe_ui import confirmed_procesverbal  # noqa: E402


def box_shot(app, name, theme="light"):
    app.driver.execute_script("localStorage.setItem('tema', arguments[0])", theme)
    app.driver.refresh()
    box = app.find("[data-testid=seksioni-lloji]")
    app.wait(lambda d: "Duke u ngarkuar" not in d.find_element(By.TAG_NAME, "body").text)
    app.driver.execute_script("arguments[0].scrollIntoView({block: 'start'}); window.scrollBy(0, -90)", box)
    time.sleep(0.6)
    folder = Path(OUT)
    folder.mkdir(parents=True, exist_ok=True)
    box.screenshot(str(folder / f"{name}.png"))


def test_section_3(app, api, seed_users):
    inspector, _, pv_id = confirmed_procesverbal(api, seed_users, confirm=False, emri="Rrethana")
    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
    app.driver.set_window_size(1366, 1000)
    app.open(f"/procesverbal/{pv_id}")
    box_shot(app, "1-jo-e-cela")
    refused = app.driver.find_elements(By.CSS_SELECTOR, "#pv-pranimi_refuzuar button[data-value='true']")
    if refused:
        app.driver.execute_script("arguments[0].scrollIntoView({block: 'center'})", refused[0])
        refused[0].click()
        time.sleep(1.5)
    box_shot(app, "2-po-me-arsye")
    box_shot(app, "3-erret", theme="dark")
    app.driver.set_window_size(500, 900)
    box_shot(app, "4-telefon")
    app.driver.execute_script("localStorage.setItem('tema', 'light')")
