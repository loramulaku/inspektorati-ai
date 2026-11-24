"""The whole cycle in one flow (STEP 22–24 QA), browser ↔ API ↔ database ↔ PDF:

 A. the admin: an inspection type with its source PDF; a measure that asks for a date
 1. a citizen submits a complaint on the public form
 2. the AI analyses it; on the request, "Nenet përkatëse" lists the suggested articles and an
    inspector selects + confirms two (before the assignment, as with the categorization)
 3. the director assigns it and adds a second inspector to the team (multi-inspector)
 4. the inspector creates the procesverbal: the confirmed articles are recorded, no penalty
    field, no AI text in "Gjetjet"; a voluntary member added / removed / added; the
    admin-managed dropdowns (type + PDF link, deviation "Tjetër", samples, measure date)
 5. draft saved and reopened, then confirmed; the PDF opens IN the app, prints, no download
 6. the deadline: the register's start date moved so the deadline is due → the dashboard card
    and the daily alert; the decision recorded in "Evidenca" closes the case; "Raporti" for the
    same period = the register's numbers
"""

import uuid
from datetime import date, timedelta

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select
from sqlalchemy import select

from app.db.models import (
    Kerkese,
    KerkeseNen,
    LlojInspektimi,
    LlojMostre,
    MaseShkallezimi,
    Njoftim,
    Procesverbal,
    ProcesverbalInspektor,
    ProcesverbalMoster,
)
from app.db.session import SessionLocal
from app.services import afatet
from pdf_view import open_viewer, pages_text, print_and_close
from test_nenet_ui import close_panel, open_panel
from test_procesverbal_ui import PDF, set_value, wait_saved
from test_qa_step18 import citizen_submits


def kerkese_by_numri(numri):
    with SessionLocal() as db:
        return db.scalar(select(Kerkese).where(Kerkese.numri_gjurmimit == numri))


def db_get(model, row_id):
    with SessionLocal() as db:
        return db.get(model, row_id)


def test_the_whole_cycle_from_the_citizen_to_the_report(app, api, seed_users, tmp_path):
    suffix = uuid.uuid4().hex[:6]
    arta = api.create_user("inspektor", emri="Arta")      # assigned
    besnik = api.create_user("inspektor", emri="Besnik")  # added to the team by the director
    visar = api.create_user("inspektor", emri="Visar")    # takes part voluntarily
    with SessionLocal() as db:
        measure = db.scalar(select(MaseShkallezimi).where(MaseShkallezimi.emri == "Riinspektim"))
        measure_id, before = measure.id, (measure.kerkon_date, measure.emri_dates)
    try:
        # --- A. the admin -------------------------------------------------------------------------------
        admin = seed_users["admin"]
        app.login(admin["email"], admin["password"], expect_path="/admin")
        manual = tmp_path / "manuali.pdf"
        manual.write_bytes(PDF)
        type_title = f"Inspektim i kombinuar {suffix}"
        app.open("/admin/llojet-inspektimit")
        app.type("#li-titulli", type_title)
        app.type("#li-pershkrimi", "Inspektim i planifikuar së bashku me një ankesë.")
        app.find("#li-file").send_keys(str(manual))
        app.find("[data-testid=lloji-inspektimit-form] button[type=submit]").click()
        app.wait_text("U shtua.")
        app.open("/admin/masat")
        app.find(f"[data-testid=masat] li[data-id='{measure_id}'] [data-testid=ndrysho]").click()
        if not app.find("#m-kerkon-date").is_selected():
            app.find("#m-kerkon-date").click()
        app.find("#m-emri-dates").clear()
        app.type("#m-emri-dates", "Data e riinspektimit")
        app.find("[data-testid=masa-form] button[type=submit]").click()
        app.wait_text("Ndryshimet u ruajtën.")
        app.logout()

        # --- 1. the citizen submits ----------------------------------------------------------------------
        numri = citizen_submits(app, f"Llambat e ndriçimit publik në rrugën tonë janë të djegura prej një muaji ({suffix}).")
        case = kerkese_by_numri(numri)
        kerkesa_id = case.id
        # the public form submits an ankesë: its default type is "Ankesë (30 ditë)" (LPPA Art. 127)
        assert case.lloji_parashtreses_id and case.afati_dite == 30 and case.data_fillimit == date.today()
        days = case.afati_dite

        # --- 2. AI analysis; "Nenet përkatëse": the inspector confirms two suggested articles ------------
        app.login(arta["email"], arta["password"], expect_path="/inspektor")
        app.open(f"/kerkesat/{kerkesa_id}/kategorizim")
        app.wait_text("Të dhëna të nxjerra")  # the AI card loaded
        if "nuk është analizuar ende" in app.text():
            app.click_text("Analizo me AI", "button")
        app.wait_text("Besueshmëria")
        panel = open_panel(app, kerkesa_id)
        assert "përmbledhja e AI-së" in app.find("[data-testid=pse-sugjerohen]").text  # suggested from the AI summary
        suggested = panel.find_elements(By.CSS_SELECTOR, "[data-testid=nenet-sugjeruara] li[data-nr]")
        chosen = [int(li.get_attribute("data-nr")) for li in suggested[:2]]
        for li in suggested[:2]:
            li.find_element(By.CSS_SELECTOR, "[data-testid=zgjidh-nenin]").click()
        app.find("[data-testid=konfirmo-nenet]").click()
        app.wait_text("Nenet u konfirmuan.")
        with SessionLocal() as db:
            confirmed = db.scalars(select(KerkeseNen).where(KerkeseNen.kerkesa_id == kerkesa_id)).all()
        assert sorted(n.nr_katalogut for n in confirmed) == sorted(chosen)
        assert all(n.konfirmuar_nga == arta["id"] and n.konfirmuar_at for n in confirmed)
        articles = {n.nr_katalogut: n.neni for n in confirmed}
        close_panel(app)
        app.logout()

        # --- 3. the director assigns it and adds a second inspector --------------------------------------
        director = seed_users["drejtor"]
        app.login(director["email"], director["password"], expect_path="/drejtor")
        app.open("/drejtor/caktimi")
        box = app.find(f"[data-testid=kerkesa-caktim][data-id='{kerkesa_id}']")
        box.find_element(By.XPATH, ".//button[normalize-space()='Zgjidh tjetër']").click()
        picker = box.find_element(By.CSS_SELECTOR, "[data-testid=zgjidh-tjeter]")
        picker.find_element(By.CSS_SELECTOR, f"input[value='{arta['id']}']").click()
        picker.find_element(By.XPATH, ".//button[normalize-space()='Cakto']").click()
        app.wait_text(f"Kërkesa {numri} iu caktua Arta Selenium.")
        app.open("/drejtor/caktimi?tab=assigned")
        card = app.find(f"[data-testid=rast-caktuar][data-id='{kerkesa_id}']")
        card.find_element(By.CSS_SELECTOR, "[data-testid=shto-ne-ekip]").click()
        picker = app.find(f"[data-testid=rast-caktuar][data-id='{kerkesa_id}'] [data-testid=zgjidh-tjeter]")
        picker.find_element(By.CSS_SELECTOR, f"input[value='{besnik['id']}']").click()
        picker.find_element(By.XPATH, ".//button[normalize-space()='Shto në ekip']").click()
        app.wait_text(f"Besnik Selenium u shtua në ekipin e {numri}.")
        assert db_get(Kerkese, kerkesa_id).status == "caktuar"
        app.logout()

        # --- 4. the procesverbal --------------------------------------------------------------------------
        app.login(arta["email"], arta["password"], expect_path="/inspektor")
        app.open("/inspektor/rastet")
        app.find(f"[data-testid=aktive] li[data-id='{kerkesa_id}'] [data-testid=krijo-procesverbal]").click()
        app.wait(lambda d: "/procesverbal/" in d.current_url, "the editor never opened")
        pv_id = int(app.path.rsplit("/", 1)[1])
        serial = app.find("[data-testid=numri-serik]").get_attribute("value")
        # the confirmed articles, from the request; no AI findings; no penalty
        recorded = app.find("[data-testid=nenet-pv]")
        assert sorted(int(li.get_attribute("data-nr")) for li in recorded.find_elements(By.CSS_SELECTOR, "li[data-nr]")) == sorted(chosen)
        assert app.find("#pv-gjetjet").get_attribute("value") == ""
        assert not app.find("[data-testid=seksioni-gjetjet]").find_elements(By.CSS_SELECTOR, "[data-testid=ai-sugjerim]")
        assert "Gjoba" not in app.text() and "Shënim për devijimin" not in app.text()
        for gone in ("#pv-vendimi_gjoba", "#pv-vendimi_neni", "#pv-devijimi_shenim", "[data-testid=shkarko-pdf]"):
            assert app.driver.find_elements(By.CSS_SELECTOR, gone) == [], gone
        # the team: Arta + Besnik (the case team), Visar voluntary — added, removed, added again
        rows = app.find("[data-testid=inspektoret-pv]").find_elements(By.CSS_SELECTOR, "li")
        assert [r.get_attribute("data-id") for r in rows] == [str(arta["id"]), str(besnik["id"])]
        assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=inspektoret-pv] [data-testid=vullnetar]")
        visar_row = f"[data-testid=inspektoret-pv] li[data-id='{visar['id']}']"
        Select(app.find("#pv-shto-inspektor")).select_by_value(str(visar["id"]))
        assert "Vullnetar" in app.find(f"{visar_row} [data-testid=vullnetar]").text
        app.find(f"{visar_row} [data-testid=hiq-inspektor]").click()
        app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, visar_row))
        Select(app.find("#pv-shto-inspektor")).select_by_value(str(visar["id"]))
        app.find(f"{visar_row} [data-field=nr_karteles]").send_keys(f"KV-{suffix}")
        # the admin-managed dropdowns
        Select(app.find("#pv-lloji_inspektimit")).select_by_visible_text(type_title)
        app.wait_text("Inspektim i planifikuar së bashku me një ankesë.")
        handles = len(app.driver.window_handles)
        app.find("[data-testid=lloji-dokumenti]").click()  # "Shiko dokumentin": the source PDF
        app.wait(lambda d: len(d.window_handles) == handles + 1, "the source PDF did not open")
        main = app.driver.current_window_handle
        app.driver.switch_to.window([h for h in app.driver.window_handles if h != main][0])
        app.driver.close()
        app.driver.switch_to.window(main)
        Select(app.find("#pv-devijimi_arsyeja")).select_by_visible_text("Tjetër")
        app.type("#pv-devijimi_tjeter", "Mbrojtja e fëmijëve në rrugën e shkollës")
        Select(app.find("#pv-mostrat")).select_by_visible_text("Mostra produktesh")
        Select(app.find("#pv-mostrat")).select_by_visible_text("Dokumentacion")
        Select(app.find("#pv-masa_id")).select_by_value(str(measure_id))
        assert app.find("label[for=pv-masa_data]").text == "Data e riinspektimit"
        reinspection = date.today() + timedelta(days=20)
        set_value(app, "#pv-masa_data", reinspection.isoformat())
        set_value(app, "#pv-ora_fillimit", "08:30")
        set_value(app, "#pv-ora_perfundimit", "09:45")
        if not app.find("#pv-subjekti").get_attribute("value"):
            app.type("#pv-subjekti", "Ndriçimi publik")
        app.type("#pv-gjetjet", "Shtatë llamba të djegura përgjatë rrugës.")
        wait_saved(app)

        # --- 5. the draft persists; confirmed; the PDF in the app ------------------------------------------
        app.find("[data-testid=ruaj-draft]").click()
        app.driver.refresh()
        app.wait(lambda d: d.find_element(By.CSS_SELECTOR, "#pv-gjetjet").get_attribute("value")
                 == "Shtatë llamba të djegura përgjatë rrugës.", "the draft was not kept")
        assert app.find("#pv-devijimi_tjeter").get_attribute("value") == "Mbrojtja e fëmijëve në rrugën e shkollës"
        with SessionLocal() as db:
            pv = db.get(Procesverbal, pv_id)
            acting = db.scalars(select(ProcesverbalInspektor).where(ProcesverbalInspektor.procesverbal_id == pv_id)
                                .order_by(ProcesverbalInspektor.renditja)).all()
            samples = db.scalars(select(LlojMostre.emri).join(ProcesverbalMoster, ProcesverbalMoster.lloji_mostres_id == LlojMostre.id)
                                 .where(ProcesverbalMoster.procesverbal_id == pv_id).order_by(LlojMostre.id)).all()
            kind = db.get(LlojInspektimi, pv.lloji_inspektimit_id)
        assert pv.status == "draft" and kind.titulli == type_title
        assert [(r.inspektori_id, r.vullnetar) for r in acting] == [(arta["id"], False), (besnik["id"], False), (visar["id"], True)]
        assert samples == ["Mostra produktesh", "Dokumentacion"]
        assert (pv.masa_data, pv.masa_emri_dates) == (reinspection, "Data e riinspektimit")
        app.find("[data-testid=konfirmo]").click()
        app.find("[data-testid=konfirmo-po]").click()
        app.wait_text(f"Procesverbali {serial} u përfundua.")
        assert db_get(Kerkese, kerkesa_id).status == "procesverbal"

        downloads = tmp_path / "downloads"
        first, second = pages_text(open_viewer(app, downloads))
        for text in (f"Lloji i inspektimit {type_title}", "Tjetër: Mbrojtja e fëmijëve në rrugën e shkollës",
                     "Me rastin e inspektimit janë marrë Mostra produktesh Dokumentacion",
                     f"Visar Selenium (vullnetar): KV-{suffix}", "Besnik Selenium"):
            assert text in first, text
        for neni in articles.values():
            assert f"Neni: {' '.join(neni.split())}" in second, neni
        assert f"Data e riinspektimit: {reinspection.strftime('%d.%m.%Y')}" in second
        assert "Shtatë llamba të djegura përgjatë rrugës." in second
        assert "Gjoba" not in second and "duhet verifikuar" not in second
        print_and_close(app, downloads)
        # the request's articles are locked now
        panel = open_panel(app, kerkesa_id)
        assert "Procesverbali është konfirmuar" in panel.text
        close_panel(app)
        app.logout()

        # --- 6. the deadline, the decision in the register, the report -------------------------------------
        start = date.today() - timedelta(days=days)  # the deadline is due (≤ 2 days left, after any roll-over)
        app.login(director["email"], director["password"], expect_path="/drejtor")
        app.open("/evidenca")
        set_value(app, "#f-nga", start.isoformat())
        set_value(app, "#f-deri", date.today().isoformat())
        row_css = f"[data-testid=evidenca-table] tr[data-id='kerkese-{kerkesa_id}']"
        app.wait(lambda d: d.find_elements(By.CSS_SELECTOR, row_css), "the case in the register")
        app.find(f"{row_css} [data-testid=ndrysho]").click()
        set_value(app, "#e-fillimi", start.isoformat())
        app.find("[data-testid=evidenca-dialog] button[type=submit]").click()
        app.wait_text("Lënda u ruajt.")
        info = afatet.compute(start, days)
        assert info["gjendja_afatit"] == afatet.NEAR, info
        # the daily job: the assigned inspector is alerted; the dashboard card lists the case
        with SessionLocal() as db:
            afatet.send_daily_alerts(db)
            alert = db.scalar(select(Njoftim).where(Njoftim.perdoruesi_id == arta["id"], Njoftim.kerkesa_id == kerkesa_id,
                                                    Njoftim.kodi == "afat_afer"))
        assert alert is not None
        app.open("/drejtor")
        app.wait(lambda d: d.find_elements(By.CSS_SELECTOR, f"[data-testid=afatet-afer] li[data-id='{kerkesa_id}']"),
                 "the due case on the dashboard card")
        # the decision closes the case and leaves the card
        app.open("/evidenca")
        set_value(app, "#f-nga", start.isoformat())
        set_value(app, "#f-deri", date.today().isoformat())
        app.wait(lambda d: d.find_elements(By.CSS_SELECTOR, row_css), "the case in the register")
        app.find(f"{row_css} [data-testid=ndrysho]").click()
        app.type("#e-protokolli", f"13/{uuid.uuid4().int % 100000}/26")
        Select(app.find("#e-rezultati")).select_by_value("miratuar")
        set_value(app, "#e-perfundimi", date.today().isoformat())
        app.find("[data-testid=evidenca-dialog] button[type=submit]").click()
        app.wait_text("Lënda u ruajt.")
        app.wait(lambda d: "Miratuar" in d.find_element(By.CSS_SELECTOR, row_css).text)
        assert app.find(f"{row_css} [data-testid=brenda]").text == "Po"
        assert db_get(Kerkese, kerkesa_id).status == "mbyllur"
        # a decided case: the director can no longer reopen its procesverbal (QA fix G2)
        app.open(f"/procesverbal/{pv_id}")
        app.find("[data-testid=shiko-pdf]")
        assert app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=rihap]") == []
        app.open("/evidenca")
        set_value(app, "#f-nga", start.isoformat())
        set_value(app, "#f-deri", date.today().isoformat())
        app.wait(lambda d: "Miratuar" in d.find_element(By.CSS_SELECTOR, row_css).text)
        register = {key: app.find(f"[data-testid=sum-{key}] dd").text for key in ("total", "decided", "within")}
        app.open("/raporti")
        set_value(app, "#r-nga", start.isoformat())
        set_value(app, "#r-deri", date.today().isoformat())
        shown = f"{start.strftime('%d.%m.%Y')} – {date.today().strftime('%d.%m.%Y')}"
        app.wait(lambda d: shown in d.find_element(By.CSS_SELECTOR, "[data-testid=raporti]").text)
        report = {key: app.find(f"[data-testid=raporti-treguesit] tr[data-row={key}]").text.split()[-1]
                  for key in ("directed", "reviewed", "reviewedWithin")}
        assert report == {"directed": register["total"], "reviewed": register["decided"],
                          "reviewedWithin": register["within"]}
        app.open("/drejtor")
        app.find("[data-testid=afatet]")
        app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, f"[data-testid=afatet] li[data-id='{kerkesa_id}']"),
                 "the decided case is still on the card")
    finally:
        with SessionLocal() as db:
            stored = db.get(MaseShkallezimi, measure_id)
            stored.kerkon_date, stored.emri_dates = before
            db.commit()
