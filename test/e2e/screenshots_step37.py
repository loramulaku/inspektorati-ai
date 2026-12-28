"""Screenshots of STEP 37 — opt-in, NOT part of the suite: the app with the demo data at every size, in the
light and the dark theme and in the three languages, into docs/37-screenshots:

    set SCREENSHOTS_DIR=docs\\37-screenshots
    backend\\venv\\Scripts\\python.exe -m pytest test/e2e/screenshots_step37.py -q

- every page of every role (and the citizen pages) at 1366×768, light and dark (folders drita/ and erret/);
- the busiest pages at 1920×1080, on a tablet (820×1180) and on a phone (390×844) (madhesite/);
- a few pages in English and Serbian (gjuhet/).

Next to the images, findings.json lists per screenshot what sticks out of the screen (as in test_step36_ui),
whether the page scrolls sideways, a raw translation key or "{{" left in the text, and the generic error.
"""

import json
import os
from pathlib import Path

import pytest

OUT = os.getenv("SCREENSHOTS_DIR")
pytestmark = pytest.mark.skipif(not OUT, reason="set SCREENSHOTS_DIR to take the screenshots")

from test_step36_ui import OVERFLOW, PAGES, demo_samples, seed, set_viewport, settle  # noqa: E402

DESKTOP = (1366, 768)
SIZES = {"1920": (1920, 1080), "tablet": (820, 1180), "telefoni": (390, 844)}
PUBLIC = ["/", "/kerkese", "/gjurmo", "/kycu"]
BUSY = {
    "qytetari": ["/", "/kerkese"],
    "admin": ["/admin", "/admin/perdoruesit", "/admin/audit"],
    "drejtor": ["/drejtor", "/drejtor/caktimi", "/biseda", "/harta", "/evidenca", "CASE", "PV", "DECISION"],
    "inspektor": ["/inspektor", "/inspektor/kerkesat"],
}
LANGUAGES = {"qytetari": ["/kerkese"], "drejtor": ["/drejtor", "/drejtor/caktimi", "DECISION", "/biseda"],
             "inspektor": ["/inspektor/kerkesat"]}
# a translation key left in the text: two or more dot-separated lowercase words with no space, e.g. "nav.back"
RAW_KEY = r"return [...document.body.innerText.matchAll(/(?<![\w@/.-])[a-z]+(?:\.[a-zA-Z_]+){1,3}(?![\w@/.-])/g)]" \
          r".map((m) => m[0]).filter((k) => !/\.(pdf|xlsx|jpg|png|com|net|org)$/.test(k)).slice(0, 5)"


@pytest.fixture(scope="module")
def demo(servers, seed_users):
    yield demo_samples()
    seed("--remove")


def slug(page):
    if page.isupper():
        return page.lower()
    return page.strip("/").replace("/", "-") or "kreu"


def look(app, theme="light", language="sq"):
    app.driver.execute_script("localStorage.setItem('tema', arguments[0]); localStorage.setItem('gjuha', arguments[1])",
                              theme, language)


def take(app, findings, folder, name, path):
    app.open(path)
    settle(app)
    target = Path(OUT) / folder
    target.mkdir(parents=True, exist_ok=True)
    app.driver.save_screenshot(str(target / f"{name}.png"))
    found = app.driver.execute_script(OVERFLOW)
    found["keys"] = app.driver.execute_script(RAW_KEY)
    findings[f"{folder}/{name}"] = found


def shoot(app, findings, role, pages, demo):
    for page in pages:
        path = demo.get(page, page)
        for theme, folder in (("light", "drita"), ("dark", "erret")):
            set_viewport(app, *DESKTOP)
            look(app, theme)
            take(app, findings, folder, f"{role}--{slug(page)}", path)
    look(app)
    for page in BUSY.get(role, []):
        for size, (width, height) in SIZES.items():
            set_viewport(app, width, height)
            take(app, findings, "madhesite", f"{role}--{slug(page)}--{size}", demo.get(page, page))
    set_viewport(app, *DESKTOP)
    for page in LANGUAGES.get(role, []):
        for language in ("en", "sr"):
            look(app, language=language)
            take(app, findings, "gjuhet", f"{role}--{slug(page)}--{language}", demo.get(page, page))
    look(app)


def test_screenshots(app, seed_users, demo):
    Path(OUT).mkdir(parents=True, exist_ok=True)
    findings = {}
    try:
        app.open("/")
        shoot(app, findings, "qytetari", PUBLIC, demo)
        for role in ("admin", "drejtor", "inspektor"):
            user = demo["inspector"] if role == "inspektor" else seed_users[role]
            set_viewport(app, *DESKTOP)
            look(app)
            app.login(user["email"], user["password"], expect_path=f"/{role}")
            shoot(app, findings, role, PAGES[role], demo)
            set_viewport(app, *DESKTOP)
            app.open(f"/{role}")  # in Albanian again (shoot ends on another language), outside the decision view
            settle(app)
            app.logout()
    finally:
        app.driver.execute_cdp_cmd("Emulation.clearDeviceMetricsOverride", {})
        (Path(OUT) / "findings.json").write_text(json.dumps(findings, indent=1, ensure_ascii=False), encoding="utf-8")
    problems = {name: f for name, f in findings.items()
                if f["page"] > 1 or f["out"] or f["squeezed"] or f["text"] or f["generic"] or f["keys"]}
    print(json.dumps(problems, indent=1, ensure_ascii=False))
