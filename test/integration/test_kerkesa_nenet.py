"""Integration tests (STEP 24): the legal articles of a request — the local RAG search only
suggests (GET /kerkesa/{id}/nenet), an inspector on the case team selects and confirms
(PUT /kerkesa/{id}/nenet/konfirmuara); who confirmed and when is recorded, audited, locked
while the procesverbal is confirmed, and the procesverbal shows the confirmed articles.
"""

from datetime import datetime

from sqlalchemy import select

from app.ai.catalog import load_catalog
from app.db.models import AuditLog, KerkeseNen
from helpers import RAG_TARGETS
from test_procesverbal import complete, create, team  # noqa: F401 (fixture)

NDRICIMI, GROPIMI, LUMI = RAG_TARGETS["ndricimi"], RAG_TARGETS["gropimi"], RAG_TARGETS["lumi"]


def put(client, team, numbers, who="first"):  # noqa: F811
    return client.put(f"/kerkesa/{team['kerkesa_id']}/nenet/konfirmuara", headers=team["headers"][who],
                      json={"nenet": numbers})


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
    director = client.get(f"/kerkesa/{team['kerkesa_id']}/nenet", headers=team["headers"]["director"]).json()
    assert director["mund_te_konfirmoje"] is False  # the director reads, the inspector decides
    assert client.get(f"/kerkesa/{team['kerkesa_id']}/nenet", headers=team["headers"]["outsider"]).json()[
        "mund_te_konfirmoje"] is False


def test_the_inspector_confirms_records_who_and_when_and_it_is_audited(client, db, team):  # noqa: F811
    first, second = team["people"]["first"], team["people"]["second"]
    before = datetime.now().replace(microsecond=0)
    response = put(client, team, [NDRICIMI])
    assert response.status_code == 200, response.text
    [confirmed] = response.json()["konfirmuara"]
    catalog = load_catalog()
    assert (confirmed["nr_katalogut"], confirmed["neni"], confirmed["shkelja"]) == (
        NDRICIMI, catalog[NDRICIMI]["neni"], catalog[NDRICIMI]["shkelja"])
    assert confirmed["konfirmuar_nga"]["id"] == first.id
    row = stored(db, team["kerkesa_id"])[NDRICIMI]
    assert row.konfirmuar_nga == first.id and row.konfirmuar_at >= before

    # the second team member adds another one: the first keeps its who / when
    body = put(client, team, [NDRICIMI, GROPIMI], who="second").json()
    assert [n["nr_katalogut"] for n in body["konfirmuara"]] == [NDRICIMI, GROPIMI]
    rows = stored(db, team["kerkesa_id"])
    assert (rows[NDRICIMI].konfirmuar_nga, rows[NDRICIMI].konfirmuar_at) == (first.id, row.konfirmuar_at)
    assert rows[GROPIMI].konfirmuar_nga == second.id
    # removing one; saving the same selection again changes nothing
    assert [n["nr_katalogut"] for n in put(client, team, [GROPIMI]).json()["konfirmuara"]] == [GROPIMI]
    put(client, team, [GROPIMI])
    db.commit()
    audits = db.scalars(select(AuditLog).where(AuditLog.veprimi == "nenet_konfirmuar").order_by(AuditLog.id)).all()
    assert [(a.vlera_vjeter["nenet"], a.vlera_re["nenet"]) for a in audits] == [
        ([], [NDRICIMI]), ([NDRICIMI], sorted([NDRICIMI, GROPIMI])), (sorted([NDRICIMI, GROPIMI]), [GROPIMI])]
    assert all(a.eshte_ai is False and a.kerkesa_id == team["kerkesa_id"] for a in audits)


def test_role_guards_and_validation(client, team, make_user, login, auth_header):  # noqa: F811
    assert put(client, team, [999999]).status_code == 422 and put(client, team, [999999]).json()["code"] == "nen_not_found"
    assert put(client, team, ["x"]).status_code == 422
    assert client.put(f"/kerkesa/{team['kerkesa_id']}/nenet/konfirmuara", headers=team["headers"]["first"],
                      json={"nenet": list(range(1, 22))}).status_code == 422  # at most 20
    for who in ("director", "outsider"):
        response = put(client, team, [NDRICIMI], who=who)
        assert response.status_code == 403 and response.json()["code"] == "nenet_not_in_team", who
    admin = auth_header(login(make_user("admin").email)["access_token"])
    assert client.put(f"/kerkesa/{team['kerkesa_id']}/nenet/konfirmuara", headers=admin,
                      json={"nenet": [NDRICIMI]}).status_code == 403
    assert client.put(f"/kerkesa/{team['kerkesa_id']}/nenet/konfirmuara", json={"nenet": [NDRICIMI]}).status_code == 401
    assert client.put("/kerkesa/999999/nenet/konfirmuara", headers=team["headers"]["first"],
                      json={"nenet": [NDRICIMI]}).status_code == 404


def test_a_cancelled_case_cannot_change_its_articles(client, team):  # noqa: F811
    put(client, team, [NDRICIMI])
    client.post(f"/kerkesa/{team['kerkesa_id']}/anulo", headers=team["headers"]["director"], json={"arsyeja": "Dublikatë"})
    response = put(client, team, [])
    assert response.status_code == 409 and response.json()["code"] == "nenet_case_closed"


def test_the_procesverbal_records_the_confirmed_articles_and_locks_them(client, db, team, rag_index):  # noqa: F811
    put(client, team, [NDRICIMI, LUMI])
    pv = create(client, team).json()
    assert [n["nr_katalogut"] for n in pv["nenet"]] == [NDRICIMI, LUMI]  # defaulted in from the request
    assert pv["nenet"][0]["konfirmuar_nga"]["id"] == team["people"]["first"].id
    # still editable on the request while the procesverbal is a draft: the procesverbal follows
    put(client, team, [LUMI])
    body = client.get(f"/procesverbal/{pv['id']}", headers=team["headers"]["first"]).json()
    assert [n["nr_katalogut"] for n in body["nenet"]] == [LUMI]

    complete(client, team, pv["id"])
    assert client.post(f"/procesverbal/{pv['id']}/perfundo", headers=team["headers"]["first"]).status_code == 200
    locked = put(client, team, [NDRICIMI])
    assert locked.status_code == 409 and locked.json()["code"] == "nenet_locked"
    state = client.get(f"/kerkesa/{team['kerkesa_id']}/nenet", headers=team["headers"]["first"]).json()
    assert (state["bllokuar"], state["mund_te_konfirmoje"]) == (True, False)
    assert [n["nr_katalogut"] for n in state["konfirmuara"]] == [LUMI]
    # the director reopens: they can change again
    assert client.post(f"/procesverbal/{pv['id']}/rihap", headers=team["headers"]["director"]).status_code == 200
    assert put(client, team, [NDRICIMI]).status_code == 200


def test_before_assignment_any_inspector_confirms_then_only_the_team(client, db, team, make_user, login, auth_header):  # noqa: F811
    """As with the categorization: no team yet → any inspector; assigned → only the case team."""
    from app.db.models import Kerkese

    assert client.post("/kerkesa", data={"lloji": "kerkese", "emri": "Ana", "mbiemri": "B", "numri_personal": "1234567890",
                                         "telefoni": "+383 44 111 222", "lokacioni": "Qendra", "deklarata_pranuar": "true",
                                         "pershkrimi": "Ndriçimi publik nuk punon në rrugën kryesore."}).status_code == 201
    db.commit()
    kerkesa_id = db.scalar(select(Kerkese.id).order_by(Kerkese.id.desc()))
    any_inspector = auth_header(login(make_user("inspektor").email)["access_token"])
    url = f"/kerkesa/{kerkesa_id}/nenet/konfirmuara"
    response = client.put(url, headers=any_inspector, json={"nenet": [NDRICIMI]})
    assert response.status_code == 200, response.text  # not assigned yet
    assert client.put(url, headers=team["headers"]["director"], json={"nenet": []}).status_code == 403  # director reads
    # assigned to the team's primary inspector: the other inspector may no longer change them
    assert client.post(f"/kerkesa/{kerkesa_id}/cakto", headers=team["headers"]["director"],
                       json={"inspektori_id": team["people"]["first"].id}).status_code == 200
    assert client.put(url, headers=any_inspector, json={"nenet": []}).status_code == 403
    assert client.put(url, headers=team["headers"]["first"], json={"nenet": [NDRICIMI, LUMI]}).status_code == 200
    assert sorted(stored(db, kerkesa_id)) == sorted([NDRICIMI, LUMI])
