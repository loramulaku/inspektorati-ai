"""Selenium (STEP 30): the work reports in the browser — "Raportet e mia" (the three buttons, the
"Është koha" highlight, another period, the "not ended" warning), the weekly editor (auto-filled
rows with initials only, edits kept by "Rifresko", manual rows and "Punë administrative"), the
in-app print view (the template's labels and column order, always in Albanian), sending, the
director returning and accepting, the six-month / annual reports, the director's page with the
consolidated report, the admin's read-only view and the access rules.

The procesverbals are written straight into the test database (the facts each test checks). The
weeks are taken relative to today, so the tests work on any day.
"""

import itertools
import re
from datetime import date, datetime, timedelta

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select
from sqlalchemy import select

from app.db.models import Kategori, Kerkese, KerkesaInspektor, LlojInspektimi, Perdorues, Procesverbal, ProcesverbalInspektor
from app.db.session import SessionLocal
from app.services import raportet as service
from app.services import raportet_periudha as periudha
from leave_calendar import set_date
from pdf_view import open_viewer, pages_text, print_and_close

TODAY = date.today()
WEEK = TODAY - timedelta(days=TODAY.weekday() + 21)  # the Monday three weeks ago: a past, ended week
SERIAL = itertools.count(1)
LLOJET = ("javor", "gjashtemujor", "vjetor")
MONTHS = ["Jan", "Shk", "Mar", "Pri", "Maj", "Qer", "Kor", "Gush", "Sht", "Tet", "Nën", "Dhj"]
COLUMNS = ["Nr.", "Data", "Subjekti / vendi", "Aktiviteti / lloji i", "Veprimi i ndërmarrë", "Hapi pasues / afati",
           "Emri i"]


# --- data and helpers -----------------------------------------------------------------------------------------

def add_pv(inspector_id, day, kind="Inspektim sipas ankesës/parashtresës", masa_data=None,
           gjetjet="Janë hedhur mbeturina buzë rrugës."):
    """A procesverbal of a named complaint (Emine Morina) by the inspector, on `day`."""
    n = next(SERIAL)
    with SessionLocal() as db:
        person = db.get(Perdorues, inspector_id)
        case = Kerkese(numri_gjurmimit=f"VU-E{n:05d}{inspector_id}", teksti_origjinal="Tekst", lloji="ankese",
                       aplikuesi_emri="Emine", aplikuesi_mbiemri="Morina", aplikuesi_numri_personal="1234567890",
                       aplikuesi_telefoni="044 000 000", deklarata_emri="Emine Morina", status="procesverbal",
                       inspektori_id=inspector_id,
                       kategori_id=db.scalar(select(Kategori.id).where(Kategori.emri == "Mbeturina & Pastërti")))
        db.add(case)
        db.flush()
        db.add(KerkesaInspektor(kerkesa_id=case.id, inspektori_id=inspector_id, kryesor=True))
        pv = Procesverbal(kerkesa_id=case.id, inspektori_id=inspector_id, numri_serik=f"PV-E-{n:05d}-{inspector_id}",
                          status="perfunduar", data_fillimit=day, subjekti="Fshati Bukosh", gjetjet=gjetjet,
                          masa_data=masa_data,
                          lloji_inspektimit_id=db.scalar(select(LlojInspektimi.id).where(LlojInspektimi.titulli == kind)))
        db.add(pv)
        db.flush()
        db.add(ProcesverbalInspektor(procesverbal_id=pv.id, inspektori_id=inspector_id, renditja=0,
                                     emri_plote=f"{person.emri} {person.mbiemri}", vullnetar=False))
        db.commit()


def joined(inspector_id, day):
    """The account existed since `day` (the missing weekly reports are counted from then)."""
    with SessionLocal() as db:
        db.get(Perdorues, inspector_id).created_at = datetime.combine(day, datetime.min.time())
        db.commit()


def switch_user(app, user, path):
    app.driver.delete_all_cookies()
    if app.driver.current_url.startswith("http"):  # a fresh browser has no page (and no storage) yet
        app.driver.execute_script("window.localStorage.clear()")
    app.login(user["email"], user["password"], expect_path=path)


def dmy(day):
    return day.strftime("%d.%m.%Y")


def report_id(app):
    app.wait(lambda d: re.fullmatch(r"/raportet/\d+", app.path), "the report did not open")
    app.find("[data-testid=raporti]")
    return int(app.path.rsplit("/", 1)[1])


def status_is(app, status):
    app.wait(lambda d: d.find_elements(By.CSS_SELECTOR, f"[data-testid=raporti][data-status={status}]"), status)


def rows(app):
    return app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=rresht]")


def cell(app, nr, name):
    return app.find(f"[data-testid=rresht][data-nr='{nr}'] td[data-cell={name}]")


def write_cell(app, nr, name, text):
    """Type into a cell and leave it (saved on blur); wait until it is marked as edited."""
    box = cell(app, nr, name).find_element(By.TAG_NAME, "textarea")
    box.clear()
    box.send_keys(text)
    app.find("h1").click()
    app.wait(lambda d: cell(app, nr, name).get_attribute("data-mark") == "edited", f"{name} not saved")


def in_order(text, labels):
    position = 0
    for label in labels:
        found = text.find(label, position)
        assert found >= 0, (label, text[position:position + 300])
        position = found + len(label)


def generate_other(app, lloji, day):
    """'Raportet e mia' → another period → Gjenero; returns the report id."""
    app.open("/inspektor/raportet")
    Select(app.find("#periudha-lloji")).select_by_value(lloji)
    if lloji == "javor":
        set_date(app, "#periudha-dita", day.isoformat())
    else:
        Select(app.find("#periudha-viti")).select_by_value(str(day.year))
        if lloji == "gjashtemujor":
            Select(app.find("#periudha-gjysma")).select_by_value("h1" if day.month <= 6 else "h2")
    app.find("[data-testid=gjenero-periudhe]").click()
    return report_id(app)


def api_report(api, person, lloji, day):
    token = api.token(person)
    status, body = api._call("POST", "/raportet", {"lloji": lloji, "data": day.isoformat()}, token=token)
    assert status in (200, 201), body
    return body["raport"], token


# --- "Raportet e mia" ------------------------------------------------------------------------------------------

def test_the_three_buttons_the_highlight_and_the_not_ended_warning(app, api):
    person = api.create_user("inspektor", "Arta")
    app.login(person["email"], person["password"], expect_path="/inspektor")
    app.find("[data-testid=sidebar] a[data-nav='/inspektor/raportet']").click()
    app.wait_path("/inspektor/raportet")
    app.wait_text("Gjenero raportin javor")
    assert "Gjenero raportin gjashtëmujor" in app.text() and "Gjenero raportin vjetor" in app.text()
    for lloji in LLOJET:  # nothing sent yet: each button opens its due period, highlighted
        start, end = periudha.due_period(lloji, TODAY)
        assert app.find(f"[data-testid=periudha-{lloji}]").text == f"{dmy(start)} – {dmy(end)}"
        assert app.find(f"[data-testid=eshte-koha-{lloji}]").text == "Është koha"
        assert bool(app.driver.find_elements(By.CSS_SELECTOR, f"[data-testid=pa-perfunduar-{lloji}]")) == (
            not periudha.has_ended(end, TODAY))

    # once the due weekly report is sent, the button points to the current week, not highlighted
    start, _ = periudha.due_period("javor", TODAY)
    raport, token = api_report(api, person, "javor", start)
    assert api._call("POST", f"/raportet/{raport['id']}/dergo", token=token)[0] == 200
    app.driver.refresh()
    current, current_end = periudha.period("javor", TODAY)
    if current != start:
        app.wait(lambda d: app.find("[data-testid=periudha-javor]").text == f"{dmy(current)} – {dmy(current_end)}")
    app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, "[data-testid=eshte-koha-javor]"), "still highlighted")
    assert app.find("[data-testid=butoni-javor]").get_attribute("data-time") == "false"

    # a period that has not ended: allowed, with the warning in the editor
    generate_other(app, "javor", TODAY)
    if periudha.has_ended(periudha.period("javor", TODAY)[1], TODAY):  # a Saturday / Sunday
        assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=periudha-pa-perfunduar]")
    else:
        assert "Periudha nuk ka përfunduar ende" in app.find("[data-testid=periudha-pa-perfunduar]").text
    generate_other(app, "vjetor", TODAY)
    assert "Periudha nuk ka përfunduar ende" in app.find("[data-testid=periudha-pa-perfunduar]").text


# --- the weekly report: from generate to accepted --------------------------------------------------------------

def test_weekly_report_fill_edit_print_send_return_and_accept(app, api, seed_users, tmp_path):
    person = api.create_user("inspektor", "Vjollca")
    add_pv(person["id"], WEEK + timedelta(days=1), masa_data=WEEK + timedelta(days=11))  # Tuesday, an order with a date
    add_pv(person["id"], WEEK + timedelta(days=5), kind="Riinspektim")  # Saturday: weekend work is not lost
    app.login(person["email"], person["password"], expect_path="/inspektor")
    first = generate_other(app, "javor", WEEK + timedelta(days=2))
    assert generate_other(app, "javor", WEEK) == first  # one report per period: generating again opens it

    # the auto-filled rows, sorted by date and numbered
    app.wait(lambda d: len(rows(app)) == 2, "two rows")
    assert [r.get_attribute("data-nr") for r in rows(app)] == ["1", "2"]
    assert cell(app, 1, "data").text.startswith(dmy(WEEK + timedelta(days=1)))
    assert cell(app, 2, "data").text.startswith(dmy(WEEK + timedelta(days=5)))
    place = cell(app, 1, "subjekti_vendi").find_element(By.TAG_NAME, "textarea").get_attribute("value")
    assert place == "Fshati Bukosh – pala E.M."
    assert "Emine" not in app.find("[data-testid=tabela-javore]").get_attribute("innerHTML")  # initials only
    assert cell(app, 2, "aktiviteti").find_element(By.TAG_NAME, "textarea").get_attribute("value") == \
        "Përcjellje e zbatimit të urdhëresave."
    assert f"(afati: {dmy(WEEK + timedelta(days=11))})" in \
        cell(app, 1, "hapi_pasues").find_element(By.TAG_NAME, "textarea").get_attribute("value")
    assert cell(app, 2, "hapi_pasues").get_attribute("data-mark") == "suggested"  # "Vazhdon monitorimi."
    assert cell(app, 1, "emri_inspektorit").text == "Vjollca Selenium"
    for box in app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=tabela-javore] textarea"):  # read whole
        assert box.get_property("scrollHeight") <= box.get_property("clientHeight") + 1, box.get_attribute("value")
    # the period line is extended from Friday to the last date with a row: the Saturday
    assert f"{dmy(WEEK)} – {dmy(WEEK + timedelta(days=5))}" in app.text()

    # edit a cell; add a manual row and a "Punë administrative" day
    write_cell(app, 1, "veprimi", "U verifikua terreni dhe u la urdhëresë me afat.")
    set_date(app, "#akt-data", (WEEK + timedelta(days=3)).isoformat())
    Select(app.find("#akt-lloji")).select_by_value("monitorim")
    app.type("#akt-subjekti", "Tregu i qytetit")
    app.find("[data-testid=shto-aktivitet-ruaj]").click()
    app.wait(lambda d: len(rows(app)) == 3, "the manual row")
    set_date(app, "#admin-data", (WEEK + timedelta(days=4)).isoformat())
    app.find("[data-testid=pune-administrative]").click()
    app.wait(lambda d: len(rows(app)) == 4, "the administrative row")
    # sorted by date: Tuesday, Thursday (monitoring), Friday (administrative), Saturday
    assert cell(app, 3, "aktiviteti").find_element(By.TAG_NAME, "textarea").get_attribute("value") == "Punë administrative."
    assert cell(app, 3, "veprimi").find_element(By.TAG_NAME, "textarea").get_attribute("value") == \
        "Kam kryer punë administrative në zyrë."
    manual = app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=rresht][data-manual=true]")
    assert len(manual) == 2 and len(app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=fshij-rresht]")) == 2

    # a new procesverbal in the week: "Rifresko" adds it and keeps the edited cell
    add_pv(person["id"], WEEK, gjetjet="Kontroll i rregullt.")
    app.find("[data-testid=rifresko]").click()
    app.wait(lambda d: len(rows(app)) == 5, "the refresh did not add the new procesverbal")
    system_cells = "[data-testid=rresht][data-manual=false] td[data-cell=veprimi][data-mark=edited] textarea"
    edited = app.driver.find_elements(By.CSS_SELECTOR, system_cells)  # a manual row counts as edited throughout
    assert [box.get_attribute("value") for box in edited] == ["U verifikua terreni dhe u la urdhëresë me afat."]
    # delete the manual monitoring row
    monitoring = [r for r in rows(app) if r.get_attribute("data-manual") == "true"
                  and "Tregu" in r.find_element(By.CSS_SELECTOR, "td[data-cell=subjekti_vendi] textarea").get_attribute("value")][0]
    monitoring.find_element(By.CSS_SELECTOR, "[data-testid=fshij-rresht]").click()
    app.confirm()
    app.wait(lambda d: len(rows(app)) == 4, "the manual row was not deleted")

    # the print view: the template's labels and columns, in order, inside the app
    text = " ".join(pages_text(open_viewer(app, tmp_path / "downloads")))
    in_order(text, ["DREJTORIA E INSPEKCIONIT", "Raporti javor i punës së inspekcionit", "Periudha e raportimit",
                    f"Nga {dmy(WEEK)} deri më {dmy(WEEK + timedelta(days=5))}", *COLUMNS, dmy(WEEK),
                    "U verifikua terreni", "Punë administrative", "Përcjellje e zbatimit", "Shënime",
                    "Emri i drejtorit", "Nënshkrimi"])
    assert "Emine" not in text and "Morina" not in text
    print_and_close(app, tmp_path / "downloads")

    # send → locked
    app.find("[data-testid=dergo]").click()
    app.confirm()
    status_is(app, "derguar")
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=tabela-javore] textarea")
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=dergo], [data-testid=rifresko]")

    # the director returns it with a comment
    switch_user(app, seed_users["drejtor"], "/drejtor")
    app.find("[data-testid=sidebar] a[data-nav='/raportet']").click()
    app.wait_path("/raportet")
    set_date(app, "#raportet-dita", WEEK.isoformat())
    line = f"[data-testid=inspektori-raport][data-id='{person['id']}']"
    app.wait(lambda d: d.find_elements(By.CSS_SELECTOR, f"{line}[data-statusi=derguar]"), "the director's list")
    assert "Dërguar" in app.find(line).text
    app.find(f"{line} [data-testid=hap-raport]").click()
    assert report_id(app) == first
    app.find("[data-testid=kthe]").click()
    app.type("#arsyeja", "Plotësoni hapin pasues të rreshtit 4.")
    app.find("[data-testid=dialog] button[type=submit]").click()
    status_is(app, "kthyer")

    # the inspector sees the comment, corrects and sends again
    switch_user(app, person, "/inspektor")
    app.open(f"/raportet/{first}")
    assert "Plotësoni hapin pasues të rreshtit 4." in app.find("[data-testid=koment-kthimi]").text
    write_cell(app, 4, "hapi_pasues", "Riinspektim pas skadimit të afatit.")
    app.find("[data-testid=dergo]").click()
    app.confirm()
    status_is(app, "derguar")

    # the director accepts: who and when are shown
    switch_user(app, seed_users["drejtor"], "/drejtor")
    app.open(f"/raportet/{first}")
    app.find("[data-testid=prano]").click()
    status_is(app, "pranuar")
    assert "Pranuar nga" in app.find("[data-testid=pranuar-nga]").text
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=prano], [data-testid=kthe]")


# --- six-month and annual ---------------------------------------------------------------------------------------

def test_six_month_and_annual_reports_numbers_sections_and_print(app, api, tmp_path):
    person = api.create_user("inspektor", "Driton")
    half_start, half_end = periudha.period("gjashtemujor", WEEK)
    joined(person["id"], half_start)
    add_pv(person["id"], WEEK + timedelta(days=1), masa_data=WEEK + timedelta(days=9))
    add_pv(person["id"], WEEK + timedelta(days=2), kind="Riinspektim")
    weekly, token = api_report(api, person, "javor", WEEK)
    assert api._call("POST", f"/raportet/{weekly['id']}/rreshtat", {"data": WEEK.isoformat(),
                     "aktiviteti_lloji": "administrative"}, token=token)[0] == 201
    assert api._call("POST", f"/raportet/{weekly['id']}/dergo", token=token)[0] == 200

    app.login(person["email"], person["password"], expect_path="/inspektor")
    generate_other(app, "gjashtemujor", WEEK)
    assert app.find("h1").text == "Raporti gjashtëmujor"
    for section in ("1. Përmbledhje", "2. Pasqyra në shifra", "3. Aktivitetet kryesore", "4. Sfida dhe rekomandime"):
        assert section in app.text()
    # the figures shown are the system's, per month + total
    with SessionLocal() as db:
        expected = service.numbers(db, [person["id"]], half_start, half_end)
    table = app.find("[data-testid=pasqyra]")
    headers = [th.text for th in table.find_elements(By.CSS_SELECTOR, "thead th")][1:]
    assert headers == [MONTHS[m["muaji"] - 1] for m in expected["muajt"]] + ["Gjithsej"]
    assert headers[:6] == (MONTHS[:6] if half_start.month == 1 else MONTHS[6:])
    for row in expected["rreshtat"]:
        shown = table.find_element(By.CSS_SELECTOR, f"tr[data-kodi='{row['kodi']}']")
        values = [td.text for td in shown.find_elements(By.TAG_NAME, "td")][1:]
        assert values == [str(v) for v in row["vlerat"]] + [str(row["gjithsej"])], row["kodi"]
    assert table.find_element(By.CSS_SELECTOR, "tr[data-kodi=riinspektime] [data-testid=gjithsej]").text == "1"
    assert table.find_element(By.CSS_SELECTOR, "tr[data-kodi=dite_administrative] [data-testid=gjithsej]").text == "1"
    # weeks of the half without a sent weekly report are listed
    if periudha.mondays(half_start, min(half_end, TODAY))[0] != WEEK:
        assert "Mungojnë raportet javore" in app.find("[data-testid=mungojne]").text
    assert app.find("#aktivitet-0")  # the activities, grouped from the weekly rows
    summary = app.find("#raport-permbledhja")
    summary.clear()
    summary.send_keys("Përmbledhja e shkruar nga inspektori.")
    app.find("h1").click()
    app.find("[data-testid=rifresko]").click()
    app.wait_text("u rifreskua")
    assert app.find("#raport-permbledhja").get_attribute("value") == "Përmbledhja e shkruar nga inspektori."

    text = " ".join(pages_text(open_viewer(app, tmp_path / "downloads")))
    in_order(text, ["DREJTORIA E INSPEKCIONIT", "Raporti gjashtëmujor", f"Nga {dmy(half_start)} deri më {dmy(half_end)}",
                    "Inspektori", "Driton Selenium", "1. Përmbledhje", "Përmbledhja e shkruar nga inspektori.",
                    "2. Pasqyra në shifra", "Gjithsej", "3. Aktivitetet kryesore", "4. Sfida dhe rekomandime",
                    "Shënime", "Emri i drejtorit", "Nënshkrimi", "Data"])
    print_and_close(app, tmp_path / "downloads")

    generate_other(app, "vjetor", WEEK)
    assert app.find("h1").text == "Raporti vjetor"
    heads = [th.text for th in app.find("[data-testid=pasqyra]").find_elements(By.CSS_SELECTOR, "thead th")]
    assert heads == ["", *MONTHS, "Gjithsej"]
    text = " ".join(pages_text(open_viewer(app, tmp_path / "downloads2")))
    in_order(text, ["DREJTORIA E INSPEKCIONIT", "Raporti vjetor", f"Nga 01.01.{WEEK.year} deri më 31.12.{WEEK.year}",
                    "1. Përmbledhje", "2. Pasqyra në shifra", "3. Aktivitetet kryesore", "4. Sfida dhe rekomandime"])


# --- the director's page, the consolidated report, the admin ---------------------------------------------------

def test_director_page_statuses_and_consolidated_report(app, api, seed_users):
    sent, draft, none = (api.create_user("inspektor", name) for name in ("Besa", "Gent", "Hana"))
    add_pv(sent["id"], WEEK + timedelta(days=1))
    add_pv(draft["id"], WEEK + timedelta(days=2))
    report, token = api_report(api, sent, "javor", WEEK)
    assert api._call("POST", f"/raportet/{report['id']}/dergo", token=token)[0] == 200
    api_report(api, draft, "javor", WEEK)

    switch_user(app, seed_users["drejtor"], "/drejtor")
    app.open(f"/raportet?lloji=javor&data={WEEK.isoformat()}")
    app.wait_text("Raportet e punës")
    statuses = {}
    app.wait(lambda d: d.find_elements(By.CSS_SELECTOR, f"[data-testid=inspektori-raport][data-id='{none['id']}']"))
    for person, code, label in ((sent, "derguar", "Dërguar"), (draft, "draft", "Draft"), (none, "pa_dorezuar", "Pa dorëzuar")):
        line = app.find(f"[data-testid=inspektori-raport][data-id='{person['id']}']")
        statuses[person["emri"]] = line.get_attribute("data-statusi")
        assert label in line.text
    assert statuses == {"Besa": "derguar", "Gent": "draft", "Hana": "pa_dorezuar"}
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=konsoliduar]")  # weekly: none

    Select(app.find("#raportet-lloji")).select_by_value("gjashtemujor")
    Select(app.find("#raportet-viti")).select_by_value(str(WEEK.year))
    Select(app.find("#raportet-gjysma")).select_by_value("h1" if WEEK.month <= 6 else "h2")
    app.find("[data-testid=gjenero-konsoliduar]").click()
    report_id(app)
    assert app.find("h1").text == "Raporti i konsoliduar i drejtorisë"
    per_inspector = app.find("[data-testid=pasqyra-inspektoret]")
    heads = [th.text for th in per_inspector.find_elements(By.CSS_SELECTOR, "thead th")]
    assert "Besa Selenium" in heads and "Gent Selenium" in heads and heads[-1] == "Gjithsej"
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=dergo]")  # kept and printed by the director
    app.driver.back()
    app.wait(lambda d: d.find_elements(By.CSS_SELECTOR, "[data-testid=hap-konsoliduar]"), "open the consolidated one")

    # the admin reads everything and changes nothing
    switch_user(app, seed_users["admin"], "/admin")
    app.find("[data-testid=sidebar] a[data-nav='/raportet']").click()
    app.wait_path("/raportet")
    app.open(f"/raportet?lloji=javor&data={WEEK.isoformat()}")
    app.find(f"[data-testid=inspektori-raport][data-id='{sent['id']}'] [data-testid=hap-raport]").click()
    status_is(app, "derguar")
    assert app.find("[data-testid=shiko-pdf]")
    for action in ("dergo", "rifresko", "prano", "kthe"):
        assert not app.driver.find_elements(By.CSS_SELECTOR, f"[data-testid={action}]"), action
    assert not app.driver.find_elements(By.CSS_SELECTOR, "textarea")


# --- languages and access ---------------------------------------------------------------------------------------

def test_printed_labels_stay_albanian_when_the_ui_is_english_or_serbian(app, api, tmp_path):
    person = api.create_user("inspektor", "Lirie")
    add_pv(person["id"], WEEK + timedelta(days=1))
    raport, _ = api_report(api, person, "javor", WEEK)
    app.login(person["email"], person["password"], expect_path="/inspektor")
    for language, title, column in (("en", "Weekly report", "Action taken"), ("sr", "Nedeljni izveštaj", "Preduzeta radnja")):
        app.driver.execute_script("localStorage.setItem('gjuha', arguments[0])", language)
        app.open(f"/raportet/{raport['id']}")
        app.wait(lambda d: d.find_element(By.TAG_NAME, "h1").text == title, title)
        assert app.find("[data-testid=tabela-javore] th[data-column=veprimi]").text == column
        text = " ".join(pages_text(open_viewer(app, tmp_path / language)))
        in_order(text, ["DREJTORIA E INSPEKCIONIT", "Raporti javor i punës së inspekcionit", "Periudha e raportimit",
                        *COLUMNS, "Shënime", "Emri i drejtorit", "Nënshkrimi"])
        assert "Weekly" not in text and "Nedeljni" not in text and column not in text
        print_and_close(app, tmp_path / language)
    app.driver.execute_script("localStorage.setItem('gjuha', 'sq')")


def test_an_inspector_sees_only_own_reports(app, api):
    owner, other = api.create_user("inspektor", "Mira"), api.create_user("inspektor", "Ilir")
    raport, _ = api_report(api, owner, "javor", WEEK)
    app.login(other["email"], other["password"], expect_path="/inspektor")
    app.open(f"/raportet/{raport['id']}")
    app.wait_text("Nuk keni leje për këtë veprim")
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=raporti]")
    status, _ = api._call("GET", f"/raportet/{raport['id']}/pdf", token=api.token(other))
    assert status == 403
    app.open("/raportet")  # the director's page is not for inspectors
    app.wait_path("/inspektor")
    app.open("/inspektor/raportet")
    app.wait_text("Raportet e mia")
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=raport-rresht]")
