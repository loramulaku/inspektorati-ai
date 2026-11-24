"""Integration tests (STEP 22, parts 2–5): the register, recording decisions, the one-time
extension, the statistical report, the PDF / Excel exports and the deadline alerts.

The October 2026 data set:
    K1 kërkesë  7 d  start 01.10  decided 06.10 Miratuar      →  5 days, within  (deadline 08.10)
    K2 kërkesë  7 d  start 01.10  decided 12.10 Refuzuar      → 11 days, OVER
    K3 ankesë  30 d  start 05.10  decided 02.11 Hedhur poshtë → 28 days, within  (deadline 04.11)
    K4 kërkesë 45 d  start 10.10  open
    K5 kërkesë       start 02.10  CANCELLED → never in the register
    K6 kërkesë 15 d  start 15.09  decided 25.09 Miratuar      → outside October
    A1 appeal (ankesat) 30 d  start 20.10  decided 25.10 Pezulluar → 5 days, within
"""

from datetime import date, timedelta
from io import BytesIO

import pytest
from openpyxl import load_workbook
from pypdf import PdfReader
from sqlalchemy import select

from app.core import config
from app.db.models import (
    Ankese,
    AuditLog,
    Kerkese,
    KerkeseAI,
    LlojParashtrese,
    Njoftim,
    Procesverbal,
    Vendim,
)
from app.services import afatet
from helpers import PASSWORD

OCTOBER = {"nga": "2026-10-01", "deri": "2026-10-31"}


def headers(client, user):
    token = client.post("/auth/login", json={"email": user.email, "password": PASSWORD}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def type_id(db, name):
    return db.scalar(select(LlojParashtrese.id).where(LlojParashtrese.emri == name))


DAYS_TYPE = {7: "Afat 7 ditë", 15: "Afat 15 ditë", 30: "Ankesë (30 ditë)", 45: "Afat i përgjithshëm (45 ditë)"}


def make_case(db, numri, start, days=7, lloji="kerkese", rezultati="ne_proces", end=None, status="caktuar",
              inspector=None, officer=None, protocol=None, reference=None):
    case = Kerkese(numri_gjurmimit=numri, teksti_origjinal=f"Ankesë për lënden {numri} " + "x" * 150, lloji=lloji,
                   aplikuesi_emri="Arben", aplikuesi_mbiemri=f"Krasniqi{numri[-1]}",
                   aplikuesi_numri_personal="1234567890", aplikuesi_telefoni="+383 44 1", deklarata_emri="Arben K",
                   deklarata_pranuar=True, status=status, data_fillimit=start, afati_dite=days,
                   lloji_parashtreses_id=type_id(db, DAYS_TYPE[days]) if days in DAYS_TYPE else None,
                   rezultati=rezultati, data_perfundimit=end, inspektori_id=inspector, zyrtari_vendosi_id=officer,
                   numri_protokollit=protocol, numri_references_dokumentit=reference)
    db.add(case)
    db.commit()
    return case


@pytest.fixture
def director(make_user):
    return make_user("drejtor")


@pytest.fixture
def october(db, director):
    k1 = make_case(db, "VU-2026-0001", date(2026, 10, 1), 7, rezultati="miratuar", end=date(2026, 10, 6),
                   status="mbyllur", officer=director.id, protocol="13/31551/26", reference="VND-01")
    db.add(KerkeseAI(kerkesa_id=k1.id, permbledhja="Ndriçimi publik nuk funksionon në rrugën Dëshmorët."))
    make_case(db, "VU-2026-0002", date(2026, 10, 1), 7, rezultati="refuzuar", end=date(2026, 10, 12),
              status="mbyllur", officer=director.id)
    make_case(db, "VU-2026-0003", date(2026, 10, 5), 30, lloji="ankese", rezultati="hedhur_poshte",
              end=date(2026, 11, 2), status="mbyllur", officer=director.id)
    k4 = make_case(db, "VU-2026-0004", date(2026, 10, 10), 45)
    make_case(db, "VU-2026-0005", date(2026, 10, 2), 7, status="anuluar")
    make_case(db, "VU-2026-0006", date(2026, 9, 15), 15, rezultati="miratuar", end=date(2026, 9, 25),
              status="mbyllur", officer=director.id)
    vendim = Vendim(kerkesa_id=k1.id)
    db.add(vendim)
    db.flush()
    appeal = Ankese(vendim_id=vendim.id, arsyeja="Parashtruesi nuk pajtohet me vendimin.", statusi="ne_shqyrtim",
                    data_fillimit=date(2026, 10, 20), afati_dite=30, lloji_parashtreses_id=type_id(db, DAYS_TYPE[30]),
                    rezultati="pezulluar", data_perfundimit=date(2026, 10, 25), zyrtari_vendosi_id=director.id)
    db.add(appeal)
    db.commit()
    return {"k1": k1.id, "k4": k4.id, "appeal": appeal.id}


# --- the register ------------------------------------------------------------------------------------------

def test_register_rows_and_summary(client, director, october):
    data = client.get("/evidenca", headers=headers(client, director), params=OCTOBER).json()
    rows = data["rreshtat"]
    assert [r["numri_gjurmimit"] for r in rows] == ["VU-2026-0001", "VU-2026-0002", "VU-2026-0003", "VU-2026-0004",
                                                     "VU-2026-0001"]  # the appeal is on K1's decision
    k1 = rows[0]
    assert k1["numri_protokollit"] == "13/31551/26" and k1["parashtruesi"] == "Arben Krasniqi1"
    assert k1["pershkrimi"] == "Ndriçimi publik nuk funksionon në rrugën Dëshmorët."  # the AI summary
    assert k1["afati_dite"] == 7 and k1["lloji_parashtreses"]["emri"] == "Afat 7 ditë"
    assert k1["rezultati"] == "miratuar" and k1["data_perfundimit"] == "2026-10-06"
    assert k1["kohezgjatja_dite"] == 5 and k1["brenda_afatit"] is True
    assert k1["zyrtari"]["mbiemri"] == "Drejtor" and k1["numri_references_dokumentit"] == "VND-01"
    assert rows[1]["kohezgjatja_dite"] == 11 and rows[1]["brenda_afatit"] is False
    assert len(rows[1]["pershkrimi"]) == 120 and rows[1]["pershkrimi"].endswith("…")  # the citizen's text, cut
    assert rows[3]["rezultati"] == "ne_proces" and rows[3]["brenda_afatit"] is None
    assert rows[3]["dite_mbetur"] is not None
    assert rows[4]["burimi"] == "ankese" and rows[4]["rezultati"] == "pezulluar"

    summary = data["permbledhje"]
    assert summary["sipas_rezultatit"] == {"miratuar": 1, "refuzuar": 1, "hedhur_poshte": 1, "pezulluar": 1,
                                           "ne_proces": 1}
    assert summary["mesatarja_vendosjes"] == 12.3  # (5 + 11 + 28 + 5) / 4 = 12.25, rounded like Excel
    categories = {c["afati"]: c for c in summary["sipas_afatit"]}
    assert categories[7] == {"afati": 7, "lende": 2, "dite": 16, "jashte_afatit": 1}
    assert categories[30] == {"afati": 30, "lende": 2, "dite": 33, "jashte_afatit": 0}
    assert categories[45]["lende"] == 0
    assert summary["totali"] == {"lende": 5, "te_shqyrtuara": 4, "dite": 49, "jashte_afatit": 1}
    assert summary["brenda_afatit"] == 3
    assert summary["sipas_llojit"] == {"kerkese": 3, "ankese": 2}


def test_register_filters(client, db, director, october):
    h = headers(client, director)

    def numbers(**params):
        return [(r["burimi"], r["numri_gjurmimit"]) for r in
                client.get("/evidenca", headers=h, params={**OCTOBER, **params}).json()["rreshtat"]]

    assert numbers(lloji=type_id(db, "Afat 7 ditë")) == [("kerkese", "VU-2026-0001"), ("kerkese", "VU-2026-0002")]
    assert numbers(statusi="ne_proces") == [("kerkese", "VU-2026-0004")]
    assert numbers(brenda_afatit="jo") == [("kerkese", "VU-2026-0002")]
    assert numbers(brenda_afatit="po") == [("kerkese", "VU-2026-0001"), ("kerkese", "VU-2026-0003"),
                                           ("ankese", "VU-2026-0001")]
    every = client.get("/evidenca", headers=h).json()["rreshtat"]
    assert len(every) == 6 and "VU-2026-0005" not in {r["numri_gjurmimit"] for r in every}  # no period; no cancelled
    assert client.get("/evidenca", headers=h, params={"statusi": "x"}).status_code == 422


# --- recording a decision / editing a case -------------------------------------------------------------------

def test_recording_a_decision_closes_the_case(client, db, director, october):
    h = headers(client, director)
    k4 = october["k4"]
    assert client.patch(f"/evidenca/kerkese/{k4}", headers=h, json={"rezultati": "miratuar"}).json()["code"] == \
        "end_required"
    response = client.patch(f"/evidenca/kerkese/{k4}", headers=h, json={
        "rezultati": "miratuar", "data_perfundimit": "2026-11-20", "numri_protokollit": "13/40000/26",
        "numri_references_dokumentit": "VND-44"})
    assert response.status_code == 200, response.text
    row = response.json()
    assert row["rezultati"] == "miratuar" and row["status"] == "mbyllur"
    assert row["kohezgjatja_dite"] == 41 and row["brenda_afatit"] is True  # deadline 24.11
    assert row["zyrtari"]["id"] == director.id and row["numri_protokollit"] == "13/40000/26"
    db.expire_all()
    audit = db.scalar(select(AuditLog).where(AuditLog.veprimi == "evidenca_ndryshuar"))
    assert audit.kerkesa_id == k4 and audit.perdoruesi_id == director.id
    assert audit.vlera_vjeter["status"] == "caktuar" and audit.vlera_re["status"] == "mbyllur"


def test_suspending_does_not_close_and_reopening_restores_the_status(client, db, director, october, make_user):
    h = headers(client, director)
    inspector = make_user("inspektor")
    case = make_case(db, "VU-2026-0010", date(2026, 11, 2), 7, inspector=inspector.id)
    suspended = client.patch(f"/evidenca/kerkese/{case.id}", headers=h,
                             json={"rezultati": "pezulluar", "data_perfundimit": "2026-11-05"}).json()
    assert suspended["status"] == "caktuar" and suspended["rezultati"] == "pezulluar"
    closed = client.patch(f"/evidenca/kerkese/{case.id}", headers=h, json={"rezultati": "refuzuar"}).json()
    assert closed["status"] == "mbyllur" and closed["data_perfundimit"] == "2026-11-05"
    reopened = client.patch(f"/evidenca/kerkese/{case.id}", headers=h, json={"rezultati": "ne_proces"}).json()
    assert reopened["status"] == "caktuar" and reopened["data_perfundimit"] is None and reopened["zyrtari"] is None
    db.add(Procesverbal(kerkesa_id=case.id, numri_serik="PV-2026-9999", status="perfunduar"))
    db.commit()
    client.patch(f"/evidenca/kerkese/{case.id}", headers=h, json={"rezultati": "miratuar", "data_perfundimit": "2026-11-06"})
    again = client.patch(f"/evidenca/kerkese/{case.id}", headers=h, json={"rezultati": "ne_proces"}).json()
    assert again["status"] == "procesverbal"  # a confirmed procesverbal exists


@pytest.mark.parametrize("payload, code", [
    ({"rezultati": "miratuar", "data_perfundimit": "2026-10-09"}, "end_invalid"),   # before the start (10.10)
    ({"rezultati": "miratuar", "data_perfundimit": "2099-01-01"}, "end_invalid"),   # in the future
    ({"data_fillimit": "2099-01-01"}, "start_invalid"),
    ({"zyrtari_vendosi_id": 99999, "rezultati": "miratuar", "data_perfundimit": "2026-11-01"}, "officer_invalid"),
])
def test_invalid_decisions(client, director, october, payload, code):
    response = client.patch(f"/evidenca/kerkese/{october['k4']}", headers=headers(client, director), json=payload)
    assert response.status_code == 422 and response.json()["code"] == code


def test_type_days_protocol_and_cancelled(client, db, director, october):
    h = headers(client, director)
    k4 = october["k4"]
    fifteen = type_id(db, "Afat 15 ditë")
    assert client.patch(f"/evidenca/kerkese/{k4}", headers=h,
                        json={"lloji_parashtreses_id": fifteen}).json()["afati_dite"] == 15
    row = client.patch(f"/evidenca/kerkese/{k4}", headers=h, json={"lloji_parashtreses_id": fifteen, "afati_dite": 20}).json()
    assert row["afati_dite"] == 20 and row["lloji_parashtreses"]["id"] == fifteen  # the days stay editable per case
    taken = client.patch(f"/evidenca/kerkese/{k4}", headers=h, json={"numri_protokollit": "13/31551/26"})
    assert taken.status_code == 409 and taken.json()["code"] == "protocol_taken"
    db.get(LlojParashtrese, fifteen).aktiv = False
    db.commit()
    assert client.patch(f"/evidenca/kerkese/{k4}", headers=h,
                        json={"lloji_parashtreses_id": fifteen}).json()["code"] == "lloji_invalid"
    cancelled = db.scalar(select(Kerkese.id).where(Kerkese.status == "anuluar"))
    assert client.patch(f"/evidenca/kerkese/{cancelled}", headers=h, json={"afati_dite": 9}).json()["code"] == \
        "lenda_cancelled"
    assert client.patch("/evidenca/kerkese/99999", headers=h, json={"afati_dite": 9}).status_code == 404


def test_the_one_time_extension(client, db, director):
    h = headers(client, director)
    start = date.today() - timedelta(days=2)
    case = make_case(db, "VU-2026-0020", start, 7)
    initial = afatet.initial_deadline(start, 7)
    longest = afatet.next_working_day(start + timedelta(days=14))
    too_long = client.patch(f"/evidenca/kerkese/{case.id}", headers=h, json={
        "afat_shtyrje_data": (longest + timedelta(days=1)).isoformat(), "afat_shtyrje_arsye": "Ekspertizë"})
    assert too_long.status_code == 422 and too_long.json()["code"] == "extension_range"
    assert too_long.json()["afati_maksimal"] == longest.isoformat()
    ok = client.patch(f"/evidenca/kerkese/{case.id}", headers=h, json={
        "afat_shtyrje_data": longest.isoformat(), "afat_shtyrje_arsye": "Nevojitet ekspertizë teknike"})
    assert ok.status_code == 200, ok.text
    assert ok.json()["afati_fillestar"] == initial.isoformat() and ok.json()["afati_efektiv"] == longest.isoformat()
    twice = client.patch(f"/evidenca/kerkese/{case.id}", headers=h, json={
        "afat_shtyrje_data": longest.isoformat(), "afat_shtyrje_arsye": "Sërish"})
    assert twice.status_code == 409 and twice.json()["code"] == "extension_twice"

    late = make_case(db, "VU-2026-0021", date.today() - timedelta(days=40), 7)
    response = client.patch(f"/evidenca/kerkese/{late.id}", headers=h, json={
        "afat_shtyrje_data": date.today().isoformat(), "afat_shtyrje_arsye": "Vonë"})
    assert response.json()["code"] == "extension_late"


def test_editing_an_appeal_row(client, db, director, october):
    h = headers(client, director)
    row = client.patch(f"/evidenca/ankese/{october['appeal']}", headers=h,
                       json={"rezultati": "refuzuar", "numri_protokollit": "13/50000/26"}).json()
    assert row["burimi"] == "ankese" and row["rezultati"] == "refuzuar" and row["numri_protokollit"] == "13/50000/26"
    assert row["data_perfundimit"] == "2026-10-25"
    db.expire_all()
    audit = db.scalar(select(AuditLog).where(AuditLog.entiteti == "ankese"))
    assert audit.kerkesa_id == october["k1"]


def test_officers_are_directors_and_admins(client, make_user, director):
    make_user("admin")
    make_user("inspektor")
    officers = client.get("/evidenca/zyrtaret", headers=headers(client, director)).json()
    assert sorted(o["role"] for o in officers) == ["admin", "drejtor"]


# --- the statistical report ----------------------------------------------------------------------------------

def test_report_matches_the_register(client, director, october):
    h = headers(client, director)
    report = client.get("/raporti", headers=h, params=OCTOBER).json()
    summary = client.get("/evidenca", headers=h, params=OCTOBER).json()["permbledhje"]
    assert report["periudha"] == {"nga": "2026-10-01", "deri": "2026-10-31"}
    assert (report["te_drejtuara"], report["te_shqyrtuara"], report["brenda_afatit"]) == (5, 4, 3)
    assert report["sipas_afatit"] == summary["sipas_afatit"] and report["totali"] == summary["totali"]
    september = client.get("/raporti", headers=h, params={"nga": "2026-09-01", "deri": "2026-09-30"}).json()
    assert (september["te_drejtuara"], september["te_shqyrtuara"], september["brenda_afatit"]) == (1, 1, 1)
    assert next(c for c in september["sipas_afatit"] if c["afati"] == 15) == {
        "afati": 15, "lende": 1, "dite": 10, "jashte_afatit": 0}


# --- exports -------------------------------------------------------------------------------------------------

def pdf_text(content):
    return "\n".join(page.extract_text() for page in PdfReader(BytesIO(content)).pages)


def cells(sheet):
    return [[c for c in row] for row in sheet.iter_rows(values_only=True)]


def test_register_exports(client, director, october):
    h = headers(client, director)
    pdf = client.get("/evidenca/eksport.pdf", headers=h, params=OCTOBER)
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
    assert 'filename="evidenca_2026-10-01_2026-10-31.pdf"' in pdf.headers["content-disposition"]
    text = pdf_text(pdf.content)
    assert "Evidenca e lëndëve" in text and "13/31551/26" in text and "Hedhur poshtë" in text
    assert "Mesatarja e vendosjes" in text and "Gjithsej" in text

    xlsx = client.get("/evidenca/eksport.xlsx", headers=h, params=OCTOBER)
    assert xlsx.status_code == 200
    book = load_workbook(BytesIO(xlsx.content))
    rows = cells(book["Evidenca"])
    assert rows[0][0] == "Evidenca e lëndëve" and rows[3][1] == "Nr. i protokollit"
    assert rows[4][1] == "13/31551/26" and rows[4][8] == 5 and rows[4][9] == "Po"
    assert len([r for r in rows[4:] if r[0]]) == 5
    summary = {r[0]: r[1:] for r in cells(book["Përmbledhje"]) if r[0]}
    assert summary["Miratuara"][0] == 1 and summary["Brenda afatit"][0] == 3 and summary["Kërkesa"][0] == 3
    assert summary["7 ditë"][:3] == [2, 16, 1] and summary["Gjithsej"][:3] == [4, 49, 1]


def test_report_exports(client, director, october):
    h = headers(client, director)
    text = pdf_text(client.get("/raporti/eksport.pdf", headers=h, params=OCTOBER).content)
    assert "Raporti statistikor" in text and "01.10.2026 – 31.10.2026" in text
    assert "Lëndë të shqyrtuara brenda afatit ligjor" in text
    assert "Më" in text and "Nr. protokollit" in text and "Nënshkrimi" in text
    book = load_workbook(BytesIO(client.get("/raporti/eksport.xlsx", headers=h, params=OCTOBER).content))
    values = {r[0]: r[1:] for r in cells(book["Raporti"]) if r[0]}
    assert values["Lëndë të drejtuara"][0] == 5 and values["Lëndë të shqyrtuara"][0] == 4
    assert values["Lëndë të shqyrtuara brenda afatit ligjor"][0] == 3
    assert values["30 ditë"][:3] == [2, 33, 0] and values["Gjithsej"][:3] == [4, 49, 1]
    assert any(str(k).startswith("Nënshkrimi") or "Nënshkrimi" in str(v) for k, v in values.items())


# --- deadline alerts -----------------------------------------------------------------------------------------

TODAY = date(2026, 11, 10)  # a Tuesday


@pytest.fixture
def alert_cases(db, make_user):
    inspector = make_user("inspektor")
    director = make_user("drejtor")
    overdue = make_case(db, "VU-2026-0031", date(2026, 11, 2), 7, inspector=inspector.id)   # deadline 09.11 → -1
    near = make_case(db, "VU-2026-0032", date(2026, 11, 5), 7, inspector=inspector.id)      # deadline 12.11 → 2
    make_case(db, "VU-2026-0033", date(2026, 11, 9), 7, inspector=inspector.id)             # deadline 16.11 → 6
    make_case(db, "VU-2026-0034", date(2026, 11, 2), 7, rezultati="miratuar", end=date(2026, 11, 5),
              status="mbyllur")
    make_case(db, "VU-2026-0035", date(2026, 11, 2), 7, status="anuluar")
    make_case(db, "VU-2026-0036", date(2026, 11, 2), 7)  # overdue, no inspector yet
    return {"inspector": inspector, "director": director, "overdue": overdue.id, "near": near.id}


def test_near_and_overdue_detection(db, alert_cases, monkeypatch):
    monkeypatch.setattr(config, "AFAT_PARALAJMERIM_DITE", 2)
    found = [(case.numri_gjurmimit, info["gjendja_afatit"], info["dite_mbetur"])
             for case, info in afatet.alerts(db, TODAY)]
    assert found == [("VU-2026-0031", "kaluar", -1), ("VU-2026-0036", "kaluar", -1), ("VU-2026-0032", "afer", 2)]


def test_daily_notifications_once_per_day(client, db, alert_cases, monkeypatch):
    monkeypatch.setattr(config, "AFAT_PARALAJMERIM_DITE", 2)
    assert afatet.send_daily_alerts(db, TODAY) == (2, 1)
    rows = db.scalars(select(Njoftim).order_by(Njoftim.id)).all()
    by_code = {r.kodi: r for r in rows}
    assert by_code["afat_kaluar"].perdoruesi_id == alert_cases["inspector"].id
    assert by_code["afat_kaluar"].kerkesa_id == alert_cases["overdue"] and by_code["afat_kaluar"].parametrat == {"dite": 1}
    assert by_code["afat_afer"].kerkesa_id == alert_cases["near"] and by_code["afat_afer"].parametrat == {"dite": 2}
    assert all(r.lloji == "afat" for r in rows)
    summary = by_code["afat_permbledhje"]
    assert summary.perdoruesi_id == alert_cases["director"].id and summary.kerkesa_id is None
    assert summary.parametrat == {"afer": 1, "kaluar": 2}
    assert afatet.send_daily_alerts(db, TODAY) == (0, 0)  # never twice the same day
    assert afatet.send_daily_alerts(db, TODAY + timedelta(days=1)) == (2, 1)  # 11.11: -2 and 1 day

    notes = client.get("/njoftimet", headers=headers(client, alert_cases["inspector"])).json()
    assert {"kodi": "afat_kaluar", "parametrat": {"dite": 1}} in [
        {"kodi": n["kodi"], "parametrat": n["parametrat"]} for n in notes]


def test_dashboard_alerts_endpoint(client, db, make_user, monkeypatch):
    monkeypatch.setattr(config, "AFAT_PARALAJMERIM_DITE", 5)
    inspector = make_user("inspektor")
    director = make_user("drejtor")
    make_case(db, "VU-2026-0041", date.today() - timedelta(days=60), 7, inspector=inspector.id)  # long overdue
    make_case(db, "VU-2026-0042", date.today() - timedelta(days=7), 7, inspector=inspector.id)   # due about now
    make_case(db, "VU-2026-0043", date.today(), 45)                                               # plenty of time
    data = client.get("/afatet/paralajmerime", headers=headers(client, director)).json()
    assert data["prag_dite"] == 5
    assert [c["numri_gjurmimit"] for c in data["kaluar"]] == ["VU-2026-0041"]
    assert data["kaluar"][0]["dite_mbetur"] < 0 and data["kaluar"][0]["inspektori"]["id"] == inspector.id
    assert [c["numri_gjurmimit"] for c in data["afer"]] == ["VU-2026-0042"]


def test_the_alert_loop_is_off_in_tests():
    assert config.AFAT_NJOFTIME_AKTIVE is False


# --- access --------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("method, path", [
    ("get", "/evidenca"), ("get", "/evidenca/eksport.pdf"), ("get", "/evidenca/eksport.xlsx"),
    ("get", "/evidenca/zyrtaret"), ("patch", "/evidenca/kerkese/1"), ("get", "/raporti"),
    ("get", "/raporti/eksport.pdf"), ("get", "/raporti/eksport.xlsx"), ("get", "/afatet/paralajmerime"),
])
def test_the_inspector_is_refused(client, make_user, method, path):
    h = headers(client, make_user("inspektor"))
    kwargs = {"json": {"afati_dite": 9}} if method == "patch" else {}
    assert getattr(client, method)(path, headers=h, **kwargs).status_code == 403
    assert getattr(client, method)(path, **kwargs).status_code == 401


def test_admin_has_access(client, make_user, october):
    h = headers(client, make_user("admin"))
    assert client.get("/evidenca", headers=h, params=OCTOBER).json()["permbledhje"]["totali"]["lende"] == 5
    assert client.get("/raporti", headers=h, params=OCTOBER).json()["te_drejtuara"] == 5
    assert client.patch(f"/evidenca/kerkese/{october['k4']}", headers=h, json={"afati_dite": 30}).status_code == 200

