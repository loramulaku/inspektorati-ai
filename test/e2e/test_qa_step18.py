"""STEP 19 · Part A — end-to-end QA of STEP 18 (frontend ↔ backend ↔ database).

One test per checklist item of docs/19. Each goes through the real UI and checks
the database and the captured email (EMAIL_CAPTURE_FILE, never really sent).
"""

import uuid
from datetime import date, timedelta

from selenium.webdriver.common.by import By
from sqlalchemy import select

from app.db.models import AuditLog, Kerkese, Njoftim, Perdorues, Pushim
from app.db.session import SessionLocal
from test_kerkesa_ui import accept_declaration, fill_valid, open_form, submit

TODAY = date.today()


# --- helpers ---------------------------------------------------------------------------------

def login(app, user, path):
    app.login(user["email"], user["password"], expect_path=path)


def db_user(email):
    with SessionLocal() as db:
        return db.scalar(select(Perdorues).where(Perdorues.email == email))


def kerkese_by_numri(numri):
    with SessionLocal() as db:
        return db.scalar(select(Kerkese).where(Kerkese.numri_gjurmimit == numri))


def kerkese(kerkesa_id):
    with SessionLocal() as db:
        return db.get(Kerkese, kerkesa_id)


def audit_actions(kerkesa_id):
    with SessionLocal() as db:
        return db.scalars(select(AuditLog.veprimi).where(AuditLog.kerkesa_id == kerkesa_id).order_by(AuditLog.id)).all()


def note_codes(user_id, kerkesa_id):
    with SessionLocal() as db:
        return db.scalars(select(Njoftim.kodi).where(Njoftim.perdoruesi_id == user_id,
                                                     Njoftim.kerkesa_id == kerkesa_id).order_by(Njoftim.id)).all()


def queue(api, seed_users):
    return api._call("GET", "/kerkesa/per-caktim", token=api.token(seed_users["drejtor"]))[1]


def citizen_submits(app, text):
    """A citizen fills the public form; returns the tracking number."""
    open_form(app)
    fill_valid(app)
    pershkrimi = app.find("#pershkrimi")
    pershkrimi.clear()
    pershkrimi.send_keys(text)
    accept_declaration(app)
    submit(app)
    return app.find("[data-testid=numri-gjurmimit]").text


def set_date(app, css, iso):
    """Fill an <input type="date"> the way React notices."""
    app.driver.execute_script(
        "const el = arguments[0];"
        "Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(el, arguments[1]);"
        "el.dispatchEvent(new Event('input', { bubbles: true }));",
        app.find(css), iso,
    )


def dialog_submit(app, text):
    dialog = app.find("[data-testid=dialog]")
    if text:
        dialog.find_element(By.CSS_SELECTOR, "#arsyeja").send_keys(text)
    dialog.find_element(By.CSS_SELECTOR, "button[type=submit]").click()


def unique(text):
    return f"{text} (rasti {uuid.uuid4().hex[:6]})."


# --- 1. admin creates a director who can log in --------------------------------------------------

def test_qa_1_admin_creates_a_director_who_logs_in(app, seed_users):
    email = f"qa.drejtor.{uuid.uuid4().hex[:6]}@example.com"
    login(app, seed_users["admin"], "/admin")
    app.click_text("Përdoruesit", "a")
    app.click_text("+ Shto përdorues", "button")
    app.type("#u-emri", "Qendresa")
    app.type("#u-mbiemri", "Drejtore")
    app.type("#u-email", email)
    app.find("#u-role option[value='drejtor']").click()
    app.type("#u-password", "Qendresa!123")
    app.click_text("Krijo llogarinë", "button")
    app.wait_text("Llogaria për Qendresa Drejtore u krijua.")
    assert db_user(email).role == "drejtor"

    app.logout()
    app.login(email, "Qendresa!123", expect_path="/drejtor")
    app.wait_text("Caktimi i rasteve")


# --- 2. the director registers an inspector (with a title) who can log in -----------------------------

def test_qa_2_director_registers_an_inspector_who_logs_in(app, api, seed_users):
    email = f"qa.inspektor.{uuid.uuid4().hex[:6]}@example.com"
    login(app, seed_users["drejtor"], "/drejtor")
    app.open("/drejtor/inspektore")
    app.type("#r-emri", "Arton")
    app.type("#r-mbiemri", "Inspektori")
    app.type("#r-email", email)
    app.type("#r-password", "Arton!12345")
    assert app.find("#r-titulli").get_attribute("value")  # the job title is chosen
    app.click_text("Regjistro inspektorin", "button")
    app.wait_text("Inspektori Arton Inspektori u regjistrua dhe hyn në rotacion.")
    user = db_user(email)
    assert user.role == "inspektor" and user.titull_id is not None and user.aktiv
    assert user.id in [i["id"] for i in queue(api, seed_users)["te_lire"]]  # joined the rotation

    app.logout()
    app.login(email, "Arton!12345", expect_path="/inspektor")
    app.wait_text("Rastet e mia")


# --- 3. queue → proposal → Konfirmo / Zgjidh tjetër → notification + email ------------------------------

def test_qa_3_complaint_is_proposed_assigned_and_the_inspector_is_told(app, api, seed_users, emails):
    numri = citizen_submits(app, unique("Kontejnerët pranë shkollës nuk janë zbrazur"))
    case = kerkese_by_numri(numri)
    assert case.status == "per_caktim"  # in the director's queue
    proposed = queue(api, seed_users)["propozuar"]

    login(app, seed_users["drejtor"], "/drejtor")
    app.open("/drejtor/caktimi")
    box = app.find(f"[data-testid=kerkesa-caktim][data-id='{case.id}']")
    assert f"{proposed['emri']} {proposed['mbiemri']}" in box.find_element(By.CSS_SELECTOR, "[data-testid=propozuar]").text
    box.find_element(By.XPATH, ".//button[normalize-space()='Konfirmo']").click()
    app.wait_text(f"Kërkesa {numri} iu caktua {proposed['emri']} {proposed['mbiemri']}.")
    assigned = kerkese(case.id)
    assert (assigned.status, assigned.inspektori_id) == ("caktuar", proposed["id"])
    assert audit_actions(case.id)[-1] == "caktim_propozuar"
    assert note_codes(proposed["id"], case.id) == ["kerkesa_caktuar"]
    mail = emails()[-1]
    assert mail["to"] == db_user_by_id(proposed["id"]).email
    assert numri in mail["subject"] and f"/kerkesat/{case.id}/kategorizim" in mail["body"]

    # "Zgjidh tjetër": a fresh inspector we can log in as
    chosen = api.create_user("inspektor", emri="Zgjedhuri")
    numri2 = citizen_submits(app, unique("Gropë e madhe në trotuar te stacioni"))
    case2 = kerkese_by_numri(numri2)
    app.open("/drejtor/caktimi")  # still logged in as the director
    box = app.find(f"[data-testid=kerkesa-caktim][data-id='{case2.id}']")
    box.find_element(By.XPATH, ".//button[normalize-space()='Zgjidh tjetër']").click()
    picker = box.find_element(By.CSS_SELECTOR, "[data-testid=zgjidh-tjeter]")
    picker.find_element(By.CSS_SELECTOR, f"input[value='{chosen['id']}']").click()
    picker.find_element(By.XPATH, ".//button[normalize-space()='Cakto']").click()
    app.wait_text(f"Kërkesa {numri2} iu caktua Zgjedhuri Selenium.")
    assert kerkese(case2.id).inspektori_id == chosen["id"]
    assert audit_actions(case2.id)[-1] in ("caktim_ndryshuar", "caktim_propozuar")
    assert emails()[-1]["to"] == chosen["email"]

    # the inspector sees it: notification + "Rastet e mia"
    app.logout()
    login(app, chosen, "/inspektor")
    app.wait(lambda d: f"Ju është caktuar kërkesa {numri2}." in d.find_element(By.CSS_SELECTOR, "[data-testid=njoftimet]").text)
    app.find(f"[data-testid=rastet-e-mia] li[data-id='{case2.id}']")


def db_user_by_id(user_id):
    with SessionLocal() as db:
        return db.get(Perdorues, user_id)


# --- 4. "Ricakto" ------------------------------------------------------------------------------------------

def test_qa_4_reassign_moves_the_case_and_tells_both(app, api, seed_users, emails):
    first = api.create_user("inspektor", emri="Pari")
    second = api.create_user("inspektor", emri="Dyti")
    kerkesa_id = api.create_kerkesa(unique("Ndriçimi në rrugë nuk punon"))
    api.assign(kerkesa_id, seed_users, inspector_id=first["id"])

    login(app, seed_users["drejtor"], "/drejtor")
    app.open("/drejtor/caktimi?tab=assigned")
    app.find("[role=tab][data-tab='assigned']").click()
    card = app.find(f"[data-testid=rast-caktuar][data-id='{kerkesa_id}']")
    card.find_element(By.XPATH, ".//button[normalize-space()='Ricakto']").click()
    picker = card.find_element(By.CSS_SELECTOR, "[data-testid=zgjidh-tjeter]")
    # the current inspector is not offered (same-inspector reassignment is impossible here)
    assert not picker.find_elements(By.CSS_SELECTOR, f"input[value='{first['id']}']")
    picker.find_element(By.CSS_SELECTOR, f"input[value='{second['id']}']").click()
    picker.find_element(By.XPATH, ".//button[normalize-space()='Ricakto']").click()
    app.wait_text("u ricaktua te Dyti Selenium.")

    assert kerkese(kerkesa_id).inspektori_id == second["id"]
    assert audit_actions(kerkesa_id)[-1] == "rikaktim"
    assert note_codes(first["id"], kerkesa_id) == ["kerkesa_caktuar", "kerkesa_larguar"]
    assert note_codes(second["id"], kerkesa_id) == ["kerkesa_caktuar"]
    assert emails()[-1]["to"] == second["email"]
    # and the API refuses the same inspector
    status, body = api._call("POST", f"/kerkesa/{kerkesa_id}/cakto", {"inspektori_id": second["id"]},
                             token=api.token(seed_users["drejtor"]))
    assert status == 409 and body["code"] == "already_assigned_to_inspector"


# --- 5. cancellation, both paths -----------------------------------------------------------------------------

def test_qa_5_cancellation_both_paths_and_what_each_side_sees(app, api, seed_users):
    inspector = api.create_user("inspektor", emri="Anulimi")

    # path 1: the director cancels directly, with a reason
    direct = api.create_kerkesa(unique("Mbeturina te tregu"))
    api.assign(direct, seed_users, inspector_id=inspector["id"])
    login(app, seed_users["drejtor"], "/drejtor")
    app.open("/drejtor/caktimi")
    app.find("[role=tab][data-tab='assigned']").click()
    app.find(f"[data-testid=rast-caktuar][data-id='{direct}']").find_element(
        By.XPATH, ".//button[normalize-space()='Anulo rastin']").click()
    dialog_submit(app, "Ankesë e dyfishtë — sekret i brendshëm")
    app.wait_text(f"Rasti {kerkese(direct).numri_gjurmimit} u anulua.")
    row = kerkese(direct)
    assert row.status == "anuluar" and row.arsyeja_anulimit == "Ankesë e dyfishtë — sekret i brendshëm"
    assert audit_actions(direct)[-1] == "anulim"
    assert note_codes(inspector["id"], direct)[-1] == "kerkesa_anuluar"

    # path 2a: the inspector requests, the director confirms
    confirmed = api.create_kerkesa(unique("Parkim mbi trotuar"))
    api.assign(confirmed, seed_users, inspector_id=inspector["id"])
    # path 2b: the inspector requests, the director refuses
    refused = api.create_kerkesa(unique("Qen endacak në park"))
    api.assign(refused, seed_users, inspector_id=inspector["id"])
    app.logout()
    login(app, inspector, "/inspektor")
    for kerkesa_id, reason in ((confirmed, "U zgjidh nga pronari"), (refused, "Nuk gjeta asgjë")):
        app.open(f"/kerkesat/{kerkesa_id}/kategorizim")
        app.find("[data-testid=rasti]").find_element(By.XPATH, ".//button[normalize-space()='Kërko anulim']").click()
        dialog_submit(app, reason)
        app.wait_text("Kërkesa për anulim u dërgua te drejtori.")
        assert "Anulim i kërkuar" in app.find("[data-testid=anulim-kerkuar]").text
        assert kerkese(kerkesa_id).status == "caktuar"

    app.logout()
    login(app, seed_users["drejtor"], "/drejtor")
    app.open("/drejtor/caktimi")
    app.find("[role=tab][data-tab='requests']").click()
    app.find(f"[data-testid=rast-caktuar][data-id='{confirmed}']").find_element(
        By.XPATH, ".//button[normalize-space()='Konfirmo anulimin']").click()
    app.confirm()  # STEP 27: approving the request is asked first
    app.wait_text(f"Rasti {kerkese(confirmed).numri_gjurmimit} u anulua.")
    assert kerkese(confirmed).arsyeja_anulimit == "U zgjidh nga pronari"  # the inspector's reason is kept
    app.find(f"[data-testid=rast-caktuar][data-id='{refused}']").find_element(
        By.XPATH, ".//button[normalize-space()='Refuzo']").click()
    dialog_submit(app, "Shkoni sërish në terren")
    app.wait_text("Kërkesa për anulim u refuzua; rasti vazhdon.")
    assert kerkese(refused).status == "caktuar" and kerkese(refused).anulim_kerkuar_nga is None
    assert note_codes(inspector["id"], refused)[-1] == "anulim_refuzuar"

    # "Rastet e anuluara" lists both cancelled cases
    app.click_text("Rastet e anuluara", "a")
    table = app.find("[data-testid=te-anuluarat]")
    for kerkesa_id in (direct, confirmed):
        table.find_element(By.CSS_SELECTOR, f"tr[data-id='{kerkesa_id}']")

    # the inspector sees them as "Anuluar", out of active work; the refused one stays active
    app.logout()
    login(app, inspector, "/inspektor")
    mine = app.find("[data-testid=rastet-e-mia]")
    app.wait(lambda d: mine.find_elements(By.CSS_SELECTOR, f"[data-testid=anuluara] li[data-id='{direct}']"))
    assert "Anuluar" in mine.find_element(By.CSS_SELECTOR, f"[data-testid=anuluara] li[data-id='{confirmed}']").text
    assert mine.find_elements(By.CSS_SELECTOR, f"[data-testid=aktive] li[data-id='{refused}']")

    # the citizen sees only "E mbyllur" — never the reason
    app.logout()
    app.open(f"/gjurmo/{kerkese(direct).numri_gjurmimit}")
    result = app.find("[data-testid=rezultati]").text
    assert "E MBYLLUR" in result
    assert "sekret" not in app.text() and "dyfishtë" not in app.text()


# --- 6. leave --------------------------------------------------------------------------------------------------

def test_qa_6_leave_rules_and_the_rotation(app, api, seed_users):
    resting = api.create_user("inspektor", emri="Pushuesi")
    login(app, seed_users["drejtor"], "/drejtor")
    app.open("/drejtor/pushimet")

    def set_leave(start, end):
        app.find(f"#p-inspektori option[value='{resting['id']}']").click()
        set_date(app, "#p-fillimi", start.isoformat())
        set_date(app, "#p-kthimi", end.isoformat())
        app.click_text("Ruaj pushimin", "button")

    # rule: expected return ≥ start
    set_leave(TODAY, TODAY - timedelta(days=1))
    app.wait_text("Data e kthimit nuk mund të jetë para datës së fillimit")
    # a valid leave from today
    set_leave(TODAY, TODAY + timedelta(days=3))
    app.wait_text("Pushimi për Pushuesi Selenium u ruajt.")
    # rule: no overlap with an open leave
    set_leave(TODAY + timedelta(days=1), TODAY + timedelta(days=5))
    app.wait_text("Inspektori ka tashmë një pushim të hapur në këto data")

    # out of the proposals and the pick list
    available = [i["id"] for i in queue(api, seed_users)["te_lire"]]
    assert resting["id"] not in available
    row = app.find(f"[data-testid=inspektoret] li[data-id='{resting['id']}']")
    app.wait(lambda d: "Në pushim deri" in row.text)
    with SessionLocal() as db:
        leave_id = db.scalar(select(Pushim.id).where(Pushim.inspektori_id == resting["id"]))

    # rule: the return cannot be before the start
    leave_row = app.find(f"[data-testid=pushimet] tr[data-id='{leave_id}']")
    leave_row.find_element(By.XPATH, ".//button[normalize-space()='Regjistro kthimin']").click()
    set_date(app, f"#kthimi-{leave_id}", (TODAY - timedelta(days=1)).isoformat())
    leave_row.find_element(By.XPATH, ".//button[normalize-space()='Ruaj kthimin']").click()
    app.wait_text("Data e kthimit nuk mund të jetë para fillimit të pushimit")
    # back today, before the expected day: on time ✓
    set_date(app, f"#kthimi-{leave_id}", TODAY.isoformat())
    leave_row.find_element(By.XPATH, ".//button[normalize-space()='Ruaj kthimin']").click()
    app.wait_text("Kthimi u regjistrua.")
    mark = app.find(f"[data-testid=pushimet] tr[data-id='{leave_id}'] [data-testid=kthimi-shenja]")
    assert "✓ Në kohë" in mark.text
    # rule: recorded once — no second "Regjistro kthimin" for this leave
    assert not app.find(f"[data-testid=pushimet] tr[data-id='{leave_id}']").find_elements(
        By.XPATH, ".//button[normalize-space()='Regjistro kthimin']")
    # back in the rotation
    assert resting["id"] in [i["id"] for i in queue(api, seed_users)["te_lire"]]
    app.wait(lambda d: "Në punë" in d.find_element(
        By.CSS_SELECTOR, f"[data-testid=inspektoret] li[data-id='{resting['id']}']").text)

    # a late return: ⚠ with the director's note
    set_leave(TODAY - timedelta(days=8), TODAY - timedelta(days=3))
    app.wait_text("Pushimi për Pushuesi Selenium u ruajt.")
    with SessionLocal() as db:
        late_id = db.scalar(select(Pushim.id).where(Pushim.inspektori_id == resting["id"], Pushim.ne_kohe.is_(None)))
    late_row = app.find(f"[data-testid=pushimet] tr[data-id='{late_id}']")
    late_row.find_element(By.XPATH, ".//button[normalize-space()='Regjistro kthimin']").click()
    app.type(f"#kthimi-shenim-{late_id}", "Pa njoftuar paraprakisht")
    late_row.find_element(By.XPATH, ".//button[normalize-space()='Ruaj kthimin']").click()
    app.wait_text("Kthimi u regjistrua.")
    mark = app.find(f"[data-testid=pushimet] tr[data-id='{late_id}'] [data-testid=kthimi-shenja]")
    assert "⚠ Me vonesë" in mark.text and "Pa njoftuar paraprakisht" in mark.text
    with SessionLocal() as db:
        assert db.get(Pushim, late_id).ne_kohe is False
