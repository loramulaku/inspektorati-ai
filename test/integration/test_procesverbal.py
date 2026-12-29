"""Integration tests (STEP 20, parts 2 + 4; STEP 24): the procesverbal draft workflow.

Defaults pulled from the case (subject, address, team, card numbers, contact,
type, measure) and the AI suggestion of the inspected object; autosave; legal bases;
confirm (locks it, sets data_perfundimit, moves the case on, generates the PDF); reopen;
access. STEP 24: the findings are never prefilled, the procesverbal never searches the legal
index (the articles are confirmed on the request), and there is no penalty field.
"""

from datetime import date
from io import BytesIO

import pytest
from pypdf import PdfReader
from sqlalchemy import select

from app.core import config
from app.db.models import (
    Attachment,
    AuditLog,
    Kategori,
    Kerkese,
    Lokacion,
    KerkeseAI,
    ArsyeDevijimi,
    LlojInspektimi,
    MaseShkallezimi,
    Perdorues,
    Procesverbal,
    Subjekt,
    TitullPozite,
)
from app.services import procesverbal as service
from app.ai import rag
from app.ai.catalog import load_catalog
from helpers import PASSWORD

FORM = {
    "lloji": "ankese", "emri": "Arben", "mbiemri": "Krasniqi", "numri_personal": "1234567890",
    "telefoni": "+383 44 123 456", "lokacioni": "Rruga Dëshmorët",
    "pershkrimi": "Gjysma e llambave në rrugën tonë janë të djegura prej një muaji.", "deklarata_pranuar": "true",
}
SUMMARY = "Mosfunksionimi i ndriçimit publik në rrugën Dëshmorët."
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def _headers(client, email):
    token = client.post("/auth/login", json={"email": email, "password": PASSWORD}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _new_case(client, db, director_headers, inspector_id, ai=True, **form):
    assert client.post("/kerkesa", data={**FORM, **form}).status_code == 201
    db.commit()
    kerkesa_id = db.scalar(select(Kerkese.id).order_by(Kerkese.id.desc()))
    kerkese = db.get(Kerkese, kerkesa_id)
    kerkese.kategori_id = db.scalar(select(Kategori.id).where(Kategori.emri == "Ndriçim publik"))
    kerkese.shkallezim_nivel = 2
    if ai:
        db.add(KerkeseAI(kerkesa_id=kerkesa_id, kategoria_propozuar="Ndriçim publik", subjekti_nxjerre="Ndriçimi publik",
                         lokacioni_nxjerre="Rruga Dëshmorët", besueshmeria=0.9, permbledhja=SUMMARY))
    db.commit()
    response = client.post(f"/kerkesa/{kerkesa_id}/cakto", headers=director_headers, json={"inspektori_id": inspector_id})
    assert response.status_code == 200, response.text
    return kerkesa_id


def make_draft(client, db, make_user, director_headers):
    """A draft procesverbal on a fresh case (used by other test files too); returns its id."""
    inspector = make_user("inspektor")
    kerkesa_id = _new_case(client, db, director_headers, inspector.id, ai=False)
    response = client.post(f"/kerkesa/{kerkesa_id}/procesverbal", headers=_headers(client, inspector.email))
    assert response.status_code == 201, response.text
    return response.json()["id"]


@pytest.fixture
def team(client, db, make_user):
    """A director, the primary inspector (with card number + phone), a second team member and an outsider."""
    director = make_user("drejtor")
    first, second, outsider = make_user("inspektor"), make_user("inspektor"), make_user("inspektor")
    for user, card, phone, name in ((first, "K-1001", "+383 44 100 100", "Blerim"), (second, "K-2002", None, "Drita"),
                                    (outsider, None, None, "Fatos")):
        user.nr_karteles, user.telefoni, user.emri = card, phone, name
    db.commit()
    people = {"director": director, "first": first, "second": second, "outsider": outsider}
    headers = {name: _headers(client, user.email) for name, user in people.items()}
    kerkesa_id = _new_case(client, db, headers["director"], first.id)
    assert client.post(f"/kerkesa/{kerkesa_id}/ekipi", headers=headers["director"],
                       json={"inspektori_id": second.id}).status_code == 200
    return {"people": people, "headers": headers, "kerkesa_id": kerkesa_id}


def create(client, team, who="first"):
    return client.post(f"/kerkesa/{team['kerkesa_id']}/procesverbal", headers=team["headers"][who])


@pytest.fixture
def pv(client, team):
    response = create(client, team)
    assert response.status_code == 201, response.text
    return response.json()


def patch(client, team, pv_id, who="first", **body):
    return client.patch(f"/procesverbal/{pv_id}", headers=team["headers"][who], json=body)


def complete(client, team, pv_id):
    response = patch(client, team, pv_id, ora_fillimit="09:30", ora_perfundimit="11:15",
                     gjetjet="Llambat e djegura në gjysmën e rrugës.")
    assert response.status_code == 200, response.text
    return response.json()


def audits(db, veprimi):
    db.commit()
    return db.scalars(select(AuditLog).where(AuditLog.veprimi == veprimi).order_by(AuditLog.id)).all()


# --- creation & defaults ------------------------------------------------------------------------------

def test_create_fills_every_default_it_can(client, db, team, pv):
    first, second = team["people"]["first"], team["people"]["second"]
    assert pv["numri_serik"] == f"PV-{date.today().year}-0001" and pv["status"] == "draft"
    assert pv["data_fillimit"] == date.today().isoformat()
    assert pv["subjekti"] == "Ndriçimi publik"  # the AI's extracted subject (no subject record)
    assert pv["adresa"] == "Rruga Dëshmorët"  # the case location
    assert pv["udhehequr_nga"] is None
    assert pv["inspektoret"] == [
        {"inspektori_id": first.id, "emri_plote": f"Blerim {first.mbiemri}", "nr_karteles": "K-1001",
         "email": first.email, "telefoni": "+383 44 100 100", "vullnetar": False},
        {"inspektori_id": second.id, "emri_plote": f"Drita {second.mbiemri}", "nr_karteles": "K-2002",
         "email": second.email, "telefoni": None, "vullnetar": False},
    ]
    # the case is an ankesë: the seeded complaint type
    assert pv["lloji_inspektimit"]["titulli"] == "Inspektim sipas ankesës/parashtresës"
    assert pv["lloji_inspektimit_id"] == pv["lloji_inspektimit"]["id"]
    assert pv["me_miratim"] is True
    assert (pv["pranimi_refuzuar"], pv["munguar_perfaqesuesi"], pv["miratimi_fizikisht"]) == (False, False, False)
    db.commit()
    assert pv["masa"] == "Afat" and db.get(MaseShkallezimi, pv["masa_id"]).rendi == 2  # the escalation step chosen
    assert pv["mund_ta_ndryshoje"] is True and pv["pdf_attachment_id"] is None


def test_the_procesverbal_gives_the_route_from_the_municipality_building(client, db, team, pv):
    """STEP 37: "Hap në Google Maps" on the procesverbal: the case's point and the route's origin (the
    municipality building of the map data); no point → None (the button is disabled)."""
    from app.services import harta
    assert pv["komuna"] == harta.komuna() and pv["komuna"]["emri"] == "Komuna e Vushtrrisë"
    kerkese = db.get(Kerkese, team["kerkesa_id"])
    lokacion = db.get(Lokacion, kerkese.lokacion_id)
    lokacion.latitude, lokacion.longitude, lokacion.saktesia, lokacion.vendbanimi = 42.83, 20.97, "e_perafert", "Vushtrri"
    db.commit()
    again = client.get(f"/procesverbal/{pv['id']}", headers=team["headers"]["first"]).json()
    assert again["vendndodhja"] == {"lat": 42.83, "lng": 20.97, "perafert": True, "vendbanimi": "Vushtrri", "burimi": lokacion.burimi}
    lokacion.saktesia = "pa_vendndodhje"
    db.commit()
    assert client.get(f"/procesverbal/{pv['id']}", headers=team["headers"]["first"]).json()["vendndodhja"] is None


def test_only_the_inspected_object_is_ai_prefilled(pv):
    # the object and place the AI extracted, then what the request is about (STEP 40: its AI summary)
    expected = f"Ndriçimi publik, Rruga Dëshmorët — {SUMMARY}"
    assert pv["objekti_inspektuar"] == expected
    assert pv["ai_sugjerime"] == {"fushat": {"objekti_inspektuar": expected}}
    # the findings are the inspector's own text (STEP 24): no AI summary, no "Shkelja e mundshme"
    assert pv["gjetjet"] is None
    # no penalty and no AI-suggested article in the procesverbal: the articles come from the request
    for field in ("vendimi_gjoba", "vendimi_duhet_verifikuar", "vendimi_neni", "vendimi_nr_katalogut"):
        assert field not in pv, field
    assert pv["nenet"] == []


def test_free_fields_stay_free(pv):
    for field in ("numri_references", "ora_fillimit", "pretendimet_subjektit", "verejtjet_subjektit",
                  "arsyeja_pa_miratim", "devijimi_arsyeja_id", "devijimi_arsyeja", "devijimi_tjeter", "vendimi_detaje",
                  "data_perfundimit", "ora_perfundimit", "masa_data", "masa_emri_dates"):
        assert pv[field] is None, field
    assert pv["bazat"] == [] and pv["mostrat"] == []
    assert "devijimi_shenim" not in pv  # removed in STEP 23


def test_creation_is_audited_and_leaves_the_case_assigned(client, db, team, pv):
    audit = audits(db, "procesverbal_krijuar")[0]
    assert audit.entiteti == "procesverbal" and audit.entitet_id == pv["id"] and audit.kerkesa_id == team["kerkesa_id"]
    assert audit.vlera_re["numri_serik"] == pv["numri_serik"]
    assert audit.vlera_re["inspektoret"] == [team["people"]["first"].id, team["people"]["second"].id]
    db.expire_all()
    assert db.get(Kerkese, team["kerkesa_id"]).status == "caktuar"
    case = client.get("/kerkesa/te-miat", headers=team["headers"]["first"]).json()[0]
    assert (case["procesverbal_id"], case["procesverbal_status"]) == (pv["id"], "draft")


def test_subject_record_fills_subject_manager_and_address(client, db, team):
    subjekt = Subjekt(emri="Kompania Ndriçimi SH.P.K.", lloji="biznes", adresa="Rr. Skënderbeu 4", kontakti="Agron Berisha")
    db.add(subjekt)
    db.commit()
    db.get(Kerkese, team["kerkesa_id"]).subjekt_id = subjekt.id
    db.commit()
    body = create(client, team).json()
    assert (body["subjekti"], body["udhehequr_nga"], body["adresa"]) == (
        "Kompania Ndriçimi SH.P.K.", "Agron Berisha", "Rr. Skënderbeu 4")


def test_a_kerkese_not_ankese_has_no_default_type(client, db, team, make_user):
    inspector = make_user("inspektor")
    kerkesa_id = _new_case(client, db, team["headers"]["director"], inspector.id, lloji="kerkese")
    body = client.post(f"/kerkesa/{kerkesa_id}/procesverbal", headers=_headers(client, inspector.email)).json()
    assert body["lloji_inspektimit"] is None and body["lloji_inspektimit_id"] is None


def test_an_ankese_gets_no_default_type_when_the_complaint_type_is_inactive(client, db, team, make_user):
    db.query(LlojInspektimi).filter(LlojInspektimi.titulli == service.COMPLAINT_TYPE).update({"aktiv": False})
    db.commit()
    inspector = make_user("inspektor")
    kerkesa_id = _new_case(client, db, team["headers"]["director"], inspector.id)
    body = client.post(f"/kerkesa/{kerkesa_id}/procesverbal", headers=_headers(client, inspector.email)).json()
    assert body["lloji_inspektimit_id"] is None


def test_without_ai_data_only_the_system_defaults_are_filled(client, db, team, make_user, monkeypatch):
    inspector = make_user("inspektor")
    kerkesa_id = _new_case(client, db, team["headers"]["director"], inspector.id, ai=False)
    body = client.post(f"/kerkesa/{kerkesa_id}/procesverbal", headers=_headers(client, inspector.email)).json()
    assert body["ai_sugjerime"] is None and body["gjetjet"] is None
    # STEP 40: what the request is about, in the citizen's own words (not marked as an AI suggestion)
    assert body["objekti_inspektuar"] == FORM["pershkrimi"]
    assert body["subjekti"] is None and body["adresa"] == "Rruga Dëshmorët"


def test_a_long_request_is_cut_at_a_word():
    from types import SimpleNamespace
    words = "Uji rrjedh në rrugë prej disa ditësh dhe askush nuk e ndal " * 20
    text = service.request_description(SimpleNamespace(teksti_origjinal=words))
    assert len(text) <= service.DESCRIPTION_LIMIT + 1 and text.endswith("…") and not text[:-1].endswith(" ")
    assert words.startswith(text[:-1])
    assert service.request_description(SimpleNamespace(teksti_origjinal="  Dy   fjalë "), None) == "Dy fjalë"


def test_serial_numbers_are_sequential(client, db, team, pv, make_user):
    inspector = make_user("inspektor")
    kerkesa_id = _new_case(client, db, team["headers"]["director"], inspector.id)
    second = client.post(f"/kerkesa/{kerkesa_id}/procesverbal", headers=_headers(client, inspector.email)).json()
    assert second["numri_serik"] == f"PV-{date.today().year}-0002"


def test_one_procesverbal_per_case(client, team, pv):
    response = create(client, team, who="second")
    assert response.status_code == 409
    assert response.json()["code"] == "procesverbal_exists" and response.json()["procesverbal_id"] == pv["id"]


def test_only_a_team_inspector_may_create_it(client, team):
    response = create(client, team, who="outsider")
    assert response.status_code == 403 and response.json()["code"] == "pv_not_in_team"
    assert create(client, team, who="director").status_code == 403
    assert client.post(f"/kerkesa/{team['kerkesa_id']}/procesverbal").status_code == 401
    assert client.post("/kerkesa/999999/procesverbal", headers=team["headers"]["first"]).status_code == 404


def test_an_unassigned_case_cannot_get_a_procesverbal(client, db, team):
    assert client.post("/kerkesa", data=FORM).status_code == 201
    db.commit()
    kerkesa_id = db.scalar(select(Kerkese.id).order_by(Kerkese.id.desc()))
    response = client.post(f"/kerkesa/{kerkesa_id}/procesverbal", headers=team["headers"]["first"])
    assert response.status_code == 409 and response.json()["code"] == "case_not_active"


# --- autosave -------------------------------------------------------------------------------------------

def test_autosave_changes_only_the_fields_sent(client, db, team, pv):
    response = patch(client, team, pv["id"], numri_references="REF-77/2026", ora_fillimit="09:30")
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["numri_references"], body["ora_fillimit"]) == ("REF-77/2026", "09:30:00")
    for field in ("subjekti", "adresa", "gjetjet", "inspektoret", "masa_id", "data_fillimit"):
        assert body[field] == pv[field], field
    assert audits(db, "procesverbal_ruajtur")[-1].vlera_re == {"fushat": ["numri_references", "ora_fillimit"]}


def test_saving_the_same_values_again_is_not_audited(client, db, team, pv):
    patch(client, team, pv["id"], objekti_inspektuar="Dy shtylla")
    patch(client, team, pv["id"], objekti_inspektuar="Dy shtylla")
    assert len(audits(db, "procesverbal_ruajtur")) == 1


def test_the_draft_persists_across_sessions(client, db, team, pv):
    reason = db.scalar(select(ArsyeDevijimi.id).where(ArsyeDevijimi.emri == "Mbrojtja e sigurisë publike"))
    patch(client, team, pv["id"], pretendimet_subjektit="Subjekti pretendon se llambat janë porositur.",
          devijimi_arsyeja_id=reason, me_miratim=False, arsyeja_pa_miratim="Rrezik i menjëhershëm")
    # a new login (another day): everything is still there
    fresh = _headers(client, team["people"]["first"].email)
    body = client.get(f"/procesverbal/{pv['id']}", headers=fresh).json()
    assert body["pretendimet_subjektit"] == "Subjekti pretendon se llambat janë porositur."
    assert (body["devijimi_arsyeja"]["emri"], body["me_miratim"], body["arsyeja_pa_miratim"]) == (
        "Mbrojtja e sigurisë publike", False, "Rrezik i menjëhershëm")
    assert body["status"] == "draft"
    # the other team member continues the same draft
    assert patch(client, team, pv["id"], who="second", objekti_inspektuar="Kablli").status_code == 200


def test_empty_text_clears_a_field_and_yes_no_fields_never_become_empty(client, team, pv):
    body = patch(client, team, pv["id"], gjetjet="   ", me_miratim=None).json()
    assert body["gjetjet"] is None and body["me_miratim"] is True


def test_acting_inspectors_can_be_edited(client, db, team, pv):
    outsider = team["people"]["outsider"]
    first = pv["inspektoret"][0]
    rows = [{**first, "nr_karteles": "K-1001-B"},
            {"inspektori_id": outsider.id, "emri_plote": "Fatos Inspektor", "nr_karteles": "K-3003",
             "email": "fatos@example.com", "telefoni": "+383 45 300 300"}]
    body = patch(client, team, pv["id"], inspektoret=rows).json()
    # the second member did not go; another inspector (not on the case team) went voluntarily
    assert body["inspektoret"] == [{**rows[0], "vullnetar": False}, {**rows[1], "vullnetar": True}]
    assert audits(db, "procesverbal_ruajtur")[-1].vlera_re == {"fushat": ["inspektoret"]}
    bad = patch(client, team, pv["id"], inspektoret=[{"inspektori_id": team["people"]["director"].id, "emri_plote": "X"}])
    assert bad.status_code == 422 and bad.json()["code"] == "inspector_not_found"
    assert patch(client, team, pv["id"], inspektoret=[{"emri_plote": ""}]).status_code == 422


def test_legal_bases_are_a_multi_select(client, db, team, pv):
    director = team["headers"]["director"]

    def baza(title):
        return client.post("/baza-ligjore", headers=director, data={"titulli": title},
                           files={"file": ("l.pdf", PDF, "application/pdf")}).json()["id"]

    a, b, c = baza("Ligji për Inspektimet"), baza("Rregullorja për Shërbimet Publike"), baza("Udhëzimi administrativ")
    body = patch(client, team, pv["id"], bazat=[b, a]).json()
    assert [x["titulli"] for x in body["bazat"]] == ["Ligji për Inspektimet", "Rregullorja për Shërbimet Publike"]
    assert all(x["attachment_id"] for x in body["bazat"])  # the file can be opened
    assert [x["id"] for x in patch(client, team, pv["id"], bazat=[b]).json()["bazat"]] == [b]
    # a deactivated entry cannot be newly picked, but one already picked stays
    client.patch(f"/baza-ligjore/{c}", headers=director, data={"aktiv": "false"})
    client.patch(f"/baza-ligjore/{b}", headers=director, data={"aktiv": "false"})
    response = patch(client, team, pv["id"], bazat=[b, c])
    assert response.status_code == 422 and response.json()["code"] == "baza_invalid"
    assert patch(client, team, pv["id"], bazat=[b, a]).status_code == 200
    assert patch(client, team, pv["id"], bazat=[999999]).status_code == 422


def test_invalid_values_are_refused(client, team, pv):
    assert patch(client, team, pv["id"], masa_id=999999).json()["code"] == "measure_not_found"
    for body in ({"lloji_inspektimit_id": "sekret"}, {"devijimi_arsyeja_id": "tjeter"}, {"ora_fillimit": "25:00"},
                 {"numri_references": "x" * 61}, {"fushe_e_panjohur": 1}, {"mostrat": "tekst i lirë"},
                 {"devijimi_shenim": "u hoq"}, {"lloji_inspektimit": "sipas_ankeses"},
                 {"vendimi_gjoba": "100 €"}, {"vendimi_duhet_verifikuar": True}, {"vendimi_neni": "Neni 12"},
                 {"vendimi_nr_katalogut": 120}):  # removed in STEP 23 / 24
        assert patch(client, team, pv["id"], **body).status_code == 422, body


def test_only_team_inspectors_may_edit(client, team, pv):
    response = patch(client, team, pv["id"], who="outsider", gjetjet="x")
    assert response.status_code == 403
    response = patch(client, team, pv["id"], who="director", gjetjet="x")
    # STEP 40: the director does not even see a draft
    assert response.status_code == 403 and response.json()["code"] == "forbidden"


def test_a_removed_team_member_can_no_longer_edit(client, team, pv):
    second = team["people"]["second"]
    client.delete(f"/kerkesa/{team['kerkesa_id']}/ekipi/{second.id}", headers=team["headers"]["director"])
    assert patch(client, team, pv["id"], who="second", gjetjet="x").status_code == 403


def test_a_cancelled_case_locks_the_draft(client, team, pv):
    client.post(f"/kerkesa/{team['kerkesa_id']}/anulo", headers=team["headers"]["director"], json={"arsyeja": "Dublikatë"})
    response = patch(client, team, pv["id"], gjetjet="x")
    assert response.status_code == 409 and response.json()["code"] == "case_not_active"


# --- confirm & PDF -------------------------------------------------------------------------------------------

def test_confirm_lists_the_missing_fields(client, team, pv):
    patch(client, team, pv["id"], gjetjet="", me_miratim=False, lloji_inspektimit_id=None)
    response = client.post(f"/procesverbal/{pv['id']}/perfundo", headers=team["headers"]["first"])
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "procesverbal_incomplete"
    assert body["mungojne"] == ["ora_fillimit", "lloji_inspektimit_id", "gjetjet", "ora_perfundimit",
                                "arsyeja_pa_miratim"]


def test_confirm_finalizes_and_locks(client, db, team, pv):
    complete(client, team, pv["id"])
    response = client.post(f"/procesverbal/{pv['id']}/perfundo", headers=team["headers"]["first"])
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "perfunduar" and body["data_perfundimit"] == date.today().isoformat()
    assert body["perfunduar_nga"]["id"] == team["people"]["first"].id and body["perfunduar_at"]
    assert body["mund_ta_ndryshoje"] is False and body["pdf_attachment_id"]
    db.expire_all()
    assert db.get(Kerkese, team["kerkesa_id"]).status == "procesverbal"
    audit = audits(db, "procesverbal_perfunduar")[0]
    assert audit.vlera_re["pdf_attachment_id"] == body["pdf_attachment_id"]
    # read-only now
    response = patch(client, team, pv["id"], gjetjet="x")
    assert response.status_code == 409 and response.json()["code"] == "procesverbal_final"
    assert client.post(f"/procesverbal/{pv['id']}/perfundo", headers=team["headers"]["first"]).status_code == 409


def test_confirm_keeps_an_edited_end_date(client, team, pv):
    complete(client, team, pv["id"])
    patch(client, team, pv["id"], data_perfundimit="2026-11-02")
    body = client.post(f"/procesverbal/{pv['id']}/perfundo", headers=team["headers"]["first"]).json()
    assert body["data_perfundimit"] == "2026-11-02"


def test_the_pdf_matches_the_fields(client, db, team, pv):
    director = team["headers"]["director"]
    baza = client.post("/baza-ligjore", headers=director, data={"titulli": "Ligji Nr. 06/L-001 për Inspektimet"},
                       files={"file": ("l.pdf", PDF, "application/pdf")}).json()["id"]
    patch(client, team, pv["id"], bazat=[baza], numri_references="REF-12", objekti_inspektuar="Dy fotografi të shtyllave",
          verejtjet_subjektit="Nuk ka vërejtje", vendimi_detaje="Afati 15 ditë për riparim")
    # the legal article confirmed on the request is the procesverbal's article
    assert client.post(f"/kerkesa/{team['kerkesa_id']}/nenet/120", headers=team["headers"]["first"]).status_code == 201
    article = load_catalog()[120]
    complete(client, team, pv["id"])
    before = client.get(f"/procesverbal/{pv['id']}/pdf", headers=team["headers"]["first"])
    assert before.status_code == 409 and before.json()["code"] == "procesverbal_not_final"
    client.post(f"/procesverbal/{pv['id']}/perfundo", headers=team["headers"]["first"])

    response = client.get(f"/procesverbal/{pv['id']}/pdf", headers=team["headers"]["first"])
    assert response.status_code == 200 and response.headers["content-type"] == "application/pdf"
    # shown inside the app, not downloaded
    assert response.headers["content-disposition"].startswith("inline")
    reader = PdfReader(BytesIO(response.content))
    assert len(reader.pages) == 2  # the official template has two pages
    first_page, second_page = (" ".join(p.extract_text().split()) for p in reader.pages)
    for text in ("REPUBLIKA E KOSOVËS", "KOMUNA VUSHTRRI", "DREJTORIA PËR INSPEKTIME", "PROCESVERBAL",
                 pv["numri_serik"], "REF-12", "Ndriçimi publik", "Rruga Dëshmorët", "Blerim", "K-1001", "K-2002",
                 "+383 44 100 100", "Ligji Nr. 06/L-001 për Inspektimet", "Inspektim sipas ankesës/parashtresës",
                 "Me miratim",
                 "Dy fotografi të shtyllave", date.today().strftime("%d.%m.%Y"), "09:30"):
        assert text in first_page, text
    assert "Gjoba" not in second_page and "duhet verifikuar" not in second_page  # no penalty field
    for text in ("Gjetjet e inspektimit", "Llambat e djegura në gjysmën e rrugës.", "Afat", "Afati 15 ditë për riparim",
                 f"Neni: {article['neni']}", "Nuk ka vërejtje", "11:15", "Inspektori/ët", "Përfaqësuesi i subjektit",
                 "Drita"):
        assert text in second_page, text
    db.commit()
    attachment = db.scalar(select(Attachment).where(Attachment.procesverbal_id == pv["id"]))
    assert attachment.kerkesa_id == team["kerkesa_id"] and attachment.lloji == "dokument"
    assert (config.UPLOAD_DIR / attachment.path).is_file()


def test_the_team_may_reopen_and_confirm_again_the_director_only_reads(client, db, team, pv):
    """STEP 42: reopening moved from the director to the case team; the director reads the confirmed one."""
    complete(client, team, pv["id"])
    first_pdf = client.post(f"/procesverbal/{pv['id']}/perfundo", headers=team["headers"]["first"]).json()["pdf_attachment_id"]
    director_view = client.get(f"/procesverbal/{pv['id']}", headers=team["headers"]["director"]).json()
    assert director_view["mund_ta_rihape"] is False and director_view["mund_ta_ndryshoje"] is False
    refused = client.post(f"/procesverbal/{pv['id']}/rihap", headers=team["headers"]["director"])
    assert refused.status_code == 403
    assert client.get(f"/procesverbal/{pv['id']}", headers=team["headers"]["first"]).json()["mund_ta_rihape"] is True
    response = client.post(f"/procesverbal/{pv['id']}/rihap", headers=team["headers"]["first"])
    assert response.status_code == 200 and response.json()["status"] == "draft"
    db.expire_all()
    assert db.get(Kerkese, team["kerkesa_id"]).status == "caktuar"
    assert audits(db, "procesverbal_rihapur")[0].perdoruesi_id == team["people"]["first"].id
    again = client.post(f"/procesverbal/{pv['id']}/rihap", headers=team["headers"]["first"])
    assert again.status_code == 409 and again.json()["code"] == "procesverbal_not_final"
    # edit and confirm again: a new PDF
    patch(client, team, pv["id"], objekti_inspektuar="Mostër shtesë")
    second_pdf = client.post(f"/procesverbal/{pv['id']}/perfundo", headers=team["headers"]["first"]).json()["pdf_attachment_id"]
    assert second_pdf != first_pdf
    text = PdfReader(BytesIO(client.get(f"/procesverbal/{pv['id']}/pdf", headers=team["headers"]["first"]).content)).pages[0].extract_text()
    assert "Mostër shtesë" in " ".join(text.split())


# --- lists, access, options ---------------------------------------------------------------------------------

def test_list_by_role_and_status(client, team, pv):
    for who in ("first", "second"):
        assert [p["id"] for p in client.get("/procesverbalet", headers=team["headers"][who]).json()] == [pv["id"]], who
    # STEP 40: the director sees only finished work, never a draft
    assert client.get("/procesverbalet", headers=team["headers"]["director"]).json() == []
    assert client.get("/procesverbalet?status=draft", headers=team["headers"]["director"]).json() == []
    assert client.get("/procesverbalet", headers=team["headers"]["outsider"]).json() == []
    assert len(client.get("/procesverbalet?status=draft", headers=team["headers"]["first"]).json()) == 1
    assert client.get("/procesverbalet?status=perfunduar", headers=team["headers"]["first"]).json() == []
    item = client.get("/procesverbalet", headers=team["headers"]["first"]).json()[0]
    assert item["numri_serik"] == pv["numri_serik"] and item["inspektoret"] == [
        r["emri_plote"] for r in pv["inspektoret"]]
    # STEP 40: what the lists filter by and show
    assert (item["kategoria"], item["status_rastit"], item["masa"]) == ("Ndriçim publik", "caktuar", "Afat")
    assert item["vendim_gjobe"]["vendim_id"] is None and "procesverbali" in item["vendim_gjobe"]["mungon"]
    assert client.get("/procesverbalet?status=tjeter", headers=team["headers"]["first"]).status_code == 422


def test_view_access(client, team, pv, make_user, login, auth_header):
    assert client.get(f"/procesverbal/{pv['id']}", headers=team["headers"]["outsider"]).status_code == 403
    admin = auth_header(login(make_user("admin").email)["access_token"])
    body = client.get(f"/procesverbal/{pv['id']}", headers=admin).json()
    assert body["mund_ta_ndryshoje"] is False and body["mund_ta_rihape"] is False
    assert client.get("/procesverbal/999999", headers=admin).status_code == 404


def test_options_for_the_dropdowns(client, team, pv):
    body = client.get(f"/procesverbal/{pv['id']}/opsionet", headers=team["headers"]["first"]).json()
    assert [m["emri"] for m in body["masat"]] == ["Vërejtje", "Afat", "Riinspektim", "Gjobë"]
    assert {i["id"] for i in body["inspektoret"]} == {team["people"][n].id for n in ("first", "second", "outsider")}
    assert body["bazat"] == []


# --- card number (part 2) -----------------------------------------------------------------------------------

def test_card_number_at_registration_defaults_into_the_procesverbal(client, db, team):
    title_id = db.scalar(select(TitullPozite.id))
    response = client.post("/drejtor/inspektore", headers=team["headers"]["director"], json={
        "emri": "Genta", "mbiemri": "Hoxha", "email": "genta@example.com", "password": PASSWORD,
        "titull_id": title_id, "nr_karteles": " K-7007 "})
    assert response.status_code == 201, response.text
    assert response.json()["nr_karteles"] == "K-7007"
    db.commit()
    genta = db.get(Perdorues, response.json()["id"])
    listed = client.get("/inspektore", headers=team["headers"]["director"]).json()
    assert next(i for i in listed if i["id"] == genta.id)["nr_karteles"] == "K-7007"
    kerkesa_id = _new_case(client, db, team["headers"]["director"], genta.id)
    body = client.post(f"/kerkesa/{kerkesa_id}/procesverbal", headers=_headers(client, "genta@example.com")).json()
    assert body["inspektoret"][0]["nr_karteles"] == "K-7007"


def test_card_number_is_optional_and_admin_can_edit_it(client, db, team, make_user, login, auth_header):
    admin = auth_header(login(make_user("admin").email)["access_token"])
    first = team["people"]["first"]
    response = client.patch(f"/admin/perdorues/{first.id}", headers=admin, json={"nr_karteles": "K-9999"})
    assert response.status_code == 200 and response.json()["nr_karteles"] == "K-9999"
    assert client.patch(f"/admin/perdorues/{first.id}", headers=admin, json={"nr_karteles": ""}).json()["nr_karteles"] is None
    assert client.patch(f"/admin/perdorues/{first.id}", headers=admin, json={"nr_karteles": "x" * 41}).status_code == 422
    title_id = db.scalar(select(TitullPozite.id))
    created = client.post("/admin/perdorues", headers=admin, json={
        "emri": "Ilir", "mbiemri": "Gashi", "email": "ilir@example.com", "password": PASSWORD, "role": "inspektor",
        "titull_id": title_id, "nr_karteles": "K-5005"})
    assert created.status_code == 201 and created.json()["nr_karteles"] == "K-5005"


# --- no legal search inside the procesverbal (STEP 24) ------------------------------------------------------------

def test_the_procesverbal_never_searches_the_legal_index(client, team, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("the procesverbal must not search the legal index")

    monkeypatch.setattr(rag, "search", forbidden)
    response = create(client, team)
    assert response.status_code == 201, response.text
    assert response.json()["gjetjet"] is None and response.json()["nenet"] == []
