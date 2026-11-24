"""Selenium (QA): a late answer of a superseded load must never undo what the user just did.

In development React runs each effect twice (StrictMode), so a page loads its data twice; a slow
answer can also simply arrive late. If the earlier load's answer arrives AFTER the user acted, the
page used to reset the user's work (found by the QA flow test). Each test holds back the FIRST
matching request by 3 s, acts, waits for that answer, and checks the user's work is still there.
"""

import time
import uuid

from selenium.webdriver.common.by import By
from sqlalchemy import select

from app.db.models import KerkeseNen
from app.db.session import SessionLocal
from test_nenet_ui import open_panel


def delay_first(app, url_part):
    """Hold back the first XHR whose URL contains url_part (once per page load) by 3 s."""
    source = (
        "const open = XMLHttpRequest.prototype.open, send = XMLHttpRequest.prototype.send; let held = false;"
        "XMLHttpRequest.prototype.open = function (m, url) { this.__url = String(url); return open.apply(this, arguments) };"
        "XMLHttpRequest.prototype.send = function () {"
        f"  if (!held && this.__url.includes({url_part!r}) && !this.__url.includes('konfirmuara')) {{"
        "    held = true; const args = arguments; setTimeout(() => send.apply(this, args), 3000); return }"
        "  return send.apply(this, arguments) };"
    )
    return app.driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source": source})["identifier"]


def test_a_late_answer_does_not_untick_the_articles(app, api, seed_users):
    inspector = api.create_user("inspektor", emri="Rina")
    kerkesa_id = api.create_kerkesa(f"Ndriçimi publik në rrugë nuk punon (rasti {uuid.uuid4().hex[:6]}).")
    api.assign(kerkesa_id, seed_users, inspector_id=inspector["id"])
    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
    script = delay_first(app, f"/kerkesa/{kerkesa_id}/nenet")
    try:
        panel = open_panel(app, kerkesa_id)
        article = panel.find_elements(By.CSS_SELECTOR, "[data-testid=nenet-sugjeruara] li[data-nr]")[0]
        nr = int(article.get_attribute("data-nr"))
        article.find_element(By.CSS_SELECTOR, "[data-testid=zgjidh-nenin]").click()
        time.sleep(3.5)  # the held-back answer arrives now
        box = app.find(f"[data-testid=nenet-sugjeruara] li[data-nr='{nr}'] [data-testid=zgjidh-nenin]")
        assert box.is_selected(), "the late answer unticked the article"
        app.find("[data-testid=konfirmo-nenet]").click()
        app.wait_text("Nenet u konfirmuan.")
        with SessionLocal() as db:
            assert db.scalars(select(KerkeseNen.nr_katalogut).where(KerkeseNen.kerkesa_id == kerkesa_id)).all() == [nr]
    finally:
        app.driver.execute_cdp_cmd("Page.removeScriptToEvaluateOnNewDocument", {"identifier": script})


def test_a_late_answer_does_not_wipe_what_the_inspector_typed(app, api, seed_users):
    inspector = api.create_user("inspektor", emri="Dren")
    kerkesa_id = api.create_kerkesa(f"Kontejnerët nuk janë zbrazur (rasti {uuid.uuid4().hex[:6]}).")
    api.assign(kerkesa_id, seed_users, inspector_id=inspector["id"])
    status, body = api._call("POST", f"/kerkesa/{kerkesa_id}/procesverbal", {}, token=api.token(inspector))
    assert status == 201, body
    pv_id = body["id"]
    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
    script = delay_first(app, f"/procesverbal/{pv_id}")
    try:
        app.open(f"/procesverbal/{pv_id}")
        app.wait(lambda d: d.find_elements(By.CSS_SELECTOR, "#pv-gjetjet"), "the editor")
        app.find("#pv-gjetjet").send_keys("Kontejnerët plot në tri rrugë.")
        time.sleep(3.5)  # the held-back answer arrives now
        assert app.find("#pv-gjetjet").get_attribute("value") == "Kontejnerët plot në tri rrugë."
        app.wait(lambda d: d.find_element(By.CSS_SELECTOR, "[data-testid=autosave]").get_attribute("data-state") == "saved")
        status, saved = api._call("GET", f"/procesverbal/{pv_id}", token=api.token(inspector))
        assert saved["gjetjet"] == "Kontejnerët plot në tri rrugë."
    finally:
        app.driver.execute_cdp_cmd("Page.removeScriptToEvaluateOnNewDocument", {"identifier": script})
