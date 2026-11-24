"""Selenium (STEP 20): the case team, the legal-basis library and the procesverbal,
end to end (browser -> API -> database -> PDF).

The director adds a second inspector to a case and uploads a legal basis; the
primary inspector creates the procesverbal from "Rastet e mia", fills it mostly
with dropdowns and toggles, it autosaves, survives a reload, is confirmed and the
PDF is downloaded and checked.
"""

import time
import uuid
from datetime import date

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select
from sqlalchemy import select

from app.db.models import (
    ArsyeDevijimi,
    BazaLigjore,
    KerkesaInspektor,
    Kerkese,
    LlojMostre,
    Perdorues,
    Procesverbal,
    ProcesverbalBaza,
    ProcesverbalMoster,
)
from app.db.session import SessionLocal
from pdf_view import open_viewer, pages_text, print_and_close

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def db_get(model, row_id):
    with SessionLocal() as db:
        return db.get(model, row_id)


def set_value(app, css, value):
    """Set an <input type=date|time> the way a user's picker would (React sees the change)."""
    element = app.find(css)
    app.driver.execute_script(
        "const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;"
        "setter.call(arguments[0], arguments[1]);"
        "arguments[0].dispatchEvent(new Event('input', { bubbles: true }));",
        element, value,
    )


def wait_saved(app):
    app.wait(lambda d: d.find_element(By.CSS_SELECTOR, "[data-testid=autosave]").get_attribute("data-state") == "saved",
             "the autosave never finished")


def test_team_legal_basis_and_procesverbal_end_to_end(app, api, seed_users, tmp_path):
    # --- data: two inspectors (the first with a card number) and an assigned complaint ---------
    first = api.create_user("inspektor", emri="Blerim")
    second = api.create_user("inspektor", emri="Drita")
    card = f"K-{uuid.uuid4().hex[:5].upper()}"
    status, body = api._call("PATCH", f"/admin/perdorues/{first['id']}", {"nr_karteles": card}, token=api.admin_token())
    assert status == 200 and body["nr_karteles"] == card
    kerkesa_id = api.create_kerkesa(f"Ndriçimi në rrugë nuk punon (rasti {uuid.uuid4().hex[:6]}).", lokacioni="Rruga Dëshmorët")
    api.assign(kerkesa_id, seed_users, inspector_id=first["id"])
    numri = db_get(Kerkese, kerkesa_id).numri_gjurmimit

    # --- the director adds the second inspector to the team --------------------------------------
    director = seed_users["drejtor"]
    app.login(director["email"], director["password"], expect_path="/drejtor")
    app.open("/drejtor/caktimi?tab=assigned")
    case_card = app.find(f"[data-testid=rast-caktuar][data-id='{kerkesa_id}']")
    case_card.find_element(By.CSS_SELECTOR, "[data-testid=shto-ne-ekip]").click()
    picker = app.find(f"[data-testid=rast-caktuar][data-id='{kerkesa_id}'] [data-testid=zgjidh-tjeter]")
    picker.find_element(By.CSS_SELECTOR, f"input[value='{second['id']}']").click()
    picker.find_element(By.XPATH, ".//button[normalize-space()='Shto në ekip']").click()
    app.wait_text(f"Drita Selenium u shtua në ekipin e {numri}.")
    team = app.find(f"[data-testid=rast-caktuar][data-id='{kerkesa_id}'] [data-testid=ekipi]")
    assert team.find_element(By.CSS_SELECTOR, f"[data-id='{first['id']}']").get_attribute("data-kryesor") == "true"
    assert team.find_element(By.CSS_SELECTOR, f"[data-id='{second['id']}']").get_attribute("data-kryesor") == "false"
    with SessionLocal() as db:
        rows = {r.inspektori_id: r.kryesor for r in db.scalars(
            select(KerkesaInspektor).where(KerkesaInspektor.kerkesa_id == kerkesa_id, KerkesaInspektor.aktiv.is_(True)))}
    assert rows == {first["id"]: True, second["id"]: False}

    # --- the director uploads a legal basis ---------------------------------------------------------
    title = f"Ligji për Inspektimet {uuid.uuid4().hex[:4]}"
    pdf_path = tmp_path / "ligji.pdf"
    pdf_path.write_bytes(PDF)
    app.open("/drejtor/baza-ligjore")
    app.type("#b-titulli", title)
    app.find("#b-file").send_keys(str(pdf_path))
    app.find("[data-testid=baza-form] button[type=submit]").click()
    app.wait_text("Baza ligjore u shtua.")
    app.wait_text(title)
    with SessionLocal() as db:
        baza = db.scalar(select(BazaLigjore).where(BazaLigjore.titulli == title))
    assert baza.aktiv and baza.attachment_id
    app.logout()

    # --- the primary inspector creates the procesverbal from "Rastet e mia" --------------------------
    app.login(first["email"], first["password"], expect_path="/inspektor")
    app.open("/inspektor/rastet")
    app.find(f"[data-testid=aktive] li[data-id='{kerkesa_id}'] [data-testid=krijo-procesverbal]").click()
    app.wait(lambda d: "/procesverbal/" in d.current_url, "the editor never opened")
    pv_id = int(app.path.rsplit("/", 1)[1])
    serial = app.find("[data-testid=numri-serik]").get_attribute("value")
    assert serial.startswith(f"PV-{date.today().year}-")

    # defaults: address from the case, both inspectors with the card number, the type from "ankesë"
    assert app.find("#pv-adresa").get_attribute("value") == "Rruga Dëshmorët"
    assert app.find("#pv-data_fillimit").get_attribute("value") == date.today().isoformat()
    rows = app.find("[data-testid=inspektoret-pv]")
    assert [li.get_attribute("data-id") for li in rows.find_elements(By.CSS_SELECTOR, "li")] == [str(first["id"]), str(second["id"])]
    assert rows.find_element(By.CSS_SELECTOR, "[data-field=nr_karteles]").get_attribute("value") == card
    assert Select(app.find("#pv-lloji_inspektimit")).first_selected_option.text == "Inspektim sipas ankesës/parashtresës"

    # confirming too early lists what is missing
    app.find("[data-testid=konfirmo]").click()
    app.find("[data-testid=konfirmo-po]").click()
    app.wait(lambda d: "Ora e fillimit" in d.find_element(By.CSS_SELECTOR, "[data-testid=mungojne]").text)

    # fill mostly with dropdowns, toggles and pickers
    Select(app.find("#pv-bazat")).select_by_visible_text(title)
    Select(app.find("#pv-devijimi_arsyeja")).select_by_visible_text("Mbrojtja e sigurisë publike")
    app.find("#pv-munguar_perfaqesuesi button[data-value='true']").click()
    Select(app.find("#pv-masa_id")).select_by_index(2)  # 2. Afat
    set_value(app, "#pv-ora_fillimit", "09:30")
    set_value(app, "#pv-ora_perfundimit", "11:15")
    if not app.find("#pv-subjekti").get_attribute("value"):  # no subject record / AI subject: typed
        app.type("#pv-subjekti", "Ndriçimi publik")
    if not app.find("#pv-gjetjet").get_attribute("value"):
        app.type("#pv-gjetjet", "Llambat e djegura në gjysmën e rrugës.")
    Select(app.find("#pv-mostrat")).select_by_visible_text("Dokumentacion")
    wait_saved(app)

    with SessionLocal() as db:
        pv = db.get(Procesverbal, pv_id)
        picked = db.scalars(select(ProcesverbalBaza.baza_id).where(ProcesverbalBaza.procesverbal_id == pv_id)).all()
        reason = db.get(ArsyeDevijimi, pv.devijimi_arsyeja_id).emri
        samples = db.scalars(select(LlojMostre.emri).join(ProcesverbalMoster, ProcesverbalMoster.lloji_mostres_id == LlojMostre.id)
                             .where(ProcesverbalMoster.procesverbal_id == pv_id)).all()
    assert pv.status == "draft" and reason == "Mbrojtja e sigurisë publike" and pv.munguar_perfaqesuesi is True
    assert pv.ora_fillimit.strftime("%H:%M") == "09:30" and samples == ["Dokumentacion"]
    assert picked == [baza.id]

    # reopen later: the draft is still there
    app.driver.refresh()
    assert app.find("#pv-ora_fillimit").get_attribute("value") == "09:30"
    assert Select(app.find("#pv-devijimi_arsyeja")).first_selected_option.text == "Mbrojtja e sigurisë publike"
    assert title in app.find("[data-testid=bazat-zgjedhura]").text
    app.open("/procesverbalet?tab=draft")
    app.find(f"[data-testid=procesverbalet] li[data-id='{pv_id}']").click()
    app.wait_path(f"/procesverbal/{pv_id}")

    # confirm: read-only, the case moves on
    app.find("[data-testid=konfirmo]").click()
    app.find("[data-testid=konfirmo-po]").click()
    app.wait_text(f"Procesverbali {serial} u përfundua.")
    assert app.driver.find_elements(By.CSS_SELECTOR, "#pv-mostrat") == []  # no picker once confirmed
    assert "Dokumentacion" in app.find("[data-testid=mostrat-zgjedhura]").text
    assert app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=konfirmo]") == []
    pv = db_get(Procesverbal, pv_id)
    assert pv.status == "perfunduar" and pv.data_perfundimit == date.today()
    assert db_get(Kerkese, kerkesa_id).status == "procesverbal"

    # the PDF: viewed and printed inside the app (STEP 24), never downloaded
    downloads = tmp_path / "downloads"
    text = " ".join(pages_text(open_viewer(app, downloads)))
    for expected in (serial, "PROCESVERBAL", "Rruga Dëshmorët", card, title, "Mbrojtja e sigurisë publike", "09:30",
                     "11:15", "Dokumentacion", "Drita Selenium"):
        assert expected in text, expected
    print_and_close(app, downloads)

    # it is listed under the finalized ones
    app.open("/procesverbalet?tab=perfunduar")
    assert serial in app.find(f"[data-testid=procesverbalet] li[data-id='{pv_id}']").text


def test_card_number_in_the_register_form(app, api, seed_users):
    director = seed_users["drejtor"]
    app.login(director["email"], director["password"], expect_path="/drejtor")
    app.open("/drejtor/inspektore")
    email = f"e2e.kartela.{uuid.uuid4().hex[:6]}@example.com"
    app.type("#r-emri", "Genta")
    app.type("#r-mbiemri", "Hoxha")
    app.type("#r-email", email)
    app.type("#r-password", "Fjalekalim!1")
    app.type("#r-kartela", "K-7007")
    app.find("form button[type=submit]").click()
    app.wait_text("K-7007")
    with SessionLocal() as db:
        assert db.scalar(select(Perdorues.nr_karteles).where(Perdorues.email == email)) == "K-7007"
