"""Unit tests (STEP 20 + 23): the procesverbal serial number and the PDF builder. No database."""

from datetime import date, time
from io import BytesIO

import pytest
from pypdf import PdfReader

from app.services import procesverbal_pdf
from app.services.procesverbal import SERIAL_PATTERN, format_serial

DATA = dict(
    numri_serik="PV-2026-0007", numri_references=None, data_fillimit=date(2026, 11, 13), ora_fillimit=time(9, 30),
    subjekti="Kompania <Ndriçimi> & Co", udhehequr_nga=None, adresa="Rruga Dëshmorët",
    inspektoret=[dict(emri_plote="Blerim Krasniqi", nr_karteles="K-1001", email="b@vushtrri.org", telefoni="+383 44 100 100",
                      vullnetar=False),
                 dict(emri_plote="Đorđe Čolić", nr_karteles=None, email=None, telefoni=None, vullnetar=True)],
    bazat=["Ligji Nr. 06/L-001 për Inspektimet"], lloji_inspektimit="Riinspektim", me_miratim=False,
    arsyeja_pa_miratim="Rrezik i menjëhershëm", pranimi_refuzuar=True, pranimi_refuzuar_pershkrimi=None,
    munguar_perfaqesuesi=False,
    miratimi_fizikisht=False, devijimi_arsyeja="Mbrojtja e mjedisit", devijimi_tjeter=None, objekti_inspektuar=None,
    mostrat=["Mostra produktesh", "Dokumentacion"],
    gjetjet="Rreshti 1\nRreshti 2", pretendimet_subjektit=None, verejtjet_subjektit=None, masa="Gjobë",
    masa_data=None, masa_emri_dates=None,
    vendimi_detaje=None, nenet=[dict(neni="Neni 40", shkelja="Mosmirëmbajtja e ndriçimit"), dict(neni="Neni 41", shkelja=None)],
    data_perfundimit=date(2026, 11, 14), ora_perfundimit=time(11, 15),
)


def pages(pdf_bytes):
    return [" ".join(p.extract_text().split()) for p in PdfReader(BytesIO(pdf_bytes)).pages]


@pytest.mark.parametrize("year, sequence, expected", [(2026, 1, "PV-2026-0001"), (2026, 12345, "PV-2026-12345")])
def test_serial_number_format(year, sequence, expected):
    assert format_serial(year, sequence) == expected
    assert SERIAL_PATTERN.fullmatch(expected)


def test_pdf_has_the_two_template_pages():
    first, second = pages(procesverbal_pdf.build_pdf(DATA))
    assert "REPUBLIKA E KOSOVËS" in first and "PV-2026-0007" in first
    assert "Kompania <Ndriçimi> & Co" in first  # user text is escaped, not read as markup
    assert "Pa miratim — arsyeja: Rrezik i menjëhershëm" in first
    assert "Lloji i inspektimit Riinspektim" in first
    assert "Arsyeja për devijim nga lista e kontrollit Mbrojtja e mjedisit" in first
    assert "Me rastin e inspektimit janë marrë Mostra produktesh Dokumentacion" in first
    assert "Pranimi i inspektimit u refuzua Po" in first
    # the voluntary member is marked in the team and the card-number rows
    assert "Blerim Krasniqi: K-1001" in first and "Đorđe Čolić (vullnetar): —" in first
    assert "Inspektimi realizuar nga Blerim Krasniqi Đorđe Čolić (vullnetar)" in first
    assert "Rreshti 1 Rreshti 2" in second
    assert "Masa: Gjobë" in second
    # the articles confirmed on the request; no penalty field (STEP 24)
    assert "Neni: Neni 40 — Mosmirëmbajtja e ndriçimit" in second and "Neni: Neni 41" in second
    assert "Gjoba" not in second and "duhet verifikuar" not in second
    assert "14.11.2026, në orën 11:15" in second
    assert "Faqja 2" in second


def test_empty_values_print_as_a_dash():
    data = {**DATA, "inspektoret": [], "bazat": [], "data_fillimit": None, "ora_fillimit": None, "masa": None,
            "lloji_inspektimit": None, "devijimi_arsyeja": None, "mostrat": []}
    first, second = pages(procesverbal_pdf.build_pdf(data))
    assert "Data e fillimit të inspektimit —, ora —" in first
    assert "Inspektimi realizuar nga —" in first
    assert "Lloji i inspektimit —" in first and "Arsyeja për devijim nga lista e kontrollit —" in first
    assert "Me rastin e inspektimit janë marrë —" in first
    assert "Masa: —" in second


def test_the_other_deviation_reason_is_printed_with_its_text():
    first, _ = pages(procesverbal_pdf.build_pdf({**DATA, "devijimi_arsyeja": None,
                                                 "devijimi_tjeter": "Mbrojtja e <fëmijëve>"}))
    assert "Arsyeja për devijim nga lista e kontrollit Tjetër: Mbrojtja e <fëmijëve>" in first


def test_the_refusal_is_printed_in_words_only_with_po():
    text = "Pronari <Arben> refuzoi hyrjen"
    first, _ = pages(procesverbal_pdf.build_pdf({**DATA, "pranimi_refuzuar_pershkrimi": text}))
    assert f"Pranimi i inspektimit u refuzua Po — {text}" in first  # escaped, not read as markup
    first, _ = pages(procesverbal_pdf.build_pdf({**DATA, "pranimi_refuzuar": False, "pranimi_refuzuar_pershkrimi": text}))
    assert "Pranimi i inspektimit u refuzua Jo" in first and text not in first


def test_a_measure_date_is_printed_with_its_label():
    data = {**DATA, "masa": "Afat", "masa_data": date(2026, 12, 1), "masa_emri_dates": "Afati për përmirësim"}
    _, second = pages(procesverbal_pdf.build_pdf(data))
    assert "Masa: Afat Afati për përmirësim: 01.12.2026" in second
    _, second = pages(procesverbal_pdf.build_pdf({**data, "masa_data": None}))
    assert "Afati për përmirësim" not in second


def test_helvetica_is_the_fallback_font(tmp_path, monkeypatch):
    monkeypatch.setattr(procesverbal_pdf, "FONT_DIR", tmp_path)  # no Arial here
    assert procesverbal_pdf._fonts() == ("Helvetica", "Helvetica-Bold")
    first, _ = pages(procesverbal_pdf.build_pdf({**DATA, "inspektoret": [], "subjekti": "Subjekti"}))
    assert "PV-2026-0007" in first
