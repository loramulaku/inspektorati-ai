"""Selenium tests for "Baza ligjore (RAG)" (EPIC 5).

The backend searches the small RAG test index with the real local embedding
model; Gemini is faked (test/e2e/fake_ai_app.py).
"""

import uuid

from selenium.webdriver.common.by import By
from sqlalchemy import select

from app.ai.catalog import load_catalog
from app.db.models import AuditLog, Kerkese, Perdorues
from app.db.session import SessionLocal
from helpers import RAG_TARGETS

CATALOG = load_catalog()
LIGHTING = "Gjysma e llambave në rrugën tonë janë të djegura prej një muaji dhe natën është errësirë e plotë"
DIGGING = "Gropimi i sipërfaqes publike pa lejen e organit kompetent"
UNCERTAIN_NOTE = "Dënimi duhet verifikuar nga inspektori"


def neni(name):
    return CATALOG[RAG_TARGETS[name]]["neni"]


def seed_id(seed_users, role="inspektor"):
    with SessionLocal() as db:
        return db.scalar(select(Perdorues.id).where(Perdorues.email == seed_users[role]["email"]))


def login(app, seed_users, role="inspektor"):
    user = seed_users[role]
    app.login(user["email"], user["password"], expect_path=f"/{role}")


def search(app, query):
    field = app.find("input[aria-label='Kërko në bazën ligjore']")
    field.clear()
    field.send_keys(query)
    app.click_text("Kërko", "button")


def main_article(app):
    return app.find("[data-testid=neni-kryesor]").text


def others(app):
    return app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=nene-te-tjera] button")


def test_manual_search_shows_the_best_article_and_flags_an_uncertain_penalty(app, seed_users):
    login(app, seed_users)
    app.open("/baza-ligjore")  # reached from a case; not in the sidebar
    app.wait_text("Kërkim në bazën ligjore")

    search(app, LIGHTING)
    app.wait(lambda d: main_article(app) == neni("ndricimi"))
    card = app.find("[data-testid=rezultati-kryesor]").text
    assert "rezultati më i përputhshëm" in card.lower()  # the label is uppercased by CSS
    assert app.find("[data-testid=perputhja]").text.endswith("%")
    assert f"Burimi: shp_catalog.json · nr {RAG_TARGETS['ndricimi']}" in card
    assert UNCERTAIN_NOTE in app.find("[data-testid=denimi-pasigurt]").text
    assert "(e pasigurt)" in card
    assert len(others(app)) == 4  # RAG_TOP_K = 5: one main + four similar

    # the full regulation text is hidden until asked for
    full_text = CATALOG[RAG_TARGETS["ndricimi"]]["pershkrimi"][:60]
    assert full_text not in app.text()
    app.click_text("Shfaq tekstin e plotë", "button")
    app.wait_text(full_text)


def test_certain_penalty_is_shown_without_the_flag(app, seed_users):
    login(app, seed_users)
    app.open("/baza-ligjore")
    search(app, DIGGING)
    app.wait(lambda d: main_article(app) == neni("gropimi"))
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=denimi-pasigurt]")
    assert CATALOG[RAG_TARGETS["gropimi"]]["gjoba"][:30] in app.find("[data-testid=rezultati-kryesor]").text


def test_clicking_a_similar_article_shows_it_in_the_main_card(app, seed_users):
    login(app, seed_users, role="drejtor")
    app.open("/baza-ligjore")
    search(app, DIGGING)
    app.wait(lambda d: main_article(app) == neni("gropimi"))

    second = others(app)[0]
    second_neni = second.find_element(By.CSS_SELECTOR, "span span").text
    second.click()
    app.wait(lambda d: main_article(app) == second_neni)
    # the previous best match moved to the list of similar articles
    app.wait(lambda d: any(neni("gropimi") in b.text for b in others(app)))


def test_too_short_search_is_refused(app, seed_users):
    login(app, seed_users)
    app.open("/baza-ligjore")
    search(app, "ab")
    app.wait_text("Shkruani të paktën 3 shkronja.")


def test_from_a_complaint_to_its_articles(app, api, seed_users):
    kerkesa_id = api.create_kerkesa(f"{LIGHTING} (rasti {uuid.uuid4().hex[:6]}).")
    with SessionLocal() as db:
        numri = db.get(Kerkese, kerkesa_id).numri_gjurmimit
    login(app, seed_users)
    # STEP 41: before the assignment nobody chooses articles ("Gjej nenin" is the assigned inspector's), but the
    # suggestions may be looked at
    app.open(f"/kerkesat/{kerkesa_id}/kategorizim")
    app.find("[data-testid=nenet-e-inspektorit] [data-testid=pa-nene]")
    app.open(f"/baza-ligjore?kerkesa={kerkesa_id}")
    app.wait_text(f"Për kërkesën {numri} · pyetja: teksti i qytetarit")
    app.wait(lambda d: main_article(app) == neni("ndricimi"))
    with SessionLocal() as db:
        log = db.scalars(select(AuditLog).where(AuditLog.kerkesa_id == kerkesa_id,
                                                AuditLog.veprimi == "rag_nenet")).all()
        assert len(log) == 1 and log[0].eshte_ai

    # after the AI analysis the formal summary is searched instead
    app.click_text(numri, "a")
    app.wait_path(f"/kerkesat/{kerkesa_id}/kategorizim")
    app.click_text("Analizo me AI", "button")
    app.wait_text("Besueshmëria 94%")
    app.open(f"/baza-ligjore?kerkesa={kerkesa_id}")
    app.wait_text(f"Për kërkesën {numri} · pyetja: përmbledhja e AI-së")
    app.find("[data-testid=rezultati-kryesor]")
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=konfirmo-nenin]")  # nobody's to choose yet


def test_admin_has_no_legal_search(app, seed_users):
    login(app, seed_users, role="admin")
    # the admin's "Baza ligjore" is the legal-basis library (STEP 20), never the RAG search page
    app.find("aside")
    assert app.driver.find_elements(By.CSS_SELECTOR, "aside a[data-nav='/baza-ligjore']") == []
    app.open("/baza-ligjore")
    app.wait_path("/admin")


def test_a_search_without_an_answer_ends_with_a_message_and_a_retry(app, api, seed_users):
    """The spinner is never endless: after 20 s the page says why and offers "Provo përsëri"."""
    def latency(milliseconds):
        app.driver.execute_cdp_cmd("Network.emulateNetworkConditions", {
            "offline": False, "latency": milliseconds, "downloadThroughput": -1, "uploadThroughput": -1})

    kerkesa_id = api.create_kerkesa(f"{LIGHTING} (rasti {uuid.uuid4().hex[:6]}).")
    api.assign(kerkesa_id, seed_users, inspector_id=seed_id(seed_users))  # STEP 41: "Gjej nenin" is the assigned inspector's
    login(app, seed_users)
    app.open(f"/kerkesat/{kerkesa_id}/kategorizim")
    app.wait_text("Gjej nenin në bazën ligjore →")
    app.driver.execute_cdp_cmd("Network.enable", {})
    latency(60000)  # the backend "does not answer"
    app.click_text("Gjej nenin në bazën ligjore →", "a")
    app.wait_text("Duke kërkuar në bazën ligjore")
    app.wait_text("Kërkimi po zgjat më shumë se zakonisht")
    assert "Duke kërkuar në bazën ligjore" not in app.text()

    latency(0)
    app.find("[data-testid=provo-perseri]").click()
    app.wait(lambda d: main_article(app) == neni("ndricimi"))
    assert "Kërkimi po zgjat" not in app.text()
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=provo-perseri]")
