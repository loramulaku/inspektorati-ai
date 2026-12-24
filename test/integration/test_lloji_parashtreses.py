"""Integration tests (STEP 26): the AI suggests the submission type + legal deadline, an officer
confirms (human in the loop).

- the AI step stores only a SUGGESTION (type + confidence): the case keeps its provisional
  default (from the citizen's own choice) until an officer confirms;
- the request page's view: the suggested type, its deadline, the legal basis grounded in the
  knowledge base (exact article or by meaning), "verifikoni" below LLOJI_MIN_CONFIDENCE;
- confirming / choosing another type with edited days: saved with who / when, audited, and it
  flows into the deadline tracking and the register;
- the guards (who may confirm, closed cases, invalid input); an Evidenca edit is a confirmation.
Gemini is faked; the knowledge base uses the real local model (legal_kb).
"""

from datetime import date

import pytest
from sqlalchemy import select

from app.ai import gemini
from app.core import config
from app.db.models import AuditLog, Kerkese, KerkeseAI, LlojParashtrese
from app.services import afatet
from test_kategorizim import AI_ANSWER, FORM
from test_procesverbal import team  # noqa: F401 (fixture)

GENERAL = "Afat i përgjithshëm (45 ditë)"
APPEAL = "Ankesë (30 ditë)"
INFO = "Kërkesë për qasje në dokumente publike / informatë"


@pytest.fixture
def fake_ai(monkeypatch):
    """Gemini replaced: answers the categorization + the type in state["type"] / state["confidence"]."""
    state = {"type": INFO, "confidence": 0.92, "types": None}

    def classify(text, lokacioni=None, model_name=None, types=None, manual=False):
        state["types"] = types
        return {**AI_ANSWER, "lloji_parashtreses_propozuar": state["type"], "besueshmeria_llojit": state["confidence"]}

    monkeypatch.setattr(gemini, "classify", classify)
    return state


@pytest.fixture
def inspector(make_user, login, auth_header):
    user = make_user("inspektor")
    return auth_header(login(user.email)["access_token"]), user


@pytest.fixture
def kerkesa_id(client, db):
    assert client.post("/kerkesa", data={**FORM, "lloji": "kerkese"}).status_code == 201
    db.commit()
    return db.scalar(select(Kerkese.id).order_by(Kerkese.id.desc()))


def type_id(db, name):
    return db.scalar(select(LlojParashtrese.id).where(LlojParashtrese.emri == name))


def fresh(db, kerkesa_id):
    db.commit()  # a new snapshot (MySQL repeatable read), and the row re-read
    case = db.get(Kerkese, kerkesa_id)
    db.refresh(case)
    return case


def analyze(client, headers, kerkesa_id):
    response = client.post(f"/kerkesa/{kerkesa_id}/analyze", headers=headers)
    assert response.status_code == 200, response.text


def view(client, headers, kerkesa_id):
    response = client.get(f"/kerkesa/{kerkesa_id}/lloji", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def confirm(client, headers, kerkesa_id, lloji_id, afati_dite):
    return client.put(f"/kerkesa/{kerkesa_id}/lloji", headers=headers,
                      json={"lloji_parashtreses_id": lloji_id, "afati_dite": afati_dite})


# --- the AI step: only a suggestion ---------------------------------------------------------------------

def test_the_ai_suggestion_never_changes_the_case(client, db, fake_ai, inspector, kerkesa_id):
    headers, _ = inspector
    before = fresh(db, kerkesa_id)
    assert (before.lloji_parashtreses_id, before.afati_dite) == (type_id(db, GENERAL), 45)  # the provisional default
    analyze(client, headers, kerkesa_id)
    # the model was offered the admin's active types, with their description, days and legal basis
    offered = {t["emri"]: t for t in fake_ai["types"]}
    assert len(offered) == 8 and offered[INFO]["afati_dite"] == 7 and offered[INFO]["pershkrimi"]
    case = fresh(db, kerkesa_id)
    row = db.scalar(select(KerkeseAI).where(KerkeseAI.kerkesa_id == kerkesa_id))
    assert (row.lloji_propozuar_id, row.besueshmeria_llojit) == (type_id(db, INFO), 0.92)
    assert (case.lloji_parashtreses_id, case.afati_dite) == (type_id(db, GENERAL), 45)
    assert case.lloji_konfirmuar_nga is None and case.lloji_konfirmuar_at is None


def test_an_unknown_or_missing_type_is_no_suggestion(client, db, fake_ai, inspector, kerkesa_id):
    headers, _ = inspector
    fake_ai["type"] = "Një lloj që nuk ekziston"
    analyze(client, headers, kerkesa_id)
    assert view(client, headers, kerkesa_id)["sugjerimi"] is None
    db.commit()
    row = db.scalar(select(KerkeseAI).where(KerkeseAI.kerkesa_id == kerkesa_id))
    assert row.lloji_propozuar_id is None and row.besueshmeria_llojit is None


# --- the request page: suggestion + deadline + legal basis -----------------------------------------------

def test_the_view_shows_the_suggestion_its_deadline_and_legal_basis(client, db, fake_ai, inspector, kerkesa_id,
                                                                    legal_kb):
    headers, _ = inspector
    fake_ai["type"] = APPEAL
    analyze(client, headers, kerkesa_id)
    body = view(client, headers, kerkesa_id)
    assert body["aktuali"]["lloji"]["emri"] == GENERAL and body["aktuali"]["afati_dite"] == 45
    assert body["aktuali"]["konfirmuar"] is False and body["aktuali"]["konfirmuar_nga"] is None
    suggestion = body["sugjerimi"]
    assert suggestion["lloji"]["emri"] == APPEAL and suggestion["afati_dite"] == 30
    assert suggestion["besueshmeria"] == 0.92 and suggestion["verifiko"] is False
    # the basis "LPPA (Ligji Nr. 05/L-031), Neni 127" is grounded on the stored article itself
    basis = suggestion["baza"]
    assert (basis["ligji_numri"], basis["neni"], basis["perputhja"]) == ("05/L-031", "127", "e_sakte")
    assert basis["titulli"] == "Afati për ankesë" and "30" in basis["teksti"] and basis["tekst_zyrtar"] is False
    assert len(body["llojet"]) == 8 and body["mund_te_konfirmoje"] is True and body["bllokuar"] is False


def test_a_basis_without_an_article_is_grounded_by_meaning(client, db, fake_ai, inspector, kerkesa_id, legal_kb):
    headers, _ = inspector
    analyze(client, headers, kerkesa_id)  # the information type: "Ligji Nr. 06/L-081" names no article
    basis = view(client, headers, kerkesa_id)["sugjerimi"]["baza"]
    assert basis["perputhja"] == "sipas_kuptimit" and basis["ligji_numri"] == "06/L-081"
    assert 0 < basis["ngjashmeria"] <= 1


def test_low_confidence_asks_to_verify(client, db, fake_ai, inspector, kerkesa_id):
    headers, _ = inspector
    fake_ai["confidence"] = config.LLOJI_MIN_CONFIDENCE - 0.01
    analyze(client, headers, kerkesa_id)
    assert view(client, headers, kerkesa_id)["sugjerimi"]["verifiko"] is True


# --- the officer confirms ------------------------------------------------------------------------------------

def audits(db, kerkesa_id, *actions):
    db.commit()
    return db.scalars(select(AuditLog).where(AuditLog.kerkesa_id == kerkesa_id, AuditLog.veprimi.in_(actions))
                      .order_by(AuditLog.id)).all()


def test_the_inspector_confirms_the_suggestion(client, db, fake_ai, inspector, kerkesa_id):
    headers, user = inspector
    analyze(client, headers, kerkesa_id)
    response = confirm(client, headers, kerkesa_id, type_id(db, INFO), 7)
    assert response.status_code == 200, response.text
    current = response.json()["aktuali"]
    assert current["lloji"]["emri"] == INFO and current["afati_dite"] == 7 and current["konfirmuar"] is True
    assert current["konfirmuar_nga"]["id"] == user.id and current["konfirmuar_at"]
    case = fresh(db, kerkesa_id)
    assert (case.lloji_parashtreses_id, case.afati_dite, case.lloji_konfirmuar_nga) == (type_id(db, INFO), 7, user.id)
    [entry] = audits(db, kerkesa_id, "lloji_konfirmuar", "lloji_korrigjuar", "lloji_manual")
    assert entry.veprimi == "lloji_konfirmuar" and entry.eshte_ai is False and entry.perdoruesi_id == user.id
    assert entry.vlera_vjeter["lloji_parashtreses_id"] == type_id(db, GENERAL) and entry.vlera_vjeter["konfirmuar"] is False
    assert entry.vlera_re == {"lloji_parashtreses_id": type_id(db, INFO), "lloji": INFO, "afati_dite": 7}


def test_another_type_with_edited_days_flows_into_the_deadline_tracking(client, db, fake_ai, inspector, kerkesa_id,
                                                                         make_user, login, auth_header):
    headers, _ = inspector
    analyze(client, headers, kerkesa_id)
    assert confirm(client, headers, kerkesa_id, type_id(db, "Afat 15 ditë"), 20).status_code == 200
    [entry] = audits(db, kerkesa_id, "lloji_konfirmuar", "lloji_korrigjuar", "lloji_manual")
    assert entry.veprimi == "lloji_korrigjuar" and entry.vlera_vjeter["lloji_ai"] == type_id(db, INFO)
    case = fresh(db, kerkesa_id)
    assert afatet.deadline_days(db, case) == 20
    director = auth_header(login(make_user("drejtor").email)["access_token"])
    row = next(r for r in client.get("/evidenca", headers=director).json()["rreshtat"]
               if r["burimi"] == "kerkese" and r["id"] == kerkesa_id)
    assert row["afati_dite"] == 20 and row["lloji_parashtreses"]["emri"] == "Afat 15 ditë" and row["lloji_konfirmuar"]
    assert row["afati_fillestar"] == afatet.initial_deadline(case.data_fillimit, 20).isoformat()
    # the same days stay editable: a second decision replaces it (audited again)
    assert confirm(client, headers, kerkesa_id, type_id(db, "Afat 15 ditë"), 15).status_code == 200
    assert fresh(db, kerkesa_id).afati_dite == 15


def test_without_a_suggestion_the_choice_is_manual(client, db, inspector, kerkesa_id):
    headers, _ = inspector
    assert view(client, headers, kerkesa_id)["sugjerimi"] is None
    assert confirm(client, headers, kerkesa_id, type_id(db, APPEAL), 30).status_code == 200
    assert [a.veprimi for a in audits(db, kerkesa_id, "lloji_konfirmuar", "lloji_korrigjuar", "lloji_manual")] == [
        "lloji_manual"]


# --- the guards ----------------------------------------------------------------------------------------------

def test_who_may_confirm(client, db, team, make_user, login, auth_header):  # noqa: F811
    kerkesa_id, h = team["kerkesa_id"], team["headers"]
    general = type_id(db, GENERAL)
    assert client.get(f"/kerkesa/{kerkesa_id}/lloji").status_code == 401
    admin = auth_header(login(make_user("admin").email)["access_token"])
    assert client.get(f"/kerkesa/{kerkesa_id}/lloji", headers=admin).status_code == 403
    assert confirm(client, admin, kerkesa_id, general, 45).status_code == 403
    # assigned: an inspector outside the team neither reads it nor confirms (STEP 37)
    for refused in (client.get(f"/kerkesa/{kerkesa_id}/lloji", headers=h["outsider"]),
                    confirm(client, h["outsider"], kerkesa_id, general, 45)):
        assert refused.status_code == 403 and refused.json()["code"] == "case_forbidden"
    # the team and the director may
    assert view(client, h["second"], kerkesa_id)["mund_te_konfirmoje"] is True
    assert confirm(client, h["second"], kerkesa_id, general, 45).status_code == 200
    assert view(client, h["director"], kerkesa_id)["mund_te_konfirmoje"] is True
    assert confirm(client, h["director"], kerkesa_id, general, 40).status_code == 200
    assert fresh(db, kerkesa_id).lloji_konfirmuar_nga == team["people"]["director"].id


def test_invalid_choices_and_closed_cases(client, db, team):  # noqa: F811
    kerkesa_id, h = team["kerkesa_id"], team["headers"]
    general = type_id(db, GENERAL)
    for body in ({"lloji_parashtreses_id": general, "afati_dite": 0},
                 {"lloji_parashtreses_id": general, "afati_dite": 366},
                 {"lloji_parashtreses_id": general, "afati_dite": 45, "konfirmuar_nga": 1}):
        assert client.put(f"/kerkesa/{kerkesa_id}/lloji", headers=h["first"], json=body).status_code == 422
    kind = db.get(LlojParashtrese, type_id(db, "Afat 60 ditë"))
    kind.aktiv = False
    db.commit()
    response = confirm(client, h["first"], kerkesa_id, kind.id, 60)
    assert response.status_code == 422 and response.json()["code"] == "lloji_invalid"
    assert confirm(client, h["first"], kerkesa_id, 999999, 45).status_code == 422
    assert client.get("/kerkesa/999999/lloji", headers=h["first"]).status_code == 404
    # a cancelled case is locked
    assert client.post(f"/kerkesa/{kerkesa_id}/anulo", headers=h["director"], json={"arsyeja": "Dublikatë"}).status_code == 200
    body = view(client, h["director"], kerkesa_id)
    assert body["bllokuar"] is True and body["mund_te_konfirmoje"] is False
    response = confirm(client, h["director"], kerkesa_id, general, 45)
    assert response.status_code == 409 and response.json()["code"] == "lloji_case_closed"


def test_an_evidenca_edit_is_a_human_confirmation(client, db, team):  # noqa: F811
    kerkesa_id, h = team["kerkesa_id"], team["headers"]

    def row():
        return next(r for r in client.get("/evidenca", headers=h["director"]).json()["rreshtat"]
                    if r["burimi"] == "kerkese" and r["id"] == kerkesa_id)

    assert row()["lloji_konfirmuar"] is False  # still the provisional default
    response = client.patch(f"/evidenca/kerkese/{kerkesa_id}", headers=h["director"], json={"afati_dite": 50})
    assert response.status_code == 200, response.text
    case = fresh(db, kerkesa_id)
    assert case.afati_dite == 50 and case.lloji_konfirmuar_nga == team["people"]["director"].id
    assert case.lloji_konfirmuar_at.date() == date.today() and row()["lloji_konfirmuar"] is True
    # editing something else (the protocol number) is not a type decision
    client.patch(f"/evidenca/kerkese/{kerkesa_id}", headers=h["director"], json={"numri_protokollit": "1/2/26"})
    assert fresh(db, kerkesa_id).lloji_konfirmuar_at == case.lloji_konfirmuar_at
