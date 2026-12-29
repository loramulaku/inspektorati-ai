"""Selenium (STEP 35): the fine decision "Vendim për ndëshkim me gjobë", end to end.

Each scenario (A, B, C, D) goes from a confirmed procesverbal with the measure "Gjobë": "Gjenero vendim
për gjobë" → the editor (the form on the left, the live Letter preview on the right) → the required
fields → "Lësho vendimin" → the number "13 Nr.N", locked → "Printo" — the printed copy (Chrome's PDF of
the print media) is US Letter, two pages, with every fixed text in the official order. Also: the
button disabled with what is missing; the preview's letter-spaced headings, bold / italic / underline,
the signature block and the distribution; the document stays Albanian with the interface in EN / SR;
the director sees the list masked and annuls; delivered → the deadlines.
"""

import base64
import re
import uuid
from datetime import date, timedelta
from io import BytesIO

import pytest
from pypdf import PdfReader
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import Select
from sqlalchemy import select

from app.core.festat import next_working_day
from app.db.models import AuditLog, Kategori, Kerkese, MaseShkallezimi, VendimGjobe
from app.db.session import SessionLocal

ARTICLE = 241  # Neni 126.3 → Neni 168: 50 € or 100 €
LETTER = (612, 792)  # points

# the fixed texts of the printed decision, in the official order (scenario A, with an invoice)
ORDER_A = [
    "Republika e Kosovës", "Komuna Vushtrri", "Drejtoria për Inspektime", "Inspektorati Komunal", "13 Nr.",
    "Bazuar në", "V E N D I M", "Për ndëshkim me gjobë", "1.", "Kundër", "sepse ekziston dyshimi i bazuar",
    "Rregulloren për Shërbimet Publike Komunale Nr. 155/13, datë 27.06.2013.", "2.", "Shqiptohet gjoba",
    "në llogarinë rrjedhëse të komunës 1000650310000041", "Të bashkangjitur keni Faturën Nr", "3.",
    "Vendimi hyn në fuqi ditën e nënshkrimit.", "A r s y e t i m",
    "Andaj, nga e gjithë kjo që u cek më lartë, u vendos si në dispozitivin e këtij vendimi.",
    "Me rastin e pagesës së gjobës, një kopje e fletëpagesës i dorëzohet Inspektoratit Komunal",
    "Këshillë Juridike:", "brenda 8 ditëve", "1x1 Palës", "Inspektorati Komunal:", "1x1 Arkivës", "KVU 0019",
    "Vërejtje:", "50% të shumës së shqiptuar", "Ligjin Nr. 05/L-087 për Kundërvajtje",
]


# --- data -----------------------------------------------------------------------------------------------------

def confirmed_procesverbal(api, seed_users, *, subjekti="Kafe Bar Dardania", fine=True, confirm=True, emri="Blerim"):
    """A case for a fresh team inspector (card KVU 0019), the article confirmed, the procesverbal filled
    with the measure Gjobë and confirmed. Returns (inspector, kerkesa_id, procesverbal id)."""
    inspector = api.create_user("inspektor", emri=emri)
    status, body = api._call("PATCH", f"/admin/perdorues/{inspector['id']}", {"nr_karteles": "KVU 0019"}, token=api.admin_token())
    assert status == 200, body
    kerkesa_id = api.create_kerkesa(f"Mbeturina pranë tregut çdo natë (rasti {uuid.uuid4().hex[:6]}).", lokacioni="Rruga Dëshmorët")
    with SessionLocal() as db:
        kerkese = db.get(Kerkese, kerkesa_id)
        kerkese.kategori_id = db.scalar(select(Kategori.id).where(Kategori.emri == "Tregje"))
        db.commit()
        measure = db.scalar(select(MaseShkallezimi.id).where(MaseShkallezimi.emri == "Gjobë"))
    api.assign(kerkesa_id, seed_users, inspector_id=inspector["id"])
    token = api.token(inspector)
    status, body = api._call("POST", f"/kerkesa/{kerkesa_id}/nenet/{ARTICLE}", token=token)
    assert status == 201, body
    status, pv = api._call("POST", f"/kerkesa/{kerkesa_id}/procesverbal", token=token)
    assert status == 201, pv
    fields = {"ora_fillimit": "09:30", "ora_perfundimit": "10:15", "subjekti": subjekti, "udhehequr_nga": "Besnik Hoxha",
              "adresa": "Rr. Dëshmorët 5", "gjetjet": "Mbeturinat ishin hedhur jashtë kontejnerëve pranë tregut.",
              "masa_id": measure if fine else None}
    status, body = api._call("PATCH", f"/procesverbal/{pv['id']}", fields, token=token)
    assert status == 200, body
    if confirm:
        status, body = api._call("POST", f"/procesverbal/{pv['id']}/perfundo", token=token)
        assert status == 200, body
    return inspector, kerkesa_id, pv["id"]


# --- browser helpers ------------------------------------------------------------------------------------------------

def field(app, path):
    return app.find(f"[id='vg-{path}']")


def click(app, css):
    """Click a control in the editor, centred first (the sticky toolbar covers the top of the page)."""
    element = app.find(css)
    app.driver.execute_script("arguments[0].scrollIntoView({block: 'center'})", element)
    element.click()


def fill(app, path, value):
    """Type into a form field (a date through the picker's value setter, so React sees it)."""
    element = field(app, path)
    if element.get_attribute("type") == "date":
        app.driver.execute_script(
            "const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;"
            "setter.call(arguments[0], arguments[1]);"
            "arguments[0].dispatchEvent(new Event('input', { bubbles: true }));", element, value)
        return
    element.send_keys(Keys.CONTROL, "a")
    element.send_keys(Keys.DELETE)
    element.send_keys(value)


def wait_saved(app):
    app.wait(lambda d: d.find_element(By.CSS_SELECTOR, "[data-testid=autosave]").get_attribute("data-state") == "saved",
             "the autosave never finished")


def missing_count(app):
    return int(app.find("[data-testid=mungojne]").get_attribute("data-count"))


def preview_parts(app):
    """The blocks of the preview pages, in order."""
    return app.driver.execute_script(
        "return [...document.querySelectorAll('[data-testid=vendim-faqe] [data-part]')].map(e => e.dataset.part)")


def generate(app, pv_id, scenario):
    app.open(f"/procesverbal/{pv_id}")
    button = app.find("[data-testid=gjenero-vendim]")
    app.wait(lambda d: button.is_enabled(), "the button stayed disabled")
    button.click()
    dialog = app.find("[data-testid=dialog-gjenero]")
    Select(dialog.find_element(By.ID, "gj-skenari")).select_by_value(scenario)
    dialog.find_element(By.CSS_SELECTOR, "[data-testid=gjenero-po]").click()
    app.wait(lambda d: "/vendim-gjobe/" in d.current_url, "the editor never opened")
    app.find("[data-testid=vendim-form]")
    return int(app.path.rsplit("/", 1)[1])


def issue(app):
    app.wait(lambda d: missing_count(app) == 0, "required fields still missing")
    wait_saved(app)
    app.wait(lambda d: app.find("[data-testid=lesho]").is_enabled(), "Lësho stayed disabled")
    click(app, "[data-testid=lesho]")
    app.confirm()
    app.find("[data-testid=printo]")


def printed(app):
    """'Printo' prints the page (the print dialog stubbed); Chrome's PDF of the print media is read back.
    Returns (the PDF bytes, a PdfReader)."""
    app.driver.execute_script("window.__printed = 0; window.print = () => { window.__printed += 1 };")
    app.find("[data-testid=printo]").click()
    app.wait(lambda d: d.execute_script("return window.__printed") == 1, "Printo did not print")
    result = app.driver.execute_cdp_cmd("Page.printToPDF", {"preferCSSPageSize": True, "printBackground": True})
    content = base64.b64decode(result["data"])
    return content, PdfReader(BytesIO(content))


def assert_in_order(text, parts):
    position = 0
    for part in parts:
        found = text.find(part, position)
        assert found >= 0, f"{part!r} missing or out of order (after position {position})"
        position = found + len(part)


def check_print(app, tmp_path, name, order, two_pages=True):
    """The printed copy: US Letter portrait, the fixed texts in order, the last page opening with the
    payment-slip note (l) — two pages, or three for a long reasoning ("usually 2 pages")."""
    content, reader = printed(app)
    (tmp_path / f"{name}.pdf").write_bytes(content)
    sizes = {tuple(round(float(x)) for x in page.mediabox[2:]) for page in reader.pages}
    assert sizes == {LETTER}, sizes
    assert (len(reader.pages) == 2) if two_pages else (len(reader.pages) in (2, 3)), len(reader.pages)
    assert int(app.find("[data-testid=vendim-preview]").get_attribute("data-pages")) == len(reader.pages)  # = the preview
    pages = [" ".join(page.extract_text().split()) for page in reader.pages]
    assert_in_order(" ".join(pages), order)
    assert "Kundër" in pages[0]
    assert pages[-1].startswith("Me rastin e pagesës së gjobës") and "Vërejtje:" in pages[-1]
    return pages


# --- the button -------------------------------------------------------------------------------------------------

def test_the_button_says_what_is_missing(app, api, seed_users):
    inspector, _, pv_id = confirmed_procesverbal(api, seed_users, fine=False, confirm=False)
    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
    app.open(f"/procesverbal/{pv_id}")
    button = app.find("[data-testid=gjenero-vendim]")  # a draft procesverbal: shown, disabled
    assert not button.is_enabled() and button.get_attribute("data-mungon") == "procesverbali masa"
    assert app.find("[data-testid=gjenero-wrap]").get_attribute("title") == "Konfirmo procesverbalin · Zgjidh masën Gjobë"
    token = api.token(inspector)
    api._call("POST", f"/procesverbal/{pv_id}/perfundo", token=token)
    app.open(f"/procesverbal/{pv_id}")
    button = app.find("[data-testid=gjenero-vendim]")
    assert not button.is_enabled()
    assert button.get_attribute("data-mungon") == "masa"
    assert app.find("[data-testid=gjenero-wrap]").get_attribute("title") == "Zgjidh masën Gjobë"


# --- the four scenarios -------------------------------------------------------------------------------------------

def test_scenario_a_natural_person_end_to_end(app, api, seed_users, tmp_path):
    inspector, kerkesa_id, pv_id = confirmed_procesverbal(api, seed_users)
    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
    vendim_id = generate(app, pv_id, "A")

    # prefilled from the procesverbal, never from the complainant (Arben Krasniqi)
    assert field(app, "pala.emri").get_attribute("value") == "Besnik"
    assert field(app, "pala.mbiemri").get_attribute("value") == "Hoxha"
    assert "Arben" not in app.find("[data-testid=vendim-preview]").text
    assert app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=sugjeruar]")  # system text is marked
    assert app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=seksioni-automjeti]") == []  # no vehicle for A
    assert missing_count(app) == 2  # the personal number and the place of residence
    assert app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=vendim-faqe] [data-missing]")

    # the amount: outside the range → blocked with a message
    fill(app, "shuma", "75")
    app.wait_text("Shuma duhet të jetë brenda intervalit")
    assert not app.find("[data-testid=lesho]").is_enabled()
    # the drawer's sticky header never hides a focused field (bug fixed in STEP 35; the drawer since STEP 37)
    assert app.driver.execute_script(
        "return getComputedStyle(document.querySelector('[data-testid=vendim-form] input')).scrollMarginTop") == "72px"
    fill(app, "shuma", "100")
    fill(app, "pala.nr_personal", "1006543229")
    fill(app, "pala.vendbanimi", "Vushtrri")
    fill(app, "nr_fatures", "1201")
    issue(app)

    with SessionLocal() as db:
        v = db.get(VendimGjobe, vendim_id)
        assert v.statusi == "leshuar" and v.shuma == 100 and v.numri_rendor
        numri = f"13 Nr.{v.numri_rendor}"
        assert db.get(Kerkese, kerkesa_id).numri_references_dokumentit == numri
        assert db.scalar(select(AuditLog.id).where(AuditLog.veprimi == "vendim_gjobe_leshuar", AuditLog.entitet_id == vendim_id))
    app.wait_text(f"Vendimi {numri}")
    assert app.find("[data-testid=kopjet]").text == "2 kopje: 1x1 Palës, 1x1 Arkivës"
    assert not field(app, "pala.emri").is_enabled()  # locked

    # the preview: every block in the official order, the letter-spaced headings and the emphasis
    assert preview_parts(app) == ["emblemat", "koka", "drejtoria", "inspektorati", "numri", "baza", "titulli", "nentitulli",
                                  "pika-pala", "pika-gjoba", "pika-fuqia", "arsyetim", "arsyetimi-0", "arsyetimi-1", "andaj",
                                  "fletepagesa", "keshilla", "nenshkrimi", "verejtje"]
    style = app.driver.execute_script("""
        const q = (s) => getComputedStyle(document.querySelector('[data-testid=vendim-faqe] ' + s));
        return {
          title: [q('[data-part=titulli]').letterSpacing, q('[data-part=titulli]').fontWeight, q('[data-part=titulli]').textAlign],
          subtitle: [q('[data-part=nentitulli]').fontStyle, q('[data-part=nentitulli]').textDecorationLine, q('[data-part=nentitulli]').fontWeight],
          header: [q('[data-part=koka]').fontFamily, q('[data-part=koka]').fontStyle, q('[data-part=koka]').fontWeight],
          body: [q('[data-part=pika-pala] p').fontFamily, q('[data-part=pika-pala] p').textAlign, q('[data-part=pika-pala] p').fontSize],
          slip: [q('[data-part=fletepagesa] span').fontStyle, q('[data-part=fletepagesa] span').textDecorationLine],
          note: [q('[data-part=verejtje] span').fontWeight, q('[data-part=verejtje] span').textDecorationLine],
          fine: q('[data-part=pika-gjoba] p span.font-bold').fontWeight,
        }""")
    assert style["title"][0] not in ("normal", "0px") and int(style["title"][1]) >= 700 and style["title"][2] == "center"
    assert style["subtitle"] == ["italic", "underline", "700"]
    assert "Calibri" in style["header"][0] and style["header"][1] == "italic" and int(style["header"][2]) >= 700
    assert "Times New Roman" in style["body"][0] and style["body"][1] == "justify" and style["body"][2] == "16px"  # 12 pt
    assert style["slip"] == ["italic", "underline"] and style["note"] == ["700", "underline"] and style["fine"] == "700"
    signature = app.driver.execute_script(
        "return [...document.querySelectorAll('[data-testid=vendim-faqe] [data-part=nenshkrimi] tr')]"
        ".map(r => [...r.cells].map(c => c.textContent))")
    assert signature == [["1x1 Palës", "Inspektorati Komunal:"], ["1x1 Arkivës", "KVU 0019  ______________"]]

    pages = check_print(app, tmp_path, "A", ORDER_A)
    assert numri in pages[0] and "Kundër Besnik Hoxha, me nr. të letërnjoftimit 1006543229" in pages[0]
    assert "100 € (njëqind euro)" in pages[0] and "Faturën Nr 1201" in pages[0]

    # delivered → the appeal (+8) and payment (+15) deadlines, moved past a weekend or holiday (STEP 37)
    day = date.today()
    fill(app, "dorezuar", day.isoformat())
    click(app, "[data-testid=ruaj-dorezimin]")
    appeal, payment = (next_working_day(day + timedelta(days=n)).strftime("%d.%m.%Y") for n in (8, 15))
    app.wait(lambda d: d.find_element(By.CSS_SELECTOR, "[data-testid=afati-ankeses]").text == appeal)
    assert app.find("[data-testid=afati-pageses]").text == payment


def test_scenario_b_business_with_a_vehicle(app, api, seed_users, tmp_path):
    inspector, _, pv_id = confirmed_procesverbal(api, seed_users, subjekti="Transporti Dardania")
    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
    generate(app, pv_id, "B")
    assert field(app, "pala.biznesi").get_attribute("value") == "Transporti Dardania"
    app.find("[data-testid=seksioni-automjeti]")  # the vehicle group appears for B
    for path, value in [("pala.forma", "SHPK"), ("pala.nrb", "811000111"), ("pala.adresa_selise", "Rr. Adem Jashari"),
                        ("automjeti.lloji", "Kamion"), ("automjeti.marka", "MAN"), ("automjeti.ngjyra", "e bardhë"),
                        ("automjeti.vin", "WMAN18ZZ0XY123456"), ("automjeti.targat", "01-456-KS")]:
        fill(app, path, value)
    issue(app)
    pages = check_print(app, tmp_path, "B", ORDER_A[:15] + ORDER_A[16:])
    assert 'Kundër pronarit "Transporti Dardania" SHPK me nr. biznesi 811000111' in pages[0]
    assert "NIA WMAN18ZZ0XY123456 dhe me targa të regjistrimit 01-456-KS" in pages[0]


def test_scenario_c_vehicle_owner_with_photos_reasoning(app, api, seed_users, tmp_path):
    inspector, _, pv_id = confirmed_procesverbal(api, seed_users)
    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
    generate(app, pv_id, "C")
    for path, value in [("pala.vendbanimi", "Pantinë"), ("automjeti.lloji", "Veturë"), ("automjeti.marka", "VW Golf"),
                        ("automjeti.ngjyra", "e zezë"), ("automjeti.targat", "01-123-AB"),
                        ("automjeti.vin", "WVWZZZ1JZXW000001"), ("automjeti.regjistrim_deri", "2027-03-15")]:
        fill(app, path, value)
    reasoning = " ".join(e.get_attribute("value") for e in app.driver.find_elements(By.CSS_SELECTOR, "[id^='vg-arsyetimi-']"))
    assert "Policisë së Kosovës – njësia Vushtrri" in reasoning and "(MPB)" in reasoning  # the MPB verification
    issue(app)
    pages = check_print(app, tmp_path, "C", ORDER_A[:15] + ORDER_A[16:], two_pages=False)
    assert "Kundër Besnik Hoxha, me banim në Pantinë, pronar i automjetit Veturë VW Golf, ngjyrë e zezë" in pages[0]
    assert "me regjistrim deri më 15.03.2027" in pages[0]


def test_scenario_d_order_not_complied_with_then_annulled(app, api, seed_users, tmp_path):
    inspector, _, pv_id = confirmed_procesverbal(api, seed_users)
    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
    vendim_id = generate(app, pv_id, "D")
    app.find("[data-testid=seksioni-urdhresa]")
    Select(field(app, "d_veprimi")).select_by_value("pjeserisht")
    earlier = (date.today() - timedelta(days=20)).isoformat()
    for path, value in [("pala.forma", "SHPK"), ("pala.nrb", "811234567"), ("pala.rruga", "Dëshmorët"), ("pala.seli", "Vushtrri"),
                        ("pala.nr_personal", "1006543229"), ("pala.urdhresa", "largimin e mallrave nga trotuari"),
                        ("d_pershkrimi", "mallrat janë larguar vetëm pjesërisht"), ("pv_meparshem_nr", "PV-2026-0002"),
                        ("pv_meparshem_data", earlier)]:
        fill(app, path, value)
    issue(app)
    # D's party text (as the spec gives it): "pasi ekziston dyshimi …", the regulation without its date
    order = ORDER_A[:9] + ["Kundër subjektit afarist", "pasi ekziston dyshimi i bazuar",
                           "në kundërshtim me Rregulloren për Shërbimet Publike Komunale Nr. 155/13.", "2.", "Gjatë kontrollit inspektues është konstatuar se subjekti ka vepruar vetëm pjesërisht",
                            "mosrespektim të urdhrit zyrtar të organit kompetent.", "3.", "Shqiptohet gjoba",
                            "Bashkëngjitur këtij vendimi e keni: procesverbalin inspektues nr. PV-2026-0002", "4.",
                            "Vendimi hyn në fuqi ditën e nënshkrimit."] + ORDER_A[18:]
    pages = check_print(app, tmp_path, "D", order, two_pages=False)
    assert 'Kundër subjektit afarist SHPK "Kafe Bar Dardania" (me NRB/Nr. fiskal 811234567)' in pages[0]
    app.logout()

    # the director: the list masks the personal number; the decision is read-only for them (STEP 42)
    director = seed_users["drejtor"]
    app.login(director["email"], director["password"], expect_path="/drejtor")
    app.open("/vendimet-gjobe")
    row = app.find(f"[data-testid=vendimet-gjobe] [data-id='{vendim_id}']")
    assert "10065****29" in row.text and "1006543229" not in app.text()
    app.open(f"/vendim-gjobe/{vendim_id}")
    app.wait_path(f"/drejtor/vendimet/{vendim_id}")
    app.find("[data-testid=printo]")
    assert app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=anulo]") == []
    app.logout()

    # the team's inspector annuls it with a reason
    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
    app.open(f"/vendim-gjobe/{vendim_id}")
    app.find("[data-testid=anulo]").click()
    dialog = app.find("[data-testid=dialog]")
    dialog.find_element(By.CSS_SELECTOR, "#arsyeja").send_keys("Gabim në palën e ndëshkuar.")
    dialog.find_element(By.CSS_SELECTOR, "button[type=submit]").click()
    app.wait_text("Vendimi u anulua.")
    with SessionLocal() as db:
        assert db.get(VendimGjobe, vendim_id).statusi == "anuluar"


# --- the document stays Albanian -----------------------------------------------------------------------------------

@pytest.mark.parametrize("lang, label", [("en", "Issue the decision"), ("sr", "Izdaj rešenje")])
def test_the_document_stays_albanian_with_the_ui_in_english_or_serbian(app, api, seed_users, lang, label):
    inspector, _, pv_id = confirmed_procesverbal(api, seed_users)
    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
    app.driver.execute_script("window.localStorage.setItem('gjuha', arguments[0])", lang)
    generate(app, pv_id, "A")
    app.wait(lambda d: d.find_element(By.CSS_SELECTOR, "[data-testid=lesho]").text == label, "the UI did not switch")
    preview = app.find("[data-testid=vendim-preview]")
    for text in ("V E N D I M", "Për ndëshkim me gjobë", "A r s y e t i m", "Këshillë Juridike:", "Vërejtje:"):
        assert text in preview.text
    assert app.find("[data-testid=vendim-faqe]").get_attribute("lang") == "sq"
    assert not re.search(r"Decision|Rešenje|Issue|Izdaj", preview.text)


# --- the admin: read-only, plus the template settings ------------------------------------------------------------

def test_the_admin_reads_the_decision_and_edits_the_template(app, api, seed_users):
    inspector, _, pv_id = confirmed_procesverbal(api, seed_users)
    status, vendim = api._call("POST", f"/procesverbal/{pv_id}/vendim-gjobe", {"skenari": "A"}, token=api.token(inspector))
    assert status == 201, vendim
    admin = seed_users["admin"]
    app.login(admin["email"], admin["password"], expect_path="/admin")
    app.open(f"/vendim-gjobe/{vendim['id']}")
    app.find("[data-testid=vendim-preview]")
    app.find("[data-testid=hap-fushat]").click()  # a read-only decision opens as the document alone (STEP 37)
    assert not field(app, "pala.emri").is_enabled()  # read-only
    assert app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=lesho]") == []
    assert app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=anulo]") == []
    # the admin has no procesverbal page: "Kthehu" goes to the list (bug fixed in STEP 35)
    app.find("[data-testid=kthehu]").click()
    app.wait_path("/vendimet-gjobe")

    app.open("/admin/shablloni-vendimit")
    version = int(re.search(r"\d+", app.find("[data-testid=versioni]").text).group())
    days = app.find("#sh-dite_ankese")
    days.send_keys(Keys.CONTROL, "a")
    days.send_keys("9")
    app.find("[data-testid=ruaj-shabllonin]").click()
    app.wait_text(f"U ruajt versioni {version + 1}.")
    assert "brenda 9 ditëve" in app.text()  # the advice's preview follows the days
    app.find("[data-testid=parazgjedhur]").click()  # back to the official values, as a new version
    app.find("[data-testid=ruaj-shabllonin]").click()
    app.wait_text(f"U ruajt versioni {version + 2}.")
    with SessionLocal() as db:
        assert db.scalar(select(AuditLog.id).where(AuditLog.veprimi == "shablloni_vendimit_ndryshuar").order_by(AuditLog.id.desc()).limit(1))
