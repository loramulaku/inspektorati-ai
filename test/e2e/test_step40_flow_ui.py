"""Selenium (STEP 40): the main flow, from the complaint to the printed decision, in two real browsers at
once (the director's and the inspector's), with a fake Gemini.

citizen submits (the public form) → the AI analysis → the director assigns it in "Caktimi i kërkesave" → it
appears in the inspector's "Kërkesat e mia" without a reload (and a notification) → "Gjej nenin" → the
article ticked and saved → "Krijo procesverbal" (prefilled, the article in it) → filled, confirmed →
"Procesverbalet" → "Gjenero vendim" → the draft edited → issued → printed (the PDF's text) → the director
finds both in "Procesverbalet e përfunduara" and "Vendimet e përfunduara", and never sees a draft on the
way (the pages and the API). For the four decision scenarios A–D.

Also: a team case, a case without a fine (no "Gjenero vendim"), a reassignment, a cancellation request
approved and one refused, a reload in the middle of each step, double clicks, the old addresses, and the
director's search and filters.
"""

import base64
import uuid
from datetime import date, timedelta
from io import BytesIO

import pytest
from pypdf import PdfReader
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import Select
from sqlalchemy import func, select

from app.db.models import Kerkese, Njoftim, Procesverbal, VendimGjobe
from app.db.session import SessionLocal
from conftest import App, _new_driver
from test_step39_vendim_ui import downloaded
from test_vendim_gjobe_ui import ARTICLE, ORDER_A, check_print, confirmed_procesverbal, field, fill, issue, wait_saved

SUMMARY = "Zënia e trotuarit me materiale ndërtimore pa lejen e organit kompetent."  # the fake Gemini's
# the subcategory the tests' small search index gives article 241 (waste thrown into a river, 50 € / 100 €)
SUBCATEGORY = "Mbeturina & Pastërti"
CARD = "KVU 0019"

# what each scenario needs filled in the decision (the fields the procesverbal cannot give)
SCENARIOS = {
    "A": {"subjekti": "Kafe Bar Dardania", "fields": [("shuma", "100"), ("pala.nr_personal", "1006543229"),
                                                       ("pala.vendbanimi", "Vushtrri"), ("nr_fatures", "1201")],
          "order": ORDER_A, "two_pages": True,
          "party": "Kundër Besnik Hoxha, me nr. të letërnjoftimit 1006543229"},
    "B": {"subjekti": "Transporti Dardania", "fields": [("pala.forma", "SHPK"), ("pala.nrb", "811000111"),
                                                         ("pala.adresa_selise", "Rr. Adem Jashari"), ("automjeti.lloji", "Kamion"),
                                                         ("automjeti.marka", "MAN"), ("automjeti.ngjyra", "e bardhë"),
                                                         ("automjeti.vin", "WMAN18ZZ0XY123456"), ("automjeti.targat", "01-456-KS")],
          "order": ORDER_A[:15] + ORDER_A[16:], "two_pages": True,
          "party": 'Kundër pronarit "Transporti Dardania" SHPK me nr. biznesi 811000111'},
    "C": {"subjekti": "Kafe Bar Dardania", "fields": [("pala.vendbanimi", "Pantinë"), ("automjeti.lloji", "Veturë"),
                                                       ("automjeti.marka", "VW Golf"), ("automjeti.ngjyra", "e zezë"),
                                                       ("automjeti.targat", "01-123-AB"), ("automjeti.vin", "WVWZZZ1JZXW000001"),
                                                       ("automjeti.regjistrim_deri", "2027-03-15")],
          "order": ORDER_A[:15] + ORDER_A[16:], "two_pages": False,
          "party": "Kundër Besnik Hoxha, me banim në Pantinë, pronar i automjetit Veturë VW Golf, ngjyrë e zezë"},
    "D": {"subjekti": "Kafe Bar Dardania", "select": ("d_veprimi", "pjeserisht"),
          "fields": [("pala.forma", "SHPK"), ("pala.nrb", "811234567"), ("pala.rruga", "Dëshmorët"), ("pala.seli", "Vushtrri"),
                     ("pala.nr_personal", "1006543229"), ("pala.urdhresa", "largimin e mallrave nga trotuari"),
                     ("d_pershkrimi", "mallrat janë larguar vetëm pjesërisht"), ("pv_meparshem_nr", "PV-2026-0002"),
                     ("pv_meparshem_data", (date.today() - timedelta(days=20)).isoformat())],
          "order": ORDER_A[:9] + ["Kundër subjektit afarist", "pasi ekziston dyshimi i bazuar", "2.",
                                  "Gjatë kontrollit inspektues është konstatuar se subjekti ka vepruar vetëm pjesërisht",
                                  "3.", "Shqiptohet gjoba", "4.", "Vendimi hyn në fuqi ditën e nënshkrimit."] + ORDER_A[18:],
          "two_pages": False,
          "party": 'Kundër subjektit afarist SHPK "Kafe Bar Dardania" (me NRB/Nr. fiskal 811234567)'},
}


def tag():
    return uuid.uuid4().hex[:6]


def db_get(model, row_id):
    with SessionLocal() as db:
        return db.get(model, row_id)


# --- the people and their browsers -----------------------------------------------------------------------------

def new_inspector(api, emri="Blerim", card=CARD):
    user = api.create_user("inspektor", emri=emri)
    status, body = api._call("PATCH", f"/admin/perdorues/{user['id']}", {"nr_karteles": card}, token=api.admin_token())
    assert status == 200, body
    return user


def browser(app):
    """A second real browser, next to the `app` one."""
    return App(_new_driver(), app.base)


def login(app, user, panel):
    app.login(user["email"], user["password"], expect_path=panel)


# --- 1. the citizen ---------------------------------------------------------------------------------------------

def submit_as_citizen(app, text, place="Rruga Dëshmorët"):
    """The public form (no login), as a citizen fills it. Returns the request's id."""
    app.open("/kerkese")
    app.wait_text("Paraqit kërkesë ose ankesë")
    app.by_text("Ankesë", "span").click()
    for css, value in [("#emri", "Arben"), ("#mbiemri", "Krasniqi"), ("#numri_personal", "1234567890"),
                       ("#email", "arben@example.com"), ("#telefoni", "+383 44 123 456"),
                       ("#adresa", "Rruga Skënderbeu 12, Vushtrri"), ("#lokacioni", place), ("#pershkrimi", text)]:
        app.type(css, value)
    app.by_text("Pajtohem me deklaratën e mësipërme dhe konfirmoj saktësinë e të dhënave.", "span").click()
    app.by_text("Konfirmo dhe dërgo", "button").click()
    app.wait(lambda d: "/kerkese/konfirmim/" in d.current_url, "no confirmation page")
    numri = app.find("[data-testid=numri-gjurmimit]").text
    with SessionLocal() as db:
        return db.scalar(select(Kerkese.id).where(Kerkese.numri_gjurmimit == numri))


def analysed(api, seed_users, kerkesa_id, name=SUBCATEGORY):
    """The AI analysis (the fake Gemini; the tests' servers run it on request, not in the background), then the
    subcategory an officer sets: the fake always proposes "Rrugë & Trotuar / Gërmime", and the tests' small search
    index ties article 241 to "Mbeturina & Pastërti"."""
    token = api.token(seed_users["inspektor"])
    status, body = api._call("POST", f"/kerkesa/{kerkesa_id}/analyze", token=token)
    assert status == 200 and body["ai"]["permbledhja"] == SUMMARY, body
    status, cats = api._call("GET", "/kategorite", token=token)
    sub = next(c for c in cats["nenkategorite"] if c["emri"] == name)
    status, body = api._call("PATCH", f"/kerkesa/{kerkesa_id}/kategorizim", token=token,
                             body={"kategori_id": sub["id"], "urgjenca": "mesme", "shkallezim_nivel": 4})
    assert status == 200, body
    assert db_get(Kerkese, kerkesa_id).status == "per_caktim"


# --- 2. the director: "Caktimi i kërkesave" ----------------------------------------------------------------------

def open_assignment(app, tab="waiting"):
    app.open(f"/drejtor/caktimi?tab={tab}")
    app.wait(lambda d: d.find_element(By.CSS_SELECTOR, "[data-testid=numri-waiting]").text.isdigit(), "counts never came")


def assign_in_ui(app, kerkesa_id, inspector):
    open_assignment(app)
    card = app.find(f"[data-testid=kerkesa-caktim][data-id='{kerkesa_id}']")
    card.find_element(By.XPATH, ".//button[normalize-space()='Zgjidh tjetër']").click()
    picker = card.find_element(By.CSS_SELECTOR, "[data-testid=zgjidh-tjeter]")
    picker.find_element(By.CSS_SELECTOR, f"input[value='{inspector['id']}']").click()
    picker.find_element(By.XPATH, ".//button[normalize-space()='Cakto']").click()
    # it leaves the waiting list and is under "Të caktuarat"
    app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, f"[data-testid=kerkesa-caktim][data-id='{kerkesa_id}']"),
             "still waiting")
    app.find("[role=tab][data-tab='assigned']").click()
    return app.find(f"[data-testid=rast-caktuar][data-id='{kerkesa_id}']")


# --- 3. the inspector: "Kërkesat e mia" ----------------------------------------------------------------------------

def request_row(app, kerkesa_id, tab="aktive"):
    return app.find(f"[data-testid={tab}] [data-testid=kerkese-rresht][data-id='{kerkesa_id}']")


def wait_request(app, kerkesa_id, tab="aktive", present=True):
    css = f"[data-testid={tab}] [data-testid=kerkese-rresht][data-id='{kerkesa_id}']"
    app.wait(lambda d: bool(d.find_elements(By.CSS_SELECTOR, css)) == present,
             f"request {kerkesa_id} {'never appeared in' if present else 'stayed in'} {tab}")


def open_requests(app):
    app.open("/inspektor/kerkesat")
    app.find("[data-testid=kerkesat-e-mia][data-loaded=true]")


def articles_count(app, kerkesa_id):
    return int(request_row(app, kerkesa_id).find_element(By.CSS_SELECTOR, "[data-testid=nenet-numri]").get_attribute("data-count"))


def pick_article(app, nr=ARTICLE):
    """In the open "Gjej nenin" dialog: the article is proposed with its reasons; tick it and save."""
    dialog = app.find("[data-testid=gjej-nenin-dialog][data-loaded=true]")
    row = dialog.find_element(By.CSS_SELECTOR, f"[data-testid=neni-propozuar][data-nr='{nr}']")
    assert row.find_element(By.CSS_SELECTOR, "[data-testid=neni-arsyeja]").text.strip()  # a short "why"
    row.find_element(By.CSS_SELECTOR, "[data-testid=neni-zgjidh]").click()
    app.wait(lambda d: row.get_attribute("data-checked") == "true", "not ticked")
    save = dialog.find_element(By.CSS_SELECTOR, "[data-testid=nenet-ruaj]")
    assert save.text == "Ruaj (1 nen)"
    save.click()
    app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, "[data-testid=gjej-nenin-dialog]"), "the dialog stayed open")


def double_click(app, element):
    app.driver.execute_script("arguments[0].scrollIntoView({block: 'center'})", element)
    ActionChains(app.driver).double_click(element).perform()


def procesverbal_count(kerkesa_id):
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(Procesverbal).where(Procesverbal.kerkesa_id == kerkesa_id))


# --- the procesverbal ---------------------------------------------------------------------------------------------

def set_value(app, css, value):
    element = app.find(css)
    app.driver.execute_script(
        "const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;"
        "setter.call(arguments[0], arguments[1]);"
        "arguments[0].dispatchEvent(new Event('input', { bubbles: true }));", element, value)


def retype(app, css, value):
    element = app.find(css)
    element.send_keys(Keys.CONTROL, "a")
    element.send_keys(Keys.DELETE)
    element.send_keys(value)


def pv_saved(app):
    app.wait(lambda d: d.find_element(By.CSS_SELECTOR, "[data-testid=autosave]").get_attribute("data-state") == "saved",
             "the autosave never finished")


def choose_measure(app, fine=True):
    select = Select(app.find("#pv-masa_id"))
    wanted = next(o.text for o in select.options if ("Gjob" in o.text) == fine and o.get_attribute("value"))
    select.select_by_visible_text(wanted)


def fill_procesverbal(app, subjekti, fine=True):
    """What the inspector writes on the spot: the times, the subject, who led it, the findings, the measure."""
    retype(app, "#pv-subjekti", subjekti)
    retype(app, "#pv-udhehequr_nga", "Besnik Hoxha")
    Select(app.find("#pv-devijimi_arsyeja")).select_by_visible_text("Mbrojtja e sigurisë publike")
    choose_measure(app, fine)
    set_value(app, "#pv-ora_fillimit", "09:30")
    set_value(app, "#pv-ora_perfundimit", "10:15")
    if not app.find("#pv-gjetjet").get_attribute("value"):
        app.type("#pv-gjetjet", "Mbeturinat ishin hedhur në lumë pranë urës.")
    if app.driver.find_elements(By.CSS_SELECTOR, "#pv-masa_data"):  # a measure with a date
        set_value(app, "#pv-masa_data", (date.today() + timedelta(days=8)).isoformat())
    pv_saved(app)


def confirm_procesverbal(app):
    app.find("[data-testid=konfirmo]").click()
    app.find("[data-testid=konfirmo-po]").click()
    app.wait_text("u përfundua.")


# --- 4. "Procesverbalet" → "Gjenero vendim" -----------------------------------------------------------------------

def pv_row(app, pv_id):
    return app.find(f"[data-testid=procesverbal-rresht][data-id='{pv_id}']")


def create_decision_from_list(app, pv_id, scenario, double=False):
    app.open("/inspektor/procesverbalet?tab=perfunduar")
    app.find("[data-testid=procesverbalet][data-loaded=true]")
    row = pv_row(app, pv_id)
    assert row.get_attribute("data-decision") == "create"
    button = row.find_element(By.CSS_SELECTOR, "[data-testid=gjenero-vendim]")
    assert button.text == "Gjenero vendim"
    app.wait(lambda d: button.is_enabled(), "Gjenero vendim stayed disabled")
    button.click()
    dialog = app.find("[data-testid=dialog-gjenero]")
    Select(dialog.find_element(By.ID, "gj-skenari")).select_by_value(scenario)
    yes = dialog.find_element(By.CSS_SELECTOR, "[data-testid=gjenero-po]")
    if double:
        double_click(app, yes)
    else:
        yes.click()
    app.wait(lambda d: "/vendim-gjobe/" in d.current_url, "the editor never opened")
    app.find("[data-testid=vendim-form]")
    return int(app.path.rsplit("/", 1)[1])


def decisions_of(pv_id):
    with SessionLocal() as db:
        return db.scalars(select(VendimGjobe.id).where(VendimGjobe.procesverbal_id == pv_id)).all()


# --- 6. the director's finished lists ------------------------------------------------------------------------------

def finished_ids(app, page, kind):
    app.open(f"/drejtor/{page}")
    app.find(f"[data-testid={'procesverbalet' if page == 'procesverbalet' else 'vendimet-gjobe'}][data-loaded=true]")
    return {int(e.get_attribute("data-id")) for e in app.driver.find_elements(By.CSS_SELECTOR, f"[data-testid={kind}]")}


def director_cannot_see(api, seed_users, *, pv_id=None, vendim_id=None):
    """Through the API, the director gets no draft: not in the list, not by its id, not its PDF."""
    token = api.token(seed_users["drejtor"])
    if pv_id is not None:
        assert api._call("GET", f"/procesverbal/{pv_id}", token=token)[0] in (403, 404)
        status, rows = api._call("GET", "/procesverbalet", token=token)
        assert status == 200 and pv_id not in {r["id"] for r in rows} and all(r["status"] == "perfunduar" for r in rows)
    if vendim_id is not None:
        assert api._call("GET", f"/vendim-gjobe/{vendim_id}", token=token)[0] in (403, 404)
        assert api._call("GET", f"/vendim-gjobe/{vendim_id}/pdf", token=token)[0] in (403, 404)
        status, rows = api._call("GET", "/vendimet-gjobe", token=token)
        assert status == 200 and vendim_id not in {r["id"] for r in rows} and all(r["statusi"] != "draft" for r in rows)


def viewer_pdf(app, button):
    """'Printo' on a list row opens the in-app viewer; returns its PDF's text and prints it (print stubbed)."""
    button.click()
    frame = app.find("[data-testid=pdf-korniza]")
    app.wait(lambda d: d.find_element(By.CSS_SELECTOR, "[data-testid=printo]").is_enabled(), "the PDF did not load")
    data = app.driver.execute_async_script(
        "const done = arguments[1];"
        "fetch(arguments[0]).then(r => r.arrayBuffer()).then(b => {"
        "  let s = ''; const bytes = new Uint8Array(b);"
        "  for (let i = 0; i < bytes.length; i++) s += String.fromCharCode(bytes[i]);"
        "  done(btoa(s)); });", frame.get_attribute("src").split("#")[0])
    app.driver.execute_script(
        "window.__printed = 0;"
        "document.querySelector('[data-testid=pdf-korniza]').contentWindow.print = () => { window.__printed += 1 };")
    app.find("[data-testid=printo]").click()
    app.wait(lambda d: d.execute_script("return window.__printed") == 1, "Printo did not print")
    app.find("[data-testid=mbyll-pdf]").click()
    app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, "[data-testid=pdf-shikuesi]"), "the viewer did not close")
    return " ".join(" ".join(p.extract_text().split()) for p in PdfReader(BytesIO(base64.b64decode(data))).pages)


# --- the whole flow, A–D ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("scenario", ["A", "B", "C", "D"])
def test_from_the_complaint_to_the_printed_decision(app, api, seed_users, tmp_path, scenario):
    spec = SCENARIOS[scenario]
    inspector = new_inspector(api)
    director = seed_users["drejtor"]
    insp = browser(app)
    try:
        # 1) the citizen (in what becomes the inspector's browser: the form needs no login)
        kerkesa_id = submit_as_citizen(insp, f"Dikush hedh mbeturina në lumë pranë urës çdo natë (rasti {tag()}).")
        analysed(api, seed_users, kerkesa_id)
        numri = db_get(Kerkese, kerkesa_id).numri_gjurmimit

        login(insp, inspector, "/inspektor")
        open_requests(insp)
        assert not insp.driver.find_elements(By.CSS_SELECTOR, f"[data-testid=kerkese-rresht][data-id='{kerkesa_id}']")

        # 2) the director assigns it, in the other browser; a reload keeps the page and the tab
        login(app, director, "/drejtor")
        row = assign_in_ui(app, kerkesa_id, inspector)
        assert inspector["emri"] in row.find_element(By.CSS_SELECTOR, "[data-testid=inspektori]").text
        app.driver.refresh()
        app.find(f"[data-testid=rast-caktuar][data-id='{kerkesa_id}']")

        # 3) the inspector's list shows it without a reload, with a notification; nothing chosen yet
        wait_request(insp, kerkesa_id)
        with SessionLocal() as db:
            assert db.scalar(select(Njoftim.id).where(Njoftim.perdoruesi_id == inspector["id"], Njoftim.kerkesa_id == kerkesa_id,
                                                       Njoftim.kodi == "kerkesa_caktuar"))
        row = request_row(insp, kerkesa_id)
        assert row.get_attribute("data-step") == "articles" and articles_count(insp, kerkesa_id) == 0
        assert numri in row.text and "Afati:" in row.find_element(By.CSS_SELECTOR, "[data-testid=afati]").text

        # "Krijo procesverbal" with no article reminds to find it first → "Gjej nenin"
        row.find_element(By.CSS_SELECTOR, "[data-testid=krijo-procesverbal]").click()
        insp.find("[data-testid=pa-nen-dialog] [data-testid=pa-nen-gjej]").click()
        source = insp.find("[data-testid=gjej-nenin-dialog][data-loaded=true] [data-testid=nenet-burimi]").text
        assert "përmbledhjen e AI-së" in source and SUBCATEGORY in source
        pick_article(insp)
        insp.wait(lambda d: articles_count(insp, kerkesa_id) == 1, "the count did not follow")
        assert procesverbal_count(kerkesa_id) == 0  # nothing created by the reminder
        insp.driver.refresh()  # a reload: the choice is kept
        insp.find("[data-testid=kerkesat-e-mia][data-loaded=true]")
        assert articles_count(insp, kerkesa_id) == 1 and request_row(insp, kerkesa_id).get_attribute("data-step") == "procesverbal"

        # "Krijo procesverbal", double-clicked: one procesverbal, prefilled from the request, the article in it
        double_click(insp, request_row(insp, kerkesa_id).find_element(By.CSS_SELECTOR, "[data-testid=krijo-procesverbal]"))
        insp.wait(lambda d: "/procesverbal/" in d.current_url, "the procesverbal never opened")
        pv_id = int(insp.path.rsplit("/", 1)[1])
        assert procesverbal_count(kerkesa_id) == 1
        insp.find(f"[data-testid=nenet-pv] li[data-nr='{ARTICLE}']")
        assert insp.find("#pv-adresa").get_attribute("value") == "Rruga Dëshmorët"
        assert SUMMARY in insp.find("#pv-objekti_inspektuar").get_attribute("value")
        assert insp.find("#pv-subjekti").get_attribute("value")  # the subject the AI read
        serial = insp.find("[data-testid=numri-serik]").get_attribute("value")
        # the director sees no draft procesverbal: not on the page, not through the API
        assert pv_id not in finished_ids(app, "procesverbalet", "procesverbal-rresht")
        director_cannot_see(api, seed_users, pv_id=pv_id)

        fill_procesverbal(insp, spec["subjekti"])
        insp.driver.refresh()  # a reload in the middle: the draft is all there
        assert insp.find("#pv-ora_fillimit").get_attribute("value") == "09:30"
        assert insp.find("#pv-udhehequr_nga").get_attribute("value") == "Besnik Hoxha"
        confirm_procesverbal(insp)
        assert db_get(Procesverbal, pv_id).status == "perfunduar"

        # 4) "Procesverbalet" → "Gjenero vendim" (double-clicked: one decision)
        vendim_id = create_decision_from_list(insp, pv_id, scenario, double=True)
        assert decisions_of(pv_id) == [vendim_id]
        # the director: the procesverbal is finished, its decision still a draft they do not see
        assert pv_id in finished_ids(app, "procesverbalet", "procesverbal-rresht")
        state = pv_row(app, pv_id).find_element(By.CSS_SELECTOR, "[data-testid=vendim-statusi-rresht]")
        assert state.text == "Vendimi në punim te inspektori"
        assert pv_row(app, pv_id).get_attribute("data-decision") == "inProgress"
        assert not pv_row(app, pv_id).find_elements(By.CSS_SELECTOR, "[data-testid=gjenero-vendim]")
        assert vendim_id not in finished_ids(app, "vendimet", "vendim-rresht")
        director_cannot_see(api, seed_users, vendim_id=vendim_id)

        # 5) the draft edited (a reload in the middle keeps it), issued, printed
        if "select" in spec:
            Select(field(insp, spec["select"][0])).select_by_value(spec["select"][1])
        first, *rest = spec["fields"]
        fill(insp, *first)
        wait_saved(insp)
        insp.driver.refresh()
        insp.find("[data-testid=vendim-form]")
        if field(insp, first[0]).get_attribute("type") != "date":
            assert field(insp, first[0]).get_attribute("value") == first[1]
        for path, value in rest:
            fill(insp, path, value)
        issue(insp)
        decision = db_get(VendimGjobe, vendim_id)
        assert decision.statusi == "leshuar"
        number = f"13 Nr.{decision.numri_rendor}"
        pages = check_print(insp, tmp_path, scenario, spec["order"], two_pages=spec["two_pages"])
        assert number in pages[0] and spec["party"] in pages[0]

        # the inspector's "Vendimet": issued
        insp.open("/inspektor/vendimet?tab=leshuar")
        insp.find(f"[data-testid=vendim-rresht][data-id='{vendim_id}'][data-status=leshuar]")

        # 6) the director: both finished, read-only, view / print / download
        assert vendim_id in finished_ids(app, "vendimet", "vendim-rresht")
        row = app.find(f"[data-testid=vendim-rresht][data-id='{vendim_id}']")
        assert number in row.text
        assert number in viewer_pdf(app, row.find_element(By.CSS_SELECTOR, "[data-testid=printo-rresht]"))
        name, pdf = downloaded(app, f"[data-testid=vendim-rresht][data-id='{vendim_id}'] [data-testid=shkarko-rresht]")
        assert name.endswith(".pdf") and number in " ".join(p.extract_text() for p in pdf.pages)
        app.find(f"[data-testid=vendim-rresht][data-id='{vendim_id}'] [data-testid=shiko]").click()
        app.wait_path(f"/vendim-gjobe/{vendim_id}")  # STEP 43: the same page, read-only for the director
        app.find("[data-testid=vendim-preview]")
        for testid in ("lesho", "korrigjo", "anulo", "ruaj-dorezimin", "ruaj-pagesen"):
            assert app.driver.find_elements(By.CSS_SELECTOR, f"[data-testid={testid}]") == [], testid

        assert pv_id in finished_ids(app, "procesverbalet", "procesverbal-rresht")
        row = pv_row(app, pv_id)
        assert row.find_element(By.CSS_SELECTOR, "[data-testid=vendim-statusi-rresht]").get_attribute("data-status") == "leshuar"
        assert serial in viewer_pdf(app, row.find_element(By.CSS_SELECTOR, "[data-testid=printo-rresht]"))
        name, pdf = downloaded(app, f"[data-testid=procesverbal-rresht][data-id='{pv_id}'] [data-testid=shkarko-rresht]")
        assert name == f"{serial}.pdf" and serial in " ".join(p.extract_text() for p in pdf.pages)
    finally:
        insp.driver.quit()


# --- a team ----------------------------------------------------------------------------------------------------

def test_a_team_case_is_in_both_inspectors_lists(app, api, seed_users):
    primary, member = new_inspector(api, "Arta"), new_inspector(api, "Besnik", card="KVU 0020")
    kerkesa_id = api.create_kerkesa(f"Mbeturina në lumë pranë tregut (rasti {tag()}).", lokacioni="Rruga Dëshmorët")
    analysed(api, seed_users, kerkesa_id)
    numri = db_get(Kerkese, kerkesa_id).numri_gjurmimit
    other = browser(app)
    try:
        login(other, member, "/inspektor")
        open_requests(other)
        login(app, seed_users["drejtor"], "/drejtor")
        assign_in_ui(app, kerkesa_id, primary)
        app.find(f"[data-testid=rast-caktuar][data-id='{kerkesa_id}'] [data-testid=shto-ne-ekip]").click()
        picker = app.find(f"[data-testid=rast-caktuar][data-id='{kerkesa_id}'] [data-testid=zgjidh-tjeter]")
        picker.find_element(By.CSS_SELECTOR, f"input[value='{member['id']}']").click()
        picker.find_element(By.XPATH, ".//button[normalize-space()='Shto në ekip']").click()
        app.wait_text(f"Besnik Selenium u shtua në ekipin e {numri}.")

        # the member's list gets it live, marked as a team case; the member chooses the article and writes it
        wait_request(other, kerkesa_id)
        assert request_row(other, kerkesa_id).find_element(By.CSS_SELECTOR, "[data-testid=ekip]").text == "Ekip me 2"
        request_row(other, kerkesa_id).find_element(By.CSS_SELECTOR, "[data-testid=gjej-nenin]").click()
        pick_article(other)
        other.wait(lambda d: articles_count(other, kerkesa_id) == 1, "the count did not follow")
        request_row(other, kerkesa_id).find_element(By.CSS_SELECTOR, "[data-testid=krijo-procesverbal]").click()
        other.wait(lambda d: "/procesverbal/" in d.current_url, "the procesverbal never opened")
        pv_id = int(other.path.rsplit("/", 1)[1])
        fill_procesverbal(other, "Kafe Bar Dardania")
        confirm_procesverbal(other)
        vendim_id = create_decision_from_list(other, pv_id, "A")
        other.logout()

        # the primary inspector sees the same procesverbal and the draft decision in their lists
        login(other, primary, "/inspektor")
        open_requests(other)
        assert request_row(other, kerkesa_id).find_element(By.CSS_SELECTOR, "[data-testid=hap-procesverbal]").get_attribute("data-step") == "open"
        other.open("/inspektor/procesverbalet?tab=perfunduar")
        assert pv_row(other, pv_id).get_attribute("data-decision") == "open"
        other.open("/inspektor/vendimet")
        other.find(f"[data-testid=vendim-rresht][data-id='{vendim_id}'][data-status=draft] [data-testid=vazhdo]")
        # an inspector outside the team sees none of it
        outsider = api.create_user("inspektor", emri="Jashte")
        token = api.token(outsider)
        assert kerkesa_id not in {r["id"] for r in api._call("GET", "/kerkesa/te-miat", token=token)[1]}
        assert pv_id not in {r["id"] for r in api._call("GET", "/procesverbalet", token=token)[1]}
        assert vendim_id not in {r["id"] for r in api._call("GET", "/vendimet-gjobe", token=token)[1]}
    finally:
        other.driver.quit()


# --- no fine: "Gjenero vendim" is there but disabled (STEP 43: on every procesverbal; only a fine has a decision) ------

def test_a_case_without_a_fine_has_no_krijo_vendim(app, api, seed_users):
    inspector, kerkesa_id, pv_id = confirmed_procesverbal(api, seed_users, fine=False)
    login(app, inspector, "/inspektor")
    app.open("/inspektor/procesverbalet?tab=perfunduar")
    row = pv_row(app, pv_id)
    assert row.get_attribute("data-decision") == ""
    button = row.find_element(By.CSS_SELECTOR, "[data-testid=gjenero-vendim]")
    assert not button.is_enabled() and "masa" in button.get_attribute("data-mungon").split()
    assert row.find_element(By.CSS_SELECTOR, "[data-testid=gjenero-wrap]").get_attribute("title") == "Zgjidh masën Gjobë"
    assert row.find_elements(By.CSS_SELECTOR, "[data-testid=printo-rresht]")  # it can still be printed
    open_requests(app)
    assert request_row(app, kerkesa_id).get_attribute("data-step") == "done"
    app.logout()
    login(app, seed_users["drejtor"], "/drejtor")
    assert pv_id in finished_ids(app, "procesverbalet", "procesverbal-rresht")
    assert pv_row(app, pv_id).find_elements(By.CSS_SELECTOR, "[data-testid=vendim-statusi-rresht]") == []


# --- reassignment and cancellation --------------------------------------------------------------------------------

def test_a_reassigned_request_moves_between_the_two_inspectors_lists(app, api, seed_users):
    first, second = new_inspector(api, "Pari"), new_inspector(api, "Dyti", card="KVU 0021")
    kerkesa_id = api.create_kerkesa(f"Ndriçimi nuk punon (rasti {tag()}).")
    api.assign(kerkesa_id, seed_users, inspector_id=first["id"])
    one, two = browser(app), browser(app)
    try:
        login(one, first, "/inspektor")
        open_requests(one)
        wait_request(one, kerkesa_id)
        login(two, second, "/inspektor")
        open_requests(two)
        wait_request(two, kerkesa_id, present=False)

        login(app, seed_users["drejtor"], "/drejtor")
        open_assignment(app, "assigned")
        card = app.find(f"[data-testid=rast-caktuar][data-id='{kerkesa_id}']")
        card.find_element(By.XPATH, ".//button[normalize-space()='Ricakto']").click()
        picker = card.find_element(By.CSS_SELECTOR, "[data-testid=zgjidh-tjeter]")
        picker.find_element(By.CSS_SELECTOR, f"input[value='{second['id']}']").click()
        picker.find_element(By.XPATH, ".//button[normalize-space()='Ricakto']").click()
        app.wait_text("u ricaktua te Dyti Selenium.")

        wait_request(one, kerkesa_id, present=False)  # both lists follow, with no reload
        wait_request(two, kerkesa_id)
        # the first may still open the case (the work they did stays theirs, STEP 37) but no longer change it
        status, body = api._call("POST", f"/kerkesa/{kerkesa_id}/nenet/{ARTICLE}", token=api.token(first))
        assert status == 403 and body["code"] == "nenet_not_in_team", body
        assert kerkesa_id not in {r["id"] for r in api._call("GET", "/kerkesa/te-miat", token=api.token(first))[1]}
        assert api._call("POST", f"/kerkesa/{kerkesa_id}/nenet/{ARTICLE}", token=api.token(second))[0] == 201
    finally:
        one.driver.quit()
        two.driver.quit()


def test_a_cancellation_request_approved_and_one_refused(app, api, seed_users):
    inspector = new_inspector(api, "Anula")
    token = api.token(inspector)
    approved, refused = (api.create_kerkesa(f"Ankesë e dyfishtë (rasti {tag()}).") for _ in range(2))
    for kerkesa_id, reason in ((approved, "Dublikatë"), (refused, "E zgjidhur")):
        api.assign(kerkesa_id, seed_users, inspector_id=inspector["id"])
        status, body = api._call("POST", f"/kerkesa/{kerkesa_id}/kerko-anulim", {"arsyeja": reason}, token=token)
        assert status == 200, body
    insp = browser(app)
    try:
        login(insp, inspector, "/inspektor")
        open_requests(insp)
        for kerkesa_id in (approved, refused):  # waiting for the director: no article, no procesverbal to start
            row = request_row(insp, kerkesa_id)
            assert "Anulim i kërkuar" in row.text
            assert row.find_elements(By.CSS_SELECTOR, "[data-testid=gjej-nenin]") == []
            assert row.find_elements(By.CSS_SELECTOR, "[data-testid=krijo-procesverbal]") == []

        login(app, seed_users["drejtor"], "/drejtor")
        open_assignment(app, "requests")
        app.find(f"[data-testid=rast-caktuar][data-id='{approved}']").find_element(
            By.XPATH, ".//button[normalize-space()='Konfirmo anulimin']").click()
        app.confirm()
        app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, f"[data-testid=rast-caktuar][data-id='{approved}']"))
        app.find(f"[data-testid=rast-caktuar][data-id='{refused}']").find_element(
            By.XPATH, ".//button[normalize-space()='Refuzo']").click()
        dialog = app.find("[data-testid=dialog]")
        dialog.find_element(By.CSS_SELECTOR, "#arsyeja").send_keys("Vazhdoni inspektimin")
        dialog.find_element(By.CSS_SELECTOR, "button[type=submit]").click()
        app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, f"[data-testid=rast-caktuar][data-id='{refused}']"))

        # the inspector's list follows: the approved one moves to "Të anuluara", the refused one is work again
        wait_request(insp, approved, present=False)
        insp.wait(lambda d: request_row(insp, refused).find_elements(By.CSS_SELECTOR, "[data-testid=gjej-nenin]"),
                  "the refused one never became work again")
        insp.find("[role=tab][data-tab='anuluara']").click()
        wait_request(insp, approved, tab="anuluara")
        assert request_row(insp, approved, tab="anuluara").find_elements(By.CSS_SELECTOR, "[data-testid=veprimet]") == []
        insp.driver.refresh()  # the tab is in the address
        wait_request(insp, approved, tab="anuluara")
    finally:
        insp.driver.quit()


# --- the old addresses, the sidebars ------------------------------------------------------------------------------

def sidebar(app):
    # a link's first line is its name (a count may follow)
    return [a.text.splitlines()[0] for a in app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=sidebar] a") if a.text]


def test_the_old_addresses_lead_to_the_new_pages(app, api, seed_users):
    login(app, seed_users["inspektor"], "/inspektor")
    labels = sidebar(app)
    assert labels[:4] == ["Paneli", "Kërkesat e mia", "Procesverbalet", "Vendimet"]
    for old, new in [("/inspektor/rastet", "/inspektor/kerkesat"), ("/procesverbalet?tab=perfunduar", "/inspektor/procesverbalet"),
                     ("/vendimet-gjobe", "/inspektor/vendimet")]:
        app.open(old)
        app.wait_path(new)
    assert app.driver.current_url.endswith("/inspektor/vendimet")
    app.open("/procesverbalet?tab=perfunduar")
    app.wait(lambda d: d.current_url.endswith("/inspektor/procesverbalet?tab=perfunduar"), "the tab was not kept")
    app.logout()

    login(app, seed_users["drejtor"], "/drejtor")
    labels = sidebar(app)
    assert labels[:4] == ["Paneli", "Caktimi i kërkesave", "Procesverbalet e përfunduara", "Vendimet e përfunduara"]
    for old, new in [("/drejtor/anuluara", "/drejtor/caktimi"), ("/procesverbalet?tab=draft", "/drejtor/procesverbalet"),
                     ("/vendimet-gjobe", "/drejtor/vendimet")]:
        app.open(old)
        app.wait_path(new)
    app.open("/drejtor/anuluara")
    app.wait(lambda d: d.current_url.endswith("/drejtor/caktimi?tab=cancelled"), "not the cancelled tab")
    app.open("/procesverbalet?tab=draft")
    app.wait(lambda d: d.current_url.endswith("/drejtor/procesverbalet"), "the drafts tab was kept for the director")
    # breadcrumb: where am I
    assert "Procesverbalet e përfunduara" in app.find("[data-testid=breadcrumb]").text


# --- the director's search and filters ---------------------------------------------------------------------------

def test_the_director_searches_and_filters_the_finished_work(app, api, seed_users):
    arta, _, pv_a = confirmed_procesverbal(api, seed_users, subjekti="Kafe Bar Arta", emri=f"Arta{tag()}")
    _, _, pv_b = confirmed_procesverbal(api, seed_users, subjekti="Kafe Bar Besa", emri=f"Besa{tag()}")
    status, v = api._call("POST", f"/procesverbal/{pv_a}/vendim-gjobe", {"skenari": "A"}, token=api.token(arta))
    assert status == 201, v
    serial_a = db_get(Procesverbal, pv_a).numri_serik
    login(app, seed_users["drejtor"], "/drejtor")
    app.open("/drejtor/procesverbalet")
    app.find("[data-testid=procesverbalet][data-loaded=true]")
    shown = lambda: {int(e.get_attribute("data-id")) for e in app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=procesverbal-rresht]")}
    assert {pv_a, pv_b} <= shown()

    # the search (kept in the address)
    app.find("[data-testid=kerko]").send_keys(serial_a)
    app.wait(lambda d: shown() == {pv_a}, "the search did not narrow the list")
    assert "q=" in app.driver.current_url
    app.driver.refresh()
    app.wait(lambda d: shown() == {pv_a}, "the search was lost on a reload")
    app.find("[data-testid=pastro-filtrat]").click()
    app.wait(lambda d: {pv_a, pv_b} <= shown())

    # the inspector filter
    Select(app.find("[data-testid=filtri-inspektori]")).select_by_visible_text(f"{arta['emri']} Selenium")
    app.wait(lambda d: pv_a in shown() and pv_b not in shown(), "the inspector filter")
    app.find("[data-testid=pastro-filtrat]").click()

    # the date: from tomorrow → nothing, with the "no matches" state
    set_value(app, "[data-testid=filtri-nga]", (date.today() + timedelta(days=1)).isoformat())
    app.find("[data-testid=pa-rezultate]")
    app.find("[data-testid=pastro-filtrat]").click()
    app.wait(lambda d: {pv_a, pv_b} <= shown())

    # the decisions: the draft one is not there at all
    app.open("/drejtor/vendimet")
    app.find("[data-testid=vendimet-gjobe][data-loaded=true]")
    assert v["id"] not in {int(e.get_attribute("data-id")) for e in app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=vendim-rresht]")}
