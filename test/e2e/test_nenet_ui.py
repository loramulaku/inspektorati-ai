"""Selenium (STEP 28): the articles of a request are confirmed on the legal-search page.

The request page has one prominent button, "Gjej nenin në bazën ligjore →", with the confirmed
articles next to it. Opened from a request, the search page shows the suggested articles first; the
open article — suggested or searched — has "Konfirmo këtë nen" beside it, then "✓ Konfirmuar" and
"Hiq". Opened without a request it only searches.
"""

import uuid

from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from sqlalchemy import select

from app.ai.catalog import load_catalog
from app.db.models import AuditLog, KerkeseNen
from app.db.session import SessionLocal
from helpers import RAG_TARGETS

MAIN = "[data-testid=rezultati-kryesor]"
CONFIRM = "[data-testid=konfirmo-nenin]"
REMOVE = "[data-testid=hiq-nenin]"
BADGE = "[data-testid=konfirmuar]"
CASE = "[data-testid=nenet-konfirmuara]"
DIGGING = "Gropimi i sipërfaqes publike pa lejen e organit kompetent"


# --- helpers (also used by the other Selenium tests) ------------------------------------------------

def login(app, user, path):
    app.login(user["email"], user["password"], expect_path=path)


def none(app, css):
    return app.driver.find_elements(By.CSS_SELECTOR, css) == []


def open_articles(app, kerkesa_id):
    """Request page → "Gjej nenin në bazën ligjore →" → the suggested articles."""
    app.open(f"/kerkesat/{kerkesa_id}/kategorizim")
    app.find("[data-testid=gjej-nenin]").click()
    app.wait_path("/baza-ligjore")
    app.find(MAIN)


def open_nr(app):
    """The catalog number of the open article."""
    return int(app.find(MAIN).get_attribute("data-nr"))


def confirm_open(app):
    """Confirm the open article with the button beside it; returns its number."""
    nr = open_nr(app)
    app.find(f"{MAIN} {CONFIRM}").click()
    app.find(f"{MAIN}[data-nr='{nr}'] {BADGE}")
    return nr


def select_other(app, position=0):
    """Open another article of the list; returns its number."""
    item = app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=nene-te-tjera] button")[position]
    nr = int(item.get_attribute("data-nr"))
    item.click()
    app.find(f"{MAIN}[data-nr='{nr}']")
    return nr


def search(app, query):
    app.find("input[aria-label='Kërko në bazën ligjore']").send_keys(query)
    app.click_text("Kërko", "button")


def confirmed_rows(kerkesa_id):
    with SessionLocal() as db:
        return db.scalars(select(KerkeseNen).where(KerkeseNen.kerkesa_id == kerkesa_id).order_by(KerkeseNen.id)).all()


def assigned_case(api, seed_users, inspector, text="Ndriçimi publik në rrugë nuk punon, llambat janë djegur"):
    kerkesa_id = api.create_kerkesa(f"{text} (rasti {uuid.uuid4().hex[:6]}).")
    api.assign(kerkesa_id, seed_users, inspector_id=inspector["id"])
    return kerkesa_id


# --- the flow -----------------------------------------------------------------------------------------

def test_from_the_request_to_the_confirmed_article_and_the_procesverbal(app, api, seed_users):
    inspector = api.create_user("inspektor", emri="Liridona")
    kerkesa_id = assigned_case(api, seed_users, inspector)
    login(app, inspector, "/inspektor")

    # the request page: one prominent button, nothing confirmed yet, no trace of the old panel
    app.open(f"/kerkesat/{kerkesa_id}/kategorizim")
    button = app.find("[data-testid=veprimet-kerkeses] [data-testid=gjej-nenin]")
    assert button.text == "Gjej nenin në bazën ligjore →" and button.find_elements(By.TAG_NAME, "svg")
    assert "bg-primary" in button.get_attribute("class").split()
    assert app.find(CASE).text == "Asnjë nen i konfirmuar ende"
    assert "1. Gjej dhe konfirmo nenin" in app.find("[data-testid=hapat] li[data-step=nenet]").text
    assert "Nenet përkatëse" not in app.text()
    button.click()
    app.wait_path("/baza-ligjore")
    assert app.driver.current_url.endswith(f"?kerkesa={kerkesa_id}")

    # the suggestions first; another article is opened and the button stands beside its title
    assert app.find("[data-testid=titulli-rezultateve]").text == "Nenet e sugjeruara për këtë rast"
    assert app.find(f"{MAIN} [data-testid=perputhja]").text.endswith("%")
    nr = select_other(app)
    assert len(app.driver.find_elements(By.CSS_SELECTOR, CONFIRM)) == 1  # only beside the open article
    confirm = app.find(f"{MAIN} {CONFIRM}")
    assert confirm.text == "Konfirmo këtë nen"
    assert confirm.find_element(By.XPATH, "..").find_elements(By.CSS_SELECTOR, "[data-testid=neni-kryesor]")
    assert none(app, "[data-testid=krijo-procesverbal]")  # the next step comes after a confirmation
    confirm.click()

    app.wait_text("Neni u konfirmua për këtë rast.")
    badge = app.find(f"{MAIN}[data-nr='{nr}'] {BADGE}")
    assert badge.text == "✓ Konfirmuar" and badge.get_attribute("title").startswith("konfirmuar nga Liridona Selenium, ")
    assert none(app, f"{MAIN} {CONFIRM}")  # the same article cannot be confirmed again
    [row] = confirmed_rows(kerkesa_id)
    assert (row.nr_katalogut, row.konfirmuar_nga) == (nr, inspector["id"]) and row.konfirmuar_at

    # several articles may be confirmed; in the list a confirmed one keeps its badge
    second = select_other(app)
    assert app.find(f"[data-testid=nene-te-tjera] button[data-nr='{nr}'] {BADGE}")
    confirm_open(app)
    assert [r.nr_katalogut for r in confirmed_rows(kerkesa_id)] == [nr, second]

    # back on the request: the confirmed articles are listed, step 1 is done
    back = app.find("[data-testid=kthehu-te-rasti]")
    assert back.text.startswith("Kthehu te rasti VU-")
    back.click()
    app.wait_path(f"/kerkesat/{kerkesa_id}/kategorizim")
    app.wait(lambda d: len(d.find_elements(By.CSS_SELECTOR, f"{CASE} [data-nr]")) == 2, "the confirmed articles")
    assert f"✓ {row.neni}" in app.find(CASE).text
    assert app.find("[data-testid=hapat] li[data-step=nenet]").get_attribute("data-state") == "done"

    # the next step from the search page: the procesverbal records both
    app.find("[data-testid=gjej-nenin]").click()
    app.find(f"{CASE} [data-testid=krijo-procesverbal]").click()
    app.wait(lambda d: "/procesverbal/" in d.current_url, "the procesverbal never opened")
    recorded = app.find("[data-testid=nenet-pv]")
    assert {int(li.get_attribute("data-nr")) for li in recorded.find_elements(By.CSS_SELECTOR, "li[data-nr]")} == {nr, second}


def test_a_searched_article_is_confirmed_and_hiq_removes_it(app, api, seed_users):
    inspector = api.create_user("inspektor", emri="Besa")
    kerkesa_id = assigned_case(api, seed_users, inspector)
    login(app, inspector, "/inspektor")
    open_articles(app, kerkesa_id)
    digging = RAG_TARGETS["gropimi"]
    search(app, DIGGING)
    app.find(f"{MAIN}[data-nr='{digging}']")
    assert app.find("[data-testid=titulli-rezultateve]").text == f"Rezultatet e kërkimit për “{DIGGING}”"
    confirm_open(app)

    # back to the suggestions, then a reload: it stays confirmed, listed with its own "Hiq"
    app.find("[data-testid=shfaq-sugjerimet]").click()
    app.wait(lambda d: d.find_element(By.CSS_SELECTOR, "[data-testid=titulli-rezultateve]").text
             == "Nenet e sugjeruara për këtë rast", "the suggestions again")
    app.driver.refresh()
    listed = app.find(f"{CASE} li[data-nr='{digging}']")
    assert load_catalog()[digging]["neni"] in listed.text and "konfirmuar nga Besa Selenium" in listed.text
    listed.find_element(By.CSS_SELECTOR, REMOVE).click()
    app.wait_text("Neni u hoq nga rasti.")
    app.wait(lambda d: "Asnjë nen i konfirmuar ende" in d.find_element(By.CSS_SELECTOR, CASE).text)
    assert confirmed_rows(kerkesa_id) == []

    # "Hiq" beside the open article: the confirm button comes back
    nr = confirm_open(app)
    app.find(f"{MAIN} {REMOVE}").click()
    app.find(f"{MAIN}[data-nr='{nr}'] {CONFIRM}")
    assert confirmed_rows(kerkesa_id) == []
    with SessionLocal() as db:
        audit = db.scalars(select(AuditLog).where(
            AuditLog.kerkesa_id == kerkesa_id, AuditLog.veprimi.in_(("nenet_konfirmuar", "nenet_hequr")),
        ).order_by(AuditLog.id)).all()
    assert [(a.veprimi, a.perdoruesi_id) for a in audit] == [
        ("nenet_konfirmuar", inspector["id"]), ("nenet_hequr", inspector["id"])] * 2


def test_no_article_is_confirmed_twice(app, api, seed_users):
    inspector = api.create_user("inspektor", emri="Rina")
    kerkesa_id = assigned_case(api, seed_users, inspector)
    login(app, inspector, "/inspektor")
    open_articles(app, kerkesa_id)
    nr = open_nr(app)
    ActionChains(app.driver).double_click(app.find(f"{MAIN} {CONFIRM}")).perform()  # an impatient double click
    app.find(f"{MAIN} {BADGE}")
    assert [r.nr_katalogut for r in confirmed_rows(kerkesa_id)] == [nr]

    # a colleague (here: the same inspector in another session) confirms another one while this page is open
    other = select_other(app)
    status, body = api._call("POST", f"/kerkesa/{kerkesa_id}/nenet/{other}", token=api.token(inspector))
    assert status == 201, body
    app.find(f"{MAIN} {CONFIRM}").click()
    app.wait_text("Ky nen është konfirmuar tashmë për këtë rast.")
    app.find(f"{MAIN}[data-nr='{other}'] {BADGE}")  # the page shows the colleague's confirmation
    assert sorted(r.nr_katalogut for r in confirmed_rows(kerkesa_id)) == sorted([nr, other])


# --- who may confirm ------------------------------------------------------------------------------------

def test_the_director_only_sees_the_inspectors_articles(app, api, seed_users):
    """STEP 41: "Gjej nenin" is the inspector's; the director sees the chosen articles read-only."""
    inspector = api.create_user("inspektor", emri="Mentor")
    kerkesa_id = assigned_case(api, seed_users, inspector, "Mbeturinat hidhen në lumë pranë urës")
    status, suggested = api._call("GET", f"/kerkesa/{kerkesa_id}/nenet", token=api.token(inspector))
    nr = suggested["rezultatet"][0]["nr"]
    assert api._call("POST", f"/kerkesa/{kerkesa_id}/nenet/{nr}", token=api.token(inspector))[0] == 201
    login(app, seed_users["drejtor"], "/drejtor")
    app.open(f"/kerkesat/{kerkesa_id}/kategorizim")
    app.find(f"[data-testid=nenet-e-inspektorit] [data-nr='{nr}']")
    assert none(app, "[data-testid=gjej-nenin]")
    app.open(f"/baza-ligjore?kerkesa={kerkesa_id}")
    app.find(f"[data-testid=nenet-e-inspektorit] [data-nr='{nr}']")
    assert none(app, CONFIRM) and none(app, "[data-testid=hiq-nenin]") and none(app, "[data-testid=krijo-procesverbal]")
    status, body = api._call("DELETE", f"/kerkesa/{kerkesa_id}/nenet/{nr}", token=api.token(seed_users["drejtor"]))
    assert (status, body["code"]) == (403, "nenet_not_in_team")
    assert [r.nr_katalogut for r in confirmed_rows(kerkesa_id)] == [nr]


def test_outside_the_team_nobody_confirms(app, api, seed_users):
    kerkesa_id = assigned_case(api, seed_users, api.create_user("inspektor", emri="Ekipi"))
    outsider = api.create_user("inspektor", emri="Jashte")
    login(app, outsider, "/inspektor")
    # STEP 37: an assigned case is not opened by an inspector outside it at all — the request page and the
    # articles page with the case both say so, nothing of the case is shown
    app.open(f"/kerkesat/{kerkesa_id}/kategorizim")
    app.wait_text("Ky rast nuk është i juaji: e hapin vetëm drejtori dhe inspektorët që punojnë në të.")
    assert none(app, "[data-testid=gjej-nenin]")
    app.open(f"/baza-ligjore?kerkesa={kerkesa_id}")
    app.wait_text("Ky rast nuk është i juaji: e hapin vetëm drejtori dhe inspektorët që punojnë në të.")
    assert none(app, CONFIRM) and none(app, REMOVE) and none(app, CASE)
    nr = 241  # any article of the catalog
    status, body = api._call("POST", f"/kerkesa/{kerkesa_id}/nenet/{nr}", token=api.token(outsider))
    assert (status, body["code"]) == (403, "case_forbidden")
    # a citizen has no account: the same call without a login
    assert api._call("POST", f"/kerkesa/{kerkesa_id}/nenet/{nr}")[0] == 401
    assert confirmed_rows(kerkesa_id) == []


def test_without_a_request_the_page_only_searches(app, seed_users):
    login(app, seed_users["inspektor"], "/inspektor")
    app.open("/baza-ligjore")
    search(app, DIGGING)
    app.find(MAIN)
    select_other(app)
    for css in (CONFIRM, REMOVE, BADGE, CASE, "[data-testid=kthehu-te-rasti]"):
        assert none(app, css), css


# --- the back button ------------------------------------------------------------------------------------

def test_the_back_button_is_a_real_button_and_works_with_and_without_history(app, api, seed_users):
    inspector = api.create_user("inspektor", emri="Kthimi")
    kerkesa_id = assigned_case(api, seed_users, inspector)

    def back_button():
        # read on the page that is shown now: right after a navigation React may still replace the
        # button (a stale element is looked up again by app.wait)
        def checked(d):
            button = d.find_element(By.CSS_SELECTOR, "[data-testid=kthehu]")
            # STEP 34: a small "←" icon button in the top bar, named and titled "Kthehu"
            assert button.text == "" and button.get_attribute("aria-label") == "Kthehu"
            assert button.get_attribute("title") == "Kthehu"
            assert button.size["height"] >= 36 and button.size["width"] >= 36
            assert button.find_element(By.TAG_NAME, "svg").size["width"] >= 18
            return button
        return app.wait(checked, "the back button")

    for path in ("/kycu", "/kerkese", "/gjurmo"):
        app.open(path)
        back_button()
    login(app, inspector, "/inspektor")
    request = f"/kerkesat/{kerkesa_id}/kategorizim"

    app.open(f"/baza-ligjore?kerkesa={kerkesa_id}")  # a direct link: to the page's parent, the request
    back_button().click()
    app.wait_path(request)

    app.open("/inspektor/kerkesat")  # with history: to the page the user came from
    app.find(f"[data-testid=aktive] li[data-id='{kerkesa_id}'] a").click()
    app.wait_path(request)
    app.find("[data-testid=gjej-nenin]").click()
    app.wait_path("/baza-ligjore")
    back_button().click()
    app.wait_path(request)
    back_button().click()
    app.wait_path("/inspektor/kerkesat")


# --- the pages on a phone ---------------------------------------------------------------------------

def test_on_a_phone_the_case_pages_do_not_scroll_sideways(app, api, seed_users):
    inspector = api.create_user("inspektor", emri="Telefoni")
    kerkesa_id = api.create_kerkesa(f"Ndriçimi publik në rrugë nuk punon (rasti {uuid.uuid4().hex[:6]}).")
    status, body = api._call("POST", f"/kerkesa/{kerkesa_id}/analyze", {}, token=api.token(inspector))  # the AI cards too
    assert status == 200, body
    api.assign(kerkesa_id, seed_users, inspector_id=inspector["id"])
    login(app, inspector, "/inspektor")
    # a real 390 px phone width (a headless window cannot be narrower than about 500 px)
    app.driver.execute_cdp_cmd("Emulation.setDeviceMetricsOverride",
                               {"width": 390, "height": 844, "deviceScaleFactor": 1, "mobile": True})
    for path, ready in ((f"/kerkesat/{kerkesa_id}/kategorizim", "[data-testid=info-mungon]"),
                        (f"/baza-ligjore?kerkesa={kerkesa_id}", MAIN)):
        app.open(path)
        app.find(ready)
        width, content = app.driver.execute_script(
            "return [document.documentElement.clientWidth, document.documentElement.scrollWidth]")
        assert width == 390 and content <= width, f"{path}: {content} px of content on a {width} px screen"


# --- the best-match label ---------------------------------------------------------------------------

def test_the_best_match_label_stays_on_the_highest_score(app, api, seed_users):
    inspector = api.create_user("inspektor", emri="Perputhja")
    kerkesa_id = assigned_case(api, seed_users, inspector)
    login(app, inspector, "/inspektor")
    open_articles(app, kerkesa_id)
    label = "[data-testid=me-i-perputhshmi]"
    others = "[data-testid=nene-te-tjera] button"

    def labels():
        return len(app.driver.find_elements(By.CSS_SELECTOR, label))

    best = open_nr(app)  # the results come best first
    assert app.find(f"{MAIN} {label}").text.lower() == "rezultati më i përputhshëm" and labels() == 1
    select_other(app, 1)  # a lower score is opened: the label does not follow it
    assert none(app, f"{MAIN} {label}") and labels() == 1
    assert app.find(f"{others}[data-nr='{best}'] {label}")
    app.find(f"{others}[data-nr='{best}']").click()
    app.find(f"{MAIN}[data-nr='{best}'] {label}")
    assert labels() == 1
