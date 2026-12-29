"""Selenium (STEP 39, part 3): every paragraph of a fine decision is editable, and an issued decision is
corrected ("Korrigjo vendimin") with a reason and a version history.

- a draft: a click on a fixed paragraph of the page opens its text; the own wording is saved, kept after a
  reload, and the server's PDF says exactly what the page says;
- an issued decision: "Korrigjo vendimin" → change the fields → a reason → version 2: the pill, the history
  (who, when, why, what), version 1 viewable on the page and as a PDF stamped as replaced, the current PDF =
  the page, the audit log;
- only the author and the director can correct; the admin reads it.
"""

import base64
import re
from io import BytesIO

from pypdf import PdfReader
from selenium.webdriver.common.by import By
from sqlalchemy import select

from app.db.models import AuditLog
from app.db.session import SessionLocal
from test_vendim_gjobe_ui import confirmed_procesverbal, field, fill, generate, issue, wait_saved

OWN_CLOSING = "Andaj, në bazë të sa më lart, ky Inspektorat vendosi si në dispozitiv."
OWN_NOTE = "Gjoba e paguar brenda afatit përgjysmohet (teksti i këtij vendimi)."


def squash(text):
    return re.sub(r"\s+", "", text)


def ids(app, css):
    return app.driver.find_elements(By.CSS_SELECTOR, css)


def active_id(app):
    return app.driver.execute_script("return document.activeElement && document.activeElement.id")


def page_texts(app):
    return app.driver.execute_script("return [...document.querySelectorAll('[data-testid=vendim-faqe]')].map(p => p.innerText)")


def catch_downloads(app):
    app.driver.execute_script("""
        window.__saved = null; window.__blob = null;
        if (!window.__made) { window.__made = URL.createObjectURL; }
        URL.createObjectURL = (blob) => { window.__blob = blob; return window.__made(blob) };
        HTMLAnchorElement.prototype.click = function () { window.__saved = this.download };""")


def downloaded(app, css):
    """Click a download button; returns (the file name, the PDF)."""
    catch_downloads(app)
    element = app.find(css)
    app.driver.execute_script("arguments[0].scrollIntoView({block: 'center'})", element)
    element.click()
    app.wait(lambda d: d.execute_script("return window.__saved && window.__blob"), f"{css} handed no file to the browser")
    content = app.driver.execute_async_script("""
        const done = arguments[arguments.length - 1];
        const reader = new FileReader();
        reader.onload = () => done(reader.result.split(',')[1]);
        reader.readAsDataURL(window.__blob);""")
    return app.driver.execute_script("return window.__saved"), PdfReader(BytesIO(base64.b64decode(content)))


def assert_pdf_is_the_page(app, pdf):
    shown = page_texts(app)
    assert len(pdf.pages) == len(shown)
    for number, (text, page) in enumerate(zip(shown, pdf.pages), start=1):
        assert squash(text) == squash(page.extract_text()), f"page {number} differs"


def issued_decision(api, seed_users):
    """An issued scenario A decision, made through the API. Returns (inspector, decision id)."""
    inspector, _, pv_id = confirmed_procesverbal(api, seed_users)
    token = api.token(inspector)
    status, v = api._call("POST", f"/procesverbal/{pv_id}/vendim-gjobe", {"skenari": "A"}, token=token)
    assert status == 201, v
    status, body = api._call("PATCH", f"/vendim-gjobe/{v['id']}",
                             {"pala": {"nr_personal": "1006543229", "vendbanimi": "Vushtrri", "rruga": "Dëshmorët"}}, token=token)
    assert status == 200, body
    status, body = api._call("POST", f"/vendim-gjobe/{v['id']}/lesho", token=token)
    assert status == 200, body
    return inspector, v["id"]


def test_a_draft_paragraph_is_edited_by_clicking_it_and_printed_as_shown(app, api, seed_users):
    inspector, _, pv_id = confirmed_procesverbal(api, seed_users)
    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
    vendim_id = generate(app, pv_id, "A")

    # a click on the fixed paragraph "Andaj…" opens its text, focused
    paragraph = app.find("[data-testid=vendim-faqe] [data-part=andaj]")
    app.driver.execute_script("arguments[0].scrollIntoView({block: 'center'})", paragraph)
    paragraph.click()
    app.wait(lambda d: active_id(app) == "vg-tekste.andaj", "the click did not open the paragraph's text")
    fill(app, "tekste.andaj", OWN_CLOSING)
    fill(app, "tekste.verejtje", OWN_NOTE)
    app.find("[data-testid=tekst-i-vete]")
    app.wait(lambda d: OWN_CLOSING in app.find("[data-testid=vendim-faqe] [data-part=andaj]").text, "the page does not show the new text")
    wait_saved(app)

    # kept after a reload
    app.driver.refresh()
    app.find("[data-testid=vendim-form]")
    assert field(app, "tekste.andaj").get_attribute("value") == OWN_CLOSING
    assert "Vërejtje: " + OWN_NOTE in " ".join(app.find("[data-testid=vendim-faqe] [data-part=verejtje]").text.split())

    # "Rikthe tekstin standard" brings the template's wording back for the other one
    fill(app, "tekste.keshilla", "Një tekst që do të rikthehet.")
    app.find("[data-testid=rikthe-keshilla]").click()
    app.wait(lambda d: "Një tekst që do të rikthehet." not in app.find("[data-testid=vendim-faqe] [data-part=keshilla]").text, "not reset")

    # every other field still works, then issued: the server's PDF says exactly what the page says
    fill(app, "pala.vendbanimi", "Vushtrri")
    fill(app, "pala.nr_personal", "1006543229")
    app.find("[data-testid=ruaj]").click()
    wait_saved(app)
    issue(app)
    _, pdf = downloaded(app, "[data-testid=shkarko-pdf]")
    assert OWN_CLOSING in " ".join(" ".join(p.extract_text().split()) for p in pdf.pages)
    assert_pdf_is_the_page(app, pdf)
    status, body = api._call("GET", f"/vendim-gjobe/{vendim_id}", token=api.token(inspector))
    assert body["tekste"] == {"andaj": OWN_CLOSING, "verejtje": OWN_NOTE}


def test_an_issued_decision_is_corrected_with_a_reason_and_a_history(app, api, seed_users):
    inspector, vendim_id = issued_decision(api, seed_users)
    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
    app.open(f"/vendim-gjobe/{vendim_id}")
    app.find("[data-testid=vendim-statusi][data-status=leshuar]")
    assert ids(app, "[data-testid=versioni]") == []  # one version only: no pill

    app.find("[data-testid=korrigjo]").click()
    app.find("[data-testid=korrigjim-banner]")
    assert not app.find("[data-testid=ruaj-korrigjimin]").is_enabled()  # nothing changed yet
    fill(app, "pala.rruga", "Skënderbeu")
    fill(app, "tekste.verejtje", OWN_NOTE)
    app.wait(lambda d: "Skënderbeu" in "".join(page_texts(app)), "the page does not show the correction")
    app.find("[data-testid=ruaj-korrigjimin]").click()

    # the reason is required
    dialog = app.find("[data-testid=dialog]")
    submit = dialog.find_element(By.CSS_SELECTOR, "button[type=submit]")
    assert not submit.is_enabled()
    dialog.find_element(By.CSS_SELECTOR, "#arsyeja").send_keys("Rruga ishte shkruar gabim.")
    submit.click()
    app.wait(lambda d: not ids(app, "[data-testid=dialog]"), "the reason dialog stayed open")
    assert app.find("[data-testid=versioni]").get_attribute("data-versioni") == "2"
    assert ids(app, "[data-testid=korrigjim-banner]") == []

    # the history: two versions, the newest first; who, why and what changed
    app.wait(lambda d: len(ids(app, "[data-testid=versioni-rresht]")) == 2, "the history does not list two versions")
    rows = ids(app, "[data-testid=versioni-rresht]")
    assert [r.get_attribute("data-versioni") for r in rows] == ["2", "1"]
    assert "Rruga ishte shkruar gabim." in rows[0].find_element(By.CSS_SELECTOR, "[data-testid=versioni-arsyeja]").text
    changed = rows[0].find_element(By.CSS_SELECTOR, "[data-testid=versioni-fushat]").text
    assert "Rruga" in changed and "Vërejtja" in changed, changed
    assert inspector["emri"] in rows[0].text

    # the current PDF = the page (the corrected text)
    _, pdf = downloaded(app, "[data-testid=shkarko-pdf]")
    assert_pdf_is_the_page(app, pdf)
    assert "Skënderbeu" in pdf.pages[0].extract_text()

    # version 1 on the page and as a PDF stamped as replaced
    rows[1].find_element(By.CSS_SELECTOR, "[data-testid=shiko-versionin]").click()
    app.find("[data-testid=po-shihet-versioni][data-versioni='1']")
    app.wait(lambda d: "Skënderbeu" not in "".join(page_texts(app)) and "Dëshmorët" in "".join(page_texts(app)), "version 1 is not shown")
    assert not app.find("[data-testid=printo]").is_enabled()  # the current version is the one printed
    name, old = downloaded(app, "[data-testid=versioni-rresht][data-versioni='1'] [data-testid=pdf-versionit]")
    assert name.endswith("-v1.pdf"), name
    old_text = " ".join(" ".join(p.extract_text().split()) for p in old.pages)
    assert "I ZËVENDËSUAR" in old_text and "Skënderbeu" not in old_text
    app.find("[data-testid=versioni-aktual]").click()
    app.wait(lambda d: "Skënderbeu" in "".join(page_texts(app)), "the current version is not back")

    # the audit log
    with SessionLocal() as db:
        entry = db.scalar(select(AuditLog).where(AuditLog.veprimi == "vendim_gjobe_korrigjuar", AuditLog.entitet_id == vendim_id))
    assert entry is not None and entry.vlera_re["arsyeja"] == "Rruga ishte shkruar gabim." and entry.vlera_re["versioni"] == 2


def test_only_the_author_and_the_case_team_can_correct(app, api, seed_users):
    inspector, vendim_id = issued_decision(api, seed_users)
    admin = seed_users["admin"]
    app.login(admin["email"], admin["password"], expect_path="/admin")
    app.open(f"/vendim-gjobe/{vendim_id}")
    app.find("[data-testid=vendim-statusi][data-status=leshuar]")
    assert ids(app, "[data-testid=korrigjo]") == []
    app.logout()

    # the director only reads (STEP 42): the old address leads to the read-only view, and the API refuses
    director = seed_users["drejtor"]
    app.login(director["email"], director["password"], expect_path="/drejtor")
    app.open(f"/vendim-gjobe/{vendim_id}")
    app.wait_path(f"/drejtor/vendimet/{vendim_id}")
    app.find("[data-testid=vendim-statusi][data-status=leshuar]")
    assert ids(app, "[data-testid=korrigjo]") == []
    status, body = api._call("POST", f"/vendim-gjobe/{vendim_id}/korrigjo",
                             {"arsyeja": "x", "ndryshimet": {"pala": {"rruga": "Rruga e Re"}}}, token=api.token(director))
    assert status == 403, body
    app.logout()

    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
    app.open(f"/vendim-gjobe/{vendim_id}")
    app.find("[data-testid=korrigjo]").click()
    fill(app, "pala.rruga", "Rruga e Re")
    app.find("[data-testid=anulo-korrigjimin]").click()  # cancelled: nothing changes
    app.wait(lambda d: "Rruga e Re" not in "".join(page_texts(app)), "the cancelled correction is still shown")
    assert ids(app, "[data-testid=versioni]") == []
