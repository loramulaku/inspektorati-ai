"""QA suite of STEP 20 (like test_qa_step18.py): every item walked through the REAL UI
(Edge) against the real backend and the MySQL test database, checking the rows.

    backend\\venv\\Scripts\\python.exe -m pytest test\\e2e\\test_qa_step20.py -v

1. Team: add / remove an extra inspector, "Ricakto" to the extra keeps the primary in sync.
2. The fill-strategy table, field by field (system defaults, AI suggestions, dropdowns,
   toggles, free fields), the card numbers, the legal-basis multi-select.
3. The draft across sessions and users, confirm (data_perfundimit, read-only), the
   director's reopen, an edited end date kept, the PDF = the two-page template.
"""

import time
import uuid
from datetime import date, timedelta
from io import BytesIO

from pypdf import PdfReader
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select
from sqlalchemy import select

from app.db.models import (
    BazaLigjore,
    KerkesaInspektor,
    Kerkese,
    MaseShkallezimi,
    Njoftim,
    Procesverbal,
    ProcesverbalBaza,
    ProcesverbalInspektor,
)
from app.db.session import SessionLocal
from test_procesverbal_ui import PDF, db_get, set_value, wait_saved

SUMMARY = "Zënia e trotuarit me materiale ndërtimore pa lejen e organit kompetent."  # the fake AI's


def inspector(api, emri, card=None):
    user = api.create_user("inspektor", emri=emri)
    if card:
        status, _ = api._call("PATCH", f"/admin/perdorues/{user['id']}", {"nr_karteles": card}, token=api.admin_token())
        assert status == 200
    return user


def analyzed_case(api, seed_users, primary, level=4):
    """A complaint the (fake) AI analyzed, categorized by an inspector, assigned to `primary`."""
    kerkesa_id = api.create_kerkesa(f"Trotuari i zënë me materiale ndërtimi (rasti {uuid.uuid4().hex[:6]}).",
                                    lokacioni="Rruga Skënderbeu")
    token = api.token(seed_users["inspektor"])
    status, body = api._call("POST", f"/kerkesa/{kerkesa_id}/analyze", token=token)
    assert status == 200 and body["ai"]["permbledhja"] == SUMMARY, body
    status, cats = api._call("GET", "/kategorite", token=token)
    sub = next(c for c in cats["nenkategorite"] if c["emri"] == "Rrugë & Trotuar / Gërmime")
    status, body = api._call("PATCH", f"/kerkesa/{kerkesa_id}/kategorizim", token=token,
                             body={"kategori_id": sub["id"], "urgjenca": "mesme", "shkallezim_nivel": level})
    assert status == 200, body
    api.assign(kerkesa_id, seed_users, inspector_id=primary["id"])
    return kerkesa_id


def team_rows(kerkesa_id):
    with SessionLocal() as db:
        return {r.inspektori_id: (r.kryesor, r.aktiv) for r in
                db.scalars(select(KerkesaInspektor).where(KerkesaInspektor.kerkesa_id == kerkesa_id))}


def card_of(app, kerkesa_id):
    return app.find(f"[data-testid=rast-caktuar][data-id='{kerkesa_id}']")


def checked(app, toggle_id):
    """The value of a yes/no toggle: 'true' / 'false'."""
    return app.find(f"#{toggle_id} button[aria-checked=true]").get_attribute("data-value")


def click(app, element_or_css):
    """Scroll the control to the middle of the screen (clear of the sticky action bar), then click."""
    element = app.find(element_or_css) if isinstance(element_or_css, str) else element_or_css
    app.driver.execute_script("arguments[0].scrollIntoView({block: 'center'})", element)
    element.click()


def options(app, css):
    return [o.get_attribute("value") for o in Select(app.find(css)).options]


def download_pdf(app, tmp_path, serial):
    folder = tmp_path / f"dl-{uuid.uuid4().hex[:4]}"
    folder.mkdir()
    app.driver.execute_cdp_cmd("Browser.setDownloadBehavior", {"behavior": "allow", "downloadPath": str(folder)})
    app.find("[data-testid=shkarko-pdf]").click()
    target = folder / f"{serial}.pdf"
    deadline = time.time() + 20
    while not target.exists() and time.time() < deadline:
        time.sleep(0.25)
    assert target.exists(), list(folder.iterdir())
    time.sleep(0.3)
    return PdfReader(BytesIO(target.read_bytes()))


# --- 1. the team --------------------------------------------------------------------------------------

def test_qa1_team_add_remove_and_ricakto_keep_the_primary_in_sync(app, api, seed_users):
    first, second = inspector(api, "Arta"), inspector(api, "Besnik")
    kerkesa_id = analyzed_case(api, seed_users, first)
    numri = db_get(Kerkese, kerkesa_id).numri_gjurmimit
    director = seed_users["drejtor"]
    app.login(director["email"], director["password"], expect_path="/drejtor")
    app.open("/drejtor/caktimi?tab=assigned")

    # add
    card_of(app, kerkesa_id).find_element(By.CSS_SELECTOR, "[data-testid=shto-ne-ekip]").click()
    picker = app.find(f"[data-testid=rast-caktuar][data-id='{kerkesa_id}'] [data-testid=zgjidh-tjeter]")
    assert str(first["id"]) not in [i.get_attribute("value") for i in picker.find_elements(By.CSS_SELECTOR, "input")]
    picker.find_element(By.CSS_SELECTOR, f"input[value='{second['id']}']").click()
    picker.find_element(By.XPATH, ".//button[normalize-space()='Shto në ekip']").click()
    app.wait_text(f"Besnik Selenium u shtua në ekipin e {numri}.")
    assert team_rows(kerkesa_id) == {first["id"]: (True, True), second["id"]: (False, True)}

    # the primary has no remove button; remove the extra one
    team = card_of(app, kerkesa_id).find_element(By.CSS_SELECTOR, "[data-testid=ekipi]")
    assert team.find_element(By.CSS_SELECTOR, f"[data-id='{first['id']}']").find_elements(
        By.CSS_SELECTOR, "[data-testid=hiq-nga-ekipi]") == []
    team.find_element(By.CSS_SELECTOR, f"[data-id='{second['id']}'] [data-testid=hiq-nga-ekipi]").click()
    app.wait_text(f"Besnik Selenium u hoq nga ekipi i {numri}.")
    assert team_rows(kerkesa_id) == {first["id"]: (True, True), second["id"]: (False, False)}
    with SessionLocal() as db:
        codes = db.scalars(select(Njoftim.kodi).where(Njoftim.perdoruesi_id == second["id"]).order_by(Njoftim.id)).all()
    assert codes == ["ekip_shtuar", "ekip_hequr"]

    # add again, then "Ricakto" to the extra one: they become the primary, the old primary leaves
    card_of(app, kerkesa_id).find_element(By.CSS_SELECTOR, "[data-testid=shto-ne-ekip]").click()
    picker = app.find(f"[data-testid=rast-caktuar][data-id='{kerkesa_id}'] [data-testid=zgjidh-tjeter]")
    picker.find_element(By.CSS_SELECTOR, f"input[value='{second['id']}']").click()
    picker.find_element(By.XPATH, ".//button[normalize-space()='Shto në ekip']").click()
    app.wait_text(f"Besnik Selenium u shtua në ekipin e {numri}.")
    card_of(app, kerkesa_id).find_element(By.XPATH, ".//button[normalize-space()='Ricakto']").click()
    picker = app.find(f"[data-testid=rast-caktuar][data-id='{kerkesa_id}'] [data-testid=zgjidh-tjeter]")
    picker.find_element(By.CSS_SELECTOR, f"input[value='{second['id']}']").click()
    picker.find_element(By.XPATH, ".//button[normalize-space()='Ricakto']").click()
    app.wait_text("u ricaktua te Besnik Selenium.")
    app.wait(lambda d: card_of(app, kerkesa_id).find_element(
        By.CSS_SELECTOR, f"[data-testid=ekipi] [data-id='{second['id']}']").get_attribute("data-kryesor") == "true")
    assert card_of(app, kerkesa_id).find_elements(By.CSS_SELECTOR, f"[data-testid=ekipi] [data-id='{first['id']}']") == []
    assert team_rows(kerkesa_id) == {first["id"]: (False, False), second["id"]: (True, True)}
    assert db_get(Kerkese, kerkesa_id).inspektori_id == second["id"]


# --- 2 + 3. the procesverbal ------------------------------------------------------------------------------

def test_qa2_fill_strategy_sessions_confirm_reopen_and_pdf(app, api, seed_users, tmp_path):
    suffix = uuid.uuid4().hex[:4].upper()
    a = inspector(api, "Arben", f"KA-{suffix}")
    b = inspector(api, "Blerta", f"KB-{suffix}")
    c = inspector(api, "Cen", f"KC-{suffix}")  # not on the team
    kerkesa_id = analyzed_case(api, seed_users, a, level=4)
    status, _ = api._call("POST", f"/kerkesa/{kerkesa_id}/ekipi", {"inspektori_id": b["id"]},
                          token=api.token(seed_users["drejtor"]))
    assert status == 200

    # the director prepares the library: two active bases + one inactive
    director = seed_users["drejtor"]
    titles = [f"Ligji A {suffix}", f"Rregullorja B {suffix}", f"Udhëzimi C {suffix}"]
    pdf_path = tmp_path / "baza.pdf"
    pdf_path.write_bytes(PDF)
    app.login(director["email"], director["password"], expect_path="/drejtor")
    app.open("/drejtor/baza-ligjore")
    for title in titles:
        app.find("#b-titulli").send_keys(title)
        app.find("#b-file").send_keys(str(pdf_path))
        app.find("[data-testid=baza-form] button[type=submit]").click()
        app.wait(lambda d, t=title: t in d.find_element(By.CSS_SELECTOR, "[data-testid=bazat]").text)
    with SessionLocal() as db:
        ids = {b_.titulli: b_.id for b_ in db.scalars(select(BazaLigjore).where(BazaLigjore.titulli.in_(titles)))}
    app.find(f"[data-testid=bazat] li[data-id='{ids[titles[2]]}'] [data-testid=aktivizo]").click()
    app.wait_text("Baza ligjore u çaktivizua.")
    app.logout()

    # inspector A creates the draft from "Rastet e mia"
    app.login(a["email"], a["password"], expect_path="/inspektor")
    app.open("/inspektor/rastet")
    app.find(f"[data-testid=aktive] li[data-id='{kerkesa_id}'] [data-testid=krijo-procesverbal]").click()
    app.wait(lambda d: "/procesverbal/" in d.current_url)
    pv_id = int(app.path.rsplit("/", 1)[1])
    serial = app.find("[data-testid=numri-serik]").get_attribute("value")

    # --- SYSTEM / AI defaults ------------------------------------------------------------------------
    assert not app.find("[data-testid=numri-serik]").is_enabled()                     # serial: system, read-only
    assert app.find("#pv-numri_references").get_attribute("value") == ""             # free
    assert app.find("#pv-data_fillimit").get_attribute("value") == date.today().isoformat()  # default today
    assert app.find("#pv-ora_fillimit").get_attribute("value") == ""                 # inspector enters
    assert app.find("#pv-subjekti").get_attribute("value") == "Firmë ndërtimi"       # AI-extracted subject
    assert app.find("#pv-udhehequr_nga").get_attribute("value") == ""                # no subject record: free
    assert app.find("#pv-adresa").get_attribute("value") == "Rruga Skënderbeu"       # the case location
    rows = app.find("[data-testid=inspektoret-pv]").find_elements(By.CSS_SELECTOR, "li")
    assert [r.get_attribute("data-id") for r in rows] == [str(a["id"]), str(b["id"])]  # the team, primary first
    assert [r.find_element(By.CSS_SELECTOR, "[data-field=nr_karteles]").get_attribute("value") for r in rows] == [
        f"KA-{suffix}", f"KB-{suffix}"]                                                # card numbers
    contact = [i.get_attribute("value") for i in rows[0].find_elements(By.CSS_SELECTOR, "input")]
    assert a["email"] in contact                                                       # contact of the first
    assert Select(app.find("#pv-lloji_inspektimit")).first_selected_option.get_attribute("value") == "sipas_ankeses"
    assert options(app, "#pv-lloji_inspektimit") == ["", "e_rregullt", "sipas_ankeses", "rikontroll", "e_jashtezakonshme"]
    assert checked(app, "pv-me_miratim") == "true"
    for toggle in ("pv-pranimi_refuzuar", "pv-munguar_perfaqesuesi", "pv-miratimi_fizikisht"):
        assert checked(app, toggle) == "false", toggle
    assert options(app, "#pv-devijimi_arsyeja") == ["", "interesi_publik", "shendeti_publik", "siguria_publike", "mjedisi"]
    with SessionLocal() as db:
        masat = {m.id: m.emri for m in db.scalars(select(MaseShkallezimi))}
    selected_measure = Select(app.find("#pv-masa_id")).first_selected_option.get_attribute("value")
    assert masat[int(selected_measure)] == "Gjobë"                                    # the escalation step chosen (4)
    assert len(options(app, "#pv-masa_id")) == 5                                       # "Zgjidhni…" + 4 measures
    # AI suggestions, marked until edited
    assert app.find("#pv-objekti_inspektuar").get_attribute("value") == "Firmë ndërtimi, Lagjja e re"
    gjetjet = app.find("#pv-gjetjet").get_attribute("value")
    assert gjetjet.startswith(SUMMARY) and "Shkelja e mundshme:" in gjetjet
    assert app.find("#pv-vendimi_neni").get_attribute("value").startswith("Neni")
    assert len(app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=ai-sugjerim]")) >= 3
    assert "Neni i sugjeruar nga kërkimi ligjor" in app.find("[data-testid=neni-ai]").text
    for free in ("#pv-mostrat", "#pv-pretendimet_subjektit", "#pv-verejtjet_subjektit", "#pv-vendimi_detaje"):
        assert app.find(free).get_attribute("value") == "", free                     # narrative fields stay free

    # --- the inspector works mostly with dropdowns / toggles ------------------------------------------
    section = app.find("[data-testid=seksioni-gjetjet]")
    assert section.find_elements(By.CSS_SELECTOR, "[data-testid=ai-sugjerim]")
    app.find("#pv-gjetjet").send_keys(" U konstatua në vend.")
    app.wait(lambda d: not d.find_element(By.CSS_SELECTOR, "[data-testid=seksioni-gjetjet]").find_elements(
        By.CSS_SELECTOR, "[data-testid=ai-sugjerim]"), "the AI badge did not go away after editing")
    click(app, "#pv-me_miratim button[data-value='false']")                     # pa miratim → reason appears
    app.find("#pv-arsyeja_pa_miratim").send_keys("Rrezik i menjëhershëm për këmbësorët")
    click(app, "#pv-pranimi_refuzuar button[data-value='true']")
    Select(app.find("#pv-devijimi_arsyeja")).select_by_value("shendeti_publik")
    Select(app.find("#pv-lloji_inspektimit")).select_by_value("e_jashtezakonshme")
    assert f"{titles[2]}" not in " ".join(o.text for o in Select(app.find("#pv-bazat")).options)  # inactive: not offered
    Select(app.find("#pv-bazat")).select_by_visible_text(titles[0])
    Select(app.find("#pv-bazat")).select_by_visible_text(titles[1])
    chips = app.find("[data-testid=bazat-zgjedhura]")
    click(app, chips.find_element(By.CSS_SELECTOR, f"li[data-id='{ids[titles[0]]}'] button[aria-label]"))  # remove one
    # acting inspectors: B did not go; C went instead (card number from C's profile); A's card edited
    rows = app.find("[data-testid=inspektoret-pv]").find_elements(By.CSS_SELECTOR, "li")
    click(app, rows[1].find_element(By.CSS_SELECTOR, "[data-testid=hiq-inspektor]"))
    Select(app.find("#pv-shto-inspektor")).select_by_value(str(c["id"]))
    card_input = app.find(f"[data-testid=inspektoret-pv] li[data-id='{a['id']}'] [data-field=nr_karteles]")
    card_input.send_keys("-2")
    set_value(app, "#pv-ora_fillimit", "08:45")
    wait_saved(app)

    with SessionLocal() as db:
        pv = db.get(Procesverbal, pv_id)
        acting = db.scalars(select(ProcesverbalInspektor).where(ProcesverbalInspektor.procesverbal_id == pv_id)
                            .order_by(ProcesverbalInspektor.renditja)).all()
        picked = db.scalars(select(ProcesverbalBaza.baza_id).where(ProcesverbalBaza.procesverbal_id == pv_id)).all()
    assert (pv.me_miratim, pv.arsyeja_pa_miratim, pv.pranimi_refuzuar) == (False, "Rrezik i menjëhershëm për këmbësorët", True)
    assert (pv.devijimi_arsyeja, pv.lloji_inspektimit) == ("shendeti_publik", "e_jashtezakonshme")
    assert pv.gjetjet.endswith("U konstatua në vend.") and pv.status == "draft"
    assert [(r.inspektori_id, r.nr_karteles) for r in acting] == [(a["id"], f"KA-{suffix}-2"), (c["id"], f"KC-{suffix}")]
    assert picked == [ids[titles[1]]]
    app.logout()

    # --- another session, another team member: the same open draft ----------------------------------
    app.login(b["email"], b["password"], expect_path="/inspektor")
    app.open("/procesverbalet?tab=draft")
    app.find(f"[data-testid=procesverbalet] li[data-id='{pv_id}']").click()
    app.wait_path(f"/procesverbal/{pv_id}")
    assert app.find("#pv-ora_fillimit").get_attribute("value") == "08:45"
    assert app.find("#pv-arsyeja_pa_miratim").get_attribute("value") == "Rrezik i menjëhershëm për këmbësorët"
    assert titles[1] in app.find("[data-testid=bazat-zgjedhura]").text
    app.find("#pv-pretendimet_subjektit").send_keys("Materialet do të largohen nesër.")
    set_value(app, "#pv-ora_perfundimit", "10:20")
    wait_saved(app)
    assert db_get(Procesverbal, pv_id).pretendimet_subjektit == "Materialet do të largohen nesër."
    app.logout()

    # C is listed on the form (went instead) but is not on the case team: may read, may not edit
    app.login(c["email"], c["password"], expect_path="/inspektor")
    app.open(f"/procesverbal/{pv_id}")
    app.wait(lambda d: d.find_element(By.CSS_SELECTOR, "#pv-pretendimet_subjektit").get_attribute("value")
             == "Materialet do të largohen nesër.")
    assert not app.find("#pv-subjekti").is_enabled()
    assert app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=konfirmo]") == []
    app.logout()
    # an inspector neither on the team nor on the form cannot open it
    outsider = inspector(api, "Dafina")
    app.login(outsider["email"], outsider["password"], expect_path="/inspektor")
    app.open(f"/procesverbal/{pv_id}")
    app.wait_text("Nuk keni leje për këtë veprim")
    app.logout()

    # --- A confirms: data_perfundimit = today, read-only ---------------------------------------------
    app.login(a["email"], a["password"], expect_path="/inspektor")
    app.open(f"/procesverbal/{pv_id}")
    assert app.find("#pv-data_perfundimit").get_attribute("value") == ""             # set on confirm
    app.find("[data-testid=konfirmo]").click()
    app.find("[data-testid=konfirmo-po]").click()
    app.wait_text(f"Procesverbali {serial} u përfundua.")
    assert app.find("#pv-data_perfundimit").get_attribute("value") == date.today().isoformat()
    for css in ("#pv-subjekti", "#pv-gjetjet", "#pv-lloji_inspektimit", "#pv-masa_id",
                "#pv-me_miratim button[data-value='true']"):
        assert not app.find(css).is_enabled(), css
    assert app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=ruaj-draft]") == []
    assert app.driver.find_elements(By.CSS_SELECTOR, "#pv-bazat") == []
    pv = db_get(Procesverbal, pv_id)
    assert pv.status == "perfunduar" and pv.data_perfundimit == date.today() and pv.perfunduar_nga == a["id"]
    assert db_get(Kerkese, kerkesa_id).status == "procesverbal"
    status, body = api._call("PATCH", f"/procesverbal/{pv_id}", {"mostrat": "x"}, token=api.token(a))
    assert status == 409 and body["code"] == "procesverbal_final"
    app.logout()

    # --- the director reopens; A sets an earlier end date and confirms again ------------------------
    app.login(director["email"], director["password"], expect_path="/drejtor")
    app.open(f"/procesverbal/{pv_id}")
    assert app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=konfirmo]") == []
    assert not app.find("#pv-subjekti").is_enabled()                                  # the director does not edit
    app.find("[data-testid=rihap]").click()
    app.wait_text("Procesverbali u rihap si draft.")
    assert db_get(Procesverbal, pv_id).status == "draft" and db_get(Kerkese, kerkesa_id).status == "caktuar"
    app.logout()

    yesterday = date.today() - timedelta(days=1)
    app.login(a["email"], a["password"], expect_path="/inspektor")
    app.open(f"/procesverbal/{pv_id}")
    set_value(app, "#pv-data_perfundimit", yesterday.isoformat())
    wait_saved(app)
    app.find("[data-testid=konfirmo]").click()
    app.find("[data-testid=konfirmo-po]").click()
    app.wait_text(f"Procesverbali {serial} u përfundua.")
    assert db_get(Procesverbal, pv_id).data_perfundimit == yesterday                 # the edited value is kept

    # --- the PDF = the official two-page template ----------------------------------------------------
    reader = download_pdf(app, tmp_path, serial)
    assert len(reader.pages) == 2
    first, second = (" ".join(p.extract_text().split()) for p in reader.pages)
    for text in ("REPUBLIKA E KOSOVËS", "KOMUNA VUSHTRRI", "DREJTORIA PËR INSPEKTIME", "PROCESVERBAL", serial,
                 date.today().strftime("%d.%m.%Y") + ", ora 08:45", "Firmë ndërtimi", "Rruga Skënderbeu",
                 f"Arben Selenium: KA-{suffix}-2", f"Cen Selenium: KC-{suffix}", a["email"], titles[1],
                 "E jashtëzakonshme", "Pa miratim — arsyeja: Rrezik i menjëhershëm për këmbësorët",
                 "Pranimi i inspektimit u refuzua Po", "Shëndeti publik", "Firmë ndërtimi, Lagjja e re"):
        assert text in first, text
    assert titles[0] not in first and "Blerta" not in first                         # removed base / inspector
    for text in ("Gjetjet e inspektimit", "U konstatua në vend.", "Materialet do të largohen nesër.", "Masa: Gjobë",
                 yesterday.strftime("%d.%m.%Y") + ", në orën 10:20", "Inspektori/ët:", "Përfaqësuesi i subjektit:",
                 "Arben Selenium", "Cen Selenium", f"Procesverbal {serial}", "Faqja 2"):
        assert text in second, text
