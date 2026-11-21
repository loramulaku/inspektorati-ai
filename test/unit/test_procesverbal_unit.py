"""Unit tests (STEP 20): the procesverbal serial number and the PDF builder. No database."""

from datetime import date, time
from io import BytesIO

import pytest
from pypdf import PdfReader

from app.services import procesverbal_pdf
from app.services.procesverbal import SERIAL_PATTERN, format_serial

DATA = dict(
    numri_serik="PV-2026-0007", numri_references=None, data_fillimit=date(2026, 11, 13), ora_fillimit=time(9, 30),
    subjekti="Kompania <Ndriçimi> & Co", udhehequr_nga=None, adresa="Rruga Dëshmorët",
    inspektoret=[dict(emri_plote="Blerim Krasniqi", nr_karteles="K-1001", email="b@vushtrri.org", telefoni="+383 44 100 100"),
                 dict(emri_plote="Đorđe Čolić", nr_karteles=None, email=None, telefoni=None)],
    bazat=["Ligji Nr. 06/L-001 për Inspektimet"], lloji_inspektimit="rikontroll", me_miratim=False,
    arsyeja_pa_miratim="Rrezik i menjëhershëm", pranimi_refuzuar=True, munguar_perfaqesuesi=False,
    miratimi_fizikisht=False, devijimi_arsyeja="mjedisi", devijimi_shenim=None, objekti_inspektuar=None, mostrat=None,
    gjetjet="Rreshti 1\nRreshti 2", pretendimet_subjektit=None, verejtjet_subjektit=None, masa="Gjobë",
    vendimi_detaje=None, vendimi_neni="Neni 40", vendimi_gjoba="300 €", vendimi_duhet_verifikuar=True,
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
    assert "Rikontroll" in first and "Mjedisi" in first
    assert "Pranimi i inspektimit u refuzua Po" in first
    assert "Blerim Krasniqi: K-1001" in first and "Đorđe Čolić: —" in first
    assert "Rreshti 1 Rreshti 2" in second
    assert "Masa: Gjobë" in second and "Gjoba: 300 € (duhet verifikuar)" in second
    assert "14.11.2026, në orën 11:15" in second
    assert "Faqja 2" in second


def test_empty_values_print_as_a_dash():
    data = {**DATA, "inspektoret": [], "bazat": [], "data_fillimit": None, "ora_fillimit": None, "masa": None}
    first, second = pages(procesverbal_pdf.build_pdf(data))
    assert "Data e fillimit të inspektimit —, ora —" in first
    assert "Inspektimi realizuar nga —" in first
    assert "Masa: —" in second


def test_helvetica_is_the_fallback_font(tmp_path, monkeypatch):
    monkeypatch.setattr(procesverbal_pdf, "FONT_DIR", tmp_path)  # no Arial here
    assert procesverbal_pdf._fonts() == ("Helvetica", "Helvetica-Bold")
    first, _ = pages(procesverbal_pdf.build_pdf({**DATA, "inspektoret": [], "subjekti": "Subjekti"}))
    assert "PV-2026-0007" in first
