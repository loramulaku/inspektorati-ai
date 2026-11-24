"""QA checklist of STEP 24, end to end (browser ↔ API ↔ database ↔ PDF):

1. on the request, "Nenet përkatëse" → the inspector confirms an article (who + when stored);
2. the procesverbal records it (from the request, not AI-suggested); "Gjetjet" has no AI
   prefill; the penalty field is gone;
3. confirmed: the PDF opens INSIDE the app, shows the article and no penalty, "Printo" prints,
   nothing is downloaded;
4. the request's articles are now locked.
"""

import uuid

from selenium.webdriver.common.by import By
from sqlalchemy import select

from app.db.models import KerkeseNen
from app.db.session import SessionLocal
from pdf_view import open_viewer, pages_text, print_and_close
from test_nenet_ui import open_panel
from test_procesverbal_ui import set_value, wait_saved


def test_qa_step24_from_the_confirmed_article_to_the_printed_procesverbal(app, api, seed_users, tmp_path):
    inspector = api.create_user("inspektor", emri="Gresa")
    kerkesa_id = api.create_kerkesa(f"Ndriçimi publik nuk punon në rrugë (rasti {uuid.uuid4().hex[:6]}).",
                                    lokacioni="Rruga e Dëshmorëve")
    api.assign(kerkesa_id, seed_users, inspector_id=inspector["id"])
    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")

    # --- 1. the inspector confirms one suggested article on the request -----------------------------
    panel = open_panel(app, kerkesa_id)
    article = panel.find_elements(By.CSS_SELECTOR, "[data-testid=nenet-sugjeruara] li[data-nr]")[0]
    nr = int(article.get_attribute("data-nr"))
    article.find_element(By.CSS_SELECTOR, "[data-testid=zgjidh-nenin]").click()
    app.find("[data-testid=konfirmo-nenet]").click()
    app.wait_text("Nenet u konfirmuan.")
    with SessionLocal() as db:
        row = db.scalar(select(KerkeseNen).where(KerkeseNen.kerkesa_id == kerkesa_id))
    assert (row.nr_katalogut, row.konfirmuar_nga) == (nr, inspector["id"]) and row.konfirmuar_at
    neni = row.neni

    # --- 2. the procesverbal records it; no AI findings; no penalty -----------------------------------
    app.open("/inspektor/rastet")
    app.find(f"[data-testid=aktive] li[data-id='{kerkesa_id}'] [data-testid=krijo-procesverbal]").click()
    app.wait(lambda d: "/procesverbal/" in d.current_url, "the editor never opened")
    serial = app.find("[data-testid=numri-serik]").get_attribute("value")
    articles = app.find("[data-testid=nenet-pv]")
    assert articles.find_element(By.CSS_SELECTOR, f"li[data-nr='{nr}']").text.startswith(neni)
    assert "Nenet e konfirmuara në kërkesë" in articles.text
    assert app.find("#pv-gjetjet").get_attribute("value") == ""
    assert not app.find("[data-testid=seksioni-gjetjet]").find_elements(By.CSS_SELECTOR, "[data-testid=ai-sugjerim]")
    assert "Gjoba" not in app.text() and "dispozita ndëshkuese" not in app.text()
    for gone in ("#pv-vendimi_gjoba", "#pv-vendimi_neni", "[data-testid=duhet-verifikuar]", "[data-testid=shkarko-pdf]"):
        assert app.driver.find_elements(By.CSS_SELECTOR, gone) == [], gone

    app.type("#pv-gjetjet", "Shtatë llamba të djegura përgjatë rrugës.")
    set_value(app, "#pv-ora_fillimit", "09:00")
    set_value(app, "#pv-ora_perfundimit", "10:00")
    if not app.find("#pv-subjekti").get_attribute("value"):
        app.type("#pv-subjekti", "Ndriçimi publik")
    wait_saved(app)
    app.find("[data-testid=konfirmo]").click()
    app.find("[data-testid=konfirmo-po]").click()
    app.wait_text(f"Procesverbali {serial} u përfundua.")

    # --- 3. the PDF inside the app: the article, no penalty; printed, not downloaded -------------------
    downloads = tmp_path / "downloads"
    first, second = pages_text(open_viewer(app, downloads))
    assert f"Neni: {' '.join(neni.split())}" in second
    assert "Shtatë llamba të djegura përgjatë rrugës." in second
    assert "Gjoba" not in second and "duhet verifikuar" not in second
    print_and_close(app, downloads)

    # --- 4. the request's articles are locked now -------------------------------------------------------
    panel = open_panel(app, kerkesa_id)
    assert "Procesverbali është konfirmuar: nenet nuk ndryshohen" in panel.text
    assert app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=konfirmo-nenet]") == []
