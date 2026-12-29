"""STEP 41: "Kompetenca & shkallëzimi" is the assigned inspector's choice (PATCH /kerkesa/{id}/kompetenca).

The system suggests (the AI's urgency; step 1, or the step after the subject's last measure) and the suggestion
is the preselected default; the team inspector chooses, the choice is saved with who / when, audited, prefilled
into the procesverbal's measure (a draft follows) — and the director only sees it: the API refuses them.
"""

from datetime import datetime

from sqlalchemy import select

from app.db.models import AuditLog, Kerkese, KerkeseAI, MaseShkallezimi, Subjekt
from test_procesverbal import _headers, _new_case, complete, create, patch, team  # noqa: F401 (fixture)


def choose(client, team, who="first", kerkesa_id=None, **body):  # noqa: F811
    body = {"urgjenca": "e_larte", "shkallezim_nivel": 4, **body}
    return client.patch(f"/kerkesa/{kerkesa_id or team['kerkesa_id']}/kompetenca", headers=team["headers"][who], json=body)


def card(client, team, who="first"):  # noqa: F811
    return client.get(f"/kerkesa/{team['kerkesa_id']}", headers=team["headers"][who]).json()["kompetenca"]


def measure(db, rendi):
    return db.scalar(select(MaseShkallezimi).where(MaseShkallezimi.rendi == rendi))


def test_the_card_shows_the_suggestion_and_who_may_change_it(client, db, team):  # noqa: F811
    state = card(client, team)
    assert (state["zgjedhur"], state["zgjedhur_nga"], state["zgjedhur_at"], state["mund_ta_ndryshoje"]) == (
        False, None, None, True)
    # no AI urgency on this case: "mesme" by default; no earlier measure of the subject: step 1
    assert state["propozimi"] == {"urgjenca": "mesme", "shkallezim_nivel": 1,
                                  "arsyeja_urgjences": {"kodi": "parazgjedhur"}, "arsyeja_nivelit": {"kodi": "hera_pare"}}
    assert card(client, team, "second")["mund_ta_ndryshoje"] is True  # the whole team
    assert card(client, team, "director")["mund_ta_ndryshoje"] is False  # read-only for the director
    # the AI's urgency, with its confidence, is the suggestion once there is one
    db.execute(KerkeseAI.__table__.update().where(KerkeseAI.kerkesa_id == team["kerkesa_id"])
               .values(urgjenca_propozuar="e_larte"))
    db.commit()
    assert card(client, team)["propozimi"]["arsyeja_urgjences"] == {"kodi": "ai", "besueshmeria": 0.9}


def test_the_team_inspector_chooses_it_saved_and_audited(client, db, team):  # noqa: F811
    before = datetime.now().replace(microsecond=0)
    response = choose(client, team, who="second", urgjenca="e_ulet", shkallezim_nivel=3)
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["urgjenca"], body["shkallezim_nivel"], body["kompetenca_zgjedhur"]) == ("e_ulet", 3, True)
    state = body["kompetenca"]
    assert (state["urgjenca"], state["shkallezim_nivel"], state["zgjedhur"]) == ("e_ulet", 3, True)
    assert state["zgjedhur_nga"]["id"] == team["people"]["second"].id
    assert datetime.fromisoformat(state["zgjedhur_at"]) >= before
    # the director sees the same values, read-only
    seen = card(client, team, "director")
    assert (seen["urgjenca"], seen["shkallezim_nivel"], seen["zgjedhur"], seen["mund_ta_ndryshoje"]) == (
        "e_ulet", 3, True, False)
    # the lists carry the step and that it was chosen (the row badge)
    [row] = [r for r in client.get("/kerkesa/te-miat", headers=team["headers"]["first"]).json()
             if r["id"] == team["kerkesa_id"]]
    assert (row["shkallezim_nivel"], row["kompetenca_zgjedhur"]) == (3, True)
    db.commit()
    [audit] = db.scalars(select(AuditLog).where(AuditLog.veprimi == "kompetenca_zgjedhur")).all()
    assert (audit.perdoruesi_id, audit.kerkesa_id, audit.eshte_ai) == (team["people"]["second"].id, team["kerkesa_id"], False)
    assert audit.vlera_vjeter == {"urgjenca": None, "shkallezim_nivel": 2, "zgjedhur_nga": None}
    assert audit.vlera_re == {"urgjenca": "e_ulet", "shkallezim_nivel": 3, "zgjedhur_nga": team["people"]["second"].id,
                              "si_propozimi": False}


def test_the_director_and_everyone_else_are_refused(client, db, team, make_user, login, auth_header):  # noqa: F811
    refused = choose(client, team, who="director")
    assert (refused.status_code, refused.json()["code"]) == (403, "kompetenca_vetem_inspektori")
    outsider = choose(client, team, who="outsider")
    assert (outsider.status_code, outsider.json()["code"]) == (403, "case_forbidden")
    url = f"/kerkesa/{team['kerkesa_id']}/kompetenca"
    admin = auth_header(login(make_user("admin").email)["access_token"])
    assert client.patch(url, headers=admin, json={"urgjenca": "mesme", "shkallezim_nivel": 1}).status_code == 403
    assert client.patch(url, json={"urgjenca": "mesme", "shkallezim_nivel": 1}).status_code == 401
    for bad in ({"urgjenca": "mesme", "shkallezim_nivel": 5}, {"urgjenca": "x", "shkallezim_nivel": 1}, {"urgjenca": "mesme"}):
        assert client.patch(url, headers=team["headers"]["first"], json=bad).status_code == 422
    db.commit()
    kerkese = db.get(Kerkese, team["kerkesa_id"])
    db.refresh(kerkese)
    assert (kerkese.shkallezim_nivel, kerkese.kompetenca_zgjedhur_nga) == (2, None)  # nothing changed
    assert db.scalars(select(AuditLog).where(AuditLog.veprimi == "kompetenca_zgjedhur")).all() == []


def test_before_assignment_nobody_chooses_it(client, db, team, make_user):  # noqa: F811
    kerkesa_id = _new_case(client, db, team["headers"]["director"], team["people"]["first"].id)
    kerkese = db.get(Kerkese, kerkesa_id)
    kerkese.status, kerkese.inspektori_id = "per_caktim", None  # back in the queue
    db.commit()
    for who in ("first", "outsider"):
        response = choose(client, team, who=who, kerkesa_id=kerkesa_id)
        assert (response.status_code, response.json()["code"]) == (403, "kompetenca_jo_ne_ekip"), who


def test_the_step_is_prefilled_into_the_procesverbal_and_a_draft_follows(client, db, team):  # noqa: F811
    assert choose(client, team, shkallezim_nivel=4).status_code == 200
    pv = create(client, team).json()
    assert (pv["masa"], pv["masa_id"]) == ("Gjobë", measure(db, 4).id)  # Gjobë → "Krijo vendim" later
    # a new choice: the draft's measure follows (with the date label of a measure that asks for a date)
    assert choose(client, team, shkallezim_nivel=2).status_code == 200
    body = client.get(f"/procesverbal/{pv['id']}", headers=team["headers"]["first"]).json()
    afat = measure(db, 2)
    assert (body["masa_id"], body["masa_emri_dates"]) == (afat.id, afat.emri_dates if afat.kerkon_date else None)
    # the inspector picks another measure in the procesverbal itself: a later choice no longer overrides it
    assert patch(client, team, pv["id"], masa_id=measure(db, 1).id).status_code == 200
    assert choose(client, team, shkallezim_nivel=3).status_code == 200
    body = client.get(f"/procesverbal/{pv['id']}", headers=team["headers"]["first"]).json()
    assert body["masa_id"] == measure(db, 1).id
    db.commit()
    audits = db.scalars(select(AuditLog).where(AuditLog.veprimi == "kompetenca_zgjedhur").order_by(AuditLog.id)).all()
    assert [a.vlera_re.get("procesverbal_masa_id") for a in audits] == [None, afat.id, None]


def test_locked_while_the_procesverbal_is_confirmed_and_closed_with_the_case(client, db, team):  # noqa: F811
    pv = create(client, team).json()
    complete(client, team, pv["id"])
    assert client.post(f"/procesverbal/{pv['id']}/perfundo", headers=team["headers"]["first"]).status_code == 200
    locked = choose(client, team)
    assert (locked.status_code, locked.json()["code"]) == (409, "kompetenca_locked")
    assert card(client, team)["mund_ta_ndryshoje"] is False
    # the case team reopens it (STEP 42: the director only reads): the inspector may change it again
    assert client.post(f"/procesverbal/{pv['id']}/rihap", headers=team["headers"]["first"]).status_code == 200  # the case team reopens (STEP 42)
    assert choose(client, team, shkallezim_nivel=1).status_code == 200
    assert client.post(f"/kerkesa/{team['kerkesa_id']}/anulo", headers=team["headers"]["director"],
                       json={"arsyeja": "Dublikatë"}).status_code == 200
    closed = choose(client, team)
    assert (closed.status_code, closed.json()["code"]) == (409, "kompetenca_case_closed")


def test_a_subject_with_an_earlier_measure_gets_the_next_step(client, db, team):  # noqa: F811
    subjekt = Subjekt(emri="Kafe Bar Dardania", lloji="biznes")
    db.add(subjekt)
    db.commit()
    kerkese = db.get(Kerkese, team["kerkesa_id"])
    kerkese.subjekt_id = subjekt.id
    db.commit()
    pv = create(client, team).json()  # the old case: step 2 (Afat), confirmed
    complete(client, team, pv["id"])
    assert client.post(f"/procesverbal/{pv['id']}/perfundo", headers=team["headers"]["first"]).status_code == 200

    newer = _new_case(client, db, team["headers"]["director"], team["people"]["first"].id)
    db.get(Kerkese, newer).subjekt_id = subjekt.id
    db.commit()
    state = client.get(f"/kerkesa/{newer}", headers=team["headers"]["first"]).json()["kompetenca"]
    assert (state["propozimi"]["shkallezim_nivel"], state["propozimi"]["arsyeja_nivelit"]) == (
        3, {"kodi": "perseritje", "masa_para": 2})
