"""Screenshots of STEP 36 — opt-in, NOT part of the suite: every page of every role with the demo data
(scripts/seed_demo.py) at 1366×768, the pages with tables and the busiest ones also at phone width
(390×844), and the map in its dark theme. Run it once on the old frontend and once on the new one:

    set SCREENSHOTS_DIR=docs\\36-screenshots\\before
    set E2E_FRONTEND_DIR=<a worktree of the commit before STEP 36>\\frontend
    backend\\venv\\Scripts\\python.exe -m pytest test/e2e/screenshots_step36.py -q
    (then SCREENSHOTS_DIR=docs\\36-screenshots\\after without E2E_FRONTEND_DIR)

Next to the images, findings.json lists per page what sticks out of the screen (the same check as
test_step36_ui.py) and whether the page itself scrolls sideways.
"""

import json
import os
from pathlib import Path

import pytest

OUT = os.getenv("SCREENSHOTS_DIR")
pytestmark = pytest.mark.skipif(not OUT, reason="set SCREENSHOTS_DIR to take the screenshots")

from test_step36_ui import OVERFLOW, PAGES, demo_samples, seed, set_viewport, settle  # noqa: E402

DESKTOP = (1366, 768)
PHONE = (390, 844)
PHONE_PAGES = {
    "admin": ["/admin/perdoruesit", "/admin/audit", "/evidenca"],
    "drejtor": ["/drejtor", "/drejtor/caktimi", "/drejtor/pushimet", "/drejtor/pushimet/kalendari", "/evidenca",
                "/raporti", "/raportet", "REPORT", "/biseda", "/harta", "CASE", "DECISION"],
    "inspektor": ["/inspektor", "/inspektor/kerkesat", "/inspektor/raportet", "/biseda"],
}


@pytest.fixture(scope="module")
def demo(servers, seed_users):
    yield demo_samples()  # the same samples as the tests
    seed("--remove")


def name_of(role, path, size):
    slug = path.strip("/").replace("/", "-") or "kreu"
    return f"{role}--{slug}" + ("--telefoni" if size == PHONE else "")


def take(app, findings, role, page, size, demo):
    app.open(demo.get(page, page))
    settle(app)
    name = name_of(role, page.lower() if page.isupper() else page, size)
    app.driver.save_screenshot(str(Path(OUT) / f"{name}.png"))
    findings[name] = app.driver.execute_script(OVERFLOW)


def test_screenshots(app, seed_users, demo):
    Path(OUT).mkdir(parents=True, exist_ok=True)
    findings = {}
    try:
        for role in ("admin", "drejtor", "inspektor"):
            user = demo["inspector"] if role == "inspektor" else seed_users[role]
            set_viewport(app, *DESKTOP)
            app.login(user["email"], user["password"], expect_path=f"/{role}")
            for page in PAGES[role]:
                take(app, findings, role, page, DESKTOP, demo)
            for page in PHONE_PAGES[role]:
                set_viewport(app, *PHONE)
                take(app, findings, role, page, PHONE, demo)
            if role == "drejtor":  # the map's dark theme
                set_viewport(app, *DESKTOP)
                app.driver.execute_script("localStorage.setItem('harta.tema', 'dark')")
                take(app, findings, role, "/harta", DESKTOP, demo)
                os.replace(Path(OUT) / "drejtor--harta.png", Path(OUT) / "drejtor--harta-erret.png")
                app.driver.execute_script("localStorage.setItem('harta.tema', 'light')")
                take(app, findings, role, "/harta", DESKTOP, demo)
            set_viewport(app, *DESKTOP)
            app.logout()
    finally:
        app.driver.execute_cdp_cmd("Emulation.clearDeviceMetricsOverride", {})
        (Path(OUT) / "findings.json").write_text(json.dumps(findings, indent=1, ensure_ascii=False), encoding="utf-8")
