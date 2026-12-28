"""Selenium tests: "Ricakto" and case cancellation (the director cancels; the
inspector requests, the director refuses)."""

import uuid

from selenium.webdriver.common.by import By
from sqlalchemy import select

from app.db.models import AuditLog, Kerkese, Njoftim, Perdorues
from app.db.session import SessionLocal


def unique_text():
    return f"Ndriçimi në rrugë nuk punon prej një muaji (rasti {uuid.uuid4().hex[:6]})."


def user_id(email):
    with SessionLocal() as db:
        return db.scalar(select(Perdorues.id).where(Perdorues.email == email))


def case(kerkesa_id):
    with SessionLocal() as db:
        return db.get(Kerkese, kerkesa_id)


def last_action(kerkesa_id):
    with SessionLocal() as db:
        return db.scalars(select(AuditLog.veprimi).where(AuditLog.kerkesa_id == kerkesa_id).order_by(AuditLog.id)).all()[-1]


def assigned_case(api, seed_users, inspector_email=None):
    kerkesa_id = api.create_kerkesa(unique_text())
    inspector_id = user_id(inspector_email or seed_users["inspektor"]["email"])
    api.assign(kerkesa_id, seed_users, inspector_id=inspector_id)
    return kerkesa_id


def open_tab(app, seed_users, tab):
    director = seed_users["drejtor"]
    app.login(director["email"], director["password"], expect_path="/drejtor")
    app.open("/drejtor/caktimi")
    app.find(f"[role=tab][data-tab='{tab}']").click()


def dialog_submit(app, text):
    dialog = app.find("[data-testid=dialog]")
    if text:
        dialog.find_element(By.CSS_SELECTOR, "#arsyeja").send_keys(text)
    dialog.find_element(By.CSS_SELECTOR, "button[type=submit]").click()


def test_director_reassigns_a_case(app, api, seed_users):
    kerkesa_id = assigned_case(api, seed_users)
    other = api.create_user("inspektor", emri="Tjetri")
    open_tab(app, seed_users, "assigned")
    card = app.find(f"[data-testid=rast-caktuar][data-id='{kerkesa_id}']")
    assert seed_users["inspektor"]["emri"] in card.find_element(By.CSS_SELECTOR, "[data-testid=inspektori]").text
    card.find_element(By.XPATH, ".//button[normalize-space()='Ricakto']").click()
    picker = card.find_element(By.CSS_SELECTOR, "[data-testid=zgjidh-tjeter]")
    picker.find_element(By.CSS_SELECTOR, f"input[value='{other['id']}']").click()
    picker.find_element(By.XPATH, ".//button[normalize-space()='Ricakto']").click()
    app.wait_text(f"u ricaktua te Tjetri Selenium.")

    assert case(kerkesa_id).inspektori_id == other["id"]
    assert last_action(kerkesa_id) == "rikaktim"
    with SessionLocal() as db:
        codes = db.scalars(select(Njoftim.kodi).where(Njoftim.kerkesa_id == kerkesa_id)).all()
    assert "kerkesa_larguar" in codes and codes.count("kerkesa_caktuar") == 2


def test_director_cancels_a_case_with_a_reason(app, api, seed_users):
    kerkesa_id = assigned_case(api, seed_users)
    open_tab(app, seed_users, "assigned")
    card = app.find(f"[data-testid=rast-caktuar][data-id='{kerkesa_id}']")
    card.find_element(By.XPATH, ".//button[normalize-space()='Anulo rastin']").click()
    dialog_submit(app, "Kërkesë e dyfishtë me një rast tjetër")
    app.wait_text(f"Rasti {case(kerkesa_id).numri_gjurmimit} u anulua.")

    row = case(kerkesa_id)
    assert row.status == "anuluar" and row.arsyeja_anulimit == "Kërkesë e dyfishtë me një rast tjetër"
    assert last_action(kerkesa_id) == "anulim"

    # STEP 40: the cancelled cases are the "Të anuluara" tab of "Caktimi i kërkesave" (no page of their own)
    app.open("/drejtor/caktimi?tab=cancelled")
    listed = app.find(f"[data-testid=rast-mbyllur][data-id='{kerkesa_id}']")
    assert "Kërkesë e dyfishtë me një rast tjetër" in listed.find_element(By.CSS_SELECTOR, "[data-testid=anulimi]").text
    # the case screen shows the cancellation
    app.open(f"/kerkesat/{kerkesa_id}/kategorizim")
    assert "Kërkesë e dyfishtë me një rast tjetër" in app.find("[data-testid=anuluar-banner]").text


def test_inspector_requests_cancellation_and_the_director_refuses(app, api, seed_users):
    kerkesa_id = assigned_case(api, seed_users)
    inspector = seed_users["inspektor"]
    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
    app.find(f"[data-testid=rastet-e-mia] li[data-id='{kerkesa_id}'] a").click()
    app.wait_path(f"/kerkesat/{kerkesa_id}/kategorizim")
    panel = app.find("[data-testid=rasti]")
    panel.find_element(By.XPATH, ".//button[normalize-space()='Kërko anulim']").click()
    dialog_submit(app, "Problemi është zgjidhur nga vetë qytetari")
    app.wait_text("Kërkesa për anulim u dërgua te drejtori.")
    badge = app.find("[data-testid=anulim-kerkuar]")
    assert "Anulim i kërkuar" in badge.text and "Problemi është zgjidhur" in badge.text
    assert not app.driver.find_elements(By.XPATH, "//button[normalize-space()='Kërko anulim']")
    assert case(kerkesa_id).anulim_kerkuar_nga == user_id(inspector["email"])

    app.logout()
    open_tab(app, seed_users, "requests")
    card = app.find(f"[data-testid=rast-caktuar][data-id='{kerkesa_id}']")
    assert "Anulim i kërkuar" in card.text
    card.find_element(By.XPATH, ".//button[normalize-space()='Refuzo']").click()
    dialog_submit(app, "Verifikoni sërish në terren")
    app.wait_text("Kërkesa për anulim u refuzua; rasti vazhdon.")

    row = case(kerkesa_id)
    assert row.status == "caktuar" and row.anulim_kerkuar_nga is None
    assert last_action(kerkesa_id) == "anulim_refuzuar"

    # the inspector is told, with the note
    app.logout()
    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
    notes = app.find("[data-testid=njoftimet]")
    app.wait(lambda d: f"Kërkesa juaj për anulimin e {row.numri_gjurmimit} u refuzua." in notes.text)
    assert "Verifikoni sërish në terren" in notes.text


def test_inspector_sees_a_cancelled_case_marked_and_out_of_active_work(app, api, seed_users):
    kerkesa_id = assigned_case(api, seed_users)
    director_token = api.token(seed_users["drejtor"])
    status, body = api._call("POST", f"/kerkesa/{kerkesa_id}/anulo", {"arsyeja": "Jashtë kompetencës"}, token=director_token)
    assert status == 200, body
    inspector = seed_users["inspektor"]
    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
    card = app.find("[data-testid=rastet-e-mia]")
    app.wait(lambda d: card.find_elements(By.CSS_SELECTOR, f"[data-testid=anuluara] li[data-id='{kerkesa_id}']"))
    assert "Anuluar" in card.find_element(By.CSS_SELECTOR, f"[data-testid=anuluara] li[data-id='{kerkesa_id}']").text
    assert not card.find_elements(By.CSS_SELECTOR, f"[data-testid=aktive] li[data-id='{kerkesa_id}']")


def test_switching_language_translates_the_new_labels(app, api, seed_users):
    assigned_case(api, seed_users)
    open_tab(app, seed_users, "assigned")
    app.find("[data-testid=gjuha]").click()
    app.find("[data-lang=en]").click()
    app.wait(lambda d: "Assigned" in d.find_element(By.CSS_SELECTOR, "[role=tab][data-tab='assigned']").text)
    app.wait_text("Reassign")
    app.wait_text("Cancel case")
    app.find("[data-testid=gjuha]").click()
    app.find("[data-lang=sr]").click()
    app.wait_text("Ponovo dodeli")
    # the cancelled cases: a tab of "Caktimi" (STEP 40), shown under it in the menu and on the page
    app.wait(lambda d: "Otkazani" in d.find_element(By.CSS_SELECTOR, "[role=tab][data-tab=cancelled]").text)
