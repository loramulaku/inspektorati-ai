"""QA checklist of STEP 25, end to end (browser ↔ API ↔ database ↔ PDF):

"Pranimi i inspektimit u refuzua" keeps its Po/Jo toggle; on "Po" a free-text field appears for
the refusal in words, it autosaves; back on "Jo" the field disappears and the text is cleared;
the confirmed procesverbal shows the refusal in the in-app PDF (viewed and printed, no download).
Items 1-4 of STEP 25 (the admin lists, "Tjetër", the removed note, the samples, the measure date)
are checked end to end by test_qa_step23 and test_procesverbal_config_ui.
"""

import uuid

from selenium.webdriver.common.by import By
from sqlalchemy import select

from app.db.models import Procesverbal
from app.db.session import SessionLocal
from pdf_view import open_viewer, pages_text, print_and_close
from test_procesverbal_ui import set_value, wait_saved

FIELD = "#pv-pranimi_refuzuar_pershkrimi"
TEXT = "Pronari i lokalit nuk lejoi hyrjen e inspektorëve."


def stored(pv_id):
    with SessionLocal() as db:
        return db.execute(select(Procesverbal.pranimi_refuzuar, Procesverbal.pranimi_refuzuar_pershkrimi)
                          .where(Procesverbal.id == pv_id)).one()


def toggle(app, value):
    app.find(f"#pv-pranimi_refuzuar button[data-value='{value}']").click()


def test_qa_step25_the_refusal_in_words(app, api, seed_users, tmp_path):
    inspector = api.create_user("inspektor", emri="Liridona")
    kerkesa_id = api.create_kerkesa(f"Lokali punon pas orarit të lejuar (rasti {uuid.uuid4().hex[:6]}).")
    api.assign(kerkesa_id, seed_users, inspector_id=inspector["id"])
    status, body = api._call("POST", f"/kerkesa/{kerkesa_id}/procesverbal", {}, token=api.token(inspector))
    assert status == 201, body
    pv_id = body["id"]
    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
    app.open(f"/procesverbal/{pv_id}")
    app.wait(lambda d: d.find_elements(By.CSS_SELECTOR, "#pv-gjetjet"), "the editor")

    # "Jo" (the default): no text field
    assert app.find("#pv-pranimi_refuzuar button[aria-checked=true]").get_attribute("data-value") == "false"
    assert app.driver.find_elements(By.CSS_SELECTOR, FIELD) == []

    # "Po": the field appears, labelled; what is typed is autosaved
    toggle(app, "true")
    app.wait(lambda d: d.find_elements(By.CSS_SELECTOR, FIELD), "the refusal field did not appear")
    assert "Refuzimi i pranimit (deklarata e subjektit / kush refuzoi)" in app.text()
    app.type(FIELD, "Refuzoi menaxheri.")
    wait_saved(app)
    assert stored(pv_id) == (True, "Refuzoi menaxheri.")

    # back to "Jo": the field disappears and the text is cleared in the database
    toggle(app, "false")
    app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, FIELD), "the refusal field did not disappear")
    wait_saved(app)
    assert stored(pv_id) == (False, None)

    # "Po" again: an empty field (the old text is gone); write the refusal and confirm
    toggle(app, "true")
    app.wait(lambda d: d.find_elements(By.CSS_SELECTOR, FIELD), "the refusal field did not appear")
    assert app.find(FIELD).get_attribute("value") == ""
    app.type(FIELD, TEXT)
    app.type("#pv-gjetjet", "Inspektimi nuk u krye: hyrja u refuzua.")
    set_value(app, "#pv-ora_fillimit", "21:00")
    set_value(app, "#pv-ora_perfundimit", "21:20")
    if not app.find("#pv-subjekti").get_attribute("value"):
        app.type("#pv-subjekti", "Lokali Kafe")
    if not app.find("#pv-adresa").get_attribute("value"):
        app.type("#pv-adresa", "Rruga e Dëshmorëve")
    wait_saved(app)
    assert stored(pv_id) == (True, TEXT)
    serial = app.find("[data-testid=numri-serik]").get_attribute("value")
    app.find("[data-testid=konfirmo]").click()
    app.find("[data-testid=konfirmo-po]").click()
    app.wait_text(f"Procesverbali {serial} u përfundua.")

    # confirmed: the text is read-only, and the in-app PDF prints the refusal in words
    assert app.find(FIELD).get_attribute("disabled") is not None
    downloads = tmp_path / "downloads"
    first, _ = pages_text(open_viewer(app, downloads))
    assert f"Pranimi i inspektimit u refuzua Po — {TEXT}" in first
    print_and_close(app, downloads)
