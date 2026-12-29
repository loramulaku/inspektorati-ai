"""Selenium (STEP 35 verification): the printed fine decision is, word for word, the document of the spec.

For each scenario (A, B, C, D): a confirmed procesverbal → "Gjenero vendim për gjobë" → the form → "Lësho
vendimin" → "Printo". The PDF that Chrome prints (US Letter) is read back with pypdf:
- its WHOLE text must equal the spec's document: section 2 a → p, the party text of section 3, scenario
  D's extra point with the renumbering and its attachments line, and the invoice and photo lines only
  when they apply;
- the font of each part must be right: Times / Calibri, bold / italic, and the sizes.
The print media's layout is measured and must equal the live preview: the emblems, the header rule,
the right-aligned number and date, the centred headings, the signature columns, the margins, and
nothing cut off or overflowing. The document stays Albanian with the interface in EN (B) and SR (C).

Also covered: the edge cases (long names and a long reasoning with special characters, the amount at the
range limits, two inspectors on one draft, annul and generate again, the manual number "13 Nr. ___").
With SCREENSHOTS_DIR set, the printed pages are saved there as images.
"""

import base64
import os
import re
import time
from datetime import date, timedelta
from io import BytesIO
from pathlib import Path

import pytest
from pypdf import PdfReader
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select
from sqlalchemy import select

from app.db.models import Attachment, Kategori, Kerkese, MaseShkallezimi, VendimGjobe
from app.db.session import SessionLocal
from conftest import App, _new_driver
from test_vendim_gjobe_ui import click, field, fill, issue, wait_saved

LETTER = (612, 792)  # points
PX = 96 / 2.54  # CSS px per cm
MARGIN = 1.27 * PX  # 48 px
PAGE_W, PAGE_H = 8.5 * 96, 11 * 96  # 816 × 1056 px

# --- the document of the spec (section 2 a → p, with the official template values) -------------------------------

EMBLEM_TEXT = "KOMUNA VUSHTRRI"  # the words drawn inside the Vushtrri coat of arms (part of the image)
HEADER = "Republika e Kosovës Komuna Vushtrri Drejtoria për Inspektime Inspektorati Komunal"
BASIS = ("Bazuar në nenet 44 dhe 83 të Ligjit për Procedurën e Përgjithshme Administrative Nr. 05/L-031, nenet 56 "
         "dhe 58 të Ligjit për Kundërvajtje Nr. 05/L-087, si dhe në Rregulloren për Shërbimet Publike Komunale "
         "Nr. 155/13, datë 27.06.2013, Inspektorati Komunal nxjerr këtë:")
TITLE, SUBTITLE, REASONING = "V E N D I M", "Për ndëshkim me gjobë", "A r s y e t i m"
SUSPICION = ("sepse ekziston dyshimi i bazuar se i njëjti ka kryer kundërvajtje bazuar në Rregulloren për Shërbimet "
             "Publike Komunale Nr. 155/13, datë 27.06.2013.")
FINE = ("Shqiptohet gjoba në shumë prej {shuma} € ({fjale} euro), të cilën gjobë është i obliguar ta paguajë në "
        "afat prej 15 ditësh në llogarinë rrjedhëse të komunës 1000650310000041, konform Rregullores së lartcekur.")
INVOICE = "Të bashkangjitur keni Faturën Nr {nr}"
IN_FORCE = "Vendimi hyn në fuqi ditën e nënshkrimit."
D_POINT = ("Gjatë kontrollit inspektues është konstatuar se subjekti {veprimi} në zbatimin e urdhëresës së dhënë me "
           "procesverbal, {pershkrimi}, gjë që paraqet mosrespektim të urdhrit zyrtar të organit kompetent.")
D_ATTACHED = "Bashkëngjitur këtij vendimi e keni: procesverbalin inspektues nr. {nr} i dt. {data} dhe foto."
THEREFORE = "Andaj, nga e gjithë kjo që u cek më lartë, u vendos si në dispozitivin e këtij vendimi."
SLIP = ("Me rastin e pagesës së gjobës, një kopje e fletëpagesës i dorëzohet Inspektoratit Komunal në Komunën e "
        "Vushtrrisë.")
PHOTOS = "Bashkëngjitur me vendim mund të gjeni foto-dëshmitë e vendit të ngjarjes."
ADVICE = ("Këshillë Juridike: Kundër këtij vendimi, pala e pakënaqur mund të ushtrojë ankesë brenda 8 ditëve pranë "
          "Komisionit për shqyrtimin e ankesave, përmes organit kompetent, Drejtorisë për Inspektime në Komunën e "
          "Vushtrrisë.")
SIGNATURE = "1x1 Palës Inspektorati Komunal: 1x1 Arkivës {karta}  ______________"
NOTE = ("Vërejtje: Nëse gjoba paguhet në afat prej 15 ditësh nga dita e shqiptimit, personi juridik apo fizik "
        "paguan vetëm 50% të shumës së shqiptuar, në harmoni me Ligjin Nr. 05/L-087 për Kundërvajtje.")
WORDS = {100: "njëqind", 150: "njëqind e pesëdhjetë", 250: "dyqind e pesëdhjetë", 500: "pesëqind", 750: "shtatëqind e pesëdhjetë"}
D_ACTIONS = {"nuk_ka_vepruar": "nuk ka vepruar", "pjeserisht": "ka vepruar vetëm pjesërisht"}

# section 3: the party, as the spec writes it ({…} = the form's values)
PARTY = {
    "A": ('Kundër {pala.emri} {pala.mbiemri}, me nr. të letërnjoftimit {pala.nr_personal} të Republikës së Kosovës, '
          'me banim në {pala.vendbanimi}, komuna Vushtrri, në rrugën "{pala.rruga}"'),
    "B": ('Kundër pronarit "{pala.biznesi}" {pala.forma} me nr. biznesi {pala.nrb}, adresa e selisë '
          '{pala.adresa_selise}, pronar i automjetit {automjeti.lloji} {automjeti.marka} me ngjyrë '
          '{automjeti.ngjyra}, NIA {automjeti.vin} dhe me targa të regjistrimit {automjeti.targat}'),
    "C": ('Kundër {pala.emri} {pala.mbiemri}, me banim në {pala.vendbanimi}, pronar i automjetit {automjeti.lloji} '
          '{automjeti.marka}, ngjyrë {automjeti.ngjyra}, me nr. të targave {automjeti.targat}, numri identifikues '
          'i automjetit {automjeti.vin}, me regjistrim deri më {regjistrim}, me nr. personal {pala.nr_personal}'),
    "D": ('Kundër subjektit afarist {pala.forma} "{pala.biznesi}" (me NRB/Nr. fiskal {pala.nrb}), rr. {pala.rruga}, '
          'me seli në {pala.seli}, pronar/përgjegjës {pala.pergjegjesi} (me nr. letërnjoftimi të Republikës së '
          'Kosovës {pala.nr_personal}), pasi ekziston dyshimi i bazuar se i njëjti ka kryer kundërvajtje duke mos e '
          'zbatuar urdhëresën e Inspektoratit Komunal të lëshuar përmes procesverbalit inspektues, për '
          '{pala.urdhresa}, në kundërshtim me Rregulloren për Shërbimet Publike Komunale Nr. 155/13.'),
}

EARLIER = date.today() - timedelta(days=20)
SCENARIOS = {
    # a natural person, an invoice and photos
    "A": {"articles": (241,), "photos": 2, "lang": "sq", "shuma": 100, "invoice": "1201", "fields": [
        ("pala.emri", "Besnik"), ("pala.mbiemri", "Hoxha"), ("pala.nr_personal", "1006543229"),
        ("pala.vendbanimi", "Vushtrri"), ("pala.rruga", "Dëshmorët 5")]},
    # a business with a vehicle; two confirmed articles (the second picked); no invoice, no photos; UI in English
    "B": {"articles": (241, 26), "article": 26, "penal": "164.1.2", "photos": 0, "lang": "en", "shuma": 250,
          "invoice": None, "subjekti": "Transporti Dardania", "fields": [
              ("pala.biznesi", "Transporti Dardania"), ("pala.forma", "SHPK"), ("pala.nrb", "811000111"),
              ("pala.adresa_selise", "Rr. Adem Jashari 12, Vushtrri"), ("automjeti.lloji", "Kamion"),
              ("automjeti.marka", "MAN"), ("automjeti.ngjyra", "e bardhë"), ("automjeti.vin", "WMAN18ZZ0XY123456"),
              ("automjeti.targat", "01-456-KS")]},
    # a vehicle owner verified at the MPB, both optional parts; an invoice and photos; UI in Serbian
    "C": {"articles": (55,), "penal": "166.1.1", "photos": 1, "lang": "sr", "shuma": 150, "invoice": "1202", "fields": [
        ("pala.emri", "Besnik"), ("pala.mbiemri", "Hoxha"), ("pala.vendbanimi", "Pantinë"),
        ("pala.nr_personal", "1006543229"), ("automjeti.lloji", "Veturë"), ("automjeti.marka", "VW Golf"),
        ("automjeti.ngjyra", "e zezë"), ("automjeti.targat", "01-123-AB"), ("automjeti.vin", "WVWZZZ1JZXW000001"),
        ("automjeti.regjistrim_deri", "2027-03-15")]},
    # an order not complied with: the extra point, renumbered, the attachments line; an invoice and photos
    "D": {"articles": (26,), "penal": "164.1.2", "photos": 1, "lang": "sq", "shuma": 500, "invoice": "1203",
          "veprimi": "nuk_ka_vepruar", "fields": [
              ("pala.biznesi", "Kafe Bar Dardania"), ("pala.forma", "SHPK"), ("pala.nrb", "811234567"),
              ("pala.rruga", "Dëshmorët"), ("pala.seli", "Vushtrri"), ("pala.pergjegjesi", "Besnik Hoxha"),
              ("pala.nr_personal", "1006543229"), ("pala.urdhresa", "largimin e mallrave nga trotuari"),
              ("d_pershkrimi", "mallrat nuk janë larguar fare"), ("pv_meparshem_nr", "PV-2026-0002"),
              ("pv_meparshem_data", EARLIER.isoformat())]},
}


def norm(text):
    return " ".join(text.split())


def expected_document(scenario, values, decision):
    """(page 1, page 2) of the spec's document for this decision: the fixed texts with the values filled."""
    party = re.sub(r"\{([^}]+)\}", lambda m: values[m.group(1)], PARTY[scenario])
    fine = FINE.format(shuma=decision.shuma, fjale=WORDS[decision.shuma])
    invoice = [INVOICE.format(nr=decision.nr_fatures)] if decision.nr_fatures else []
    if scenario == "D":
        points = [f"1. {party}",
                  "2. " + D_POINT.format(veprimi=D_ACTIONS[decision.d_veprimi], pershkrimi=decision.d_pershkrimi),
                  f"3. {fine}", *invoice,
                  D_ATTACHED.format(nr=decision.pv_meparshem_nr, data=decision.pv_meparshem_data.strftime("%d.%m.%Y")),
                  f"4. {IN_FORCE}"]
    else:
        points = [f"1. {party}, {SUSPICION}", f"2. {fine}", *invoice, f"3. {IN_FORCE}"]
    first = [EMBLEM_TEXT, HEADER, decision.numri, decision.data_vendimit.strftime("%d/%m/%Y"), BASIS, TITLE,
             SUBTITLE, *points, REASONING, *decision.arsyetimi, THEREFORE]
    second = [SLIP, *([PHOTOS] if decision.foto_bashkangjitur else []), ADVICE,
              SIGNATURE.format(karta=decision.nr_karteles), NOTE]
    return norm(" ".join(first)), norm(" ".join(second))


def assert_same(actual, expected, what):
    if actual == expected:
        return
    at = next((i for i, (a, b) in enumerate(zip(actual, expected)) if a != b), min(len(actual), len(expected)))
    raise AssertionError(f"{what} differs at {at}:\n  printed: …{actual[max(0, at - 80):at + 80]!r}\n"
                         f"  spec:    …{expected[max(0, at - 80):at + 80]!r}")


# --- data -----------------------------------------------------------------------------------------------------------

def case_with(api, seed_users, *, articles, photos=0, subjekti="Kafe Bar Dardania", team=0):
    """A case for a fresh inspector (card KVU 0019) with the articles confirmed, `photos` photos and a confirmed
    procesverbal with the measure Gjobë. Returns (inspector, kerkesa_id, procesverbal id, [colleagues])."""
    admin = api.admin_token()
    inspector = api.create_user("inspektor", emri="Blerim")
    assert api._call("PATCH", f"/admin/perdorues/{inspector['id']}", {"nr_karteles": "KVU 0019"}, token=admin)[0] == 200
    kerkesa_id = api.create_kerkesa(f"Mbeturina pranë tregut çdo natë ({time.time_ns()}).", lokacioni="Rruga Dëshmorët")
    with SessionLocal() as db:
        db.get(Kerkese, kerkesa_id).kategori_id = db.scalar(select(Kategori.id).where(Kategori.emri == "Tregje"))
        for index in range(photos):
            db.add(Attachment(lloji="foto", path=f"uploads/test/vendi-{index}.jpg", kerkesa_id=kerkesa_id))
        db.commit()
        measure = db.scalar(select(MaseShkallezimi.id).where(MaseShkallezimi.emri == "Gjobë"))
    api.assign(kerkesa_id, seed_users, inspector_id=inspector["id"])
    colleagues = []
    for _ in range(team):
        colleague = api.create_user("inspektor", emri="Arta")
        status, body = api._call("POST", f"/kerkesa/{kerkesa_id}/ekipi", {"inspektori_id": colleague["id"]},
                                 token=api.token(seed_users["drejtor"]))
        assert status in (200, 201), body
        colleagues.append(colleague)
    token = api.token(inspector)
    for nr in articles:
        assert api._call("POST", f"/kerkesa/{kerkesa_id}/nenet/{nr}", token=token)[0] == 201
    status, pv = api._call("POST", f"/kerkesa/{kerkesa_id}/procesverbal", token=token)
    assert status == 201, pv
    body = {"ora_fillimit": "09:30", "ora_perfundimit": "10:15", "subjekti": subjekti, "udhehequr_nga": "Besnik Hoxha",
            "adresa": "Rr. Dëshmorët 5", "gjetjet": "Mbeturinat ishin hedhur jashtë kontejnerëve pranë tregut.",
            "masa_id": measure}
    assert api._call("PATCH", f"/procesverbal/{pv['id']}", body, token=token)[0] == 200
    assert api._call("POST", f"/procesverbal/{pv['id']}/perfundo", token=token)[0] == 200
    return inspector, kerkesa_id, pv["id"], colleagues


def decision_row(vendim_id):
    with SessionLocal() as db:
        decision = db.get(VendimGjobe, vendim_id)
        db.expunge(decision)
        return decision


# --- browser helpers ---------------------------------------------------------------------------------------------------

def generate(app, pv_id, scenario, article=None):
    app.open(f"/procesverbal/{pv_id}")
    button = app.find("[data-testid=gjenero-vendim]")
    app.wait(lambda d: button.is_enabled(), "the button stayed disabled")
    button.click()
    dialog = app.find("[data-testid=dialog-gjenero]")
    Select(dialog.find_element(By.ID, "gj-skenari")).select_by_value(scenario)
    if article:
        Select(dialog.find_element(By.ID, "gj-neni")).select_by_value(str(article))
    dialog.find_element(By.CSS_SELECTOR, "[data-testid=gjenero-po]").click()
    app.wait(lambda d: "/vendim-gjobe/" in d.current_url, "the editor never opened")
    app.find("[data-testid=vendim-form]")
    return int(app.path.rsplit("/", 1)[1])


def set_text(app, element_id, value):
    """A long text straight into a field (React sees the input event), instead of typing it key by key."""
    element = app.find(f"[id='{element_id}']")
    app.driver.execute_script(
        "const proto = arguments[0] instanceof HTMLTextAreaElement ? HTMLTextAreaElement : HTMLInputElement;"
        "Object.getOwnPropertyDescriptor(proto.prototype, 'value').set.call(arguments[0], arguments[1]);"
        "arguments[0].dispatchEvent(new Event('input', { bubbles: true }));", element, value)


def fill_form(app, spec):
    if spec.get("penal"):
        Select(field(app, "neni_ndeshkues")).select_by_value(spec["penal"])
    fill(app, "shuma", str(spec["shuma"]))
    if spec.get("veprimi"):
        Select(field(app, "d_veprimi")).select_by_value(spec["veprimi"])
    for path, value in spec["fields"]:
        fill(app, path, value)
    fill(app, "nr_fatures", spec["invoice"] or "")
    wait_saved(app)


def print_pdf(app):
    """'Printo' (the print dialog stubbed) → Chrome's PDF of the print media. (bytes, PdfReader)."""
    app.driver.execute_script("window.__printed = 0; window.print = () => { window.__printed += 1 };")
    click(app, "[data-testid=printo]")
    app.wait(lambda d: d.execute_script("return window.__printed") == 1, "Printo did not print")
    result = app.driver.execute_cdp_cmd("Page.printToPDF", {"preferCSSPageSize": True, "printBackground": True})
    content = base64.b64decode(result["data"])
    return content, PdfReader(BytesIO(content))


def chunks_of(page):
    """The PDF's text runs: (text, font, size in pt, x in CSS px from the page's left)."""
    runs = []

    def visit(text, cm, tm, font, size):
        if text.strip():
            name = str(font.get("/BaseFont", "")).split("+")[-1] if font else ""
            runs.append((text, name, round(size * abs(cm[0]), 2), round(tm[4], 1)))

    page.extract_text(visitor_text=visit)
    return runs


def font_of(runs, text):
    """(font, size pt) of the first run that starts with `text`."""
    for run, font, size, _ in runs:
        if run.strip().startswith(text):
            return font, size
    raise AssertionError(f"no run starts with {text!r}: {[r[0] for r in runs][:60]}")


def check_fonts(pages, scenario):
    """Section 2's typography in the PDF itself: Calibri for the header, Times New Roman 12 for the body, the
    bold / italic parts and the bold numbers."""
    first, second = chunks_of(pages[0]), chunks_of(pages[-1])
    every = [run for page in pages for run in chunks_of(page)]
    expect = {
        "Republika e Kosovës": ("Calibri-BoldItalic", 11), "Drejtoria për Inspektime": ("Calibri-Bold", 11),
        "Inspektorati Komunal": ("Calibri-Bold", 9), "13 Nr.": ("TimesNewRomanPSMT", 12),
        "Bazuar në nenet 44": ("TimesNewRomanPSMT", 12), TITLE: ("TimesNewRomanPS-BoldMT", 12),
        SUBTITLE: ("TimesNewRomanPS-BoldItalicMT", 12), "Kundër": ("TimesNewRomanPSMT", 12),
        "Shqiptohet gjoba": ("TimesNewRomanPS-BoldMT", 12), REASONING: ("TimesNewRomanPS-BoldMT", 12),
        "Andaj, nga e gjithë": ("TimesNewRomanPSMT", 12),
    }
    for text, wanted in expect.items():
        font, size = font_of(every, text)  # (a long reasoning puts "Andaj" on page 2)
        assert (font, round(size)) == wanted, (text, font, size)
    font, size = font_of(first, "Komuna Vushtrri")  # the header's right side
    assert (font, round(size)) == ("Calibri-BoldItalic", 11)
    for text, wanted in {"Me rastin e pagesës": "TimesNewRomanPS-ItalicMT", "Këshillë Juridike:": "TimesNewRomanPS-BoldMT",
                         "Vërejtje:": "TimesNewRomanPS-BoldMT", "1x1 Palës": "TimesNewRomanPSMT"}.items():
        assert font_of(second, text)[0] == wanted, text
    signature = [r for r in second if r[0].strip() == "Inspektorati Komunal:"]
    assert signature and signature[0][1] == "TimesNewRomanPS-BoldMT"
    # "KVU 0019  ______________": the two spaces of the spec are printed (bug fixed: HTML collapsed them)
    assert any("KVU 0019  ______________" in r[0] for r in second), [r[0] for r in second]
    if any(r[0].startswith("Të bashkangjitur") for r in every):
        assert font_of(every, "Të bashkangjitur keni Faturën Nr")[0] == "TimesNewRomanPS-ItalicMT"
    # the point numbers "1." "2." … in bold, at the left margin
    numbers = {r[0].strip() for r in every if r[1] == "TimesNewRomanPS-BoldMT" and abs(r[3] - MARGIN) < 1.5
               and re.fullmatch(r"\d\.?", r[0].strip())}
    count = 4 if scenario == "D" else 3
    assert {str(n) for n in range(1, count + 1)} <= {n.rstrip(".") for n in numbers}, numbers


LAYOUT_JS = """
const rect = (el) => el.getBoundingClientRect()
const lines = (el) => {  // the line boxes of the text (text nodes only; one rect per line)
  if (!el) return []
  const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT)
  const rects = []
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const r = document.createRange(); r.selectNodeContents(node)
    rects.push(...[...r.getClientRects()].filter((x) => x.width > 0.5))
  }
  const merged = []  // the runs of one line (bold + regular spans) become one box
  for (const x of rects.sort((a, b) => a.top - b.top || a.left - b.left)) {
    const line = merged.find((m) => Math.abs(m.top - x.top) < 3 && Math.abs(m.bottom - x.bottom) < 3)
    if (line) { line.left = Math.min(line.left, x.left); line.right = Math.max(line.right, x.right) }
    else merged.push({ left: x.left, right: x.right, top: x.top, bottom: x.bottom })
  }
  return merged.map((m) => ({ ...m, width: m.right - m.left, height: m.bottom - m.top }))
}
const pages = [...document.querySelectorAll(arguments[0] + ' .vendim-faqe')]
return pages.map((page) => {
  const p = rect(page)
  const rel = (b) => ({ left: b.left - p.left, right: p.right - b.right, top: b.top - p.top, bottom: p.bottom - b.bottom,
                        width: b.width, height: b.height })
  const part = (id) => page.querySelector(`[data-part="${id}"]`)
  const style = (el) => el && getComputedStyle(el)
  const koka = part('koka')
  const signature = part('nenshkrimi')
  return {
    width: p.width, height: p.height,
    overflowY: page.scrollHeight - page.clientHeight, overflowX: page.scrollWidth - page.clientWidth,
    parts: [...page.querySelectorAll('[data-part]')].map((e) => ({ id: e.dataset.part, ...rel(rect(e)),
                                                                     clipped: e.scrollWidth - e.clientWidth })),
    text: page.textContent,
    emblems: part('emblemat') ? [...part('emblemat').querySelectorAll('img')].map((i) => rel(rect(i))) : null,
    koka: koka ? { ...rel(rect(koka)), rule: style(koka).borderBottomWidth, ruleStyle: style(koka).borderBottomStyle,
                   sides: [...koka.children].map((c) => lines(c).map(rel)) } : null,
    numri: part('numri') ? lines(part('numri')).map(rel) : null,
    centred: ['drejtoria', 'inspektorati', 'titulli', 'nentitulli', 'arsyetim'].filter(part)
      .map((id) => [id, lines(part(id)).map(rel), style(part(id)).textAlign]),
    signature: signature ? [...signature.querySelectorAll('tr')].map((row) =>
      [...row.cells].map((cell) => lines(cell).map(rel))) : null,
    styles: {
      subtitle: part('nentitulli') && [style(part('nentitulli')).fontStyle, style(part('nentitulli')).textDecorationLine],
      slip: part('fletepagesa') && [style(part('fletepagesa').querySelector('span')).fontStyle,
                                    style(part('fletepagesa').querySelector('span')).textDecorationLine],
      note: part('verejtje') && style(part('verejtje').querySelector('span')).textDecorationLine,
      advice: part('keshilla') && style(part('keshilla').querySelector('span')).textDecorationLine,
      body: part('baza') && [style(part('baza')).textAlign, style(part('baza')).fontSize],
      title: part('titulli') && style(part('titulli')).letterSpacing,
    },
  }
})
"""


def measured(app, root):
    return app.driver.execute_script(LAYOUT_JS, root)


def near(value, target, tolerance=1.5):
    return abs(value - target) <= tolerance


def check_layout(pages):
    """The print media's pages: Letter, 1.27 cm margins, nothing outside them or cut off, the official
    positions of the emblems, the header, the number, the headings and the signature."""
    for number, page in enumerate(pages, start=1):
        # the printed page is 2 px shorter than 11 in (vendim.css: no blank page from rounding)
        assert near(page["width"], PAGE_W) and near(page["height"], PAGE_H - 2), (number, page["width"], page["height"])
        assert page["overflowY"] <= 0 and page["overflowX"] <= 0, (number, page["overflowY"], page["overflowX"])
        for part in page["parts"]:
            inside = min(part["left"], part["right"], part["top"], part["bottom"])
            assert inside >= MARGIN - 1 and part["clipped"] <= 0, (number, part)
    first, last = pages[0], pages[-1]
    left, right = first["emblems"]
    assert near(left["left"], MARGIN) and near(right["right"], MARGIN), (left, right)  # top-left / top-right
    for emblem in (left, right):
        assert near(emblem["width"], 1.6 * PX, 2) and near(emblem["height"], 1.9 * PX, 2), emblem  # 1.6 × 1.9 cm
    koka = first["koka"]
    assert near(koka["left"], MARGIN) and near(koka["right"], MARGIN), koka  # the rule spans the text width
    assert koka["rule"] not in ("0px", "") and koka["ruleStyle"] == "solid", koka
    assert near(koka["sides"][0][0]["left"], MARGIN) and near(koka["sides"][-1][-1]["right"], MARGIN), koka["sides"]
    assert near(koka["sides"][0][0]["top"], koka["sides"][-1][-1]["top"]), "the header is not one line"
    assert len(first["numri"]) == 2 and all(near(line["right"], MARGIN) for line in first["numri"]), first["numri"]
    for name, rects, align in first["centred"]:
        assert align == "center" and len(rects) == 1, (name, rects, align)
        assert abs(rects[0]["left"] - rects[0]["right"]) <= 4, (name, rects)
    (left_1, right_1), (left_2, right_2) = last["signature"]
    assert near(left_1[0]["left"], MARGIN) and near(left_2[0]["left"], MARGIN)  # "1x1 Palës" / "1x1 Arkivës"
    assert near(right_1[-1]["right"], MARGIN) and near(right_2[-1]["right"], MARGIN)  # right-aligned
    assert near(left_1[0]["top"], right_1[0]["top"]) and near(left_2[0]["top"], right_2[0]["top"])  # the same lines
    assert len(right_2) == 1, "the card number and the signature line wrapped"
    styles = first["styles"]
    assert styles["subtitle"] == ["italic", "underline"] and styles["body"] == ["justify", "16px"]
    assert styles["title"] not in ("normal", "0px")
    late = last["styles"]
    assert late["slip"] == ["italic", "underline"] and late["note"] == "underline" and late["advice"] == "none"


def capture(driver, element, path):
    """An element as a PNG by its place in the document (CDP, beyond the viewport): a Letter page whole,
    wherever it lies on the print media's long page."""
    box = driver.execute_script(
        "const r = arguments[0].getBoundingClientRect();"
        "return {x: r.left + window.scrollX, y: r.top + window.scrollY, width: r.width, height: r.height}", element)
    shot = driver.execute_cdp_cmd("Page.captureScreenshot", {
        "format": "png", "captureBeyondViewport": True, "clip": {**box, "scale": 1}})
    Path(path).write_bytes(base64.b64decode(shot["data"]))


def save_pages(app, name):
    """The printed pages (the print media) as images, when SCREENSHOTS_DIR is set."""
    out = os.getenv("SCREENSHOTS_DIR")
    if not out:
        return
    Path(out).mkdir(parents=True, exist_ok=True)
    app.driver.execute_cdp_cmd("Emulation.setEmulatedMedia", {"media": "print"})
    try:
        time.sleep(0.5)
        for number, page in enumerate(app.driver.find_elements(By.CSS_SELECTOR, ".vendim-print .vendim-faqe"), start=1):
            capture(app.driver, page, Path(out) / f"{name}-faqja-{number}.png")
    finally:
        app.driver.execute_cdp_cmd("Emulation.setEmulatedMedia", {"media": ""})


def verify_print(app, vendim_id, scenario, values, tmp_path, name):
    """The printed copy against the spec: text, fonts, page size, layout, the preview. Returns the page texts."""
    decision = decision_row(vendim_id)
    preview = measured(app, "[data-testid=vendim-preview]")
    content, reader = print_pdf(app)
    (tmp_path / f"{name}.pdf").write_bytes(content)
    assert {tuple(round(float(x)) for x in page.mediabox[2:]) for page in reader.pages} == {LETTER}
    texts = [norm(page.extract_text()) for page in reader.pages]
    first, second = expected_document(scenario, values, decision)
    assert_same(norm(" ".join(texts)), norm(f"{first} {second}"), f"the printed text of {name}")
    check_fonts(reader.pages, scenario)

    app.driver.execute_cdp_cmd("Emulation.setEmulatedMedia", {"media": "print"})
    try:
        time.sleep(0.4)
        printed = measured(app, ".vendim-print")
    finally:
        app.driver.execute_cdp_cmd("Emulation.setEmulatedMedia", {"media": ""})
    assert len(printed) == len(reader.pages), (len(printed), len(reader.pages))
    check_layout(printed)
    # page 2 opens with the payment-slip note (l), unless a long reasoning already flowed onto it: then the
    # note follows the reasoning there (never a page of its own)
    second_page = [p["id"] for p in printed[1]["parts"]]
    assert "fletepagesa" in second_page, second_page
    before = second_page[:second_page.index("fletepagesa")]
    assert all(b.startswith("arsyetimi-") or b == "andaj" for b in before), second_page
    assert texts[1].startswith(SLIP[:40]) == (not before)
    # the live preview is the printed document: the same pages, the same blocks, the same text
    assert [[p["id"] for p in page["parts"]] for page in preview] == [[p["id"] for p in page["parts"]] for page in printed]
    assert [norm(page["text"]) for page in preview] == [norm(page["text"]) for page in printed]
    save_pages(app, name)
    return texts, decision


def values_of(spec):
    values = dict(spec["fields"])
    if "automjeti.regjistrim_deri" in values:
        values["regjistrim"] = date.fromisoformat(values["automjeti.regjistrim_deri"]).strftime("%d.%m.%Y")
    return values


# --- the four scenarios -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("scenario", "ABCD")
def test_the_printed_decision_is_the_spec_document(app, api, seed_users, tmp_path, scenario):
    spec = SCENARIOS[scenario]
    inspector, kerkesa_id, pv_id, _ = case_with(api, seed_users, articles=spec["articles"], photos=spec["photos"],
                                                subjekti=spec.get("subjekti", "Kafe Bar Dardania"))
    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
    app.driver.execute_script("window.localStorage.setItem('gjuha', arguments[0])", spec["lang"])
    vendim_id = generate(app, pv_id, scenario, spec.get("article"))
    photos = app.find("[data-testid=me-foto]")
    assert photos.is_selected() == bool(spec["photos"])
    assert photos.is_enabled() == bool(spec["photos"])  # no photos: the line cannot be claimed
    if scenario == "B":  # the amount at the limits of 164.1.2 (150–750 €): the form refuses outside them
        Select(field(app, "neni_ndeshkues")).select_by_value("164.1.2")
        for amount, allowed in (("751", False), ("149", False), ("750", True), ("150", True)):
            fill(app, "shuma", amount)
            app.wait(lambda d: bool(d.find_elements(By.CSS_SELECTOR, "[id='vg-shuma'][aria-invalid=true]")) != allowed,
                     f"{amount} €: the range check did not answer")
    fill_form(app, spec)
    issue(app)
    texts, decision = verify_print(app, vendim_id, scenario, values_of(spec), tmp_path, f"{scenario}")
    assert len(texts) == 2
    assert decision.statusi == "leshuar" and decision.numri == f"13 Nr.{decision.numri_rendor}"
    assert decision.shuma == spec["shuma"] and decision.foto_bashkangjitur == bool(spec["photos"])
    with SessionLocal() as db:
        assert db.get(Kerkese, kerkesa_id).numri_references_dokumentit == decision.numri
    if spec["lang"] != "sq":  # the interface is in English / Serbian, the document (checked above) Albanian
        assert app.find("[data-testid=printo]").text == {"en": "Print", "sr": "Štampaj"}[spec["lang"]]
        assert app.find("[data-testid=vendim-faqe]").get_attribute("lang") == "sq"


# --- edge cases ---------------------------------------------------------------------------------------------------------

LONG_PARAGRAPH = (
    'Me datë 02.12.2026, gjatë kontrollit të rregullt në rrugën "Çamëria – Lagjja e Re", inspektorët e '
    "Inspektoratit Komunal kanë konstatuar se mbeturinat e lokalit ishin hedhur jashtë kontejnerëve, pranë "
    "çezmës së lagjes – në trotuar dhe në hapësirën e gjelbër. ") * 9


def test_long_names_special_characters_and_a_long_reasoning_print_cleanly(app, api, seed_users, tmp_path):
    inspector, _, pv_id, _ = case_with(api, seed_users, articles=(241,), photos=1)
    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
    vendim_id = generate(app, pv_id, "A")
    spec = {"shuma": 100, "invoice": "1301/2026", "fields": [
        ("pala.emri", "Ënjëllushe-Çlirimtare Marigona Dardanë"),
        ("pala.mbiemri", 'Gjergj-Kastrioti "Skënderbeu" – i Riu'), ("pala.nr_personal", "1006543229"),
        ("pala.vendbanimi", 'Stanovc i Epërm – Lagjja "Çeçeli"'), ("pala.rruga", 'Çamëria – "Lagjja e Re" nr. 12/3')]}
    fill_form(app, spec)
    for index in (0, 1):
        set_text(app, f"vg-arsyetimi-{index}", LONG_PARAGRAPH.strip())
    wait_saved(app)
    issue(app)
    texts, decision = verify_print(app, vendim_id, "A", values_of(spec), tmp_path, "A-gjate")
    assert decision.arsyetimi[0] == LONG_PARAGRAPH.strip() and len(texts) == 2
    # the reasoning flowed onto page 2, and the payment-slip note follows it there (no page for one line)
    assert texts[1].startswith(LONG_PARAGRAPH.strip()[:60]) or THEREFORE in texts[1]
    assert SLIP in texts[1] and NOTE in texts[1]
    for text in ('"Skënderbeu" – i Riu', 'Çamëria – "Lagjja e Re" nr. 12/3', "çezmës së lagjes – në trotuar"):
        assert text in " ".join(texts), text


def test_two_inspectors_on_one_draft_then_a_late_edit_after_the_issue(app, api, seed_users, servers, tmp_path):
    """One draft, two browsers: the same draft for both; each keeps the other's saved fields; when one issues
    it, the other's editor shows it locked (bug fixed: it stayed editable and only showed an error)."""
    inspector, _, pv_id, (colleague,) = case_with(api, seed_users, articles=(241,), team=1)
    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
    vendim_id = generate(app, pv_id, "A")
    other = App(_new_driver(), servers["web"])
    try:
        other.login(colleague["email"], colleague["password"], expect_path="/inspektor")
        other.open(f"/procesverbal/{pv_id}")
        other.find("[data-testid=hap-vendimin]").click()  # generating again opens the same draft
        other.wait(lambda d: d.current_url.endswith(f"/vendim-gjobe/{vendim_id}"), "not the same draft")
        other.find("[data-testid=vendim-form]")
        fill(other, "pala.nr_personal", "1006543229")
        wait_saved(other)
        fill(app, "pala.vendbanimi", "Vushtrri")
        wait_saved(app)
        # the first editor's save brought the colleague's number in; nothing of either was lost
        assert field(app, "pala.nr_personal").get_attribute("value") == "1006543229"
        with SessionLocal() as db:
            party = db.get(VendimGjobe, vendim_id).pala
        assert party["nr_personal"] == "1006543229" and party["vendbanimi"] == "Vushtrri"
        # different paragraphs of the reasoning, one each
        set_text(app, "vg-arsyetimi-0", "Paragrafi i parë, nga Blerimi.")
        wait_saved(app)
        set_text(other, "vg-arsyetimi-1", "Paragrafi i dytë, nga Arta.")
        wait_saved(other)
        with SessionLocal() as db:
            reasoning = db.get(VendimGjobe, vendim_id).arsyetimi
        assert reasoning[:2] == ["Paragrafi i parë, nga Blerimi.", "Paragrafi i dytë, nga Arta."]

        # the colleague issues it; the first editor, not reloaded, types again
        issue(other)
        fill(app, "nr_fatures", "777")
        app.wait_text("Vendimi është lëshuar dhe nuk mund të ndryshohet")
        app.find("[data-testid=printo]")  # now shown as issued, locked
        app.wait(lambda d: not field(app, "pala.emri").is_enabled(), "the editor stayed editable")
        assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=lesho]")
        assert decision_row(vendim_id).nr_fatures != "777"
    finally:
        other.driver.quit()


def test_annul_then_generate_again_and_the_manual_number(app, api, seed_users, tmp_path):
    inspector, _, pv_id, _ = case_with(api, seed_users, articles=(241,), photos=1)
    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
    first_id = generate(app, pv_id, "A")
    fill_form(app, SCENARIOS["A"])
    issue(app)
    status, body = api._call("POST", f"/vendim-gjobe/{first_id}/anulo", {"arsyeja": "Pala e gabuar"},
                             token=api.token(seed_users["drejtor"]))
    assert status == 403, body  # the director only reads (STEP 42): the case team annuls
    status, body = api._call("POST", f"/vendim-gjobe/{first_id}/anulo", {"arsyeja": "Pala e gabuar"},
                             token=api.token(inspector))
    assert status == 200 and body["statusi"] == "anuluar", body

    # the procesverbal offers a new decision; this one numbered by hand from the protocol book
    second_id = generate(app, pv_id, "A")
    assert second_id != first_id
    fill_form(app, SCENARIOS["A"])
    click(app, "[data-testid=numri-me-dore]")
    wait_saved(app)
    issue(app)
    _, reader = print_pdf(app)
    assert "13 Nr. ___" in norm(reader.pages[0].extract_text())
    number = 900 + time.time_ns() % 90
    fill(app, "numri", str(number))
    click(app, "[data-testid=ruaj-numrin]")
    app.wait_text(f"13 Nr.{number}")
    values = values_of(SCENARIOS["A"])
    texts, decision = verify_print(app, second_id, "A", values, tmp_path, "A-numri-me-dore")
    assert decision.numri == f"13 Nr.{number}" and texts[0].startswith(f"{EMBLEM_TEXT} {HEADER} 13 Nr.{number} ")
    assert decision_row(first_id).statusi == "anuluar"
