"""Selenium tests for "Kategorizimi & verifikimi" (EPIC 4).

The backend runs with a fake Gemini (test/e2e/fake_ai_app.py): it always
proposes "Rrugë & Trotuar / Gërmime" with 94% confidence, or fails when the
complaint contains "PA-AI". No real API call is made.
"""

import uuid

from selenium.webdriver.common.by import By
from sqlalchemy import select

from app.db.models import AuditLog, Kategori, Kerkese, Perdorues
from app.db.session import SessionLocal

PROPOSED = "Rrugë & Trotuar / Gërmime"


def unique_text(prefix="Një firmë ndërtimi i ka lënë materialet në trotuar"):
    return f"{prefix} (rasti {uuid.uuid4().hex[:6]})."


def state(kerkesa_id):
    """The complaint's saved values and its audit trail, read from the database."""
    with SessionLocal() as db:
        kerkese = db.get(Kerkese, kerkesa_id)
        kategoria = db.get(Kategori, kerkese.kategori_id).emri if kerkese.kategori_id else None
        log = [(a.veprimi, a.eshte_ai) for a in db.scalars(
            select(AuditLog).where(AuditLog.kerkesa_id == kerkesa_id).order_by(AuditLog.id))]
        return kerkese.status, kategoria, kerkese.urgjenca, kerkese.shkallezim_nivel, log


def radio(app, group, name):
    return app.find(f"[role=radiogroup][aria-label='{group}'] [role=radio][aria-label='{name}']") if group != "Urgjenca" \
        else app.wait(lambda d: d.find_element(
            By.XPATH, f"//*[@role='radiogroup'][@aria-label='Urgjenca']//*[@role='radio'][normalize-space()='{name}']"))


def open_screen(app, seed_users, kerkesa_id, role="inspektor"):
    user = seed_users[role]
    app.login(user["email"], user["password"], expect_path=f"/{role}")
    app.open(f"/kerkesat/{kerkesa_id}/kategorizim")
    app.wait_text("Kategorizimi & verifikimi")


def analyze(app):
    app.click_text("Analizo me AI", "button")
    app.wait_text("AI po analizon kërkesën…")  # loading state while the AI runs
    app.wait_text("Besueshmëria 94%")


def test_dashboard_card_opens_the_screen(app, api, seed_users):
    text = unique_text()
    kerkesa_id = api.create_kerkesa(text)
    user = seed_users["inspektor"]
    app.login(user["email"], user["password"], expect_path="/inspektor")
    app.wait_text("Kërkesa për kategorizim")
    with SessionLocal() as db:
        numri = db.get(Kerkese, kerkesa_id).numri_gjurmimit
    app.find(f"a[href='/kerkesat/{kerkesa_id}/kategorizim']").click()
    app.wait_path(f"/kerkesat/{kerkesa_id}/kategorizim")
    app.wait_text(f"Kërkesa {numri} · konfirmo ose korrigjo AI-në")
    assert text in app.find("[data-testid=teksti-origjinal]").text
    assert "Kjo kërkesë nuk është analizuar ende nga AI." in app.text()
    assert "Arben Krasniqi" in app.text()


def test_ai_analysis_shows_structured_data_and_proposal(app, api, seed_users):
    kerkesa_id = api.create_kerkesa(unique_text())
    open_screen(app, seed_users, kerkesa_id)
    analyze(app)

    text = app.text()
    for expected in ["Lagjja e re", "Firmë ndërtimi", "~2 javë", "Mesme", "Për caktim"]:
        assert expected in text, expected
    chips = app.find("[data-testid=info-mungon]").text
    assert "Emri i firmës" in chips and "Adresa e saktë" in chips
    # the AI's proposal is first in the list and pre-selected
    first = app.find("[role=radiogroup][aria-label='Nënkategoria'] [role=radio]")
    assert first.get_attribute("aria-label") == PROPOSED
    assert first.get_attribute("aria-checked") == "true"
    assert len(app.driver.find_elements(By.CSS_SELECTOR, "[aria-label='Nënkategoria'] [role=radio]")) == 13
    assert state(kerkesa_id)[:3] == ("per_caktim", PROPOSED, "mesme")  # waits for the director


def test_inspector_confirms_the_ai_proposal(app, api, seed_users):
    kerkesa_id = api.create_kerkesa(unique_text())
    open_screen(app, seed_users, kerkesa_id)
    analyze(app)
    app.click_text("Ruaj kategorizimin", "button")
    app.wait_text("Kategorizimi u ruajt. Kërkesa pret caktimin nga drejtori.")

    status, kategoria, urgjenca, nivel, log = state(kerkesa_id)
    # STEP 41: the step is the assigned inspector's choice later; the urgency stays the AI's until then
    assert (status, kategoria, urgjenca, nivel) == ("per_caktim", PROPOSED, "mesme", None)
    assert log == [("ai_kategorizim", True), ("kategorizim_konfirmuar", False)]

    # still correctable until the director assigns it, so still on the dashboard
    app.open("/inspektor")
    app.wait_text("Kërkesa për kategorizim")
    app.find(f"a[href='/kerkesat/{kerkesa_id}/kategorizim']")


def test_the_director_corrects_the_subcategory_only(app, api, seed_users):
    """STEP 41: urgency and escalation step are the assigned inspector's choice: read-only here."""
    kerkesa_id = api.create_kerkesa(unique_text("Makinat parkohen mbi trotuar te shkolla"))
    open_screen(app, seed_users, kerkesa_id, role="drejtor")
    analyze(app)

    box = app.find("[data-testid=kompetenca]")
    assert box.get_attribute("data-readonly") == "true"
    assert all(not r.is_enabled() for r in box.find_elements(By.CSS_SELECTOR, "[role=radio]"))
    assert box.find_element(By.CSS_SELECTOR, "[data-testid=kompetenca-statusi]").text == \
        "I zgjedh inspektori i caktuar, pasi kërkesa t'i caktohet."
    radio(app, "Nënkategoria", "Parkim").click()
    app.wait_text("Po e korrigjoni propozimin e AI-së; ndryshimi regjistrohet.")

    # "Ndrysho" brings back the AI's proposal…
    app.click_text("Ndrysho", "button")
    app.wait(lambda d: radio(app, "Nënkategoria", PROPOSED).get_attribute("aria-checked") == "true")
    # …then correct again and save
    radio(app, "Nënkategoria", "Parkim").click()
    app.click_text("Ruaj kategorizimin", "button")
    app.wait_text("Kategorizimi u ruajt.")

    status, kategoria, urgjenca, nivel, log = state(kerkesa_id)
    assert (status, kategoria, urgjenca, nivel) == ("per_caktim", "Parkim", "mesme", None)
    assert log[-1] == ("kategorizim_korrigjuar", False)


def test_ai_failure_leads_to_manual_categorization(app, api, seed_users):
    kerkesa_id = api.create_kerkesa(unique_text("PA-AI: varrezat janë plot mbeturina"))
    open_screen(app, seed_users, kerkesa_id)
    app.click_text("Analizo me AI", "button")
    app.wait_text("AI nuk arriti ta analizojë këtë kërkesë. Kategorizojeni manualisht ose provoni përsëri.")
    assert state(kerkesa_id)[0] == "per_caktim"  # it still waits for the director

    # nothing pre-selected: saving without a choice is refused
    app.click_text("Ruaj kategorizimin", "button")
    app.wait_text("Zgjidhni nënkategorinë para se të ruani.")

    radio(app, "Nënkategoria", "Varreza").click()
    app.click_text("Ruaj kategorizimin", "button")
    app.wait_text("Kategorizimi u ruajt.")
    status, kategoria, _, _, log = state(kerkesa_id)
    assert (status, kategoria) == ("per_caktim", "Varreza")
    assert log == [("ai_kategorizim_deshtoi", True), ("kategorizim_manual", False)]


def test_admin_cannot_open_the_categorization_screen(app, api, seed_users):
    kerkesa_id = api.create_kerkesa(unique_text())
    admin = seed_users["admin"]
    app.login(admin["email"], admin["password"], expect_path="/admin")
    app.open(f"/kerkesat/{kerkesa_id}/kategorizim")
    app.wait_path("/admin")


def test_after_assignment_and_reload_the_screen_is_read_only(app, api, seed_users):
    kerkesa_id = api.create_kerkesa(unique_text())
    open_screen(app, seed_users, kerkesa_id)
    analyze(app)
    app.click_text("Ruaj kategorizimin", "button")
    app.wait_text("Kategorizimi u ruajt.")
    with SessionLocal() as db:  # the director assigns it to this inspector (STEP 37: anyone else may not open it)
        me = db.scalar(select(Perdorues.id).where(Perdorues.email == seed_users["inspektor"]["email"]))
    api.assign(kerkesa_id, seed_users, inspector_id=me)

    app.driver.refresh()
    app.wait_text("Kjo kërkesë i është caktuar një inspektori dhe ka kaluar në fazën tjetër.")
    assert "Caktuar" in app.text()
    assert not app.driver.find_elements(By.XPATH, "//button[normalize-space()='Ruaj kategorizimin']")
    choices = app.driver.find_elements(By.CSS_SELECTOR, "[data-group=nenkategoria] [role=radio]")
    assert len(choices) == 13 and all(not c.is_enabled() for c in choices)
    assert radio(app, "Nënkategoria", PROPOSED).get_attribute("aria-checked") == "true"
    # STEP 41: now the assigned inspector's own step — "Kompetenca & shkallëzimi" is theirs to choose
    box = app.find("[data-testid=kompetenca]")
    assert box.get_attribute("data-readonly") == "false"
    assert len(box.find_elements(By.CSS_SELECTOR, "[role=radio]")) == 3 + 4


def test_assigned_to_another_inspector_the_case_closes_to_this_one(app, api, seed_users):
    """STEP 37: an unassigned complaint is open to every inspector (whoever takes it categorises it); once the
    director gives it to someone else, this inspector no longer opens it — not its complainant's details,
    not its articles."""
    text = unique_text()
    kerkesa_id = api.create_kerkesa(text)
    open_screen(app, seed_users, kerkesa_id)
    tag = text.split("(rasti ")[1][:6]
    app.wait_text(tag)  # open while unassigned
    other = api.create_user("inspektor", emri="Tjetri")
    api.assign(kerkesa_id, seed_users, inspector_id=other["id"])
    app.driver.refresh()
    app.wait_text("Ky rast nuk është i juaji: e hapin vetëm drejtori dhe inspektorët që punojnë në të.")
    assert tag not in app.text()  # nothing of the complaint is shown
    app.open(f"/baza-ligjore?kerkesa={kerkesa_id}")
    app.wait_text("Ky rast nuk është i juaji: e hapin vetëm drejtori dhe inspektorët që punojnë në të.")


def test_dashboard_says_when_nothing_waits(app, seed_users):
    # move every waiting complaint of earlier tests along, so the list is empty
    with SessionLocal() as db:
        for kerkese in db.scalars(select(Kerkese).where(Kerkese.status.in_(["e_re", "per_caktim"]))):
            kerkese.status = "caktuar"
        db.commit()
    user = seed_users["inspektor"]
    app.login(user["email"], user["password"], expect_path="/inspektor")
    app.wait_text("Nuk ka kërkesa që presin kategorizimin.")
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=kerkesa-per-kategorizim]")
