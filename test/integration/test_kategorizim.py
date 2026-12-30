"""Integration tests for EPIC 4: AI categorization + the inspector's decision.

Gemini is always faked here (no real API calls). The fake stands in for
app.ai.gemini.classify, the single function that talks to Gemini.
"""

import pytest
from google.api_core import exceptions as google_errors
from sqlalchemy import select

from app.ai import gateway, gemini
from app.ai.prompt import SUBCATEGORY_NAMES
from app.core import config
from app.db.models import AuditLog, Kategori, Kerkese, KerkeseAI

AI_ANSWER = {
    "kategoria_propozuar": "Rrugë & Trotuar / Gërmime",
    "lokacioni_nxjerre": "Lagjja e re",
    "subjekti_nxjerre": "Firmë ndërtimi",
    "kohezgjatja": "~2 javë",
    "urgjenca_propozuar": "mesme",
    "info_mungon": ["Emri i firmës", "Adresa e saktë"],
    "besueshmeria": 0.94,
    "permbledhja": "Zënia e trotuarit me materiale ndërtimore pa leje.",
}

FORM = {
    "lloji": "ankese", "emri": "Arben", "mbiemri": "Krasniqi", "numri_personal": "1234567890",
    "telefoni": "+383 44 123 456", "lokacioni": "Lagjja e re",
    "pershkrimi": "Një firmë ndërtimi i ka lënë materialet në trotuar, njerëzit ecin nëpër rrugë.",
    "deklarata_pranuar": "true",
}


@pytest.fixture
def fake_ai(monkeypatch):
    """Replace Gemini. Returns a dict to tweak: answer / error / calls."""
    state = {"answer": dict(AI_ANSWER), "error": None, "calls": []}

    def classify(text, lokacioni=None, model_name=None, types=None, manual=False):
        state["calls"].append((text, lokacioni))
        state["types"] = types
        if state["error"]:
            raise state["error"]
        return dict(state["answer"])

    monkeypatch.setattr(gemini, "classify", classify)
    return state


@pytest.fixture
def staff(make_user, login, auth_header):
    """Auth headers of a logged-in inspektor (and the user)."""
    user = make_user("inspektor")
    return auth_header(login(user.email)["access_token"]), user


@pytest.fixture
def kerkesa_id(client, db):
    assert client.post("/kerkesa", data=FORM).status_code == 201
    db.commit()
    return db.scalar(select(Kerkese.id).order_by(Kerkese.id.desc()))


def child_ids(db):
    sector = db.scalar(select(Kategori).where(Kategori.emri == "Shërbime Publike", Kategori.parent_id.is_(None)))
    return {k.emri: k.id for k in db.scalars(select(Kategori).where(Kategori.parent_id == sector.id))}


def audits(db, kerkesa_id):
    db.commit()
    return db.scalars(select(AuditLog).where(AuditLog.kerkesa_id == kerkesa_id).order_by(AuditLog.id)).all()


# --- categories -----------------------------------------------------------------------

def test_kategorite_returns_the_sector_and_13_subcategories(client, staff):
    headers, _ = staff
    body = client.get("/kategorite", headers=headers).json()
    assert body["sektori"]["emri"] == "Shërbime Publike"
    assert [k["emri"] for k in body["nenkategorite"]] == SUBCATEGORY_NAMES
    assert all(k["pershkrimi"] for k in body["nenkategorite"])


# --- analyze ------------------------------------------------------------------------------

def test_analyze_saves_the_ai_result_and_categorizes(client, db, staff, fake_ai, kerkesa_id):
    headers, user = staff
    response = client.post(f"/kerkesa/{kerkesa_id}/analyze", headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()

    assert body["status"] == "per_caktim"  # categorized -> the director's assignment queue
    assert body["kategoria"] == "Rrugë & Trotuar / Gërmime"
    assert body["urgjenca"] == "mesme"
    ai = body["ai"]
    assert ai["deshtoi"] is False
    assert ai["besueshmeria"] == 0.94
    assert ai["info_mungon"] == ["Emri i firmës", "Adresa e saktë"]
    assert ai["model_perdorur"] == config.GEMINI_MODEL
    assert ai["kategori_id_propozuar"] == child_ids(db)["Rrugë & Trotuar / Gërmime"]
    # the AI got the complaint text and the location from the form
    assert fake_ai["calls"] == [(FORM["pershkrimi"], "Lagjja e re")]

    db.commit()
    kerkese = db.get(Kerkese, kerkesa_id)
    row = db.scalar(select(KerkeseAI).where(KerkeseAI.kerkesa_id == kerkesa_id))
    assert kerkese.kategori_id == child_ids(db)["Rrugë & Trotuar / Gërmime"]
    assert (row.lokacioni_nxjerre, row.subjekti_nxjerre, row.kohezgjatja) == ("Lagjja e re", "Firmë ndërtimi", "~2 javë")

    log = audits(db, kerkesa_id)
    assert [(a.veprimi, a.eshte_ai, a.perdoruesi_id) for a in log] == [("ai_kategorizim", True, user.id)]
    assert log[0].vlera_re["kategoria_propozuar"] == "Rrugë & Trotuar / Gërmime"


@pytest.mark.parametrize("name", SUBCATEGORY_NAMES + ["Ndërtim (e panjohur)"])
def test_ai_subcategory_always_maps_to_a_valid_child(client, db, staff, fake_ai, kerkesa_id, name):
    headers, _ = staff
    fake_ai["answer"]["kategoria_propozuar"] = name
    body = client.post(f"/kerkesa/{kerkesa_id}/analyze", headers=headers).json()
    children = child_ids(db)
    assert body["kategori_id"] in children.values()
    assert body["kategoria"] == (name if name in children else "Të tjera")


def test_re_running_analyze_updates_the_same_row(client, db, staff, fake_ai, kerkesa_id):
    headers, _ = staff
    client.post(f"/kerkesa/{kerkesa_id}/analyze", headers=headers)
    fake_ai["answer"]["kategoria_propozuar"] = "Parkim"
    body = client.post(f"/kerkesa/{kerkesa_id}/analyze", headers=headers).json()
    assert body["kategoria"] == "Parkim"
    db.commit()
    assert len(db.scalars(select(KerkeseAI).where(KerkeseAI.kerkesa_id == kerkesa_id)).all()) == 1


# --- AI failure degrades gracefully -------------------------------------------------------

def test_ai_failure_marks_for_manual_categorization(client, db, staff, fake_ai, kerkesa_id):
    headers, _ = staff
    fake_ai["error"] = gemini.AIError("DeadlineExceeded: 504")
    response = client.post(f"/kerkesa/{kerkesa_id}/analyze", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "per_caktim"  # still goes to the queue: the subcategory never blocks assignment
    assert body["kategori_id"] is None
    assert body["ai"]["deshtoi"] is True
    assert body["ai"]["kategoria_propozuar"] is None
    log = audits(db, kerkesa_id)
    assert [(a.veprimi, a.eshte_ai) for a in log] == [("ai_kategorizim_deshtoi", True)]
    assert "DeadlineExceeded" in log[0].vlera_re["gabimi"]


def test_two_real_timeouts_go_through_retry_and_degrade(client, staff, kerkesa_id, monkeypatch):
    """Not the fake classify: the real one, with a model that times out twice."""
    calls = []

    class TimeoutModel:
        def generate_content(self, request, request_options=None):
            calls.append(1)
            raise google_errors.DeadlineExceeded("deadline")

    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(gateway, "RETRY_PAUSE_SECONDS", 0)
    monkeypatch.setattr(gateway, "_model", lambda *args: TimeoutModel())
    headers, _ = staff
    body = client.post(f"/kerkesa/{kerkesa_id}/analyze", headers=headers).json()
    assert len(calls) == 2  # tried once more, then gave up
    assert body["ai"]["deshtoi"] is True and body["status"] == "per_caktim"


def test_analysis_after_failure_can_succeed(client, staff, fake_ai, kerkesa_id):
    headers, _ = staff
    fake_ai["error"] = gemini.AIError("rate limit")
    client.post(f"/kerkesa/{kerkesa_id}/analyze", headers=headers)
    fake_ai["error"] = None
    body = client.post(f"/kerkesa/{kerkesa_id}/analyze", headers=headers).json()
    assert body["ai"]["deshtoi"] is False and body["status"] == "per_caktim"


# --- detail & list -----------------------------------------------------------------------

def test_detail_has_the_complaint_and_applicant_for_staff(client, staff, kerkesa_id):
    headers, _ = staff
    body = client.get(f"/kerkesa/{kerkesa_id}", headers=headers).json()
    assert body["teksti_origjinal"] == FORM["pershkrimi"]
    assert body["aplikuesi"] == "Arben Krasniqi"
    assert body["lokacioni"] == "Lagjja e re"
    assert body["ai"] is None  # not analyzed yet (AI is off in tests)


def test_detail_of_unknown_complaint_is_404(client, staff):
    headers, _ = staff
    assert client.get("/kerkesa/99999", headers=headers).status_code == 404


def test_list_shows_open_complaints_newest_first(client, db, staff, fake_ai):
    headers, _ = staff
    ids = []
    for _ in range(3):
        client.post("/kerkesa", data=FORM)
        db.commit()
        ids.append(db.scalar(select(Kerkese.id).order_by(Kerkese.id.desc())))
    client.post(f"/kerkesa/{ids[1]}/analyze", headers=headers)
    db.get(Kerkese, ids[2]).status = "caktuar"  # assigned by the director: no longer open here
    db.commit()

    listed = client.get("/kerkesa", headers=headers).json()
    assert [item["id"] for item in listed] == [ids[1], ids[0]]
    assert listed[0]["status"] == "per_caktim" and listed[0]["kategoria"] == "Rrugë & Trotuar / Gërmime"
    only_assigned = client.get("/kerkesa?status=caktuar", headers=headers).json()
    assert [item["id"] for item in only_assigned] == [ids[2]]


# --- the inspector confirms or corrects ------------------------------------------------------

def test_confirming_the_ai_proposal(client, db, staff, fake_ai, kerkesa_id):
    headers, user = staff
    client.post(f"/kerkesa/{kerkesa_id}/analyze", headers=headers)
    chosen = child_ids(db)["Rrugë & Trotuar / Gërmime"]
    response = client.patch(f"/kerkesa/{kerkesa_id}/kategorizim", headers=headers,
                            json={"kategori_id": chosen, "urgjenca": "mesme", "shkallezim_nivel": 2})
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["status"], body["kategori_id"], body["urgjenca"], body["shkallezim_nivel"]) == ("per_caktim", chosen, "mesme", 2)

    human = audits(db, kerkesa_id)[-1]
    assert (human.veprimi, human.eshte_ai, human.perdoruesi_id) == ("kategorizim_konfirmuar", False, user.id)
    assert human.vlera_re == {"kategoria": "Rrugë & Trotuar / Gërmime", "kategori_id": chosen,
                              "urgjenca": "mesme", "shkallezim_nivel": 2, "status": "per_caktim"}


def test_correcting_the_ai_proposal(client, db, staff, fake_ai, kerkesa_id):
    headers, _ = staff
    client.post(f"/kerkesa/{kerkesa_id}/analyze", headers=headers)
    parkim = child_ids(db)["Parkim"]
    body = client.patch(f"/kerkesa/{kerkesa_id}/kategorizim", headers=headers,
                        json={"kategori_id": parkim, "urgjenca": "e_larte", "shkallezim_nivel": 1}).json()
    assert (body["kategoria"], body["urgjenca"], body["status"]) == ("Parkim", "e_larte", "per_caktim")

    log = audits(db, kerkesa_id)
    assert [(a.veprimi, a.eshte_ai) for a in log] == [("ai_kategorizim", True), ("kategorizim_korrigjuar", False)]
    assert log[1].vlera_vjeter == {"kategoria_ai": "Rrugë & Trotuar / Gërmime", "urgjenca_ai": "mesme", "status": "per_caktim"}
    # the AI's proposal itself is kept for the record
    db.commit()
    assert db.scalar(select(KerkeseAI).where(KerkeseAI.kerkesa_id == kerkesa_id)).kategoria_propozuar == "Rrugë & Trotuar / Gërmime"


def test_manual_categorization_without_ai(client, db, staff, kerkesa_id):
    headers, _ = staff
    body = client.patch(f"/kerkesa/{kerkesa_id}/kategorizim", headers=headers,
                        json={"kategori_id": child_ids(db)["Varreza"], "urgjenca": "e_ulet", "shkallezim_nivel": 1}).json()
    assert body["status"] == "per_caktim"
    assert audits(db, kerkesa_id)[-1].veprimi == "kategorizim_manual"


@pytest.mark.parametrize("change", [
    {"kategori_id": 999999},
    {"urgjenca": "shume"},
    {"shkallezim_nivel": 0},
    {"shkallezim_nivel": 5},
])
def test_invalid_decision_is_rejected(client, db, staff, kerkesa_id, change):
    headers, _ = staff
    payload = {"kategori_id": child_ids(db)["Parkim"], "urgjenca": "mesme", "shkallezim_nivel": 1, **change}
    response = client.patch(f"/kerkesa/{kerkesa_id}/kategorizim", headers=headers, json=payload)
    assert response.status_code == 422


def test_the_sector_itself_is_not_a_valid_subcategory(client, staff, sector, kerkesa_id):
    headers, _ = staff
    response = client.patch(f"/kerkesa/{kerkesa_id}/kategorizim", headers=headers,
                            json={"kategori_id": sector.id, "urgjenca": "mesme", "shkallezim_nivel": 1})
    assert response.status_code == 422
    assert response.json()["detail"] == "Nënkategoria e zgjedhur nuk ekziston"


def test_after_assignment_the_complaint_is_closed_for_categorization(client, db, staff, fake_ai, kerkesa_id):
    headers, user = staff
    payload = {"kategori_id": child_ids(db)["Parkim"], "urgjenca": "mesme", "shkallezim_nivel": 1}
    # while it waits for the director it may still be corrected
    assert client.patch(f"/kerkesa/{kerkesa_id}/kategorizim", headers=headers, json=payload).status_code == 200
    assert client.patch(f"/kerkesa/{kerkesa_id}/kategorizim", headers=headers, json=payload).status_code == 200
    kerkese = db.get(Kerkese, kerkesa_id)
    kerkese.status, kerkese.inspektori_id = "caktuar", user.id  # assigned to this inspector
    db.commit()
    assert client.patch(f"/kerkesa/{kerkesa_id}/kategorizim", headers=headers, json=payload).status_code == 409
    assert client.post(f"/kerkesa/{kerkesa_id}/analyze", headers=headers).status_code == 409
    assert fake_ai["calls"] == []


# --- who may use these routes -----------------------------------------------------------------

def test_drejtor_may_categorize(client, make_user, login, auth_header, fake_ai, kerkesa_id):
    headers = auth_header(login(make_user("drejtor").email)["access_token"])
    assert client.post(f"/kerkesa/{kerkesa_id}/analyze", headers=headers).status_code == 200


@pytest.mark.parametrize("call", [
    ("get", "/kerkesa"), ("get", "/kerkesa/{id}"), ("post", "/kerkesa/{id}/analyze"),
    ("patch", "/kerkesa/{id}/kategorizim"), ("get", "/kategorite"),
])
def test_citizens_and_admins_cannot_use_these_routes(client, make_user, login, auth_header, kerkesa_id, call):
    method, path = call
    url = path.format(id=kerkesa_id)
    body = {"kategori_id": 1, "urgjenca": "mesme", "shkallezim_nivel": 1}
    kwargs = {"json": body} if method == "patch" else {}
    assert getattr(client, method)(url, **kwargs).status_code == 401  # no login (a citizen)
    admin = auth_header(login(make_user("admin").email)["access_token"])
    assert getattr(client, method)(url, headers=admin, **kwargs).status_code == 403


# --- automatic run after intake -----------------------------------------------------------------

def test_intake_triggers_the_ai_in_the_background(client, db, fake_ai, monkeypatch):
    monkeypatch.setattr(config, "AI_ENABLED", True)
    response = client.post("/kerkesa", data=FORM)
    assert response.status_code == 201
    assert response.json()["status"] == "e_re"  # the citizen's answer doesn't wait for the AI
    db.commit()
    kerkese = db.scalar(select(Kerkese).where(Kerkese.numri_gjurmimit == response.json()["numri_gjurmimit"]))
    assert kerkese.status == "per_caktim"  # categorized right after, in the background, then queued
    log = audits(db, kerkese.id)
    assert [(a.veprimi, a.eshte_ai, a.perdoruesi_id) for a in log] == [("ai_kategorizim", True, None)]


def test_intake_still_works_when_the_background_ai_crashes(client, db, fake_ai, monkeypatch):
    monkeypatch.setattr(config, "AI_ENABLED", True)
    fake_ai["error"] = RuntimeError("unexpected")
    response = client.post("/kerkesa", data=FORM)
    assert response.status_code == 201
    db.commit()
    kerkese = db.scalar(select(Kerkese).where(Kerkese.numri_gjurmimit == response.json()["numri_gjurmimit"]))
    assert kerkese.status == "per_caktim"  # it still reaches the director's queue


def test_no_ai_call_when_ai_is_disabled(client, fake_ai):
    assert client.post("/kerkesa", data=FORM).status_code == 201
    assert fake_ai["calls"] == []


# --- gaps filled for full coverage ---------------------------------------------------------------

def test_formal_summary_is_saved_and_returned(client, db, staff, fake_ai, kerkesa_id):
    headers, _ = staff
    body = client.post(f"/kerkesa/{kerkesa_id}/analyze", headers=headers).json()
    assert body["ai"]["permbledhja"] == "Zënia e trotuarit me materiale ndërtimore pa leje."
    db.commit()
    row = db.scalar(select(KerkeseAI).where(KerkeseAI.kerkesa_id == kerkesa_id))
    assert row.permbledhja == "Zënia e trotuarit me materiale ndërtimore pa leje."


def test_a_failed_rerun_keeps_the_earlier_proposal(client, db, staff, fake_ai, kerkesa_id):
    """STEP 45: a re-run that fails (a timeout) no longer erases Gemini's earlier answer."""
    headers, _ = staff
    first = client.post(f"/kerkesa/{kerkesa_id}/analyze", headers=headers).json()["ai"]
    fake_ai["error"] = gemini.AIError("timeout")
    body = client.post(f"/kerkesa/{kerkesa_id}/analyze", headers=headers).json()
    assert body["ai"]["deshtoi"] is False
    assert body["ai"]["permbledhja"] == first["permbledhja"] and body["ai"]["besueshmeria"] == first["besueshmeria"]


def test_background_run_does_nothing_once_the_complaint_moved_on(client, db, staff, fake_ai, kerkesa_id):
    from app.services.kategorizim import run_in_background

    headers, _ = staff
    client.patch(f"/kerkesa/{kerkesa_id}/kategorizim", headers=headers,
                 json={"kategori_id": child_ids(db)["Parkim"], "urgjenca": "mesme", "shkallezim_nivel": 1})
    run_in_background(kerkesa_id)
    assert fake_ai["calls"] == []
    run_in_background(999999)  # unknown id: ignored, no crash


def test_list_ignores_unknown_statuses(client, staff, kerkesa_id):
    headers, _ = staff
    assert [i["id"] for i in client.get("/kerkesa?status=xyz,per_caktim", headers=headers).json()] == [kerkesa_id]
    assert client.get("/kerkesa?status=xyz", headers=headers).json() == []


def test_drejtor_may_confirm_the_subcategory_only(client, db, make_user, login, auth_header, kerkesa_id):
    """STEP 41: urgency and escalation step are the assigned inspector's choice: the director is refused."""
    headers = auth_header(login(make_user("drejtor").email)["access_token"])
    for extra in ({"urgjenca": "e_ulet", "shkallezim_nivel": 4}, {"urgjenca": "e_ulet"}, {"shkallezim_nivel": 4}):
        response = client.patch(f"/kerkesa/{kerkesa_id}/kategorizim", headers=headers,
                                json={"kategori_id": child_ids(db)["Tregje"], **extra})
        assert response.status_code == 403 and response.json()["code"] == "kompetenca_vetem_inspektori"
    response = client.patch(f"/kerkesa/{kerkesa_id}/kategorizim", headers=headers,
                            json={"kategori_id": child_ids(db)["Tregje"]})
    assert response.status_code == 200
    assert (response.json()["kategoria"], response.json()["shkallezim_nivel"]) == ("Tregje", None)
    assert audits(db, kerkesa_id)[-1].perdoruesi_id is not None


def test_detail_after_confirmation_shows_the_final_values(client, db, staff, fake_ai, kerkesa_id):
    headers, _ = staff
    client.post(f"/kerkesa/{kerkesa_id}/analyze", headers=headers)
    chosen = child_ids(db)["Ndriçim publik"]
    client.patch(f"/kerkesa/{kerkesa_id}/kategorizim", headers=headers,
                 json={"kategori_id": chosen, "urgjenca": "e_larte", "shkallezim_nivel": 2})
    body = client.get(f"/kerkesa/{kerkesa_id}", headers=headers).json()
    assert (body["status"], body["kategori_id"], body["kategoria"], body["urgjenca"], body["shkallezim_nivel"]) == (
        "per_caktim", chosen, "Ndriçim publik", "e_larte", 2)
    # the AI's own proposal is still visible next to the decision
    assert body["ai"]["kategoria_propozuar"] == "Rrugë & Trotuar / Gërmime"


# --- STEP 19: an unsure AI is flagged for the inspector ------------------------------------------------

@pytest.mark.parametrize("confidence, flagged", [(0.45, True), (0.69, True), (0.70, False), (0.94, False)])
def test_low_ai_confidence_is_flagged(client, staff, fake_ai, kerkesa_id, confidence, flagged, make_user, login,
                                      auth_header):
    headers, _ = staff
    fake_ai["answer"]["besueshmeria"] = confidence
    body = client.post(f"/kerkesa/{kerkesa_id}/analyze", headers=headers).json()
    assert body["ai"]["besueshmeri_e_ulet"] is flagged
    director = auth_header(login(make_user("drejtor").email)["access_token"])
    item = client.get("/kerkesa/per-caktim", headers=director).json()["kerkesat"][0]
    assert item["besueshmeri_e_ulet"] is flagged


def test_a_failed_ai_is_not_reported_as_low_confidence(client, staff, fake_ai, kerkesa_id):
    headers, _ = staff
    fake_ai["error"] = gemini.AIError("no answer")
    body = client.post(f"/kerkesa/{kerkesa_id}/analyze", headers=headers).json()
    assert body["ai"]["deshtoi"] is True and body["ai"]["besueshmeri_e_ulet"] is False
