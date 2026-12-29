"""Integration tests (STEP 24, 28): the legal articles of a request — the local RAG search only
suggests (GET /kerkesa/{id}/nenet); an inspector on the assigned case's team confirms them one
by one (POST /kerkesa/{id}/nenet/{nr}) and may undo it (DELETE) — STEP 41: never the director, nobody
before assignment. Who confirmed and when is recorded,
audited, locked while the procesverbal is confirmed, and the procesverbal shows the confirmed articles.
"""

from datetime import datetime

from sqlalchemy import select

from app.ai.catalog import load_catalog
from app.db.models import AuditLog, KerkeseNen
from app.services import nenet as service
from helpers import RAG_TARGETS
from test_procesverbal import complete, create, team  # noqa: F401 (fixture)

NDRICIMI, GROPIMI, LUMI = RAG_TARGETS["ndricimi"], RAG_TARGETS["gropimi"], RAG_TARGETS["lumi"]


def confirm(client, team, nr, who="first"):  # noqa: F811
    return client.post(f"/kerkesa/{team['kerkesa_id']}/nenet/{nr}", headers=team["headers"][who])


def remove(client, team, nr, who="first"):  # noqa: F811
    return client.delete(f"/kerkesa/{team['kerkesa_id']}/nenet/{nr}", headers=team["headers"][who])


def numbers(response):
    assert response.status_code in (200, 201), response.text
    return [n["nr_katalogut"] for n in response.json()["konfirmuara"]]


def stored(db, kerkesa_id):
    db.commit()  # a fresh snapshot (MySQL repeatable read)
    return {row.nr_katalogut: row for row in db.scalars(select(KerkeseNen).where(KerkeseNen.kerkesa_id == kerkesa_id))}


def test_the_suggestions_list_the_articles_with_the_confirmation_state(client, team, rag_index):  # noqa: F811
    body = client.get(f"/kerkesa/{team['kerkesa_id']}/nenet", headers=team["headers"]["first"]).json()
    assert body["rezultatet"] and body["rezultatet"][0]["nr"] == NDRICIMI  # the AI summary, scoped to "Ndriçim publik"
    first = body["rezultatet"][0]
    for key in ("neni", "shkelja", "pershkrimi", "ngjashmeria", "perputhje_e_dobet"):
        assert key in first, key  # the detail the panel shows
    assert (body["burimi_i_pyetjes"], body["fusha"]) == ("permbledhja_ai", "Ndriçim publik")  # "why suggested"
    assert (body["konfirmuara"], body["mund_te_konfirmoje"], body["bllokuar"]) == ([], True, False)
    assert (body["status"], body["procesverbal_id"]) == ("caktuar", None)  # for the next-step link
    director = client.get(f"/kerkesa/{team['kerkesa_id']}/nenet", headers=team["headers"]["director"]).json()
    assert director["mund_te_konfirmoje"] is False  # STEP 41: the director only sees the inspector's choice
    outsider = client.get(f"/kerkesa/{team['kerkesa_id']}/nenet", headers=team["headers"]["outsider"])
    assert (outsider.status_code, outsider.json()["code"]) == (403, "case_forbidden")  # STEP 37: not their case


def test_confirming_and_removing_record_who_and_when_and_are_audited(client, db, team):  # noqa: F811
    first, second = team["people"]["first"], team["people"]["second"]
    before = datetime.now().replace(microsecond=0)
    response = confirm(client, team, NDRICIMI)
    assert response.status_code == 201, response.text
    [confirmed] = response.json()["konfirmuara"]
    catalog = load_catalog()
    assert (confirmed["nr_katalogut"], confirmed["neni"], confirmed["shkelja"]) == (
        NDRICIMI, catalog[NDRICIMI]["neni"], catalog[NDRICIMI]["shkelja"])
    assert confirmed["konfirmuar_nga"]["id"] == first.id
    row = stored(db, team["kerkesa_id"])[NDRICIMI]
    assert row.konfirmuar_nga == first.id and row.konfirmuar_at >= before

    # the second team member adds another one: the first keeps its who / when
    assert set(numbers(confirm(client, team, GROPIMI, who="second"))) == {NDRICIMI, GROPIMI}
    rows = stored(db, team["kerkesa_id"])
    assert (rows[NDRICIMI].konfirmuar_nga, rows[NDRICIMI].konfirmuar_at) == (first.id, row.konfirmuar_at)
    assert rows[GROPIMI].konfirmuar_nga == second.id
    # "Hiq" removes only that one; removing it again says so
    assert numbers(remove(client, team, NDRICIMI, who="second")) == [GROPIMI]
    again = remove(client, team, NDRICIMI)
    assert again.status_code == 404 and again.json()["code"] == "nen_not_confirmed"
    db.commit()
    audits = db.scalars(select(AuditLog).where(AuditLog.veprimi.in_(("nenet_konfirmuar", "nenet_hequr")))
                        .order_by(AuditLog.id)).all()
    both = sorted([NDRICIMI, GROPIMI])
    assert [(a.veprimi, a.perdoruesi_id, a.vlera_vjeter["nenet"], a.vlera_re["nenet"]) for a in audits] == [
        ("nenet_konfirmuar", first.id, [], [NDRICIMI]), ("nenet_konfirmuar", second.id, [NDRICIMI], both),
        ("nenet_hequr", second.id, both, [GROPIMI])]
    assert all(a.eshte_ai is False and a.kerkesa_id == team["kerkesa_id"] for a in audits)


def test_the_same_article_is_confirmed_only_once(client, db, team, monkeypatch):  # noqa: F811
    confirm(client, team, NDRICIMI)
    again = confirm(client, team, NDRICIMI, who="second")
    assert again.status_code == 409 and again.json()["code"] == "nen_already_confirmed"
    # two colleagues at the same moment: the second does not see the first's row yet, the UNIQUE key decides
    with monkeypatch.context() as patched:
        patched.setattr(service, "confirmed_of", lambda db, kerkesa_id: [])
        race = confirm(client, team, NDRICIMI, who="second")
    assert race.status_code == 409 and race.json()["code"] == "nen_already_confirmed"
    assert stored(db, team["kerkesa_id"])[NDRICIMI].konfirmuar_nga == team["people"]["first"].id
    assert len(db.scalars(select(AuditLog).where(AuditLog.veprimi == "nenet_konfirmuar")).all()) == 1


def test_the_request_lists_its_confirmed_articles(client, team):  # noqa: F811
    url, headers = f"/kerkesa/{team['kerkesa_id']}", team["headers"]["first"]
    assert client.get(url, headers=headers).json()["nenet_konfirmuara"] == []
    confirm(client, team, NDRICIMI)
    [article] = client.get(url, headers=headers).json()["nenet_konfirmuara"]
    assert article["nr_katalogut"] == NDRICIMI and article["neni"] == load_catalog()[NDRICIMI]["neni"]
    assert article["konfirmuar_nga"]["id"] == team["people"]["first"].id and article["konfirmuar_at"]


def test_role_guards_and_validation(client, db, team, make_user, login, auth_header):  # noqa: F811
    unknown = confirm(client, team, 999999)
    assert unknown.status_code == 422 and unknown.json()["code"] == "nen_not_found"
    assert confirm(client, team, "x").status_code == 422
    # STEP 41: the director may neither confirm nor undo ("Gjej nenin" is the inspector's); nor an outsider
    for response in (confirm(client, team, NDRICIMI, who="director"), remove(client, team, NDRICIMI, who="director")):
        assert response.status_code == 403 and response.json()["code"] == "nenet_not_in_team"
    assert numbers(confirm(client, team, NDRICIMI)) == [NDRICIMI]
    for response in (confirm(client, team, GROPIMI, who="outsider"), remove(client, team, NDRICIMI, who="outsider"),
                     remove(client, team, NDRICIMI, who="director")):
        assert response.status_code == 403 and response.json()["code"] in ("case_forbidden", "nenet_not_in_team")
    assert numbers(remove(client, team, NDRICIMI)) == []
    url = f"/kerkesa/{team['kerkesa_id']}/nenet/{NDRICIMI}"
    admin = auth_header(login(make_user("admin").email)["access_token"])
    for call in (client.post, client.delete):
        assert call(url, headers=admin).status_code == 403
        assert call(url).status_code == 401  # a citizen has no account
        assert call(f"/kerkesa/999999/nenet/{NDRICIMI}", headers=team["headers"]["first"]).status_code == 404
    assert stored(db, team["kerkesa_id"]) == {}


def test_a_cancelled_case_cannot_change_its_articles(client, team):  # noqa: F811
    confirm(client, team, NDRICIMI)
    client.post(f"/kerkesa/{team['kerkesa_id']}/anulo", headers=team["headers"]["director"], json={"arsyeja": "Dublikatë"})
    for response in (remove(client, team, NDRICIMI), confirm(client, team, GROPIMI)):
        assert response.status_code == 409 and response.json()["code"] == "nenet_case_closed"
    for response in (remove(client, team, NDRICIMI, "director"), confirm(client, team, GROPIMI, "director")):
        assert response.status_code == 403 and response.json()["code"] == "nenet_not_in_team"


def test_the_procesverbal_records_the_confirmed_articles_and_locks_them(client, db, team, rag_index):  # noqa: F811
    confirm(client, team, NDRICIMI)
    confirm(client, team, LUMI)
    pv = create(client, team).json()
    assert {n["nr_katalogut"] for n in pv["nenet"]} == {NDRICIMI, LUMI}  # defaulted in from the request
    assert pv["nenet"][0]["konfirmuar_nga"]["id"] == team["people"]["first"].id
    # still editable while the procesverbal is a draft: the procesverbal follows
    remove(client, team, NDRICIMI)
    body = client.get(f"/procesverbal/{pv['id']}", headers=team["headers"]["first"]).json()
    assert [n["nr_katalogut"] for n in body["nenet"]] == [LUMI]

    complete(client, team, pv["id"])
    assert client.post(f"/procesverbal/{pv['id']}/perfundo", headers=team["headers"]["first"]).status_code == 200
    for locked in (confirm(client, team, NDRICIMI), remove(client, team, LUMI)):
        assert locked.status_code == 409 and locked.json()["code"] == "nenet_locked"
    assert confirm(client, team, NDRICIMI, "director").status_code == 403  # never the director's
    state = client.get(f"/kerkesa/{team['kerkesa_id']}/nenet", headers=team["headers"]["first"]).json()
    assert (state["bllokuar"], state["mund_te_konfirmoje"], state["procesverbal_id"]) == (True, False, pv["id"])
    assert [n["nr_katalogut"] for n in state["konfirmuara"]] == [LUMI]
    # the team reopens (STEP 42: the director only reads): they can change again
    assert client.post(f"/procesverbal/{pv['id']}/rihap", headers=team["headers"]["director"]).status_code == 403
    assert client.post(f"/procesverbal/{pv['id']}/rihap", headers=team["headers"]["first"]).status_code == 200
    assert set(numbers(confirm(client, team, NDRICIMI))) == {LUMI, NDRICIMI}


def test_only_the_team_of_the_assigned_request_chooses(client, db, team, make_user, login, auth_header):  # noqa: F811
    """STEP 41: no team yet → nobody (the assigned inspector chooses); assigned → only the case team."""
    from app.db.models import Kerkese

    assert client.post("/kerkesa", data={"lloji": "kerkese", "emri": "Ana", "mbiemri": "B", "numri_personal": "1234567890",
                                         "telefoni": "+383 44 111 222", "lokacioni": "Qendra", "deklarata_pranuar": "true",
                                         "pershkrimi": "Ndriçimi publik nuk punon në rrugën kryesore."}).status_code == 201
    db.commit()
    kerkesa_id = db.scalar(select(Kerkese.id).order_by(Kerkese.id.desc()))
    any_inspector = auth_header(login(make_user("inspektor").email)["access_token"])
    url = f"/kerkesa/{kerkesa_id}/nenet"
    for headers in (any_inspector, team["headers"]["first"], team["headers"]["director"]):  # not assigned yet
        refused = client.post(f"{url}/{NDRICIMI}", headers=headers)
        assert (refused.status_code, refused.json()["code"]) == (403, "nenet_not_in_team")
    assert client.get(url, headers=any_inspector).json()["mund_te_konfirmoje"] is False
    # assigned to the team's primary inspector: only they choose now
    assert client.post(f"/kerkesa/{kerkesa_id}/cakto", headers=team["headers"]["director"],
                       json={"inspektori_id": team["people"]["first"].id}).status_code == 200
    assert client.post(f"{url}/{NDRICIMI}", headers=any_inspector).status_code == 403
    assert client.post(f"{url}/{LUMI}", headers=team["headers"]["first"]).status_code == 201
    assert sorted(stored(db, kerkesa_id)) == [LUMI]
