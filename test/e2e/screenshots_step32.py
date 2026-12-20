"""Screenshots of STEP 32 — opt-in, NOT part of the suite: "Harta e ankesave" (desktop + phone, the
layers, the details, dark mode), the citizen's picker, "Pa vendndodhje", the case mini-map and the
printed page.

Runs on the e2e test stack (test database, fictional cases, removed afterwards). Skipped unless
SCREENSHOTS_DIR is set:

    set SCREENSHOTS_DIR=docs\\32-screenshots
    backend\\venv\\Scripts\\python.exe -m pytest test/e2e/screenshots_step32.py -q

The browser reaches nothing but this computer (see conftest.py): the map is fully local.
"""

import os
import random
import time
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from selenium.webdriver.common.action_chains import ActionChains
from sqlalchemy import delete, select

from app.db.models import Kategori, Kerkese, Lokacion
from app.db.session import SessionLocal
from test_harta_ui import TOWN, VILLAGES, hover, jump, layer, map_settled, submit

OUT = os.getenv("SCREENSHOTS_DIR")
pytestmark = pytest.mark.skipif(not OUT, reason="set SCREENSHOTS_DIR to take the screenshots")

SUBCATEGORIES = ["Ujë & Kanalizim", "Mbeturina & Pastërti", "Rrugë & Trotuar / Gërmime", "Gjelbërim & Parqe",
                 "Kafshë & Qarkullim", "Parkim", "Transport publik", "Reklama & Dekor", "Varreza", "Ngrohje qendrore",
                 "Ndriçim publik", "Tregje", "Të tjera"]
STATUSES = ["e_re"] * 3 + ["per_caktim"] * 2 + ["caktuar", "ne_terren", "procesverbal", "vendim_propozuar"] * 2 + \
    ["mbyllur"] * 4 + ["anuluar"]


def shot(app, name, wait=0.8):
    time.sleep(wait)
    path = Path(OUT) / f"{name}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    app.driver.save_screenshot(str(path))


def click(app, css):
    app.find(css).click()


@pytest.fixture
def fictional_cases(api):
    """About 180 fictional cases: most in the town, the rest in the villages, some approximate and
    a few without a location; all removed afterwards."""
    rng = random.Random(32)
    template_id, _ = submit(api, point=TOWN)
    inspectors = [api.create_user("inspektor", emri=name) for name in ("Vjollca", "Driton", "Arta")]
    names = [n for n in VILLAGES if n != "Vushtrri"]
    created = []
    with SessionLocal() as db:
        template = db.get(Kerkese, template_id)
        columns = [c.key for c in Kerkese.__table__.columns if c.key not in ("id", "numri_gjurmimit", "lokacion_id")]
        categories = {c.emri: c.id for c in db.scalars(select(Kategori))}
        for i in range(180):
            in_town = rng.random() < 0.55
            village = VILLAGES["Vushtrri" if in_town else rng.choice(names)]
            spread = 0.011 if in_town else 0.006
            lng = village["qendra"][0] + rng.uniform(-spread, spread)
            lat = village["qendra"][1] + rng.uniform(-spread * 0.7, spread * 0.7)
            unlocated = i % 45 == 7
            approximate = not unlocated and rng.random() < 0.18
            if approximate:
                lng, lat = village["qendra"]
            lokacion = Lokacion(pershkrimi="te ura e vjetër" if unlocated else village["emri"],
                                latitude=None if unlocated else round(lat, 6), longitude=None if unlocated else round(lng, 6),
                                saktesia="pa_vendndodhje" if unlocated else ("e_perafert" if approximate else "e_sakte"),
                                vendbanimi=None if unlocated else village["emri"])
            db.add(lokacion)
            db.flush()
            status = rng.choice(STATUSES)
            kerkese = Kerkese(**{c: getattr(template, c) for c in columns}, numri_gjurmimit=f"VU-2026-{1000 + i:04d}",
                              lokacion_id=lokacion.id)
            kerkese.status = status
            kerkese.kategori_id = categories[rng.choice(SUBCATEGORIES)]
            kerkese.inspektori_id = None if status in ("e_re", "per_caktim") else rng.choice(inspectors)["id"]
            kerkese.created_at = datetime.now() - timedelta(days=rng.randint(0, 175), hours=rng.randint(0, 23))
            db.add(kerkese)
            db.flush()
            created.append((kerkese.id, lokacion.id, unlocated))
        db.commit()
    yield created
    with SessionLocal() as db:
        db.execute(delete(Kerkese).where(Kerkese.id.in_([k for k, _, _ in created])))
        db.execute(delete(Lokacion).where(Lokacion.id.in_([lok for _, lok, _ in created])))
        db.commit()


def open_map(app, user, panel):
    app.login(user["email"], user["password"], expect_path=panel)
    app.driver.execute_script("['harta.shtresa', 'harta.tema', 'harta.filtrat'].forEach((k) => localStorage.removeItem(k))")
    app.open("/harta")
    app.find("[data-testid=map-page][data-loaded=true]")
    map_settled(app)


def test_screenshots(app, api, seed_users, fictional_cases):
    open_map(app, seed_users["drejtor"], "/drejtor")
    shot(app, "01-harta-desktop", wait=1.2)
    click(app, "[data-testid=filters-open]")
    map_settled(app)
    shot(app, "02-filtrat", wait=1.0)
    click(app, "[data-testid=filters-close]")

    jump(app, 20.985, 42.815, 11.6)
    layer(app, "grumbuj")
    shot(app, "03-grumbuj")
    layer(app, "nxehtesia")
    shot(app, "04-nxehtesia")
    layer(app, "fshatrat")
    hover(app, *VILLAGES["Pantinë"]["qendra"])
    shot(app, "05-fshatrat")

    layer(app, "pikat")
    jump(app, *TOWN, 14.2)
    rows = app.driver.find_elements("css selector", "[data-testid=case-row]")
    rows[min(2, len(rows) - 1)].click()
    map_settled(app)
    shot(app, "06-detajet", wait=1.4)
    click(app, "[data-testid=theme]")
    map_settled(app)
    shot(app, "07-e-erret", wait=1.2)
    click(app, "[data-testid=theme]")
    map_settled(app)
    click(app, "[data-testid=drawer-close]")

    click(app, "[data-testid=unlocated-pill]")
    app.find("[data-testid=unlocated-item]")
    shot(app, "08-pa-vendndodhje")
    app.find("[data-testid=unlocated-place]").click()
    canvas = app.find("[data-testid=map] canvas")
    ActionChains(app.driver).move_to_element_with_offset(canvas, 40, 30).click().perform()
    shot(app, "09-vendosja", wait=1.0)
    click(app, "[data-testid=placement-cancel]")

    # the printed page (the browser's print media)
    app.driver.execute_script("window.print = () => {}")
    click(app, "[data-testid=print]")
    app.find("[data-testid=print-image]")
    app.driver.execute_cdp_cmd("Emulation.setEmulatedMedia", {"media": "print"})
    shot(app, "10-printimi", wait=1.0)
    app.driver.execute_cdp_cmd("Emulation.setEmulatedMedia", {"media": ""})

    case_id = next(k for k, _, unlocated in fictional_cases if not unlocated)
    app.open(f"/kerkesat/{case_id}/kategorizim")
    app.find("[data-testid=mini-map] [data-testid=map]")
    map_settled(app)
    app.driver.execute_script("document.querySelector('[data-testid=mini-map]').scrollIntoView({block: 'center'})")
    shot(app, "11-rasti-mini-harta", wait=1.0)

    app.driver.set_window_size(390, 844)
    app.open("/harta")
    app.find("[data-testid=map-page][data-loaded=true]")
    map_settled(app)
    shot(app, "12-telefoni", wait=1.2)
    click(app, "[data-testid=open-filters]")
    shot(app, "13-telefoni-filtrat")
    click(app, "[data-testid=sheet-close]")
    click(app, "[data-testid=open-list]")
    rows = app.driver.find_elements("css selector", "[data-testid=sheet-list] [data-testid=case-row]")
    rows[0].click()
    map_settled(app)
    shot(app, "14-telefoni-detajet", wait=1.4)

    # the citizen's picker: phone, then desktop with the search and the preview on the form
    app.driver.execute_script("localStorage.clear()")
    app.open("/kerkese")
    click(app, "[data-testid=map-pick-open]")
    app.find("[data-testid=picker]")
    map_settled(app)
    shot(app, "15-zgjedhesi-telefoni", wait=1.0)
    app.driver.set_window_size(1440, 1024)
    time.sleep(0.6)
    app.type("[data-testid=picker-search]", "adem jashari")
    app.find("[data-testid=picker-results]")
    shot(app, "16-zgjedhesi-kerkimi", wait=0.4)
    app.find("[data-testid=picker-results] button").click()
    map_settled(app)
    shot(app, "17-zgjedhesi", wait=1.2)
    click(app, "[data-testid=picker-confirm]")
    app.find("[data-testid=picker-preview] [data-testid=map]")
    map_settled(app)
    app.driver.execute_script("document.querySelector('[data-testid=map-pick]').scrollIntoView({block: 'center'})")
    shot(app, "18-formulari-pamja", wait=1.2)
