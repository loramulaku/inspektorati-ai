"""Unit tests (STEP 30): the work reports without a database — period boundaries, the "Është koha"
windows (holidays included), the row wording (initials only, re-inspection, measure date → next
step), the AI guard and fallback, and the printed labels (always Albanian, the template's order)."""

from datetime import date, timedelta
from io import BytesIO
from types import SimpleNamespace

import pytest
from pypdf import PdfReader

from app.ai import raporti as ai
from app.services import raportet as service
from app.services import raportet_periudha as periudha
from app.services.raportet_pdf import build_pdf


# --- periods -------------------------------------------------------------------------------------------

@pytest.mark.parametrize("day, expected", [
    (date(2026, 11, 23), (date(2026, 11, 23), date(2026, 11, 27))),  # Monday
    (date(2026, 11, 27), (date(2026, 11, 23), date(2026, 11, 27))),  # Friday
    (date(2026, 11, 28), (date(2026, 11, 23), date(2026, 11, 27))),  # Saturday → the week before it
    (date(2026, 11, 29), (date(2026, 11, 23), date(2026, 11, 27))),  # Sunday too
    (date(2026, 12, 31), (date(2026, 12, 28), date(2027, 1, 1))),    # a week across the new year
])
def test_a_week_is_monday_to_friday(day, expected):
    assert periudha.period("javor", day) == expected
    assert periudha.week_end(expected[0]) == expected[0] + timedelta(days=6)  # its weekend work counts too


@pytest.mark.parametrize("day, half", [
    (date(2026, 1, 1), (date(2026, 1, 1), date(2026, 6, 30))),
    (date(2026, 6, 30), (date(2026, 1, 1), date(2026, 6, 30))),
    (date(2026, 7, 1), (date(2026, 7, 1), date(2026, 12, 31))),
    (date(2026, 12, 31), (date(2026, 7, 1), date(2026, 12, 31))),
])
def test_the_halves_and_the_year(day, half):
    assert periudha.period("gjashtemujor", day) == half
    assert periudha.period("vjetor", day) == (date(day.year, 1, 1), date(day.year, 12, 31))


def test_the_period_before():
    assert periudha.previous("javor", date(2026, 11, 23)) == (date(2026, 11, 16), date(2026, 11, 20))
    assert periudha.previous("gjashtemujor", date(2026, 7, 1)) == (date(2026, 1, 1), date(2026, 6, 30))
    assert periudha.previous("gjashtemujor", date(2026, 1, 1)) == (date(2025, 7, 1), date(2025, 12, 31))
    assert periudha.previous("vjetor", date(2026, 1, 1)) == (date(2025, 1, 1), date(2025, 12, 31))


def test_the_period_line_and_the_months():
    assert periudha.label(date(2026, 11, 23), date(2026, 11, 27)) == "Nga 23.11.2026 deri më 27.11.2026"
    assert periudha.months(date(2026, 7, 1), date(2026, 12, 31)) == [(2026, m) for m in range(7, 13)]
    assert periudha.mondays(date(2026, 6, 1), date(2026, 6, 30)) == [date(2026, 6, d) for d in (1, 8, 15, 22, 29)]


# --- "Është koha" -------------------------------------------------------------------------------------

def test_the_weekly_button_lights_up_on_friday():
    start, end = date(2026, 11, 23), date(2026, 11, 27)
    assert periudha.window_start("javor", start, end) == date(2026, 11, 27)
    assert periudha.due_period("javor", date(2026, 11, 26)) == (date(2026, 11, 16), date(2026, 11, 20))  # Thursday
    assert periudha.due_period("javor", date(2026, 11, 27)) == (start, end)                              # Friday
    assert periudha.due_period("javor", date(2026, 11, 29)) == (start, end)                              # Sunday


def test_a_holiday_on_friday_moves_the_weekly_window_to_thursday():
    # 25.12.2026 (Christmas) is a Friday
    assert periudha.window_start("javor", date(2026, 12, 21), date(2026, 12, 25)) == date(2026, 12, 24)
    assert periudha.last_working_day(date(2026, 12, 21), date(2026, 12, 25)) == date(2026, 12, 24)


def test_the_six_month_and_annual_windows_are_the_last_five_working_days():
    # June 2026: 24, 25, 26, 29, 30 — December 2026: 24, 28, 29, 30, 31 (25.12 is a holiday)
    assert periudha.window_start("gjashtemujor", date(2026, 1, 1), date(2026, 6, 30)) == date(2026, 6, 24)
    assert periudha.window_start("gjashtemujor", date(2026, 7, 1), date(2026, 12, 31)) == date(2026, 12, 24)
    assert periudha.window_start("vjetor", date(2026, 1, 1), date(2026, 12, 31)) == date(2026, 12, 24)
    assert periudha.due_period("gjashtemujor", date(2026, 6, 23)) == (date(2025, 7, 1), date(2025, 12, 31))
    assert periudha.due_period("gjashtemujor", date(2026, 6, 24)) == (date(2026, 1, 1), date(2026, 6, 30))
    assert periudha.due_period("vjetor", date(2026, 12, 18)) == (date(2025, 1, 1), date(2025, 12, 31))
    assert periudha.due_period("vjetor", date(2026, 12, 24)) == (date(2026, 1, 1), date(2026, 12, 31))


def test_not_ended_until_the_day_after_the_period():
    assert not periudha.has_ended(date(2026, 11, 27), date(2026, 11, 27))
    assert periudha.has_ended(date(2026, 11, 27), date(2026, 11, 28))


# --- the row wording ------------------------------------------------------------------------------------

def case(**fields):
    return SimpleNamespace(**{"anonim": False, "aplikuesi_emri": "Emine", "aplikuesi_mbiemri": "Morina",
                              "lloji": "ankese", **fields})


def test_only_initials_never_the_name():
    assert service.initials("Emine", "Morina") == "E.M."
    assert service.initials("emine fatime", "morina krasniqi") == "E.M."
    assert service.initials(None, None) is None
    assert service.party(case()) == "E.M."
    assert service.party(case(anonim=True)) is None
    assert service.party(None) is None
    findings = "Emine Morina deklaroi se Morina ka ankesë; EMINE u takua."
    redacted = service.redact(findings, case())
    assert "Emine" not in redacted and "Morina" not in redacted and "EMINE" not in redacted
    assert redacted.startswith("E.M. deklaroi")
    assert service.redact("Emine ishte prezent.", case(anonim=True)) == "pala ishte prezent."


def test_the_activity_cell():
    assert service.activity("Riinspektim", None, None, None) == "Përcjellje e zbatimit të urdhëresave."
    assert service.activity("Inspektim sipas ankesës/parashtresës", "E.M.", case(), "Tregje") == \
        "Inspektim në terren sipas ankesës së palës E.M."
    assert service.activity(None, "E.M.", case(lloji="kerkese"), None) == "Inspektim në terren sipas kërkesës së palës E.M."
    assert service.activity("Inspektim i planifikuar", None, None, "Tregje") == \
        "Inspektim i planifikuar në terren për rendin dhe pastërtinë në tregje."
    assert service.activity(None, None, None, "Kategori e re") == "Inspektim në terren."


def test_the_action_and_the_next_step():
    masa = SimpleNamespace(pershkrimi="Urdhëresë me afat për pastrim", emri="Afat")
    assert service.action_text("mbeturina në trotuar", masa) == (
        "Gjatë inspektimit u konstatua: mbeturina në trotuar. Është shqiptuar masa: urdhëresë me afat për pastrim.")
    assert service.action_text("", None) == "Është kryer inspektimi në terren."
    assert service.next_step_text(SimpleNamespace(masa_data=date(2026, 12, 4))) == (
        "Urdhëresa mbetet në përcjellje; do të verifikohet në terren zbatimi i saj (afati: 04.12.2026).")
    assert service.next_step_text(SimpleNamespace(masa_data=None)) == "Vazhdon monitorimi."
    assert service.first_sentences("Një. Dy. Tre.") == "Një. Dy."


def test_the_quick_administrative_row():
    row = service.ADMIN_ROW
    assert (row["subjekti_vendi"], row["aktiviteti"], row["veprimi"]) == (
        "—", "Punë administrative.", "Kam kryer punë administrative në zyrë.")


# --- AI: facts only, one call, template on failure -----------------------------------------------------

ROW = {"id": 7, "data": "24.11.2026", "masa": "Afat", "afati": "04.12.2026", "gjetjet": "2 kontejnerë të mbushur"}


def test_a_number_not_in_the_facts_is_dropped():
    assert ai.only_known_numbers("Afati 04.12.2026, 2 kontejnerë.", ROW)
    assert not ai.only_known_numbers("U shqiptua gjobë 300 €.", ROW)
    assert not ai.only_known_numbers("Afati 05.12.2026.", ROW)


def test_one_call_for_all_rows_and_invented_text_replaced(monkeypatch):
    calls = []

    def fake(kind, task, facts):
        calls.append(kind)
        return {"rreshtat": [{"id": 7, "veprimi": "U konstatuan 2 kontejnerë të mbushur.",
                              "hapi_pasues": "Verifikim më 10.12.2026."},
                             {"id": 99, "veprimi": "rresht i panjohur", "hapi_pasues": ""}]}

    monkeypatch.setattr(ai, "enabled", lambda: True)
    monkeypatch.setattr(ai, "generate", fake)
    assert ai.phrase_weekly([ROW]) == {7: {"veprimi": "U konstatuan 2 kontejnerë të mbushur.", "hapi_pasues": None}}
    assert calls == ["javor"]


def test_without_ai_or_on_failure_the_template_is_used(monkeypatch):
    called = []
    monkeypatch.setattr(ai, "generate", lambda *a: called.append(a) or {})
    monkeypatch.setattr(ai, "enabled", lambda: False)
    assert ai.phrase_weekly([ROW]) == {} and ai.phrase_period({"grupet": []}) == {}
    assert not called

    def quota(*args):
        raise RuntimeError("429 quota exceeded")

    monkeypatch.setattr(ai, "enabled", lambda: True)
    monkeypatch.setattr(ai, "generate", quota)
    assert ai.phrase_weekly([ROW]) == {} and ai.phrase_period({"grupet": []}) == {}


def test_period_wording_keeps_only_known_groups_and_numbers(monkeypatch):
    facts = {"gjithsej": {"inspektime": 12}, "grupet": [{"grupi": "Tregje", "rreshtat": ["3 inspektime"]}]}
    monkeypatch.setattr(ai, "enabled", lambda: True)
    monkeypatch.setattr(ai, "generate", lambda *a: {
        "permbledhja": "Në periudhë u kryen 12 inspektime.",
        "aktivitetet": [{"grupi": "Tregje", "teksti": "U kryen 3 inspektime në tregje."},
                        {"grupi": "E shpikur", "teksti": "x"}]})
    assert ai.phrase_period(facts) == {"permbledhja": "Në periudhë u kryen 12 inspektime.",
                                       "aktivitetet": {"Tregje": "U kryen 3 inspektime në tregje."}}
    monkeypatch.setattr(ai, "generate", lambda *a: {"permbledhja": "U kryen 40 inspektime.", "aktivitetet": []})
    assert ai.phrase_period(facts) == {"permbledhja": None, "aktivitetet": {}}


# --- the printed report ---------------------------------------------------------------------------------

def text_of(pdf):
    return "\n".join(page.extract_text() for page in PdfReader(BytesIO(pdf)).pages)


def in_order(text, labels):
    position = 0
    for label in labels:
        found = text.find(label, position)
        assert found >= 0, (label, text[position:position + 200])
        position = found + len(label)


ROW_PRINT = {"nr": 1, "data": date(2026, 11, 23), "subjekti_vendi": "Fshati Bukosh – pala E.M.",
             "aktiviteti": "Inspektim në terren", "veprimi": "Gjatë inspektimit u konstatua: x.",
             "hapi_pasues": "Vazhdon monitorimi.", "emri_inspektorit": "Arta Inspektore"}
WEEKLY = {"lloji": "javor", "konsoliduar": False, "inspektori": "Arta Inspektore", "periudha_nga": date(2026, 11, 23),
          "periudha_deri_shfaqur": date(2026, 11, 27), "rreshtat": [ROW_PRINT], "drejtori": "Drejtor Testi",
          "shenime": None, "data": date(2026, 12, 18)}


def test_the_weekly_pdf_follows_the_template():
    text = text_of(build_pdf(WEEKLY))
    in_order(text, ["DREJTORIA E INSPEKCIONIT", "Raporti javor i punës së inspekcionit", "Periudha e raportimit",
                    "Nga 23.11.2026 deri më 27.11.2026", "Nr.", "Data", "Subjekti / vendi",
                    "Aktiviteti / lloji i", "Veprimi i ndërmarrë", "Hapi pasues / afati", "Emri i",
                    "23.11.2026", "Fshati Bukosh", "pala E.M.", "Shënime", "Emri i drejtorit", "Drejtor Testi",
                    "Nënshkrimi"])
    assert "Emine" not in text


def test_the_weekend_extends_the_period_line():
    text = text_of(build_pdf({**WEEKLY, "periudha_deri_shfaqur": date(2026, 11, 29)}))
    assert "Nga 23.11.2026 deri më 29.11.2026" in text


def test_the_six_month_pdf_has_the_four_sections():
    shifrat = {"muajt": [{"viti": 2026, "muaji": m} for m in range(7, 13)],
               "rreshtat": [{"kodi": "inspektime", "grupi_kodi": "llojet", "grupi": "Inspektimet sipas llojit",
                             "emri": "Gjithsej inspektime", "vlerat": [1, 0, 2, 0, 0, 3], "gjithsej": 6}]}
    data = {**WEEKLY, "lloji": "gjashtemujor", "periudha_nga": date(2026, 7, 1),
            "periudha_deri_shfaqur": date(2026, 12, 31), "shifrat": shifrat, "permbledhja": "U kryen 6 inspektime.",
            "aktivitetet": [{"grupi": "Tregje", "teksti": "Kontroll i tregut."}], "sfidat": None}
    text = text_of(build_pdf(data))
    in_order(text, ["DREJTORIA E INSPEKCIONIT", "Raporti gjashtëmujor", "Nga 01.07.2026 deri më 31.12.2026",
                    "Inspektori", "Arta Inspektore", "1. Përmbledhje", "U kryen 6 inspektime.",
                    "2. Pasqyra në shifra", "Kor", "Dhj", "Gjithsej", "Gjithsej inspektime",
                    "3. Aktivitetet kryesore", "Tregje", "4. Sfida dhe rekomandime", "Shënime",
                    "Emri i drejtorit", "Nënshkrimi", "Data", "18.12.2026"])


def figures(**values):
    codes = ("inspektime", "planifikuara", "sipas_ankeses", "riinspektime", "te_perbashketa", "procesverbale",
             "kerkesa", "ankesa", "urdhera_zbatuar", "urdhera_percjellje", "lende_vendosura", "brenda_afatit")
    return {"rreshtat": [{"kodi": code, "gjithsej": values.get(code, 0)} for code in codes]}


def test_the_summary_agrees_with_its_numbers():
    half = SimpleNamespace(periudha_nga=date(2026, 7, 1), periudha_deri=date(2026, 12, 31))
    one = service.summary_text(half, figures(inspektime=1, planifikuara=1, riinspektime=1, te_perbashketa=1,
                                             procesverbale=1, ankesa=1, urdhera_percjellje=1, lende_vendosura=1,
                                             brenda_afatit=1))
    assert one == ("Gjatë periudhës 01.07.2026 – 31.12.2026 inspektori ka kryer 1 inspektim: 1 i planifikuar, "
                   "0 sipas ankesës/parashtresës, 1 riinspektim dhe 1 i përbashkët. Është përfunduar 1 procesverbal "
                   "dhe është trajtuar 0 kërkesa e 1 ankesë. Nga 1 urdhëresë me afat, 0 janë zbatuar dhe 1 mbetet "
                   "në përcjellje. Është vendosur 1 lëndë, prej tyre 1 brenda afatit ligjor.")
    many = service.summary_text(half, figures(inspektime=14, planifikuara=5, sipas_ankeses=8, riinspektime=2,
                                              procesverbale=14, kerkesa=3, ankesa=11), people=4)
    assert many.startswith("Gjatë periudhës 01.07.2026 – 31.12.2026 Drejtoria e Inspekcionit (4 inspektorë) ka kryer "
                           "14 inspektime: 5 të planifikuara, 8 sipas ankesës/parashtresës, 2 riinspektime dhe "
                           "0 të përbashkëta. Janë përfunduar 14 procesverbale dhe janë trajtuar 3 kërkesa e 11 ankesa.")
    assert "urdhëres" not in many and "lëndë" not in many  # nothing to say: no sentence
