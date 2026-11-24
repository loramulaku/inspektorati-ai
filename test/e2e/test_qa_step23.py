"""QA checklist of STEP 23, end to end (browser ↔ API ↔ database ↔ PDF):

1. the admin uploads an inspection type with its source PDF and makes a measure ask for a date;
2. the inspector fills the procesverbal: the type dropdown (description + "Shiko dokumentin"),
   "Tjetër" with free text, two samples, the measure's date picker with its label, and a
   voluntary member added, removed and added again; "Shënim për devijimin" is gone;
3. everything is stored (the voluntary flag, the date + its label, the samples);
4. the confirmed PDF shows the new values.
"""

import uuid
from datetime import date, timedelta

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select
from sqlalchemy import select

from app.db.models import (
    LlojInspektimi,
    LlojMostre,
    MaseShkallezimi,
    Procesverbal,
    ProcesverbalInspektor,
    ProcesverbalMoster,
)
from app.db.session import SessionLocal
from pdf_view import open_viewer, pages_text, print_and_close
from test_procesverbal_ui import PDF, set_value, wait_saved


def test_qa_step23_the_new_procesverbal_fields_end_to_end(app, api, seed_users, tmp_path):
    suffix = uuid.uuid4().hex[:6]
    inspector = api.create_user("inspektor", emri="Arta")
    volunteer = api.create_user("inspektor", emri="Visar")
    kerkesa_id = api.create_kerkesa(f"Mbeturina në rrugë (rasti {suffix}).", lokacioni="Rruga e Re")
    api.assign(kerkesa_id, seed_users, inspector_id=inspector["id"])
    with SessionLocal() as db:
        afat = db.scalar(select(MaseShkallezimi).where(MaseShkallezimi.emri == "Afat"))
        afat_id, before = afat.id, (afat.kerkon_date, afat.emri_dates)

    try:
        # --- 1. the admin: an inspection type with its PDF, and "Afat" asks for a date -------------------
        admin = seed_users["admin"]
        app.login(admin["email"], admin["password"], expect_path="/admin")
        pdf = tmp_path / "manuali.pdf"
        pdf.write_bytes(PDF)
        title = f"Inspektim tematik {suffix}"
        app.open("/admin/llojet-inspektimit")
        app.type("#li-titulli", title)
        app.type("#li-pershkrimi", "Sipas temës së planit vjetor.")
        app.find("#li-file").send_keys(str(pdf))
        app.find("[data-testid=lloji-inspektimit-form] button[type=submit]").click()
        app.wait_text("U shtua.")
        app.open("/admin/masat")
        app.find(f"[data-testid=masat] li[data-id='{afat_id}'] [data-testid=ndrysho]").click()
        if not app.find("#m-kerkon-date").is_selected():
            app.find("#m-kerkon-date").click()
        app.find("#m-emri-dates").clear()
        app.type("#m-emri-dates", "Afati për përmirësim")
        app.find("[data-testid=masa-form] button[type=submit]").click()
        app.wait_text("Ndryshimet u ruajtën.")
        app.logout()

        # --- 2. the inspector fills the procesverbal ---------------------------------------------------
        app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
        app.open("/inspektor/rastet")
        app.find(f"[data-testid=aktive] li[data-id='{kerkesa_id}'] [data-testid=krijo-procesverbal]").click()
        app.wait(lambda d: "/procesverbal/" in d.current_url, "the editor never opened")
        pv_id = int(app.path.rsplit("/", 1)[1])
        serial = app.find("[data-testid=numri-serik]").get_attribute("value")

        assert "Shënim për devijimin" not in app.text()
        assert app.driver.find_elements(By.CSS_SELECTOR, "#pv-devijimi_shenim, #pv-devijimi_tjeter") == []
        # the type: a dropdown of the admin's list; the description as help; the PDF link
        Select(app.find("#pv-lloji_inspektimit")).select_by_visible_text(title)
        app.wait_text("Sipas temës së planit vjetor.")
        assert app.find("[data-testid=lloji-dokumenti]").text == "Shiko dokumentin"
        # the deviation: "Tjetër" reveals the free text
        Select(app.find("#pv-devijimi_arsyeja")).select_by_visible_text("Tjetër")
        app.type("#pv-devijimi_tjeter", "Mbrojtja e trashëgimisë kulturore")
        # the samples: two from the list
        Select(app.find("#pv-mostrat")).select_by_visible_text("Mostra materialesh")
        Select(app.find("#pv-mostrat")).select_by_visible_text("Dokumentacion")
        chips = app.find("[data-testid=mostrat-zgjedhura]").text
        assert "Mostra materialesh" in chips and "Dokumentacion" in chips
        assert "Dokumentacion" not in [o.text for o in Select(app.find("#pv-mostrat")).options]  # picked: not offered
        # the measure: "Afat" shows the calendar labelled "Afati për përmirësim"
        Select(app.find("#pv-masa_id")).select_by_value(str(afat_id))
        label = app.find("label[for=pv-masa_data]")
        assert label.text == "Afati për përmirësim"
        deadline = date.today() + timedelta(days=15)
        set_value(app, "#pv-masa_data", deadline.isoformat())
        # the team: add a voluntary member, remove him, add him again
        Select(app.find("#pv-shto-inspektor")).select_by_value(str(volunteer["id"]))
        volunteer_row = f"[data-testid=inspektoret-pv] li[data-id='{volunteer['id']}']"
        assert "Vullnetar" in app.find(f"{volunteer_row} [data-testid=vullnetar]").text
        assert not app.driver.find_elements(By.CSS_SELECTOR, f"[data-testid=inspektoret-pv] li[data-id='{inspector['id']}'] [data-testid=vullnetar]")
        app.find(f"{volunteer_row} [data-testid=hiq-inspektor]").click()
        app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, volunteer_row), "the member was not removed")
        Select(app.find("#pv-shto-inspektor")).select_by_value(str(volunteer["id"]))
        app.find(f"{volunteer_row} [data-field=nr_karteles]").send_keys(f"KV-{suffix}")
        # the required minimum
        set_value(app, "#pv-ora_fillimit", "09:00")
        set_value(app, "#pv-ora_perfundimit", "10:30")
        if not app.find("#pv-subjekti").get_attribute("value"):
            app.type("#pv-subjekti", "Subjekti Selenium")
        if not app.find("#pv-gjetjet").get_attribute("value"):
            app.type("#pv-gjetjet", "Mbeturina të pambledhura.")
        wait_saved(app)

        # --- 3. stored ---------------------------------------------------------------------------------------
        with SessionLocal() as db:
            pv = db.get(Procesverbal, pv_id)
            kind = db.get(LlojInspektimi, pv.lloji_inspektimit_id)
            acting = db.scalars(select(ProcesverbalInspektor).where(ProcesverbalInspektor.procesverbal_id == pv_id)
                                .order_by(ProcesverbalInspektor.renditja)).all()
            samples = db.scalars(select(LlojMostre.emri).join(ProcesverbalMoster, ProcesverbalMoster.lloji_mostres_id == LlojMostre.id)
                                 .where(ProcesverbalMoster.procesverbal_id == pv_id).order_by(LlojMostre.id)).all()
        assert kind.titulli == title
        assert (pv.devijimi_arsyeja_id, pv.devijimi_tjeter) == (None, "Mbrojtja e trashëgimisë kulturore")
        assert samples == ["Mostra materialesh", "Dokumentacion"]
        assert (pv.masa_id, pv.masa_data, pv.masa_emri_dates) == (afat_id, deadline, "Afati për përmirësim")
        assert [(r.inspektori_id, r.vullnetar) for r in acting] == [(inspector["id"], False), (volunteer["id"], True)]
        assert acting[1].nr_karteles == f"KV-{suffix}"

        # the date is required while the measure asks for it
        set_value(app, "#pv-masa_data", "")
        wait_saved(app)
        app.find("[data-testid=konfirmo]").click()
        app.find("[data-testid=konfirmo-po]").click()
        app.wait(lambda d: "Data e masës" in d.find_element(By.CSS_SELECTOR, "[data-testid=mungojne]").text)
        set_value(app, "#pv-masa_data", deadline.isoformat())
        wait_saved(app)

        # --- 4. confirmed: the PDF shows the new values ----------------------------------------------------
        app.find("[data-testid=konfirmo]").click()
        app.find("[data-testid=konfirmo-po]").click()
        app.wait_text(f"Procesverbali {serial} u përfundua.")
        assert app.find("label[for=pv-masa_data]").text == "Afati për përmirësim"
        downloads = tmp_path / "downloads"
        first, second = pages_text(open_viewer(app, downloads))
        assert f"Lloji i inspektimit {title}" in first
        assert "Tjetër: Mbrojtja e trashëgimisë kulturore" in first
        assert "Me rastin e inspektimit janë marrë Mostra materialesh Dokumentacion" in first
        assert f"Visar Selenium (vullnetar): KV-{suffix}" in first
        assert f"Afati për përmirësim: {deadline.strftime('%d.%m.%Y')}" in second
        print_and_close(app, downloads)
    finally:
        with SessionLocal() as db:
            measure = db.get(MaseShkallezimi, afat_id)
            measure.kerkon_date, measure.emri_dates = before
            db.commit()
