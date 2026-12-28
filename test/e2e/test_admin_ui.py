"""Selenium tests: the admin dashboard (overview, users incl. directors,
categories, audit log)."""

import uuid

from selenium.common.exceptions import StaleElementReferenceException
from selenium.webdriver.common.by import By
from sqlalchemy import select

from app.db.models import Kategori, Perdorues
from app.db.session import SessionLocal


def login_admin(app, seed_users):
    admin = seed_users["admin"]
    app.login(admin["email"], admin["password"], expect_path="/admin")


def test_overview_shows_the_statistics(app, seed_users):
    login_admin(app, seed_users)
    for testid in ("stat-gjithsej", "stat-inspektore", "stat-anuluara"):
        assert app.find(f"[data-testid={testid}]").text.split("\n")[-1].isdigit()
    app.wait_text("Sipas statusit")
    app.wait_text("Sipas inspektorit")


def test_admin_creates_a_director_who_can_log_in(app, seed_users):
    email = f"drejtor.{uuid.uuid4().hex[:6]}@example.com"
    login_admin(app, seed_users)
    app.click_text("Përdoruesit", "a")
    app.click_text("+ Shto përdorues", "button")
    app.type("#u-emri", "Valbona")
    app.type("#u-mbiemri", "Drejtoresha")
    app.type("#u-email", email)
    app.find("#u-role option[value='drejtor']").click()
    app.find("#u-titulli option[value='']").click()
    app.type("#u-password", "Valbona!123")
    app.click_text("Krijo llogarinë", "button")
    app.wait_text("Llogaria për Valbona Drejtoresha u krijua.")
    row = app.find(f"tr[data-email='{email}']")
    assert "Drejtor" in row.text and "Aktiv" in row.text

    app.logout()
    app.login(email, "Valbona!123", expect_path="/drejtor")
    app.wait_text("Caktimi i kërkesave")  # the director's menu


def test_delete_is_refused_for_a_user_with_history(app, api, seed_users):
    busy = api.create_user("inspektor", emri="Mehistori")
    kerkesa_id = api.create_kerkesa(f"Mbeturina pranë shkollës (rasti {uuid.uuid4().hex[:6]}).")
    api.assign(kerkesa_id, seed_users, inspector_id=busy["id"])  # now the inspector has a case
    login_admin(app, seed_users)
    app.open("/admin/perdoruesit")
    row = app.find(f"tr[data-email='{busy['email']}']")
    row.find_element(By.XPATH, ".//button[normalize-space()='Fshi']").click()
    app.confirm()  # the app's "are you sure?" dialog
    app.wait_text("çaktivizojeni në vend që ta fshini")

    clean = api.create_user("drejtor", emri="Pahistori")
    app.driver.refresh()
    app.find(f"tr[data-email='{clean['email']}']").find_element(By.XPATH, ".//button[normalize-space()='Fshi']").click()
    app.confirm()  # the app's "are you sure?" dialog
    app.wait_text("Llogaria e Pahistori Selenium u fshi.")
    with SessionLocal() as db:
        assert db.scalar(select(Perdorues.id).where(Perdorues.email == clean["email"])) is None


def test_admin_adds_edits_and_deletes_a_category(app, seed_users):
    name = f"Ndërtimi {uuid.uuid4().hex[:4]}"
    login_admin(app, seed_users)
    app.click_text("Kategoritë", "a")
    app.wait_path("/admin/kategorite")

    # the seeded ones are protected: no delete button
    with SessionLocal() as db:
        parking_id = db.scalar(select(Kategori.id).where(Kategori.emri == "Parkim"))
    parking = app.find(f"[data-testid=kategoria] li[data-id='{parking_id}']")
    assert "e mbrojtur" in parking.text
    assert not parking.find_elements(By.XPATH, ".//button[normalize-space()='Fshi']")

    app.click_text("+ Shto kategori", "button")
    app.type("#k-emri", name)
    app.find("[data-testid=forma-kategorie] button[type=submit]").click()
    app.wait_text("U shtua.")
    with SessionLocal() as db:
        kategori_id = db.scalar(select(Kategori.id).where(Kategori.emri == name))
    card = app.find(f"[data-testid=kategoria][data-id='{kategori_id}']")

    # edit: add a description
    card.find_element(By.XPATH, ".//button[normalize-space()='Modifiko']").click()
    app.type("#k-pershkrimi", "Leje ndërtimi dhe shkelje urbanistike")
    app.click_text("Ruaj ndryshimet", "button")
    app.wait_text("U ruajt.")
    app.wait_text("Leje ndërtimi dhe shkelje urbanistike")
    with SessionLocal() as db:
        assert db.get(Kategori, kategori_id).pershkrimi == "Leje ndërtimi dhe shkelje urbanistike"

    # delete it again
    app.find(f"[data-testid=kategoria][data-id='{kategori_id}']").find_element(
        By.XPATH, ".//button[normalize-space()='Fshi']").click()
    app.confirm()  # the app's "are you sure?" dialog
    app.wait_text("U fshi.")
    with SessionLocal() as db:
        assert db.get(Kategori, kategori_id) is None


def test_audit_log_lists_and_filters(app, api, seed_users):
    kerkesa_id = api.create_kerkesa(f"Ujë në rrugë (rasti {uuid.uuid4().hex[:6]}).")
    api.assign(kerkesa_id, seed_users)  # at least one recorded action
    login_admin(app, seed_users)
    app.click_text("Auditimi", "a")
    app.wait_path("/admin/audit")
    rows = app.wait(lambda d: d.find_elements(By.CSS_SELECTOR, "[data-testid=audit] tbody tr"))
    assert rows
    options = [o.get_attribute("value") for o in app.driver.find_elements(By.CSS_SELECTOR, "#a-veprimi option")]
    action = next(o for o in options if o)
    app.find(f"#a-veprimi option[value='{action}']").click()

    def only_that_action(d):
        # the table re-renders after the filter: a row replaced meanwhile just means "not yet"
        try:
            rows = d.find_elements(By.CSS_SELECTOR, "[data-testid=audit] tbody tr")
            return bool(rows) and all(r.get_attribute("data-veprimi") == action for r in rows)
        except StaleElementReferenceException:
            return False

    app.wait(only_that_action, "the audit list never showed only the chosen action")


def test_directors_and_inspectors_cannot_open_admin_pages(app, seed_users):
    director = seed_users["drejtor"]
    app.login(director["email"], director["password"], expect_path="/drejtor")
    for path in ("/admin/kategorite", "/admin/audit", "/admin/titujt"):
        app.open(path)
        app.wait_path("/drejtor")
