"""STEP 19 · QA of Parts B and C (browser ↔ API ↔ database).

- the sidebar of each role: exact items, active state, the "Caktimi" tabs,
  the new pages, the old route's redirect, the phone ☰ menu;
- the AI result on screen: subcategory + article searched inside that
  subcategory with the AI summary, the low-confidence and weak-match flags.
The backend uses the fake Gemini (fake_ai_app.py) and the real local RAG model.
"""

import uuid

from selenium.common.exceptions import StaleElementReferenceException
from selenium.webdriver.common.by import By
from sqlalchemy import select

from app.ai.catalog import load_catalog
from app.db.models import AuditLog, Perdorues
from app.db.session import SessionLocal
from helpers import RAG_TARGETS

CATALOG = load_catalog()
# STEP 20 added "Procesverbalet" and the legal-basis library ("Baza ligjore", NOT the RAG search page);
# STEP 22 the "Evidenca" group (register, report, submission types) for the director and the admin
REGISTER = ["/evidenca", "/raporti", "/llojet-parashtreses"]
# STEP 23 the admin's "Procesverbali" group: the lists behind the procesverbal dropdowns
PV_CONFIG = ["/admin/llojet-inspektimit", "/admin/arsyet-devijimit", "/admin/llojet-mostrave", "/admin/masat"]
# STEP 35: "Vendimet për gjobë"; the admin's template page in the procesverbal group
FINES = "/vendimet-gjobe"
# STEP 40: the main flow's pages — the inspector's three lists, the director's two of finished work
INSPECTOR_FLOW = ["/inspektor/kerkesat", "/inspektor/procesverbalet", "/inspektor/vendimet"]
DIRECTOR_FLOW = ["/drejtor/caktimi", "/drejtor/procesverbalet", "/drejtor/vendimet"]
EXPECTED_NAV = {
    "admin": ["/admin", "/admin/perdoruesit", "/admin/titujt", "/admin/kategorite", "/admin/audit",
              "/admin/baza-ligjore", *PV_CONFIG, FINES, "/admin/shablloni-vendimit", *REGISTER, "/raportet"],
    "drejtor": ["/drejtor", *DIRECTOR_FLOW, "/harta", "/drejtor/baza-ligjore", *REGISTER,
                "/biseda", "/drejtor/inspektore", "/drejtor/pushimet", "/raportet", "/njoftimet"],
    "inspektor": ["/inspektor", *INSPECTOR_FLOW, "/harta", "/inspektor/raportet", "/inspektor/pushimet",
                  "/biseda", "/njoftimet"],
}
HOME = {"admin": "/admin", "drejtor": "/drejtor", "inspektor": "/inspektor"}


def login(app, user, path):
    app.login(user["email"], user["password"], expect_path=path)


def top_links(app):
    """The sidebar's main links (sub-items excluded), in order."""
    app.find("[data-testid=sidebar] nav")
    links = app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=sidebar] nav > div > ul > li > a")
    return [a.get_attribute("data-nav") for a in links]


def title_is(title):
    """Wait condition: the page heading reads `title` (React may re-render it meanwhile)."""
    def check(driver):
        try:
            return driver.find_element(By.TAG_NAME, "h1").text == title
        except StaleElementReferenceException:
            return False
    return check


def active_link(app):
    return app.find("[data-testid=sidebar] a[aria-current='page']")


# --- Part C: the sidebar ---------------------------------------------------------------------------

def test_qa_c1_each_role_sees_exactly_its_sidebar(app, seed_users):
    for role in ("admin", "drejtor", "inspektor"):
        login(app, seed_users[role], HOME[role])
        app.wait(lambda d: top_links(app) == EXPECTED_NAV[role], f"{role} sidebar")
        assert active_link(app).get_attribute("data-nav") == HOME[role]
        assert "Regjistro inspektor" not in app.find("[data-testid=sidebar]").text  # merged into Inspektorët
        # the RAG search page stays off the sidebar (reached from the case screen)
        assert app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=sidebar] a[data-nav='/baza-ligjore']") == []
        app.logout()


def test_qa_c2_every_link_opens_its_page_and_becomes_active(app, seed_users):
    titles = {
        "/admin/perdoruesit": "Përdoruesit & rolet", "/admin/titujt": "Titujt e pozitës", "/admin/kategorite": "Kategoritë",
        "/admin/audit": "Auditimi", "/drejtor/caktimi": "Caktimi i kërkesave", "/drejtor/inspektore": "Inspektorët",
        "/drejtor/pushimet": "Pushimet", "/njoftimet": "Njoftimet",
        "/inspektor/kerkesat": "Kërkesat e mia", "/inspektor/procesverbalet": "Procesverbalet", "/inspektor/vendimet": "Vendimet",
        "/drejtor/procesverbalet": "Procesverbalet e përfunduara", "/drejtor/vendimet": "Vendimet e përfunduara",
        "/inspektor/pushimet": "Pushimet e mia",
        "/admin/baza-ligjore": "Baza ligjore e inspektimit", "/drejtor/baza-ligjore": "Baza ligjore e inspektimit",
        "/evidenca": "Evidenca e lëndëve", "/raporti": "Raporti statistikor", "/llojet-parashtreses": "Llojet e parashtresës",
        "/admin/llojet-inspektimit": "Llojet e inspektimit", "/admin/arsyet-devijimit": "Arsyet e devijimit",
        "/admin/llojet-mostrave": "Llojet e mostrave", "/admin/masat": "Masat",
        "/raportet": "Raportet e punës", "/inspektor/raportet": "Raportet e mia", "/biseda": "Biseda e ekipit",
        "/harta": "Harta e ankesave",  # STEP 32's link, missing here until STEP 34
        FINES: "Vendimet për gjobë", "/admin/shablloni-vendimit": "Shablloni i vendimit për gjobë",  # STEP 35
    }
    for role in ("admin", "drejtor", "inspektor"):
        login(app, seed_users[role], HOME[role])
        for target in EXPECTED_NAV[role][1:]:
            app.find(f"[data-testid=sidebar] a[data-nav='{target}']").click()
            app.wait_path(target)
            app.wait(title_is(titles[target]), target)
            assert active_link(app).get_attribute("data-nav") == target
        app.logout()


def test_qa_c3_caktimi_tabs_from_the_sidebar(app, seed_users):
    login(app, seed_users["drejtor"], "/drejtor")
    app.find("[data-testid=sidebar] a[data-nav='/drejtor/caktimi']").click()
    app.wait_path("/drejtor/caktimi")
    sub = "[data-testid=sidebar] a[data-nav='/drejtor/caktimi?tab={}']"
    assert app.find(sub.format("waiting")).get_attribute("aria-current") == "page"  # default tab
    for tab in ("assigned", "requests", "waiting"):
        app.find(sub.format(tab)).click()
        app.wait(lambda d: d.find_element(By.CSS_SELECTOR, f"[role=tab][data-tab='{tab}']").get_attribute(
            "aria-selected") == "true")
        assert app.find(sub.format(tab)).get_attribute("aria-current") == "page"
        assert app.driver.current_url.endswith(f"tab={tab}")
    # a tab clicked on the page shows in the sidebar too
    app.find("[role=tab][data-tab='assigned']").click()
    app.wait(lambda d: d.find_element(By.CSS_SELECTOR, sub.format("assigned")).get_attribute("aria-current") == "page")


def test_qa_c4_inspectors_page_and_the_old_route(app, api, seed_users):
    login(app, seed_users["drejtor"], "/drejtor")
    app.open("/drejtor/inspektore/regjistro")
    app.wait_path("/drejtor/inspektore")  # the old link redirects
    listed = app.find("[data-testid=inspektoret]")
    app.wait(lambda d: seed_users["inspektor"]["email"] in listed.text)  # the list
    assert app.find("#r-emri") and app.find("#r-titulli")  # the register form on the same page


def test_qa_c5_inspector_pages_my_cases_and_notifications(app, api, seed_users):
    inspector = api.create_user("inspektor", emri="Faqet")
    kerkesa_id = api.create_kerkesa(f"Ujë në rrugë (rasti {uuid.uuid4().hex[:6]}).")
    api.assign(kerkesa_id, seed_users, inspector_id=inspector["id"])
    login(app, inspector, "/inspektor")
    app.find("[data-testid=sidebar] a[data-nav='/inspektor/kerkesat']").click()
    app.find(f"[data-testid=kerkesat-e-mia] li[data-id='{kerkesa_id}']")
    app.find("[data-testid=sidebar] a[data-nav='/njoftimet']").click()
    app.wait(lambda d: "Ju është caktuar kërkesa" in d.find_element(By.CSS_SELECTOR, "[data-testid=njoftimet]").text)


def test_qa_c6_roles_cannot_open_other_roles_pages(app, seed_users):
    login(app, seed_users["inspektor"], "/inspektor")
    for path in ("/drejtor/inspektore", "/drejtor/caktimi", "/admin/audit"):
        app.open(path)
        app.wait_path("/inspektor")
    app.logout()
    login(app, seed_users["admin"], "/admin")
    for path in ("/njoftimet", "/drejtor/pushimet", "/inspektor/kerkesat"):
        app.open(path)
        app.wait_path("/admin")


def test_qa_c7_phone_menu(app, seed_users):
    app.driver.set_window_size(390, 844)
    login(app, seed_users["drejtor"], "/drejtor")
    sidebar = app.find("[data-testid=sidebar]")
    assert not sidebar.is_displayed()  # collapsed on a phone
    app.find("[data-testid=menu]").click()
    app.wait(lambda d: sidebar.is_displayed())
    sidebar.find_element(By.CSS_SELECTOR, "a[data-nav='/drejtor/pushimet']").click()
    app.wait_path("/drejtor/pushimet")
    app.wait(lambda d: not d.find_element(By.CSS_SELECTOR, "[data-testid=sidebar]").is_displayed())  # closes itself
    assert app.driver.execute_script("return document.documentElement.scrollWidth <= window.innerWidth + 1")


def test_qa_c8_sidebar_in_english_and_serbian(app, seed_users):
    login(app, seed_users["drejtor"], "/drejtor")
    app.find("[data-testid=gjuha]").click()
    app.find("[data-lang=en]").click()
    app.wait(lambda d: "Inspectors" in d.find_element(By.CSS_SELECTOR, "[data-testid=sidebar]").text)
    assert "TEAM" in app.find("[data-testid=sidebar]").text.upper()  # the group heading (uppercased by CSS)
    app.find("[data-testid=gjuha]").click()
    app.find("[data-lang=sr]").click()
    app.wait(lambda d: "Odsustva" in d.find_element(By.CSS_SELECTOR, "[data-testid=sidebar]").text)


# --- Part B: the AI result on screen -----------------------------------------------------------------

def test_qa_b1_subcategory_and_article_inside_it(app, api, seed_users):
    """Fake AI: "Rrugë & Trotuar / Gërmime" + a formal summary. The article search uses
    the summary and stays inside that subcategory (row 196 is its only labelled row)."""
    kerkesa_id = api.create_kerkesa(f"Materiale ndërtimi në trotuar (rasti {uuid.uuid4().hex[:6]}).")
    login(app, seed_users["inspektor"], "/inspektor")
    app.open(f"/kerkesat/{kerkesa_id}/kategorizim")
    app.click_text("Analizo me AI", "button")
    app.wait_text("Besueshmëria 94%")
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=besueshmeri-e-ulet]")
    proposed = app.find("[data-group=nenkategoria] [role=radio][aria-checked=true]")
    assert proposed.get_attribute("data-name") == "Rrugë & Trotuar / Gërmime"

    # STEP 41: "Gjej nenin" is the assigned inspector's
    with SessionLocal() as db:
        me = db.scalar(select(Perdorues.id).where(Perdorues.email == seed_users["inspektor"]["email"]))
    api.assign(kerkesa_id, seed_users, inspector_id=me)
    app.driver.refresh()
    app.click_text("Gjej nenin në bazën ligjore →", "a")
    app.wait_text("pyetja: përmbledhja e AI-së")
    assert "fusha: Rrugë & Trotuar / Gërmime" in app.find("[data-testid=fusha]").text
    app.wait(lambda d: d.find_element(By.CSS_SELECTOR, "[data-testid=neni-kryesor]").text
             == CATALOG[RAG_TARGETS["gropimi"]]["neni"])
    with SessionLocal() as db:
        audit = db.scalars(select(AuditLog).where(AuditLog.kerkesa_id == kerkesa_id,
                                                  AuditLog.veprimi == "rag_nenet")).all()[-1]
        assert audit.vlera_re["fusha"] == "Rrugë & Trotuar / Gërmime"
        assert audit.vlera_re["burimi_i_pyetjes"] == "permbledhja_ai"


def test_qa_b2_unsure_ai_is_flagged(app, api, seed_users):
    kerkesa_id = api.create_kerkesa(f"PASIGURT: diçka e çuditshme pranë shkollës (rasti {uuid.uuid4().hex[:6]}).")
    login(app, seed_users["inspektor"], "/inspektor")
    app.open(f"/kerkesat/{kerkesa_id}/kategorizim")
    app.click_text("Analizo me AI", "button")
    app.wait_text("Besueshmëria 45%")
    assert "verifikoni nënkategorinë" in app.find("[data-testid=besueshmeri-e-ulet]").text
    app.logout()
    login(app, seed_users["drejtor"], "/drejtor")
    app.open("/drejtor/caktimi")
    card = app.find(f"[data-testid=kerkesa-caktim][data-id='{kerkesa_id}']")
    assert "Besueshmëri e ulët" in card.text


def test_qa_b3_weak_match_is_never_shown_as_final(app, seed_users):
    login(app, seed_users["inspektor"], "/inspektor")
    app.open("/baza-ligjore")
    field = app.find("input[aria-label='Kërko në bazën ligjore']")
    field.send_keys("Receta e byrekut me spinaq dhe djathë")
    app.click_text("Kërko", "button")
    banner = app.find("[data-testid=perputhje-dobet]")
    assert "vetëm sugjerim" in banner.text
    # a real complaint is not flagged
    field = app.find("input[aria-label='Kërko në bazën ligjore']")
    field.clear()
    field.send_keys("Gjysma e llambave në rrugën tonë janë të djegura prej një muaji dhe natën është errësirë e plotë")
    app.click_text("Kërko", "button")
    app.wait(lambda d: d.find_element(By.CSS_SELECTOR, "[data-testid=neni-kryesor]").text
             == CATALOG[RAG_TARGETS["ndricimi"]]["neni"])
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=perputhje-dobet]")
