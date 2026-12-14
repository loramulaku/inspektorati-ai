"""Selenium (STEP 23): the admin's procesverbal lists in a real browser — deviation reasons,
sample types, inspection types (with the source PDF) and the measures' date — and that only the
admin has them.

The e2e database is shared by every test: each test adds its own entries (unique names) and
puts a changed measure back as it was.
"""

import uuid

from selenium.common.exceptions import StaleElementReferenceException
from selenium.webdriver.common.by import By
from sqlalchemy import select

from app.core import config
from app.db.models import ArsyeDevijimi, Attachment, LlojInspektimi, LlojMostre, MaseShkallezimi
from app.db.session import SessionLocal
from test_procesverbal_ui import PDF

PV_CONFIG = ("/admin/llojet-inspektimit", "/admin/arsyet-devijimit", "/admin/llojet-mostrave", "/admin/masat")


def login(app, user, path):
    app.login(user["email"], user["password"], expect_path=path)


def row(app, list_testid, text):
    """The list row whose text contains `text` (waits for it)."""
    css = f"[data-testid={list_testid}] li"

    def found(d):
        try:
            rows = [r for r in d.find_elements(By.CSS_SELECTOR, css) if text in r.text]
        except StaleElementReferenceException:  # the list re-rendered meanwhile
            return False
        return rows[0] if rows else False

    return app.wait(found, f"row {text!r}")


def click_in_row(app, list_testid, text, testid):
    """Click a row's button; retried while the list re-renders."""
    def attempt(d):
        try:
            row(app, list_testid, text).find_element(By.CSS_SELECTOR, f"[data-testid={testid}]").click()
            return True
        except StaleElementReferenceException:
            return False

    app.wait(attempt, f"{testid} of {text!r}")


def row_has(app, list_testid, text, wanted):
    def check(d):
        try:
            return wanted in row(app, list_testid, text).text
        except StaleElementReferenceException:
            return False

    app.wait(check, f"{wanted!r} in the row {text!r}")


def name_list_round_trip(app, path, model, title):
    """Add → rename → deactivate → delete an entry of a name-only list."""
    app.find(f"[data-testid=sidebar] a[data-nav='{path}']").click()
    app.wait_path(path)
    app.wait(lambda d: d.find_element(By.TAG_NAME, "h1").text == title, title)
    name = f"Hyrje Selenium {uuid.uuid4().hex[:6]}"
    app.type("#k-emri", name)
    app.find("[data-testid=emri-form] button[type=submit]").click()
    app.wait_text("U shtua.")
    entry_id = int(row(app, "lista", name).get_attribute("data-id"))
    click_in_row(app, "lista", name, "ndrysho")
    renamed = f"{name} (e ndryshuar)"
    app.find("#k-emri").clear()
    app.type("#k-emri", renamed)
    app.find("[data-testid=emri-form] button[type=submit]").click()
    app.wait_text("Ndryshimet u ruajtën.")
    click_in_row(app, "lista", renamed, "aktivizo")
    app.wait_text("U çaktivizua.")
    row_has(app, "lista", renamed, "Joaktive")
    with SessionLocal() as db:
        stored = db.get(model, entry_id)
        assert (stored.emri, stored.aktiv) == (renamed, False)
    click_in_row(app, "lista", renamed, "fshi")
    app.confirm()  # the app's "are you sure?" dialog
    app.wait_text("U fshi.")
    with SessionLocal() as db:
        assert db.get(model, entry_id) is None


def test_the_admin_manages_the_deviation_reasons_and_the_sample_types(app, seed_users):
    login(app, seed_users["admin"], "/admin")
    name_list_round_trip(app, "/admin/arsyet-devijimit", ArsyeDevijimi, "Arsyet e devijimit")
    assert "Mbrojtja e shëndetit publik" in app.find("[data-testid=lista]").text  # the seed
    name_list_round_trip(app, "/admin/llojet-mostrave", LlojMostre, "Llojet e mostrave")
    assert "Nuk janë marrë mostra" in app.find("[data-testid=lista]").text


def test_the_admin_adds_an_inspection_type_with_its_source_pdf(app, seed_users, tmp_path):
    login(app, seed_users["admin"], "/admin")
    app.find("[data-testid=sidebar] a[data-nav='/admin/llojet-inspektimit']").click()
    app.wait_path("/admin/llojet-inspektimit")
    row(app, "llojet-inspektimit", "Inspektim i paplanifikuar (ex officio)")  # the seed
    pdf = tmp_path / "manuali.pdf"
    pdf.write_bytes(PDF)
    title = f"Inspektim tematik {uuid.uuid4().hex[:6]}"
    app.type("#li-titulli", title)
    app.type("#li-pershkrimi", "Sipas temës së planit vjetor.")
    app.find("#li-file").send_keys(str(pdf))
    app.find("[data-testid=lloji-inspektimit-form] button[type=submit]").click()
    app.wait_text("U shtua.")
    row_has(app, "llojet-inspektimit", title, "Sipas temës së planit vjetor.")
    row_has(app, "llojet-inspektimit", title, "Shiko dokumentin")
    with SessionLocal() as db:
        kind = db.scalar(select(LlojInspektimi).where(LlojInspektimi.titulli == title))
        attachment = db.get(Attachment, kind.attachment_id)
        assert (config.UPLOAD_DIR / attachment.path).read_bytes() == PDF
    # a non-PDF file is refused
    image = tmp_path / "foto.png"
    image.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 32)
    app.type("#li-titulli", f"{title} 2")
    app.find("#li-file").send_keys(str(image))
    app.find("[data-testid=lloji-inspektimit-form] button[type=submit]").click()
    app.wait_text("Lejohet vetëm një skedar PDF.")
    # remove the PDF, then delete the (unused) type
    click_in_row(app, "llojet-inspektimit", title, "ndrysho")
    app.find("#li-hiq").click()
    app.find("[data-testid=lloji-inspektimit-form] button[type=submit]").click()
    app.wait_text("Ndryshimet u ruajtën.")
    def no_document(d):
        try:
            return not row(app, "llojet-inspektimit", title).find_elements(By.CSS_SELECTOR, "[data-testid=dokumenti]")
        except StaleElementReferenceException:
            return False

    app.wait(no_document, "the PDF link did not go away")
    click_in_row(app, "llojet-inspektimit", title, "fshi")
    app.confirm()  # the app's "are you sure?" dialog
    app.wait_text("U fshi.")
    with SessionLocal() as db:
        assert db.scalar(select(LlojInspektimi).where(LlojInspektimi.titulli == title)) is None


def test_the_admin_makes_a_measure_ask_for_a_date(app, seed_users):
    with SessionLocal() as db:
        measure = db.scalar(select(MaseShkallezimi).where(MaseShkallezimi.emri == "Vërejtje"))
        measure_id, before = measure.id, (measure.kerkon_date, measure.emri_dates)
    login(app, seed_users["admin"], "/admin")
    try:
        app.find("[data-testid=sidebar] a[data-nav='/admin/masat']").click()
        app.wait_path("/admin/masat")
        entry = app.find(f"[data-testid=masat] li[data-id='{measure_id}']")
        assert "Pa datë" in entry.text
        entry.find_element(By.CSS_SELECTOR, "[data-testid=ndrysho]").click()
        app.find("#m-kerkon-date").click()
        app.find("[data-testid=masa-form] button[type=submit]").click()
        app.wait_text("Shkruani emërtimin e datës")  # the label is required
        app.type("#m-emri-dates", "Afati për përmirësim")
        app.find("[data-testid=masa-form] button[type=submit]").click()
        app.wait_text("Ndryshimet u ruajtën.")
        app.wait(lambda d: "Kërkon datë: Afati për përmirësim" in d.find_element(
            By.CSS_SELECTOR, f"[data-testid=masat] li[data-id='{measure_id}']").text)
        with SessionLocal() as db:
            stored = db.get(MaseShkallezimi, measure_id)
            assert (stored.kerkon_date, stored.emri_dates, stored.rendi) == (True, "Afati për përmirësim", 1)
    finally:
        with SessionLocal() as db:
            stored = db.get(MaseShkallezimi, measure_id)
            stored.kerkon_date, stored.emri_dates = before
            db.commit()


def test_only_the_admin_has_the_lists(app, seed_users):
    for role, home in (("drejtor", "/drejtor"), ("inspektor", "/inspektor")):
        login(app, seed_users[role], home)
        app.find("[data-testid=sidebar] nav")
        for link in PV_CONFIG:
            assert app.driver.find_elements(By.CSS_SELECTOR, f"[data-testid=sidebar] a[data-nav='{link}']") == []
        for link in PV_CONFIG:
            app.open(link)
            app.wait_path(home)  # wrong role → the user's own dashboard
        app.logout()
