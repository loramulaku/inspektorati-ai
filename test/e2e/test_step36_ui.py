"""Selenium (STEP 36): the chat's link and a failed send; the app with the demo data (scripts/seed_demo.py).

- the chat: when its socket drops it says "Po rilidhet…" and reconnects by itself, a message from a second
  browser arrives in real time afterwards; a message that cannot be sent shows the reason and
  "Provo përsëri", keeps the text, and sends it on retry (never fails silently);
- with the demo data in the test database (seeded once for this module, then removed with --remove):
  the map loads every layer as the director and as an inspector; the tables have the shared style
  (header, row lines, zebra, numbers on the right, their own horizontal scroll on a phone); every page of
  every role at 1366×768 and at phone width loads without a page-wide horizontal scroll, without content
  sticking out of the screen and without an unfilled "{{…}}" text.
"""

import os
import subprocess
import sys
import time
from datetime import date

import pytest
from selenium.webdriver.common.by import By
from sqlalchemy import select

from app.db.models import DemoRresht, Kerkese, Perdorues, Procesverbal, Raport, RaportRresht, VendimGjobe
from app.db.session import SessionLocal
from conftest import App, _new_driver
from helpers import BACKEND_DIR, TEST_DB_NAME
from test_biseda_ui import message_with, open_chat, post_message, tag
from test_harta_ui import layer, map_settled, run, visible

# every chat socket the page opens, and a switch that makes the next ones fail (nothing listens on port 9);
# Vite's own socket is left alone (closing it would reload the page)
SOCKETS = """
window.__sockets = [];
window.__blockWs = false;
const NativeWebSocket = window.WebSocket;
window.WebSocket = class extends NativeWebSocket {
  constructor(url, protocols) {
    const chat = String(url).includes('/biseda/ws');
    super(chat && window.__blockWs ? 'ws://127.0.0.1:9/' : url, protocols);
    if (chat) window.__sockets.push(this);
  }
};
"""
DEMO_PASSWORD = "Demo-Vushtrri-2026"


def link_state(app):
    return app.find("[data-testid=connection]").get_attribute("data-state")


# --- the chat's link -----------------------------------------------------------------------------------------

def test_the_chat_reconnects_by_itself_and_says_so_meanwhile(app, api, seed_users):
    app.driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source": SOCKETS})
    open_chat(app, seed_users["drejtor"], "/drejtor")
    assert link_state(app) == "live"
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=reconnecting]")

    # the link drops and cannot come back for a while
    app.driver.execute_script("window.__blockWs = true; window.__sockets.forEach((s) => s.close())")
    note = app.find("[data-testid=reconnecting]")
    assert note.text == "Po rilidhet…" and note.get_attribute("role") == "status"
    assert link_state(app) == "reconnecting"
    app.wait(lambda d: d.execute_script("return window.__sockets.length") >= 4, "it did not try again", timeout=10)
    assert link_state(app) == "reconnecting"
    # meanwhile the page still polls: a message from someone else is shown
    word = tag()
    post_message(api, seed_users["inspektor"], f"Gjatë shkëputjes {word}")
    message_with(app, word)

    # the link is back: live again, without a reload, and messages arrive in real time
    app.driver.execute_script("window.__blockWs = false")
    app.wait(lambda d: link_state(app) == "live", "it never reconnected", timeout=40)
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=reconnecting]")
    other = App(_new_driver(), app.base)
    try:
        open_chat(other, seed_users["inspektor"], "/inspektor")
        word = tag()
        other.find("[data-testid=composer]").send_keys(f"Pas rilidhjes {word}")
        other.find("[data-testid=send]").click()
        started = time.time()
        message_with(app, word)
        assert time.time() - started < 5  # the socket, not the 15 s polling
    finally:
        other.driver.quit()


def test_a_message_that_cannot_be_sent_says_why_keeps_the_text_and_retries(app, seed_users):
    open_chat(app, seed_users["inspektor"], "/inspektor")
    app.driver.execute_cdp_cmd("Network.enable", {})
    app.driver.execute_cdp_cmd("Network.setBlockedURLs", {"urls": ["*/biseda/mesazhet"]})
    word = tag()
    composer = app.find("[data-testid=composer]")
    composer.send_keys(f"Mesazh që pret {word}")
    app.find("[data-testid=send]").click()
    error = app.find("[data-testid=send-error]")
    assert error.text.startswith("Mesazhi nuk u dërgua")
    assert composer.get_attribute("value") == f"Mesazh që pret {word}"
    assert not app.driver.find_elements(By.XPATH, f"//*[@data-testid='chat-message'][contains(., '{word}')]")

    app.driver.execute_cdp_cmd("Network.setBlockedURLs", {"urls": []})
    app.find("[data-testid=send-retry]").click()
    message_with(app, word)
    app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, "[data-testid=send-error]"), "the error stayed")
    assert composer.get_attribute("value") == ""
    assert len(app.driver.find_elements(By.XPATH, f"//*[@data-testid='chat-message'][contains(., '{word}')]")) == 1


# --- a slow report (the AI wording on the real key) ---------------------------------------------------------

# the browser holds the consolidated report's request for 2.5 s (the AI may take that long and longer)
SLOW = """
const open = XMLHttpRequest.prototype.open, send = XMLHttpRequest.prototype.send;
XMLHttpRequest.prototype.open = function (method, url, ...rest) { this.__url = String(url); return open.call(this, method, url, ...rest) };
XMLHttpRequest.prototype.send = function (...args) {
  if (this.__url.includes('/raportet/drejtoria')) { setTimeout(() => send.apply(this, args), 2500); return }
  return send.apply(this, args);
};
"""


def test_a_report_that_takes_long_says_it_is_being_prepared(app, seed_users):
    """Found on the real setup: the consolidated report took over 30 s and the button only turned grey."""
    app.driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source": SLOW})
    director = seed_users["drejtor"]
    app.login(director["email"], director["password"], expect_path="/drejtor")
    app.open(f"/raportet?lloji=gjashtemujor&data={date.today().year}-01-15")
    button = app.find("[data-testid=gjenero-konsoliduar]")
    button.click()
    status = app.find("[data-testid=duke-gjeneruar]")
    assert status.get_attribute("role") == "status" and "Mund të zgjasë" in status.text
    assert app.find("[data-testid=gjenero-konsoliduar]").text == "Duke gjeneruar…"
    app.wait(lambda d: "/raportet/" in d.current_url and "lloji=" not in d.current_url, "the report never opened")
    app.find("[data-testid=raporti]")


# --- the app with the demo data ------------------------------------------------------------------------------

def seed(*args):
    result = subprocess.run([sys.executable, "scripts/seed_demo.py", *args], cwd=BACKEND_DIR,
                            env={**os.environ, "DB_NAME": TEST_DB_NAME, "PYTHONIOENCODING": "utf-8"},
                            capture_output=True, text=True, encoding="utf-8", timeout=900)
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout


def demo_samples():
    """Seed the demo data; returns a demo inspector's login and the paths of a few demo pages."""
    seed()
    with SessionLocal() as db:
        ids = lambda table: select(DemoRresht.rresht_id).where(DemoRresht.tabela == table)  # noqa: E731
        inspector = db.scalars(select(Perdorues).where(Perdorues.id.in_(ids("perdoruesit")))
                               .order_by(Perdorues.id)).first()
        case = db.scalar(select(Kerkese.id).where(Kerkese.id.in_(ids("kerkesat")), Kerkese.status == "procesverbal")
                         .order_by(Kerkese.id))
        sample = {
            "inspector": {"email": inspector.email, "password": DEMO_PASSWORD, "id": inspector.id},
            "CASE": f"/kerkesat/{case}/kategorizim",
            "PV": f"/procesverbal/{db.scalar(select(Procesverbal.id).where(Procesverbal.status == 'perfunduar'))}",
            "REPORT": f"/raportet/{db.scalar(select(Raport.id).where(Raport.lloji == 'javor', Raport.status == 'pranuar', Raport.id.in_(select(RaportRresht.raport_id))).order_by(Raport.id.desc()))}",
            "DECISION": f"/vendim-gjobe/{db.scalar(select(VendimGjobe.id).where(VendimGjobe.statusi == 'leshuar'))}",
        }
    return sample


@pytest.fixture(scope="module")
def demo(servers, seed_users):
    """The demo data in the test database for this module's tests; removed afterwards (--remove)."""
    yield demo_samples()
    output = seed("--remove")
    assert "Removed" in output and "kept" not in output, output


def test_the_map_loads_every_layer_with_the_demo_data(app, seed_users, demo):
    for user, panel in ((seed_users["drejtor"], "/drejtor"), (demo["inspector"], "/inspektor")):
        app.login(user["email"], user["password"], expect_path=panel)
        app.driver.execute_script("['harta.shtresa', 'harta.tema', 'harta.filtrat'].forEach((k) => localStorage.removeItem(k))")
        app.open("/harta")
        app.find("[data-testid=map-page][data-loaded=true]")
        map_settled(app)
        assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=map-error], [data-testid=list-error]")
        assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=map-page] [aria-busy=true]")
        # STEP 37: the map starts at the municipality building (zoom 14) and the counts are of the cases in
        # view; the whole municipality in view shows them all
        run(app, "map.jumpTo({zoom: 10})")
        map_settled(app)
        least = 40 if panel == "/drejtor" else 3
        app.wait(lambda d: int(d.find_element(By.CSS_SELECTOR, "[data-testid=kpi-total]").text.split()[0]) > least,
                 f"{panel}: fewer than {least} cases in view of the whole municipality")
        assert app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=case-row]"), panel
        drawn = run(app, "return map.querySourceFeatures('rastet').length + map.querySourceFeatures('rastet-grumbuj').length")
        assert drawn > 0
        for key, layer_id in (("grumbuj", "grumbuj-pika"), ("nxehtesia", "nxehtesia"), ("pikat", "rastet")):
            layer(app, key)
            assert visible(app, layer_id), key
        layer(app, "fshatrat")
        assert run(app, "return map.querySourceFeatures('fshatrat').length") > 10
        layer(app, "fshatrat")
        app.logout()


TABLE_STYLE = """
const table = document.querySelector(arguments[0]);
const th = table.querySelector('thead th');
const rows = [...table.querySelectorAll('tbody tr')].filter((r) => !r.classList.contains('total'));
const cell = (r) => getComputedStyle(r.querySelector('td'));
const num = table.querySelector('td.num');
const frame = table.parentElement;
return {
  cls: table.className,
  head: getComputedStyle(th).backgroundColor,
  headLine: getComputedStyle(th).borderBottomWidth,
  odd: getComputedStyle(rows[0]).backgroundColor,
  even: getComputedStyle(rows[1]).backgroundColor,
  cellBg: cell(rows[0]).backgroundColor,
  line: cell(rows[0]).borderBottomWidth,
  headWrap: getComputedStyle(th).whiteSpace,
  num: num ? getComputedStyle(num).textAlign : null,
  frameScroll: getComputedStyle(frame).overflowX,
  framed: frame.scrollWidth > frame.clientWidth,
  page: document.scrollingElement.scrollWidth - window.innerWidth,
};
"""


def set_viewport(app, width, height):
    app.driver.execute_cdp_cmd("Emulation.setDeviceMetricsOverride",
                               {"width": width, "height": height, "deviceScaleFactor": 1, "mobile": width < 600})


def test_the_tables_share_one_clear_style_and_scroll_inside_on_a_phone(app, seed_users, demo):
    pages = (("drejtor", "/evidenca/regjistri", "[data-testid=evidenca-table]"), ("admin", "/admin/audit", "[data-testid=audit]"),
             ("admin", "/admin/perdoruesit", "main table"))
    signed_in = None
    try:
        for role, path, selector in pages:
            if role != signed_in:
                set_viewport(app, 1366, 768)
                if signed_in:
                    app.logout()
                app.login(seed_users[role]["email"], seed_users[role]["password"], expect_path=f"/{role}")
                signed_in = role
            for width, height in ((1366, 768), (390, 844)):
                set_viewport(app, width, height)
                app.open(path)
                app.wait(lambda d: len(d.find_elements(By.CSS_SELECTOR, f"{selector} tbody tr")) > 2,
                         f"{path}: the table has no rows")
                style = app.driver.execute_script(TABLE_STYLE, selector)
                assert "data-table" in style["cls"], (path, style)
                assert style["head"] != style["cellBg"] and style["headLine"] != "0px", (path, style)  # a distinct header
                assert style["line"] == "1px" and style["odd"] != style["even"], (path, style)  # row lines and zebra
                # one-line headers, except Evidenca's 12-column register, whose headers wrap on purpose
                assert style["headWrap"] == ("normal" if path == "/evidenca/regjistri" else "nowrap"), (path, style)
                if style["num"] is not None:
                    assert style["num"] == "right"
                assert style["frameScroll"] in ("auto", "scroll"), (path, style)
                assert style["page"] <= 1, (path, width, style)  # the page itself never scrolls sideways
                if width < 600:
                    assert style["framed"], (path, style)  # the table scrolls inside its own frame
    finally:
        app.driver.execute_cdp_cmd("Emulation.clearDeviceMetricsOverride", {})


PAGES = {
    "admin": ["/admin", "/admin/perdoruesit", "/admin/titujt", "/admin/kategorite", "/admin/audit",
              "/admin/baza-ligjore", "/admin/llojet-inspektimit", "/admin/arsyet-devijimit", "/admin/llojet-mostrave",
              "/admin/masat", "/admin/shablloni-vendimit", "/evidenca", "/raporti", "/raportet", "/llojet-parashtreses",
              "/vendimet-gjobe", "REPORT", "DECISION"],
    "drejtor": ["/drejtor", "/drejtor/caktimi", "/drejtor/caktimi?tab=cancelled", "/drejtor/pushimet", "/drejtor/pushimet/kalendari",
                "/drejtor/inspektore", "/drejtor/inspektore/regjistro", "/drejtor/baza-ligjore", "/harta/vendet-e-mesuara",
                "CASE", "PV", "/baza-ligjore", "/njoftimet", "/drejtor/procesverbalet", "/biseda", "/harta", "/evidenca",
                "/raporti", "/raportet", "REPORT", "/llojet-parashtreses", "/drejtor/vendimet", "DECISION"],
    "inspektor": ["/inspektor", "/inspektor/kerkesat", "/inspektor/pushimet", "/inspektor/raportet", "/baza-ligjore",
                  "/njoftimet", "/inspektor/procesverbalet", "/biseda", "/harta", "/inspektor/vendimet"],
}

# what sticks out of the screen without being inside something that scrolls or clips it
OVERFLOW = """
const width = window.innerWidth;
const out = [];
for (const el of document.querySelectorAll('main *, header *')) {
  const box = el.getBoundingClientRect();
  if (box.width === 0 || box.right <= width + 1) continue;
  let inside = false;
  for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
    const s = getComputedStyle(p);
    if (['auto', 'scroll', 'hidden', 'clip'].includes(s.overflowX) || s.position === 'fixed') { inside = true; break; }
  }
  if (!inside) out.push(`${el.tagName.toLowerCase()}.${String(el.className).slice(0, 60)} right=${Math.round(box.right)}`);
}
// the page title squeezed by the actions beside it (one word per line)
const header = document.querySelector('[data-testid=page-header]');
const h1 = header && header.querySelector('h1');
const squeezed = !!h1 && h1.getBoundingClientRect().width < Math.min(200, header.getBoundingClientRect().width - 1);
return {page: document.scrollingElement.scrollWidth - width, out: out.slice(0, 5), squeezed,
        text: document.body.innerText.includes('{{'), generic: document.body.innerText.includes('Diçka shkoi keq')};
"""


def settle(app):
    deadline = time.time() + 15
    while time.time() < deadline:
        busy = app.driver.execute_script(
            "return !!document.querySelector('[aria-busy=true]') || document.body.innerText.includes('Duke u ngarkuar')")
        if not busy and app.driver.find_elements(By.CSS_SELECTOR, "main h1, h1"):
            return
        time.sleep(0.25)


@pytest.mark.parametrize("role", ["admin", "drejtor", "inspektor"])
def test_every_page_of_every_role_fits_the_screen_with_the_demo_data(app, seed_users, demo, role):
    user = demo["inspector"] if role == "inspektor" else seed_users[role]
    app.login(user["email"], user["password"], expect_path=f"/{role}")
    problems = []
    try:
        for width, height in ((1366, 768), (390, 844)):
            set_viewport(app, width, height)
            for page in PAGES[role]:
                path = demo.get(page, page)
                app.open(path)
                settle(app)
                found = app.driver.execute_script(OVERFLOW)
                if found["page"] > 1 or found["out"] or found["squeezed"] or found["text"] or found["generic"]:
                    problems.append((width, path, found))
    finally:
        app.driver.execute_cdp_cmd("Emulation.clearDeviceMetricsOverride", {})
    assert problems == [], problems
