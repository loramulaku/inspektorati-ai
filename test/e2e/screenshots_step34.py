"""Screenshots and measurements of STEP 34 — opt-in, NOT part of the suite: every page of every
role (and the citizen pages) at 1366×768, plus a few on a phone (390×844). Run it once before the
layout change and once after, into two folders:

    set SCREENSHOTS_DIR=docs\\34-screenshots\\before      (then ...\\after)
    backend\\venv\\Scripts\\python.exe -m pytest test/e2e/screenshots_step34.py -q

Runs on the e2e test stack (test database, fictional people and cases). Next to the images it
writes measure.json: for each page the viewport height, the page's scroll height, the header
height, where the title ends and where the content starts (pixels from the top).
"""

import json
import os
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from selenium.webdriver.common.by import By

OUT = os.getenv("SCREENSHOTS_DIR")
pytestmark = pytest.mark.skipif(not OUT, reason="set SCREENSHOTS_DIR to take the screenshots")

from sqlalchemy import select  # noqa: E402

from app.db.models import BisedaMesazh, Perdorues, Pushim  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from screenshots_step31 import say  # noqa: E402

DESKTOP = (1366, 768)
PHONE = (390, 844)

MEASURE = """
const box = (el) => (el ? el.getBoundingClientRect() : null)
const h1 = document.querySelector('main h1') || document.querySelector('h1')
const header = document.querySelector('header')
const pageHeader = document.querySelector('[data-testid=page-header]')
const next = pageHeader ? pageHeader.nextElementSibling : null
const composer = document.querySelector('[data-testid=composer]')
return {
  viewport: window.innerHeight,
  scroll: document.scrollingElement.scrollHeight,
  header: header ? Math.round(box(header).height) : null,
  title_bottom: h1 ? Math.round(box(h1).bottom) : null,
  content_top: next ? Math.round(box(next).top) : null,
  composer_bottom: composer ? Math.round(box(composer).bottom) : null,
}
"""

STAFF = {
    "admin": ["/admin", "/admin/perdoruesit", "/admin/titujt", "/admin/kategorite", "/admin/audit",
              "/admin/baza-ligjore", "/admin/llojet-inspektimit", "/admin/arsyet-devijimit", "/admin/llojet-mostrave",
              "/admin/masat", "/evidenca", "/raporti", "/raportet", "/llojet-parashtreses"],
    "drejtor": ["/drejtor", "/drejtor/caktimi", "/drejtor/anuluara", "/drejtor/pushimet", "/drejtor/pushimet/kalendari",
                "/drejtor/inspektore", "/drejtor/baza-ligjore", "/harta/vendet-e-mesuara", "CASE", "/baza-ligjore",
                "/njoftimet", "/procesverbalet", "/biseda", "/harta", "/evidenca", "/raporti", "/raportet",
                "/llojet-parashtreses"],
    "inspektor": ["/inspektor", "/inspektor/kerkesat", "/inspektor/pushimet", "/inspektor/raportet", "CASE",
                  "/baza-ligjore", "/njoftimet", "/procesverbalet", "/biseda", "/harta"],
}
PUBLIC = ["/", "/kerkese", "/gjurmo", "/kycu"]
PHONE_PAGES = {"drejtor": ["/biseda", "/drejtor/caktimi", "CASE"], "inspektor": ["/inspektor/kerkesat"]}


def viewport(app, size):
    width, height = size
    app.driver.execute_cdp_cmd("Emulation.setDeviceMetricsOverride",
                               {"width": width, "height": height, "deviceScaleFactor": 1, "mobile": width < 600})


def settle(app):
    """Wait for the page: a heading, no loading text, the map's tiles (best effort, never fails)."""
    deadline = time.time() + 15
    while time.time() < deadline:
        body = app.driver.find_element(By.TAG_NAME, "body").text
        mapped = app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=map-page]")
        map_ready = not mapped or mapped[0].get_attribute("data-loaded") == "true"
        if app.driver.find_elements(By.TAG_NAME, "h1") and "Duke u ngarkuar" not in body and map_ready:
            break
        time.sleep(0.3)
    time.sleep(1.0)


def name_of(role, path):
    slug = path.strip("/").replace("/", "-") or "kreu"
    return f"{role}--{slug}"


def take(app, results, role, path, size, case_path):
    url = case_path if path == "CASE" else path
    app.open(url)
    settle(app)
    name = name_of(role, "rasti" if path == "CASE" else path) + ("--telefoni" if size == PHONE else "")
    Path(OUT).mkdir(parents=True, exist_ok=True)
    app.driver.save_screenshot(str(Path(OUT) / f"{name}.png"))
    results[name] = {"path": url, **app.driver.execute_script(MEASURE)}


def seed(api, seed_users):
    """Fictional cases (three for the inspector), a leave and a few chat messages."""
    inspector, director = seed_users["inspektor"], seed_users["drejtor"]
    with SessionLocal() as db:
        inspector_id = db.scalar(select(Perdorues.id).where(Perdorues.email == inspector["email"]))
    texts = [
        ("Pusetat e kanalizimit rrjedhin në rrugën Dëshmorët e Kombit.", "rruga Dëshmorët e Kombit"),
        ("Mbeturina të hedhura pranë shkollës fillore në Pantinë.", "Pantinë"),
        ("Gropë e thellë në rrugë, rrezik për fëmijët.", "rruga Adem Jashari"),
        ("Ndriçimi publik nuk punon prej një jave.", "Lagjja e re"),
        ("Kafshë endacake pranë tregut të gjelbër.", "Tregu i gjelbër"),
    ]
    ids = [api.create_kerkesa(text, lokacioni) for text, lokacioni in texts]
    for kerkesa_id in ids[:3]:
        api.assign(kerkesa_id, seed_users, inspector_id=inspector_id)
    with SessionLocal() as db:
        db.add(Pushim(inspektori_id=inspector_id, lloji="vjetor", data_fillimit=date.today() + timedelta(days=3),
                      data_parashikuar_kthimit=date.today() + timedelta(days=8)))
        db.commit()
    yesterday = datetime.now().replace(hour=15, minute=0, second=0, microsecond=0) - timedelta(days=1)
    pinned = say(api, director, "Të hënën në ora 9:00 mbledhje e përgjithshme e drejtorisë.")
    api._call("POST", f"/biseda/mesazhet/{pinned['id']}/ngulur", token=api.token(director))
    for index, (who, text) in enumerate([
        (inspector, "E kuptova, do ta sjell raportin e plotë."),
        (director, "Faleminderit. Ju lutem kontrolloni edhe rastet e reja të kësaj jave."),
        (inspector, "Po, sot pas orës 12:00 shkoj në terren."),
        (director, "Mirë. Më njoftoni kur të përfundoni."),
    ] * 3):
        message = say(api, who, text)
        with SessionLocal() as db:
            db.get(BisedaMesazh, message["id"]).created_at = yesterday + timedelta(minutes=5 * index)
            db.commit()
    return ids[0]


def test_screenshots(app, api, seed_users):
    case_id = seed(api, seed_users)
    case_path = f"/kerkesat/{case_id}/kategorizim"
    results = {}

    viewport(app, DESKTOP)
    for path in PUBLIC:
        take(app, results, "qytetari", path, DESKTOP, case_path)

    for role, pages in STAFF.items():
        user = seed_users[role]
        viewport(app, DESKTOP)
        app.login(user["email"], user["password"])
        app.wait(lambda d: "/kycu" not in d.current_url, "login")
        for path in pages:
            take(app, results, role, path, DESKTOP, case_path)
        for path in PHONE_PAGES.get(role, []):
            viewport(app, PHONE)
            take(app, results, role, path, PHONE, case_path)
        viewport(app, DESKTOP)
        app.driver.delete_all_cookies()
        app.driver.execute_cdp_cmd("Network.clearBrowserCookies", {})
        app.driver.execute_script("window.localStorage.clear()")

    (Path(OUT) / "measure.json").write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding="utf-8")
