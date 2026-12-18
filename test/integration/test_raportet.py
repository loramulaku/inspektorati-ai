"""Integration tests (STEP 30): the inspectors' work reports — weekly, six-month, annual, the
director's consolidated report — on the real API and the MySQL test database.

The procesverbals are written straight into the database (date, team, type, findings, measure),
so each test sets exactly the facts it checks. Gemini is never called: AI_ENABLED=false gives the
template text; the AI tests replace app.ai.raporti.generate with a fake.
"""

import itertools
from datetime import date, datetime
from io import BytesIO

import pytest
from pypdf import PdfReader
from sqlalchemy import select

from app.ai import raporti as ai
from app.core import config
from app.db.models import (
    AuditLog,
    Kategori,
    Kerkese,
    KerkesaInspektor,
    LlojInspektimi,
    MaseShkallezimi,
    Njoftim,
    Procesverbal,
    ProcesverbalInspektor,
    Pushim,
    Raport,
    RaportRresht,
)
from app.services import raportet as service
from helpers import PASSWORD

MONDAY = date(2026, 11, 23)  # the week of the template: 23.11.2026 – 27.11.2026
SERIAL = itertools.count(1)


# --- the facts --------------------------------------------------------------------------------------------------

@pytest.fixture
def people(db, make_user):
    director = make_user("drejtor")
    director.emri, director.mbiemri = "Remzi", "Ahmeti"
    first, second = make_user("inspektor"), make_user("inspektor")
    first.emri, first.mbiemri = "Vjollca", "Mulaku"
    second.emri, second.mbiemri = "Driton", "Hoxha"
    for user in (director, first, second):
        user.created_at = datetime(2026, 1, 1)
    admin = make_user("admin")
    db.commit()
    return {"director": director, "first": first, "second": second, "admin": admin}


@pytest.fixture
def headers(client, people):
    def _headers(who):
        response = client.post("/auth/login", json={"email": people[who].email, "password": PASSWORD})
        return {"Authorization": f"Bearer {response.json()['access_token']}"}
    return {who: _headers(who) for who in people}


def kind_id(db, title):
    return db.scalar(select(LlojInspektimi.id).where(LlojInspektimi.titulli == title))


def measure(db, rendi, kerkon_date=False):
    masa = db.scalar(select(MaseShkallezimi).where(MaseShkallezimi.rendi == rendi))
    masa.kerkon_date = kerkon_date
    masa.emri_dates = "Afati për përmirësim" if kerkon_date else None
    db.commit()
    return masa


def make_case(db, inspector, lloji="kerkese", emri="Emine", mbiemri="Morina", anonim=False,
              kategoria="Mbeturina & Pastërti", **fields):
    n = next(SERIAL)
    case = Kerkese(numri_gjurmimit=f"VU-T{n:05d}", teksti_origjinal="Tekst i kërkesës", lloji=lloji,
                   aplikuesi_emri=emri, aplikuesi_mbiemri=mbiemri, aplikuesi_numri_personal="1234567890",
                   aplikuesi_telefoni="044 000 000", deklarata_emri=f"{emri} {mbiemri}", anonim=anonim,
                   status=fields.pop("status", "procesverbal"), inspektori_id=inspector.id,
                   kategori_id=db.scalar(select(Kategori.id).where(Kategori.emri == kategoria)), **fields)
    db.add(case)
    db.flush()
    db.add(KerkesaInspektor(kerkesa_id=case.id, inspektori_id=inspector.id, kryesor=True))
    db.commit()
    return case


def make_pv(db, inspectors, day, case=None, kind="Inspektim sipas ankesës/parashtresës", status="perfunduar",
            gjetjet="Janë hedhur mbeturina buzë rrugës.", subjekti="Fshati Bukosh", adresa=None, masa=None,
            masa_data=None, **case_fields):
    case = case or make_case(db, inspectors[0], **case_fields)
    pv = Procesverbal(kerkesa_id=case.id, inspektori_id=inspectors[0].id, numri_serik=f"PV-T-{next(SERIAL):05d}",
                      status=status, data_fillimit=day, subjekti=subjekti, adresa=adresa,
                      lloji_inspektimit_id=kind_id(db, kind) if kind else None, gjetjet=gjetjet,
                      masa_id=masa.id if masa else None, masa_data=masa_data)
    db.add(pv)
    db.flush()
    for order, person in enumerate(inspectors):
        db.add(ProcesverbalInspektor(procesverbal_id=pv.id, inspektori_id=person.id, renditja=order,
                                     emri_plote=f"{person.emri} {person.mbiemri}", vullnetar=order > 0))
    db.commit()
    return pv


def generate(client, headers, lloji="javor", day=MONDAY, who="first"):
    return client.post("/raportet", headers=headers[who], json={"lloji": lloji, "data": day.isoformat()})


def weekly(client, headers, who="first", day=MONDAY):
    response = generate(client, headers, "javor", day, who)
    assert response.status_code in (200, 201), response.text
    return response.json()["raport"]


def pdf_text(client, headers, raport_id, who="first"):
    response = client.get(f"/raportet/{raport_id}/pdf", headers=headers[who])
    assert response.status_code == 200, response.text
    assert response.headers["content-disposition"].startswith("inline")  # viewed in the app, never downloaded
    return "\n".join(page.extract_text() for page in PdfReader(BytesIO(response.content)).pages)


def in_order(text, labels):
    """Each label is found after the previous one (the printed order)."""
    position = 0
    for label in labels:
        found = text.find(label, position)
        assert found >= 0, f"{label!r} not found after position {position}"
        position = found + len(label)


def audits(db, veprimi):
    db.commit()
    return db.scalars(select(AuditLog).where(AuditLog.veprimi == veprimi).order_by(AuditLog.id)).all()


# --- weekly: the rows ------------------------------------------------------------------------------------------

def test_the_weekly_report_fills_every_column_from_the_procesverbals(client, db, people, headers):
    afat = measure(db, 2, kerkon_date=True)
    first = people["first"]
    make_pv(db, [first], date(2026, 11, 25), masa=afat, masa_data=date(2026, 12, 4), subjekti="Fshati Bukosh",
            gjetjet="Gjatë kontrollit u gjet material ndërtimor buzë rrugës.")
    make_pv(db, [first], date(2026, 11, 23), kind="Inspektim i planifikuar", subjekti="Fshatrat Banjskë, Pasomë",
            anonim=True, status="draft")
    response = generate(client, headers)
    assert response.status_code == 201, response.text
    raport = response.json()["raport"]
    assert raport["periudha_nga"] == "2026-11-23" and raport["periudha_deri"] == "2026-11-27"
    rows = raport["rreshtat"]
    # sorted by date, numbered 1, 2; a draft procesverbal counts too
    assert [(r["nr"], r["data"]) for r in rows] == [(1, "2026-11-23"), (2, "2026-11-25")]
    planned, complaint = rows
    assert planned["subjekti_vendi"] == "Fshatrat Banjskë, Pasomë"  # anonymous: no initials
    assert planned["aktiviteti"] == "Inspektim i planifikuar në terren për kontrollin e pastërtisë dhe të hedhjes së mbeturinave."
    assert planned["hapi_pasues"] == "Vazhdon monitorimi." and "hapi_pasues" in planned["sugjeruar"]
    assert complaint["subjekti_vendi"] == "Fshati Bukosh – pala E.M."
    assert complaint["aktiviteti"] == "Inspektim në terren sipas kërkesës së palës E.M."
    assert complaint["veprimi"].startswith("Gjatë inspektimit u konstatua: Gjatë kontrollit u gjet material")
    assert "urdhër për mënjanimin e parregullsisë" in complaint["veprimi"]
    assert complaint["hapi_pasues"] == ("Urdhëresa mbetet në përcjellje; do të verifikohet në terren zbatimi i saj "
                                        "(afati: 04.12.2026).")
    assert {r["emri_inspektorit"] for r in rows} == {"Vjollca Mulaku"}
    assert audits(db, "raport_krijuar")[0].vlera_re["rreshta"] == 2


def test_generating_again_opens_the_same_report(client, db, people, headers):
    make_pv(db, [people["first"]], MONDAY)
    first = generate(client, headers)
    again = generate(client, headers, day=date(2026, 11, 27))  # any day of the same week
    assert (first.status_code, again.status_code) == (201, 200)
    assert again.json()["krijuar"] is False and again.json()["raport"]["id"] == first.json()["raport"]["id"]
    db.commit()
    assert len(db.scalars(select(Raport)).all()) == 1


def test_the_complainants_full_name_never_appears(client, db, people, headers):
    make_pv(db, [people["first"]], MONDAY, lloji="ankese", emri="Emine", mbiemri="Morina",
            gjetjet="Emine Morina deklaroi se mbeturinat i hedh fqinji. Morina kërkoi largimin e tyre.")
    raport = weekly(client, headers)
    row = raport["rreshtat"][0]
    assert row["subjekti_vendi"].endswith("– pala E.M.")
    assert row["aktiviteti"] == "Inspektim në terren sipas ankesës së palës E.M."
    everything = str(raport) + pdf_text(client, headers, raport["id"])
    assert "Emine" not in everything and "Morina" not in everything


def test_a_reinspection_is_follow_up_of_the_orders_without_initials(client, db, people, headers):
    make_pv(db, [people["first"]], MONDAY, kind="Riinspektim", subjekti="Rruga \"B. Pejani\"")
    row = weekly(client, headers)["rreshtat"][0]
    assert row["aktiviteti"] == "Përcjellje e zbatimit të urdhëresave."
    assert row["subjekti_vendi"] == "Rruga \"B. Pejani\""


def test_only_the_inspectors_own_week_volunteers_included(client, db, people, headers):
    first, second = people["first"], people["second"]
    volunteered = make_pv(db, [second, first], date(2026, 11, 24))  # first joined voluntarily
    make_pv(db, [second], date(2026, 11, 24))  # not on the team
    make_pv(db, [first], date(2026, 11, 30))  # the next week
    make_pv(db, [first], date(2026, 11, 20))  # the week before
    rows = weekly(client, headers)["rreshtat"]
    assert [r["procesverbal_id"] for r in rows] == [volunteered.id]


def test_weekend_work_goes_into_that_weeks_report_and_extends_the_period(client, db, people, headers):
    """A procesverbal dated Saturday or Sunday is not lost: it is in the week's report, sorted by date,
    and the period line runs to the last day with a row (Friday otherwise, as in the template)."""
    make_pv(db, [people["first"]], date(2026, 11, 29))  # Sunday
    make_pv(db, [people["first"]], date(2026, 11, 26))
    raport = weekly(client, headers)
    assert [r["data"] for r in raport["rreshtat"]] == ["2026-11-26", "2026-11-29"]
    assert raport["periudha_deri"] == "2026-11-27" and raport["periudha_deri_shfaqur"] == "2026-11-29"
    assert "Nga 23.11.2026 deri më 29.11.2026" in pdf_text(client, headers, raport["id"])
    # a week without weekend rows keeps Monday – Friday
    make_pv(db, [people["first"]], date(2026, 12, 2))
    other = weekly(client, headers, day=date(2026, 12, 2))
    assert other["periudha_deri_shfaqur"] == "2026-12-04"
    assert "Nga 30.11.2026 deri më 04.12.2026" in pdf_text(client, headers, other["id"])


# --- weekly: manual rows, editing, refresh -----------------------------------------------------------------------

def test_manual_rows_and_the_administrative_work_button(client, db, people, headers):
    raport = weekly(client, headers)
    url = f"/raportet/{raport['id']}/rreshtat"
    response = client.post(url, headers=headers["first"], json={"data": "2026-11-27", "aktiviteti_lloji": "administrative"})
    assert response.status_code == 201, response.text
    row = response.json()["rreshtat"][0]
    assert (row["subjekti_vendi"], row["aktiviteti"], row["veprimi"]) == (
        "—", "Punë administrative.", "Kam kryer punë administrative në zyrë.")
    assert row["manual"] and row["emri_inspektorit"] == "Vjollca Mulaku"
    response = client.post(url, headers=headers["first"], json={
        "data": "2026-11-24", "aktiviteti_lloji": "monitorim", "subjekti_vendi": "Tregu, afër QKMF-së",
        "veprimi": "Është ndërmarrë veprimi i largimit të shitësve ambulantë.", "hapi_pasues": "Monitorim i vazhdueshëm."})
    rows = response.json()["rreshtat"]
    assert [(r["nr"], r["aktiviteti"]) for r in rows] == [(1, "Monitorim."), (2, "Punë administrative.")]
    response = client.post(url, headers=headers["first"], json={"data": "2026-11-24", "aktiviteti_lloji": "tjeter",
                                                                "aktiviteti": "Takim me banorët e lagjes."})
    assert response.json()["rreshtat"][1]["aktiviteti"] == "Takim me banorët e lagjes."
    # a date outside the week, an unknown type
    assert client.post(url, headers=headers["first"], json={"data": "2026-12-01", "aktiviteti_lloji": "monitorim"}
                       ).json()["code"] == "report_row_date"
    assert client.post(url, headers=headers["first"], json={"data": "2026-11-24", "aktiviteti_lloji": "pushim"}
                       ).status_code == 422
    # a manual row may be removed; audited
    response = client.delete(f"{url}/{rows[0]['id']}", headers=headers["first"])
    assert response.status_code == 200 and len(response.json()["rreshtat"]) == 2
    assert audits(db, "raport_rresht_hequr")[0].vlera_vjeter["aktiviteti"] == "Monitorim."


def test_a_system_row_cannot_be_deleted_and_keeps_its_date(client, db, people, headers):
    make_pv(db, [people["first"]], MONDAY)
    raport = weekly(client, headers)
    row = raport["rreshtat"][0]
    url = f"/raportet/{raport['id']}/rreshtat/{row['id']}"
    assert client.delete(url, headers=headers["first"]).json()["code"] == "report_row_system"
    assert client.patch(url, headers=headers["first"], json={"data": "2026-11-24"}).json()["code"] == "report_row_date"


def test_refresh_brings_new_activities_and_keeps_every_edited_cell(client, db, people, headers):
    first = people["first"]
    kept = make_pv(db, [first], MONDAY, gjetjet="Mbeturina në trotuar.")
    leaving = make_pv(db, [first], date(2026, 11, 24))
    edited_leaving = make_pv(db, [first], date(2026, 11, 25))
    raport = weekly(client, headers)
    rows = {r["procesverbal_id"]: r for r in raport["rreshtat"]}
    url = f"/raportet/{raport['id']}/rreshtat"
    client.patch(f"{url}/{rows[kept.id]['id']}", headers=headers["first"], json={"veprimi": "Teksti im."})
    client.patch(f"{url}/{rows[edited_leaving.id]['id']}", headers=headers["first"], json={"hapi_pasues": "Afati im."})

    # meanwhile: a new procesverbal, new facts on the kept one, two procesverbals moved to another week
    added = make_pv(db, [first], date(2026, 11, 26))
    for pv, day in ((kept, None), (leaving, date(2026, 12, 2)), (edited_leaving, date(2026, 12, 2))):
        pv = db.get(Procesverbal, pv.id)
        if day:
            pv.data_fillimit = day
        else:
            pv.subjekti, pv.gjetjet = "Lagjja e Re", "Kontejnerë të mbushur."
    db.commit()

    response = client.post(f"/raportet/{raport['id']}/rifresko", headers=headers["first"])
    assert response.status_code == 200, response.text
    assert response.json()["rreshtat"] == {"shtuar": 1, "perditesuar": 1, "hequr": 1}
    rows = {r["procesverbal_id"]: r for r in response.json()["raport"]["rreshtat"]}
    assert set(rows) == {kept.id, added.id, edited_leaving.id}  # the edited one stays
    assert rows[kept.id]["veprimi"] == "Teksti im."  # edited: untouched
    assert rows[kept.id]["subjekti_vendi"].startswith("Lagjja e Re")  # not edited: updated from the system
    assert rows[edited_leaving.id]["hapi_pasues"] == "Afati im."
    assert audits(db, "raport_rifreskuar")[0].vlera_re["rreshtat"]["shtuar"] == 1


def test_editing_a_cell_marks_it_and_is_audited(client, db, people, headers):
    make_pv(db, [people["first"]], MONDAY)
    raport = weekly(client, headers)
    row = raport["rreshtat"][0]
    assert set(row["sugjeruar"]) == {"veprimi", "hapi_pasues"} and row["ndryshuar"] == []
    response = client.patch(f"/raportet/{raport['id']}/rreshtat/{row['id']}", headers=headers["first"],
                            json={"hapi_pasues": "Do të verifikohet më 04.12.2026."})
    row = response.json()["rreshtat"][0]
    assert row["ndryshuar"] == ["hapi_pasues"] and row["sugjeruar"] == ["veprimi"]
    assert audits(db, "raport_ruajtur")[0].vlera_re["fushat"] == ["hapi_pasues"]


# --- AI ------------------------------------------------------------------------------------------------------

@pytest.fixture
def fake_ai(monkeypatch):
    """Gemini replaced: records each call and answers from the facts (or as told)."""
    calls = []
    answers = {}

    def fake(kind, task, facts):
        calls.append((kind, facts))
        if "error" in answers:
            raise answers["error"]
        if kind == "javor":
            return {"rreshtat": [{"id": r["id"], "veprimi": answers.get("veprimi", f"AI: veprim më {r['data']}."),
                                  "hapi_pasues": answers.get("hapi_pasues", "AI: vazhdon monitorimi.")}
                                 for r in facts["rreshtat"]]}
        return {"permbledhja": answers.get("permbledhja", "AI: përmbledhje."),
                "aktivitetet": [{"grupi": g["grupi"], "teksti": f"AI: {g['grupi']}."} for g in facts["grupet"]]}

    monkeypatch.setattr(config, "AI_ENABLED", True)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(ai, "generate", fake)
    return {"calls": calls, "answers": answers}


def test_one_ai_call_per_report_and_one_more_only_for_new_rows(client, db, people, headers, fake_ai):
    for day in (MONDAY, date(2026, 11, 24), date(2026, 11, 25)):
        make_pv(db, [people["first"]], day)
    raport = weekly(client, headers)
    assert len(fake_ai["calls"]) == 1 and len(fake_ai["calls"][0][1]["rreshtat"]) == 3  # all rows, one call
    assert raport["rreshtat"][0]["veprimi"] == "AI: veprim më 23.11.2026."
    assert audits(db, "raport_krijuar")[0].eshte_ai
    client.post(f"/raportet/{raport['id']}/rifresko", headers=headers["first"])
    assert len(fake_ai["calls"]) == 1  # nothing new: no call
    make_pv(db, [people["first"]], date(2026, 11, 26))
    client.post(f"/raportet/{raport['id']}/rifresko", headers=headers["first"])
    assert len(fake_ai["calls"]) == 2 and len(fake_ai["calls"][1][1]["rreshtat"]) == 1  # only the new row
    weekly(client, headers)  # opening it again: no call
    assert len(fake_ai["calls"]) == 2


def test_the_ai_gets_only_facts_and_an_invented_number_is_dropped(client, db, people, headers, fake_ai):
    make_pv(db, [people["first"]], MONDAY, gjetjet="Emine Morina tha se mbeturinat janë hedhur natën.")
    fake_ai["answers"]["veprimi"] = "Subjektit iu shqiptua gjobë prej 500 euro."  # 500 is in no fact
    row = weekly(client, headers)["rreshtat"][0]
    facts = fake_ai["calls"][0][1]["rreshtat"][0]
    assert "Emine" not in str(facts) and "Morina" not in str(facts)
    assert row["veprimi"].startswith("Gjatë inspektimit u konstatua:")  # the template text instead
    assert row["hapi_pasues"] == "AI: vazhdon monitorimi."


def test_without_the_ai_or_when_it_fails_the_template_text_is_used(client, db, people, headers, fake_ai):
    from google.api_core.exceptions import ResourceExhausted

    make_pv(db, [people["first"]], MONDAY)
    fake_ai["answers"]["error"] = ResourceExhausted("quota")
    row = weekly(client, headers)["rreshtat"][0]
    assert row["veprimi"].startswith("Gjatë inspektimit u konstatua:") and row["hapi_pasues"] == "Vazhdon monitorimi."
    assert not audits(db, "raport_krijuar")[0].eshte_ai


# --- the workflow -------------------------------------------------------------------------------------------

def test_send_lock_return_with_a_comment_resend_and_accept(client, db, people, headers):
    make_pv(db, [people["first"]], MONDAY)
    raport = weekly(client, headers)
    rid, row_id = raport["id"], raport["rreshtat"][0]["id"]
    sent = client.post(f"/raportet/{rid}/dergo", headers=headers["first"])
    assert sent.status_code == 200 and sent.json()["status"] == "derguar" and not sent.json()["mund_te_ndryshohet"]
    # locked: no edit, no refresh, no new row, not sent twice
    assert client.patch(f"/raportet/{rid}/rreshtat/{row_id}", headers=headers["first"],
                        json={"veprimi": "x"}).json()["code"] == "report_locked"
    assert client.post(f"/raportet/{rid}/rifresko", headers=headers["first"]).status_code == 409
    assert client.post(f"/raportet/{rid}/dergo", headers=headers["first"]).status_code == 409
    db.commit()
    note = db.scalar(select(Njoftim).where(Njoftim.perdoruesi_id == people["director"].id))
    assert note.kodi == "raport_derguar" and note.lloji == "raport" and note.parametrat["raport_id"] == rid

    # returned: a comment is required; the inspector is told why
    assert client.post(f"/raportet/{rid}/kthe", headers=headers["director"], json={"koment": " "}
                       ).json()["code"] == "report_comment_required"
    back = client.post(f"/raportet/{rid}/kthe", headers=headers["director"], json={"koment": "Plotësoni afatin."})
    assert back.json()["status"] == "kthyer" and back.json()["koment_kthimi"] == "Plotësoni afatin."
    db.commit()
    note = db.scalar(select(Njoftim).where(Njoftim.perdoruesi_id == people["first"].id))
    assert note.kodi == "raport_kthyer" and note.shenim == "Plotësoni afatin."
    assert client.post(f"/raportet/{rid}/prano", headers=headers["director"]).json()["code"] == "report_not_sent"

    # edited and sent again, then accepted (who + when)
    assert client.patch(f"/raportet/{rid}/rreshtat/{row_id}", headers=headers["first"],
                        json={"hapi_pasues": "Afati: 04.12.2026."}).status_code == 200
    assert client.post(f"/raportet/{rid}/dergo", headers=headers["first"]).json()["status"] == "derguar"
    accepted = client.post(f"/raportet/{rid}/prano", headers=headers["director"]).json()
    assert accepted["status"] == "pranuar" and accepted["pranuar_nga"] == "Remzi Ahmeti" and accepted["pranuar_at"]
    db.commit()
    assert [a.veprimi for a in db.scalars(select(AuditLog).where(AuditLog.entiteti == "raport").order_by(AuditLog.id))] == [
        "raport_krijuar", "raport_derguar", "raport_kthyer", "raport_ruajtur", "raport_derguar", "raport_pranuar"]


def test_the_directors_name_comes_from_the_system(client, db, people, headers):
    raport = weekly(client, headers)
    assert raport["drejtori"] == "Remzi Ahmeti"
    text = pdf_text(client, headers, raport["id"])
    assert "Emri i drejtorit" in text and "Remzi Ahmeti" in text and "Nënshkrimi" in text


# --- the printed weekly report -----------------------------------------------------------------------------------

def test_the_printed_weekly_report_has_the_template_labels_in_order(client, db, people, headers):
    make_pv(db, [people["first"]], MONDAY)
    raport = weekly(client, headers)
    text = pdf_text(client, headers, raport["id"])
    order = ["DREJTORIA E INSPEKCIONIT", "Raporti javor i punës së inspekcionit", "Periudha e raportimit",
             "Nga 23.11.2026 deri më 27.11.2026", "Nr.", "Data", "Subjekti / vendi", "Aktiviteti / lloji i",
             "Veprimi i ndërmarrë", "Hapi pasues /", "Emri i", "1", "23.11.2026", "Shënime", "Emri i drejtorit",
             "Nënshkrimi"]
    in_order(text, order)


# --- six-month / annual ------------------------------------------------------------------------------------------

def test_six_month_numbers_per_month_match_the_system_data(client, db, people, headers):
    first, second = people["first"], people["second"]
    afat, verejtje = measure(db, 2, kerkon_date=True), measure(db, 1)
    # July: a planned and a complaint inspection (one confirmed with an order whose case is decided)
    decided = make_case(db, first, lloji="ankese", rezultati="miratuar", data_fillimit=date(2026, 7, 1),
                        data_perfundimit=date(2026, 7, 20), status="mbyllur")
    make_pv(db, [first], date(2026, 7, 6), case=decided, masa=afat, masa_data=date(2026, 7, 15))
    make_pv(db, [first], date(2026, 7, 8), kind="Inspektim i planifikuar", status="draft")
    # September: a re-inspection with an order still open, a joint inspection with a warning
    make_pv(db, [first], date(2026, 9, 14), kind="Riinspektim", masa=afat, masa_data=date(2026, 9, 30),
            kategoria="Tregje")
    make_pv(db, [second, first], date(2026, 9, 16), kind="Inspektim i përbashkët", masa=verejtje)
    make_pv(db, [second], date(2026, 9, 17))  # another inspector's: not counted
    make_pv(db, [first], date(2026, 6, 30))  # the first half-year: not counted

    response = generate(client, headers, "gjashtemujor", date(2026, 8, 1))
    assert response.status_code == 201, response.text
    raport = response.json()["raport"]
    assert (raport["periudha_nga"], raport["periudha_deri"]) == ("2026-07-01", "2026-12-31")
    shifrat = raport["shifrat"]
    assert [m["muaji"] for m in shifrat["muajt"]] == [7, 8, 9, 10, 11, 12]
    values = {r["emri"]: (r["vlerat"], r["gjithsej"]) for r in shifrat["rreshtat"]}
    assert values["Gjithsej inspektime"] == ([2, 0, 2, 0, 0, 0], 4)
    assert values["Të planifikuara"] == ([1, 0, 0, 0, 0, 0], 1)
    assert values["Sipas ankesës/parashtresës"] == ([1, 0, 0, 0, 0, 0], 1)
    assert values["Riinspektime"] == ([0, 0, 1, 0, 0, 0], 1)
    assert values["Të përbashkëta"] == ([0, 0, 1, 0, 0, 0], 1)
    assert values["Procesverbale të përfunduara"] == ([1, 0, 2, 0, 0, 0], 3)  # the draft is not
    assert values["Ankesa"] == ([1, 0, 0, 0, 0, 0], 1) and values["Kërkesa"] == ([1, 0, 2, 0, 0, 0], 3)
    assert values["Tregje"] == ([0, 0, 1, 0, 0, 0], 1)
    assert values["Afat"] == ([1, 0, 1, 0, 0, 0], 2) and values["Vërejtje"] == ([0, 0, 1, 0, 0, 0], 1)
    assert values["Të zbatuara (lënda e vendosur)"] == ([1, 0, 0, 0, 0, 0], 1)
    assert values["Në përcjellje"] == ([0, 0, 1, 0, 0, 0], 1)
    assert values["Të vendosura"] == ([1, 0, 0, 0, 0, 0], 1)
    assert values["Brenda afatit ligjor"] == ([1, 0, 0, 0, 0, 0], 1)
    assert "4 inspektime" in raport["permbledhja"]


def test_administrative_days_and_activities_come_from_the_weekly_reports(client, db, people, headers):
    make_pv(db, [people["first"]], MONDAY, kategoria="Tregje")
    week = weekly(client, headers)
    for day in ("2026-11-26", "2026-11-26", "2026-11-27"):
        client.post(f"/raportet/{week['id']}/rreshtat", headers=headers["first"],
                    json={"data": day, "aktiviteti_lloji": "administrative"})
    raport = generate(client, headers, "vjetor", date(2026, 3, 1)).json()["raport"]
    assert len(raport["shifrat"]["muajt"]) == 12
    admin_days = next(r for r in raport["shifrat"]["rreshtat"] if r["kodi"] == "dite_administrative")
    assert admin_days["vlerat"][10] == 2 and admin_days["gjithsej"] == 2  # two different days in November
    groups = {a["grupi"]: a["teksti"] for a in raport["aktivitetet"]}
    assert set(groups) == {"Tregje", "Punë administrative"}
    assert groups["Punë administrative"].startswith("Gjithsej 3 aktivitete")


def test_missing_weekly_reports_are_listed(client, db, people, headers):
    first = people["first"]
    first.created_at = datetime(2026, 11, 2)
    db.add(Pushim(inspektori_id=first.id, lloji="vjetor", data_fillimit=date(2026, 11, 9),
                  data_parashikuar_kthimit=date(2026, 11, 16)))
    db.commit()
    sent = weekly(client, headers, day=date(2026, 11, 2))
    client.post(f"/raportet/{sent['id']}/dergo", headers=headers["first"])
    weekly(client, headers, day=date(2026, 11, 16))  # a draft: not sent
    raport = generate(client, headers, "gjashtemujor", date(2026, 11, 1)).json()["raport"]
    missing = [(m["nga"], m["status"]) for m in raport["mungojne"]]
    # 02.11 sent; 09.11 on leave all week; 16.11 a draft; 23.11 → today: none; weeks before 02.11 before the account
    assert missing[:2] == [("2026-11-16", "draft"), ("2026-11-23", None)]
    assert all(m[0] >= "2026-11-16" for m in missing)


def test_edited_text_parts_survive_a_refresh(client, db, people, headers):
    make_pv(db, [people["first"]], date(2026, 7, 6))
    weekly(client, headers, day=date(2026, 7, 6))  # the source of "Aktivitetet kryesore"
    raport = generate(client, headers, "gjashtemujor", date(2026, 7, 6)).json()["raport"]
    url = f"/raportet/{raport['id']}"
    groups = [{"grupi": a["grupi"], "teksti": "Teksti im."} for a in raport["aktivitetet"]]
    client.patch(url, headers=headers["first"], json={"permbledhja": "Përmbledhja ime.", "aktivitetet": groups,
                                                      "sfidat": "Mungesa e automjetit."})
    make_pv(db, [people["first"]], date(2026, 8, 3))
    refreshed = client.post(f"{url}/rifresko", headers=headers["first"]).json()["raport"]
    assert refreshed["permbledhja"] == "Përmbledhja ime." and refreshed["sfidat"] == "Mungesa e automjetit."
    assert refreshed["aktivitetet"][0]["teksti"] == "Teksti im."
    assert next(r for r in refreshed["shifrat"]["rreshtat"] if r["kodi"] == "inspektime")["gjithsej"] == 2


def test_the_printed_six_month_report_has_its_sections(client, db, people, headers):
    make_pv(db, [people["first"]], date(2026, 7, 6))
    raport = generate(client, headers, "gjashtemujor", date(2026, 7, 6)).json()["raport"]
    text = pdf_text(client, headers, raport["id"])
    order = ["DREJTORIA E INSPEKCIONIT", "Raporti gjashtëmujor i punës së inspekcionit",
             "Nga 01.07.2026 deri më 31.12.2026", "Vjollca Mulaku", "1. Përmbledhje", "2. Pasqyra në shifra", "Kor",
             "Dhj", "Gjithsej", "3. Aktivitetet kryesore", "4. Sfida dhe rekomandime", "Shënime", "Emri i drejtorit",
             "Nënshkrimi", "Data"]
    in_order(text, order)


# --- the director ----------------------------------------------------------------------------------------------

def test_the_directors_overview_lists_every_inspector_with_a_status(client, db, people, headers):
    make_pv(db, [people["first"]], MONDAY)
    raport = weekly(client, headers)
    client.post(f"/raportet/{raport['id']}/dergo", headers=headers["first"])
    response = client.get("/raportet", headers=headers["director"], params={"lloji": "javor", "data": "2026-11-25"})
    assert response.status_code == 200, response.text
    statuses = {i["emri"]: i["statusi"] for i in response.json()["inspektoret"]}
    assert statuses == {"Vjollca Mulaku": "derguar", "Driton Hoxha": "pa_dorezuar"}
    assert client.get("/raportet", headers=headers["admin"], params={"lloji": "javor"}).status_code == 200


def test_the_consolidated_report_has_the_directorate_and_each_inspector(client, db, people, headers):
    first, second = people["first"], people["second"]
    make_pv(db, [first, second], date(2026, 7, 6))  # a joint inspection: once in the total, in both columns
    make_pv(db, [second], date(2026, 8, 3))
    response = client.post("/raportet/drejtoria", headers=headers["director"], json={"lloji": "gjashtemujor",
                                                                                     "data": "2026-07-06"})
    assert response.status_code == 201, response.text
    raport = response.json()["raport"]
    assert raport["konsoliduar"] and raport["inspektori"] is None and raport["mund_te_ndryshohet"]
    total = next(r for r in raport["shifrat"]["rreshtat"] if r["kodi"] == "inspektime")
    assert total["vlerat"][:2] == [1, 1] and total["gjithsej"] == 2
    per = raport["shifrat"]["sipas_inspektorit"]
    names = [i["emri"] for i in per["inspektoret"]]
    row = next(r for r in per["rreshtat"] if r["kodi"] == "inspektime")
    assert dict(zip(names, row["vlerat"])) == {"Vjollca Mulaku": 1, "Driton Hoxha": 2} and row["gjithsej"] == 2
    # only six-month / annual; not sent; inspectors cannot make one
    assert client.post("/raportet/drejtoria", headers=headers["director"], json={"lloji": "javor"}
                       ).json()["code"] == "report_consolidated_type"
    assert client.post(f"/raportet/{raport['id']}/dergo", headers=headers["first"]).status_code == 403
    assert client.post("/raportet/drejtoria", headers=headers["first"], json={"lloji": "vjetor"}).status_code == 403
    text = pdf_text(client, headers, raport["id"], who="director")
    assert "Raporti i konsoliduar" in text and "Sipas inspektorëve" in text and "Driton Hoxha" in text


# --- access -----------------------------------------------------------------------------------------------------

def test_inspectors_see_only_their_own_reports_director_and_admin_all(client, db, people, headers):
    raport = weekly(client, headers)
    rid = raport["id"]
    assert client.get(f"/raportet/{rid}", headers=headers["second"]).status_code == 403
    assert client.get(f"/raportet/{rid}/pdf", headers=headers["second"]).status_code == 403
    assert client.post(f"/raportet/{rid}/rifresko", headers=headers["second"]).status_code == 403
    assert client.get(f"/raportet/{rid}", headers=headers["director"]).status_code == 200
    admin_view = client.get(f"/raportet/{rid}", headers=headers["admin"])
    assert admin_view.status_code == 200 and not admin_view.json()["mund_te_ndryshohet"]
    assert client.patch(f"/raportet/{rid}", headers=headers["admin"], json={"shenime": "x"}).status_code == 403
    assert client.patch(f"/raportet/{rid}", headers=headers["director"], json={"shenime": "x"}).status_code == 403
    assert client.get(f"/raportet/{rid}").status_code == 401
    assert [r["id"] for r in client.get("/raportet/te-mia", headers=headers["first"]).json()] == [rid]
    assert client.get("/raportet/te-mia", headers=headers["second"]).json() == []
    assert client.get("/raportet/999999", headers=headers["director"]).status_code == 404


def test_the_buttons_say_when_it_is_time(client, db, people, headers):
    first = people["first"]
    # Thursday 26.11: the weekly window has not started → the previous week, still due (not sent)
    buttons = {b["lloji"]: b for b in service.buttons(db, first, today=date(2026, 11, 26))}
    assert (buttons["javor"]["periudha_nga"], buttons["javor"]["eshte_koha"]) == (date(2026, 11, 16), True)
    assert buttons["javor"]["ka_perfunduar"]
    # Friday 27.11: this week, before it ends
    friday = {b["lloji"]: b for b in service.buttons(db, first, today=date(2026, 11, 27))}
    assert (friday["javor"]["periudha_nga"], friday["javor"]["eshte_koha"], friday["javor"]["ka_perfunduar"]) == (
        MONDAY, True, False)
    # once this week's report is sent: still the current week, no longer highlighted
    raport = weekly(client, headers)
    client.post(f"/raportet/{raport['id']}/dergo", headers=headers["first"])
    db.commit()
    friday = {b["lloji"]: b for b in service.buttons(db, first, today=date(2026, 11, 27))}
    assert friday["javor"]["eshte_koha"] is False and friday["javor"]["raport"]["status"] == "derguar"
    # the six-month / annual reports: from the last 5 working days of December (24.12 … 31.12, 25.12 a holiday)
    december = {b["lloji"]: b for b in service.buttons(db, first, today=date(2026, 12, 23))}
    assert december["gjashtemujor"]["periudha_nga"] == date(2026, 1, 1)  # still the first half, not sent
    assert december["vjetor"]["periudha_nga"] == date(2025, 1, 1)  # last year's, never sent
    assert client.get("/raportet/statusi", headers=headers["first"]).status_code == 200
    assert client.get("/raportet/statusi", headers=headers["director"]).status_code == 403


# --- reminders --------------------------------------------------------------------------------------------------

def test_reminders_on_the_due_day_once_and_only_when_not_sent(client, db, people, headers, monkeypatch):
    monkeypatch.setattr(config, "RAPORT_KUJTESE_JAVOR", "12:00")
    friday = date(2026, 11, 27)
    assert service.send_report_reminders(db, datetime(2026, 11, 26, 13, 0)) == 0  # Thursday: not the due day
    assert service.send_report_reminders(db, datetime.combine(friday, datetime.min.time().replace(hour=11))) == 0
    raport = weekly(client, headers, who="second")
    client.post(f"/raportet/{raport['id']}/dergo", headers=headers["second"])  # second has sent it
    db.commit()
    assert service.send_report_reminders(db, datetime(2026, 11, 27, 12, 5)) == 1  # only the first inspector
    assert service.send_report_reminders(db, datetime(2026, 11, 27, 16, 0)) == 0  # never twice
    db.commit()
    note = db.scalar(select(Njoftim).where(Njoftim.kodi == "raport_kujtese_javor"))
    assert note.perdoruesi_id == people["first"].id and note.lloji == "raport"
    assert note.parametrat["nga"] == "23.11.2026" and note.parametrat["deri"] == "27.11.2026"
    # a holiday Friday: the reminder comes on Thursday (Christmas, 25.12.2026)
    assert service.send_report_reminders(db, datetime(2026, 12, 24, 12, 30)) == 2
