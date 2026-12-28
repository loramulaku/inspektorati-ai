"""Selenium tests: case assignment (director-in-the-loop), leave, inspector
registration, notifications, and switching the UI language (sq / en / sr).

AI is off for the test backend, so a new complaint goes straight to the
director's queue. Email is never sent (captured by the backend).
"""

import uuid
from datetime import date, timedelta

from selenium.webdriver.common.by import By
from sqlalchemy import delete, select

from app.db.models import AuditLog, Kerkese, Perdorues, Pushim
from app.db.session import SessionLocal
from leave_calendar import badge_text, field, month_of, open_calendar, open_leave, record_return

TODAY = date.today()


def unique_text():
    return f"Kontejnerët nuk janë zbrazur prej dy javësh (rasti {uuid.uuid4().hex[:6]})."


def login(app, user, path):
    app.login(user["email"], user["password"], expect_path=path)


def card(app, kerkesa_id):
    return app.find(f"[data-testid=kerkesa-caktim][data-id='{kerkesa_id}']")


def numri_of(kerkesa_id):
    with SessionLocal() as db:
        return db.get(Kerkese, kerkesa_id).numri_gjurmimit


def user_id(email):
    with SessionLocal() as db:
        return db.scalar(select(Perdorues.id).where(Perdorues.email == email))


def queue(api, seed_users):
    return api._call("GET", "/kerkesa/per-caktim", token=api.token(seed_users["drejtor"]))[1]


def last_audit(kerkesa_id):
    with SessionLocal() as db:
        return db.scalars(select(AuditLog).where(AuditLog.kerkesa_id == kerkesa_id).order_by(AuditLog.id)).all()[-1]


def set_date(app, css, iso):
    """Fill an <input type="date"> the way React notices (its format depends on the browser locale)."""
    app.driver.execute_script(
        "const el = arguments[0];"
        "Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(el, arguments[1]);"
        "el.dispatchEvent(new Event('input', { bubbles: true }));",
        app.find(css), iso,
    )


def test_director_confirms_the_proposed_inspector(app, api, seed_users):
    kerkesa_id = api.create_kerkesa(unique_text())
    proposed = queue(api, seed_users)["propozuar"]
    login(app, seed_users["drejtor"], "/drejtor")
    app.click_text("Caktimi i kërkesave", "a")
    app.wait_path("/drejtor/caktimi")

    box = card(app, kerkesa_id)
    assert f"{proposed['emri']} {proposed['mbiemri']}" in box.find_element(By.CSS_SELECTOR, "[data-testid=propozuar]").text
    assert "Kontejnerët nuk janë zbrazur" in box.text  # the complaint text (data) is shown as written
    box.find_element(By.XPATH, ".//button[normalize-space()='Konfirmo']").click()
    app.wait_text(f"Kërkesa {numri_of(kerkesa_id)} iu caktua {proposed['emri']} {proposed['mbiemri']}.")
    # the toast comes first, the list reloads right after it
    app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, f"[data-testid=kerkesa-caktim][data-id='{kerkesa_id}']"),
             "the assigned case stayed in the list")

    with SessionLocal() as db:
        kerkese = db.get(Kerkese, kerkesa_id)
        assert (kerkese.status, kerkese.inspektori_id) == ("caktuar", proposed["id"])
        assert kerkese.caktuar_nga == user_id(seed_users["drejtor"]["email"]) and kerkese.caktuar_at
    audit = last_audit(kerkesa_id)
    assert (audit.veprimi, audit.eshte_ai, audit.vlera_re["override"]) == ("caktim_propozuar", False, False)


def test_choose_another_overrides_and_moves_the_rotation(app, api, seed_users):
    api.create_user("inspektor", emri="Rezervë")  # make sure there are at least two to choose from
    kerkesa_id = api.create_kerkesa(unique_text())
    before = queue(api, seed_users)
    proposed = before["propozuar"]
    other = next(i for i in before["te_lire"] if i["id"] != proposed["id"])

    login(app, seed_users["drejtor"], "/drejtor")
    app.open("/drejtor/caktimi")
    box = card(app, kerkesa_id)
    box.find_element(By.XPATH, ".//button[normalize-space()='Zgjidh tjetër']").click()
    picker = box.find_element(By.CSS_SELECTOR, "[data-testid=zgjidh-tjeter]")
    picker.find_element(By.CSS_SELECTOR, f"input[value='{other['id']}']").click()
    picker.find_element(By.XPATH, ".//button[normalize-space()='Cakto']").click()
    app.wait_text(f"iu caktua {other['emri']} {other['mbiemri']}.")

    with SessionLocal() as db:
        assert db.get(Kerkese, kerkesa_id).inspektori_id == other["id"]
    audit = last_audit(kerkesa_id)
    assert audit.veprimi == "caktim_ndryshuar"
    assert audit.vlera_re["propozuar_id"] == proposed["id"] and audit.vlera_re["inspektori_id"] == other["id"]

    # the next proposal follows the ACTUAL assignment
    api.create_kerkesa(unique_text())
    after = queue(api, seed_users)
    ids = [i["id"] for i in after["te_lire"]]
    expected = next((i for i in ids if i > other["id"]), ids[0])
    assert after["propozuar"]["id"] == expected
    app.driver.refresh()
    expected_name = next(f"{i['emri']} {i['mbiemri']}" for i in after["te_lire"] if i["id"] == expected)
    app.wait(lambda d: expected_name in d.find_element(By.CSS_SELECTOR, "[data-testid=propozuar]").text)


def test_inspector_gets_the_notification(app, api, seed_users):
    kerkesa_id = api.create_kerkesa(unique_text())
    inspector = seed_users["inspektor"]
    api.assign(kerkesa_id, seed_users, inspector_id=user_id(inspector["email"]))
    login(app, inspector, "/inspektor")
    notes = app.find("[data-testid=njoftimet]")
    app.wait(lambda d: f"Ju është caktuar kërkesa {numri_of(kerkesa_id)}." in notes.text)


def test_leave_removes_from_the_pick_list_and_a_late_return_warns(app, api, seed_users):
    resting = api.create_user("inspektor", emri="Pushuesi")
    login(app, seed_users["drejtor"], "/drejtor")
    app.click_text("Pushimet", "a")
    app.wait_path("/drejtor/pushimet")

    # set a leave from today, through the form
    app.find("#p-inspektori option[value='%s']" % resting["id"]).click()
    set_date(app, "#p-fillimi", TODAY.isoformat())
    set_date(app, "#p-kthimi", (TODAY + timedelta(days=3)).isoformat())
    app.click_text("Ruaj pushimin", "button")
    app.wait_text(f"Pushimi për Pushuesi Selenium u ruajt.")
    row = app.find(f"[data-testid=inspektoret] li[data-id='{resting['id']}']")
    back = (TODAY + timedelta(days=3)).strftime("%d.%m.%Y")
    app.wait(lambda d: f"Në pushim · kthim {back}" in row.text)

    # not pickable while on leave
    kerkesa_id = api.create_kerkesa(unique_text())
    app.open("/drejtor/caktimi")
    box = card(app, kerkesa_id)
    box.find_element(By.XPATH, ".//button[normalize-space()='Zgjidh tjetër']").click()
    picker = box.find_element(By.CSS_SELECTOR, "[data-testid=zgjidh-tjeter]")
    assert not picker.find_elements(By.CSS_SELECTOR, f"input[value='{resting['id']}']")
    assert resting["id"] not in [i["id"] for i in queue(api, seed_users)["te_lire"]]

    # a past leave (expected back 2 days ago) recorded today: late -> warning
    late = api.create_user("inspektor", emri="Vonuesi")
    with SessionLocal() as db:
        db.add(Pushim(inspektori_id=late["id"], lloji="vjetor", data_fillimit=TODAY - timedelta(days=6),
                      data_parashikuar_kthimit=TODAY - timedelta(days=2)))
        db.commit()
        leave_id = db.scalar(select(Pushim.id).where(Pushim.inspektori_id == late["id"]))
    # STEP 29: recorded from the leave calendar's details panel
    open_calendar(app, month_of(TODAY - timedelta(days=3)), late["id"])
    drawer = open_leave(app, leave_id)
    record_return(app)
    app.wait_text("Kthimi u regjistrua.")
    app.wait(lambda d: badge_text(app) == "U kthye me vonesë")
    assert field(drawer, "verejtja").endswith("Kthim me vonesë: 2 ditë")
    with SessionLocal() as db:
        assert db.get(Pushim, leave_id).ne_kohe is False


def test_no_available_inspector_is_shown_clearly(app, api, seed_users):
    kerkesa_id = api.create_kerkesa(unique_text())
    with SessionLocal() as db:
        inspectors = db.scalars(select(Perdorues.id).where(Perdorues.role == "inspektor", Perdorues.aktiv.is_(True))).all()
        # back tomorrow: the planned return day is the first day back (STEP 29), so today they are away
        busy = [Pushim(inspektori_id=i, lloji="tjeter", data_fillimit=TODAY, data_parashikuar_kthimit=TODAY + timedelta(days=1),
                       verejtje="e2e") for i in inspectors]
        db.add_all(busy)
        db.commit()
    try:
        login(app, seed_users["drejtor"], "/drejtor")
        app.open("/drejtor/caktimi")
        app.find("[data-testid=pa-inspektor]")
        app.wait_text("Asnjë inspektor nuk është i disponueshëm")
        box = card(app, kerkesa_id)
        assert "Asnjë propozim" in box.text
        assert not box.find_element(By.XPATH, ".//button[normalize-space()='Konfirmo']").is_enabled()
        assert not box.find_element(By.XPATH, ".//button[normalize-space()='Zgjidh tjetër']").is_enabled()
    finally:
        with SessionLocal() as db:
            db.execute(delete(Pushim).where(Pushim.verejtje == "e2e", Pushim.data_fillimit == TODAY))
            db.commit()


def test_director_registers_an_inspector(app, api, seed_users):
    email = f"e2e.regjistrim.{uuid.uuid4().hex[:6]}@example.com"
    login(app, seed_users["drejtor"], "/drejtor")
    app.click_text("Inspektorët", "a")
    app.wait_path("/drejtor/inspektore")
    app.type("#r-emri", "Liridon")
    app.type("#r-mbiemri", "Berisha")
    app.type("#r-email", email)
    app.type("#r-password", "Fjalekalim!1")
    app.click_text("Regjistro inspektorin", "button")
    app.wait_text("Inspektori Liridon Berisha u regjistrua dhe hyn në rotacion.")
    with SessionLocal() as db:
        user = db.scalar(select(Perdorues).where(Perdorues.email == email))
        assert user.role == "inspektor" and user.aktiv and user.titull_id is not None
    assert user.id in [i["id"] for i in queue(api, seed_users)["te_lire"]]


def test_inspectors_cannot_open_the_directors_pages(app, seed_users):
    login(app, seed_users["inspektor"], "/inspektor")
    assert "Caktimi i kërkesave" not in app.find("aside").text
    app.open("/drejtor/caktimi")
    app.wait_path("/inspektor")


def test_language_switch_changes_the_ui_and_is_remembered(app, seed_users):
    app.open("/")
    app.wait_text("Raporto problemin.")
    app.find("[data-testid=gjuha]").click()
    app.find("[data-lang=en]").click()
    app.wait_text("Report the problem.")
    assert app.local_storage("gjuha") == "en"

    login(app, seed_users["drejtor"], "/drejtor")
    nav = app.find("aside")
    app.wait(lambda d: "Request assignment" in nav.text and "Leave" in nav.text)  # STEP 40: "requests"
    app.driver.refresh()  # the choice survives a reload
    app.wait(lambda d: "Request assignment" in d.find_element(By.TAG_NAME, "aside").text)

    app.find("[data-testid=gjuha]").click()
    app.find("[data-lang=sr]").click()
    app.wait(lambda d: "Dodela zahteva" in d.find_element(By.TAG_NAME, "aside").text)
    app.open("/drejtor/caktimi")
    app.wait_text("Algoritam rotacije predlaže")
    assert app.driver.find_element(By.TAG_NAME, "html").get_attribute("lang") == "sr"

    app.find("[data-testid=gjuha]").click()
    app.find("[data-lang=sq]").click()
    app.wait_text("Algoritmi i rotacionit propozon")
