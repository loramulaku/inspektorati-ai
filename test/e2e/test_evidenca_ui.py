"""Selenium (STEP 22): the case register, the statistical report, the submission types and the
deadline alerts, in a real browser.

The e2e database is shared by every test, so each test works on its own cases and, where it
checks totals, on a period no other test uses (dates in 2025).
"""

import time
import uuid
from datetime import date, timedelta
from io import BytesIO

import pytest
from openpyxl import load_workbook
from pypdf import PdfReader
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select
from sqlalchemy import select

from app.db.models import Kerkese, LlojParashtrese, Perdorues
from app.db.session import SessionLocal
from app.services import afatet

REGISTER_LINKS = ("/evidenca", "/raporti", "/llojet-parashtreses")


def set_value(app, css, value):
    """Set an <input type=date> the way a user's picker would (React sees the change)."""
    app.driver.execute_script(
        "const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;"
        "setter.call(arguments[0], arguments[1]);"
        "arguments[0].dispatchEvent(new Event('input', { bubbles: true }));",
        app.find(css), value,
    )


def prepare(api, start, days, rezultati="ne_proces", end=None, status=None, inspector_id=None):
    """A citizen case moved to `start` with a `days` deadline (and optionally decided)."""
    kerkesa_id = api.create_kerkesa(f"Rasti {uuid.uuid4().hex[:6]}: mbeturinat nuk janë mbledhur në lagje.")
    with SessionLocal() as db:
        case = db.get(Kerkese, kerkesa_id)
        type_name = {7: "Afat 7 ditë", 45: "Afat i përgjithshëm (45 ditë)"}[days]
        case.lloji_parashtreses_id = db.scalar(select(LlojParashtrese.id).where(LlojParashtrese.emri == type_name))
        case.afati_dite, case.data_fillimit, case.rezultati, case.data_perfundimit = days, start, rezultati, end
        if status:
            case.status = status
        if inspector_id:
            case.inspektori_id, case.status = inspector_id, status or "caktuar"
        db.commit()
        return kerkesa_id, case.numri_gjurmimit


def db_case(kerkesa_id):
    with SessionLocal() as db:
        return db.get(Kerkese, kerkesa_id)


def user_id(email):
    with SessionLocal() as db:
        return db.scalar(select(Perdorues.id).where(Perdorues.email == email))


def login(app, user, path):
    app.login(user["email"], user["password"], expect_path=path)


def filter_period(app, nga, deri, prefix="f"):
    set_value(app, f"#{prefix}-nga", nga)
    set_value(app, f"#{prefix}-deri", deri)


def summary_value(app, key):
    return app.find(f"[data-testid=sum-{key}] dd").text


def bucket_text(app, table, bucket):
    return " ".join(app.find(f"[data-testid={table}] tr[data-bucket='{bucket}']").text.split())


def downloaded(app, folder, name, click_css):
    app.find(click_css).click()
    target = folder / name
    deadline = time.time() + 20
    while not target.exists() and time.time() < deadline:
        time.sleep(0.25)
    assert target.exists(), list(folder.iterdir())
    time.sleep(0.3)  # the browser finishes writing
    return target.read_bytes()


def test_the_director_records_a_decision(app, api, seed_users):
    director = seed_users["drejtor"]
    kerkesa_id, numri = prepare(api, date(2025, 3, 3), 7)
    login(app, director, "/drejtor")
    app.driver.set_window_size(1920, 1080)  # every column of the full register on screen
    app.find("[data-testid=sidebar] a[data-nav='/evidenca']").click()
    app.wait_path("/evidenca")
    filter_period(app, "2025-03-03", "2025-03-03")
    app.wait(lambda d: summary_value(app, "ne_proces") == "1" and summary_value(app, "complaints") == "1")
    # STEP 44: the table is on its own page, "Regjistri i plotë i lëndëve", with the same filters
    app.find("[data-testid=regjistri-i-plote]").click()
    app.wait(lambda d: "/evidenca/regjistri" in d.current_url)
    row_css = f"[data-testid=evidenca-table] tr[data-id='kerkese-{kerkesa_id}']"
    app.wait(lambda d: d.find_elements(By.CSS_SELECTOR, row_css), "the case row")
    app.wait(lambda d: len(d.find_elements(By.CSS_SELECTOR, "[data-testid=evidenca-table] tbody tr[data-id]")) == 1)
    assert numri in app.find(row_css).text and "Në proces" in app.find(row_css).text

    app.find(f"{row_css} [data-testid=ndrysho]").click()
    app.find("[data-testid=evidenca-dialog]")
    app.type("#e-protokolli", "13/71001/25")
    Select(app.find("#e-rezultati")).select_by_value("miratuar")
    set_value(app, "#e-perfundimi", "2025-03-07")
    app.find("#e-referenca").send_keys("VND-2025-11")
    app.find("[data-testid=evidenca-dialog] button[type=submit]").click()
    app.wait_text("Lënda u ruajt.")
    app.wait(lambda d: "Miratuar" in d.find_element(By.CSS_SELECTOR, row_css).text, "the decision in the row")
    row = " ".join(app.find(row_css).text.split())
    for expected in ("13/71001/25", "07.03.2025", "VND-2025-11"):
        assert expected in row, expected
    assert app.find(f"{row_css} [data-testid=brenda]").text == "Po"
    app.find("[data-testid=kthehu]").click()
    app.wait(lambda d: d.current_url.split("?")[0].endswith("/evidenca"))
    app.wait(lambda d: summary_value(app, "miratuar") == "1")
    assert summary_value(app, "within") == "1"
    assert bucket_text(app, "evidenca-buckets", "7") == "7 ditë 1 4 0"
    case = db_case(kerkesa_id)
    assert case.status == "mbyllur" and case.rezultati == "miratuar"
    assert case.zyrtari_vendosi_id == user_id(director["email"]) and case.numri_protokollit == "13/71001/25"


def test_the_one_time_extension_in_the_dialog(app, api, seed_users):
    start = date.today() - timedelta(days=2)
    kerkesa_id, _ = prepare(api, start, 7)
    new_deadline = afatet.next_working_day(start + timedelta(days=14))
    login(app, seed_users["drejtor"], "/drejtor")
    app.open("/evidenca/regjistri")  # STEP 44: the full register is its own page
    row_css = f"[data-testid=evidenca-table] tr[data-id='kerkese-{kerkesa_id}']"
    app.wait(lambda d: d.find_elements(By.CSS_SELECTOR, row_css), "the case row")
    app.find(f"{row_css} [data-testid=ndrysho]").click()
    set_value(app, "#e-shtyrja", new_deadline.isoformat())
    app.find("#e-arsyeja").send_keys("Nevojitet ekspertizë teknike")
    app.find("[data-testid=evidenca-dialog] button[type=submit]").click()
    app.wait_text("Lënda u ruajt.")
    shown = new_deadline.strftime("%d.%m.%Y")
    app.wait(lambda d: f"Shtyrë deri më {shown}" in d.find_element(By.CSS_SELECTOR, row_css).text, "the extension")
    app.find(f"{row_css} [data-testid=ndrysho]").click()
    assert "Nevojitet ekspertizë teknike" in app.find("[data-testid=extension-done]").text
    assert app.driver.find_elements(By.CSS_SELECTOR, "#e-shtyrja") == []  # only once
    assert db_case(kerkesa_id).afat_shtyrje_data == new_deadline


@pytest.fixture
def february(api):
    """February 2025: one decided within (4 days), one late (14 days), one open."""
    prepare(api, date(2025, 2, 3), 7, "miratuar", date(2025, 2, 7), status="mbyllur")
    prepare(api, date(2025, 2, 3), 7, "refuzuar", date(2025, 2, 17), status="mbyllur")
    prepare(api, date(2025, 2, 10), 45)


def test_the_report_page_and_the_exports(app, api, seed_users, february, tmp_path):
    login(app, seed_users["drejtor"], "/drejtor")
    app.find("[data-testid=sidebar] a[data-nav='/raporti']").click()
    app.wait_path("/raporti")
    filter_period(app, "2025-02-01", "2025-02-28", prefix="r")
    app.wait(lambda d: "01.02.2025 – 28.02.2025" in d.find_element(By.CSS_SELECTOR, "[data-testid=raporti]").text)
    rows = {key: app.find(f"[data-testid=raporti-treguesit] tr[data-row={key}]").text.split()[-1]
            for key in ("directed", "reviewed", "reviewedWithin")}
    assert rows == {"directed": "3", "reviewed": "2", "reviewedWithin": "1"}
    assert bucket_text(app, "raporti-kategorite", "7") == "7 ditë 2 18 1"
    assert bucket_text(app, "raporti-kategorite", "total") == "Gjithsej 2 18 1"
    signature = app.find("[data-testid=raporti-nenshkrimi]").text
    assert "Më" in signature and "Nr. protokollit" in signature and "Nënshkrimi" in signature

    folder = tmp_path / "downloads"
    folder.mkdir()
    app.driver.execute_cdp_cmd("Browser.setDownloadBehavior", {"behavior": "allow", "downloadPath": str(folder)})
    pdf = downloaded(app, folder, "raporti_2025-02-01_2025-02-28.pdf", "[data-testid=export-pdf]")
    text = " ".join(" ".join(p.extract_text() for p in PdfReader(BytesIO(pdf)).pages).split())
    assert "Raporti statistikor" in text and "Lëndë të drejtuara 3" in text and "Nënshkrimi" in text
    xlsx = downloaded(app, folder, "raporti_2025-02-01_2025-02-28.xlsx", "[data-testid=export-xlsx]")
    values = {r[0]: r[1:] for r in load_workbook(BytesIO(xlsx))["Raporti"].iter_rows(values_only=True) if r[0]}
    assert values["Lëndë të shqyrtuara brenda afatit ligjor"][0] == 1 and list(values["7 ditë"][:3]) == [2, 18, 1]

    # the register's export for the same period has the same cases
    app.open("/evidenca/regjistri")  # STEP 44: the table on its own page, the summary on /evidenca
    filter_period(app, "2025-02-01", "2025-02-28")
    app.wait(lambda d: len(d.find_elements(By.CSS_SELECTOR, "[data-testid=evidenca-table] tbody tr[data-id]")) == 3)
    app.find("[data-testid=kthehu]").click()  # back to the summary, the filters kept
    app.wait_path("/evidenca")
    assert summary_value(app, "decided") == "2" and summary_value(app, "outside") == "1"
    register = downloaded(app, folder, "evidenca_2025-02-01_2025-02-28.xlsx", "[data-testid=export-xlsx]")
    sheet = list(load_workbook(BytesIO(register))["Evidenca"].iter_rows(values_only=True))
    assert len([r for r in sheet[4:] if r[0]]) == 3


def test_the_admin_manages_the_types_and_the_director_reads_them(app, seed_users):
    name = f"Leje mjedisore {uuid.uuid4().hex[:4]}"
    login(app, seed_users["admin"], "/admin")
    app.find("[data-testid=sidebar] a[data-nav='/llojet-parashtreses']").click()
    app.wait_path("/llojet-parashtreses")
    listing = app.find("[data-testid=llojet]")
    app.wait(lambda d: "Parazgjedhur për kërkesat" in listing.text and "Parazgjedhur për ankesat" in listing.text)
    app.type("#l-emri", name)
    app.type("#l-afati", "20")
    app.find("#l-baza").send_keys("Ligji për mbrojtjen e mjedisit")
    app.find("[data-testid=lloji-form] button[type=submit]").click()
    app.wait_text("Lloji u shtua.")
    item = lambda: next(li for li in app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=llojet] li") if name in li.text)  # noqa: E731
    assert "20 ditë" in item().text
    item().find_element(By.CSS_SELECTOR, "[data-testid=aktivizo]").click()
    app.wait_text("Lloji u çaktivizua.")
    app.wait(lambda d: "Joaktiv" in item().text)
    item().find_element(By.CSS_SELECTOR, "button[aria-label='Fshi']").click()  # STEP 44: the trash icon
    app.confirm()
    app.wait_text("Lloji u fshi.")
    app.wait(lambda d: name not in d.find_element(By.CSS_SELECTOR, "[data-testid=llojet]").text)
    app.logout()

    login(app, seed_users["drejtor"], "/drejtor")
    app.open("/llojet-parashtreses")
    app.wait_text("Vetëm administratori i ndryshon llojet e parashtresës.")
    assert "Afat i përgjithshëm (45 ditë)" in app.find("[data-testid=llojet]").text
    assert app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=lloji-form]") == []
    assert app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=llojet] button") == []


def test_the_inspector_has_no_register(app, seed_users):
    login(app, seed_users["inspektor"], "/inspektor")
    app.find("[data-testid=sidebar] nav")
    for link in REGISTER_LINKS:
        assert app.driver.find_elements(By.CSS_SELECTOR, f"[data-testid=sidebar] a[data-nav='{link}']") == []
    for link in REGISTER_LINKS:
        app.open(link)
        app.wait_path("/inspektor")  # wrong role → the inspector's own dashboard


def test_deadline_card_and_notifications(app, api, seed_users):
    inspector = seed_users["inspektor"]
    kerkesa_id, numri = prepare(api, date.today() - timedelta(days=60), 7, inspector_id=user_id(inspector["email"]))
    login(app, seed_users["drejtor"], "/drejtor")
    overdue = f"[data-testid=afatet-kaluar] li[data-id='{kerkesa_id}']"
    app.wait(lambda d: d.find_elements(By.CSS_SELECTOR, overdue), "the overdue case on the dashboard")
    assert numri in app.find(overdue).text and "ditë vonesë" in app.find(overdue).text
    assert "Inspektori:" in app.find(overdue).text

    with SessionLocal() as db:
        afatet.send_daily_alerts(db)
    app.open("/njoftimet")
    app.wait_text("Afatet sot:")  # the director's daily summary, translated with its counts
    app.logout()

    login(app, seed_users["admin"], "/admin")
    app.wait(lambda d: d.find_elements(By.CSS_SELECTOR, overdue), "the overdue case on the admin overview")
    app.logout()

    login(app, inspector, "/inspektor")
    app.open("/njoftimet")
    app.wait_text(f"Afati i lëndës {numri} ka kaluar")


def test_a_slower_answer_for_an_earlier_period_never_overwrites_the_report(app, api, seed_users):
    """The default period's answer is delayed (3 s) until after the chosen period's answer: the
    page must keep the chosen period's numbers and label (the latest request wins)."""
    today = date.today().isoformat()
    prepare(api, date(date.today().year, 1, 1), 7)  # a case earlier this year: the two periods differ
    prepare(api, date.today(), 7)
    token = api.token(seed_users["drejtor"])
    status, expected = api._call("GET", f"/raporti?nga={today}&deri={today}", token=token)
    assert status == 200
    status, default = api._call("GET", f"/raporti?nga={date.today().year}-01-01&deri={today}", token=token)
    assert status == 200 and default["te_drejtuara"] > expected["te_drejtuara"]
    login(app, seed_users["drejtor"], "/drejtor")
    script = app.driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source": (
        "const open = XMLHttpRequest.prototype.open, send = XMLHttpRequest.prototype.send;"
        "XMLHttpRequest.prototype.open = function (m, url) { this.__url = String(url); return open.apply(this, arguments) };"
        "XMLHttpRequest.prototype.send = function () {"
        "  if (this.__url.includes('/raporti') && this.__url.includes('-01-01')) {"
        "    const args = arguments; setTimeout(() => send.apply(this, args), 3000); return }"
        "  return send.apply(this, arguments) };")})
    try:
        app.open("/raporti")
        filter_period(app, today, today, prefix="r")
        shown = date.today().strftime("%d.%m.%Y")
        app.wait(lambda d: f"{shown} – {shown}" in d.find_element(By.CSS_SELECTOR, "[data-testid=raporti]").text)
        time.sleep(4)  # the delayed answer for 1 January – today has arrived by now
        numbers = {key: app.find(f"[data-testid=raporti-treguesit] tr[data-row={key}]").text.split()[-1]
                   for key in ("directed", "reviewed", "reviewedWithin")}
        assert numbers == {"directed": str(expected["te_drejtuara"]), "reviewed": str(expected["te_shqyrtuara"]),
                           "reviewedWithin": str(expected["brenda_afatit"])}
        assert f"{shown} – {shown}" in app.find("[data-testid=raporti]").text
    finally:
        app.driver.execute_cdp_cmd("Page.removeScriptToEvaluateOnNewDocument", {"identifier": script["identifier"]})
