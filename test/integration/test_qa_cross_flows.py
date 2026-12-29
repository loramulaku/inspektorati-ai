"""Integration tests (QA): the state machine across features — what happens to a case when the
register, the cancellation, the team and the procesverbal act on it in different orders.

Found by the QA review (and fixed):
- G2: the director could reopen the procesverbal of a case already decided in the register
  ("mbyllur") or cancelled; the reopened draft could then never be edited or confirmed again.
  Now refused (409 procesverbal_case_decided) and the "Rihap" button is hidden.
- G19: a volunteer the director later added to the case team still printed "(vullnetar)":
  the flag is now recomputed from the case team when the procesverbal is confirmed.
"""

from datetime import date

from sqlalchemy import select

from app.db.models import Kerkese, ProcesverbalInspektor
from test_procesverbal import complete, create, patch, team  # noqa: F401 (fixture)


def confirmed_pv(client, team):  # noqa: F811
    pv = create(client, team).json()
    complete(client, team, pv["id"])
    response = client.post(f"/procesverbal/{pv['id']}/perfundo", headers=team["headers"]["first"])
    assert response.status_code == 200, response.text
    return pv


def decide_in_register(client, team, rezultati="miratuar"):  # noqa: F811
    return client.patch(f"/evidenca/kerkese/{team['kerkesa_id']}", headers=team["headers"]["director"],
                        json={"rezultati": rezultati, "data_perfundimit": date.today().isoformat()})


def case(db, kerkesa_id):
    db.commit()
    return db.get(Kerkese, kerkesa_id)


# --- G2: no reopening of the procesverbal of a decided / cancelled case ---------------------------------

def test_a_decided_case_cannot_reopen_its_procesverbal(client, db, team):  # noqa: F811
    pv = confirmed_pv(client, team)
    assert decide_in_register(client, team).status_code == 200
    assert case(db, team["kerkesa_id"]).status == "mbyllur"
    # STEP 42: the case team reopens (the director only reads); a decided case: not even the team
    view = client.get(f"/procesverbal/{pv['id']}", headers=team["headers"]["first"]).json()
    assert view["mund_ta_rihape"] is False  # the button is hidden
    response = client.post(f"/procesverbal/{pv['id']}/rihap", headers=team["headers"]["first"])
    assert response.status_code == 409 and response.json()["code"] == "procesverbal_case_decided"
    assert client.get(f"/procesverbal/{pv['id']}", headers=team["headers"]["first"]).json()["status"] == "perfunduar"
    # reopening the decision in the register gives the case back its procesverbal status: then it reopens
    assert decide_in_register(client, team, "ne_proces").status_code == 200
    assert case(db, team["kerkesa_id"]).status == "procesverbal"
    assert client.post(f"/procesverbal/{pv['id']}/rihap", headers=team["headers"]["first"]).status_code == 200
    assert case(db, team["kerkesa_id"]).status == "caktuar"


def test_a_cancelled_case_cannot_reopen_its_procesverbal(client, db, team):  # noqa: F811
    pv = confirmed_pv(client, team)
    assert client.post(f"/kerkesa/{team['kerkesa_id']}/anulo", headers=team["headers"]["director"],
                       json={"arsyeja": "Dublikatë"}).status_code == 200
    response = client.post(f"/procesverbal/{pv['id']}/rihap", headers=team["headers"]["first"])
    assert response.status_code == 409 and response.json()["code"] == "procesverbal_case_decided"
    assert client.get(f"/procesverbal/{pv['id']}", headers=team["headers"]["first"]).json()["mund_ta_rihape"] is False


def test_a_suspended_decision_keeps_the_case_open_for_reopening(client, db, team):  # noqa: F811
    pv = confirmed_pv(client, team)
    assert decide_in_register(client, team, "pezulluar").status_code == 200  # Pezulluar does not close
    assert case(db, team["kerkesa_id"]).status == "procesverbal"
    assert client.post(f"/procesverbal/{pv['id']}/rihap", headers=team["headers"]["first"]).status_code == 200


# --- G19: the voluntary flag follows the case team at confirmation ------------------------------------------

def test_a_volunteer_added_to_the_team_later_is_not_printed_as_voluntary(client, db, team):  # noqa: F811
    pv = create(client, team).json()
    outsider = team["people"]["outsider"]
    rows = [{k: v for k, v in r.items() if k != "vullnetar"} for r in pv["inspektoret"]]
    body = patch(client, team, pv["id"], inspektoret=[*rows, {"inspektori_id": outsider.id, "emri_plote": "Fatos V"}]).json()
    assert body["inspektoret"][-1]["vullnetar"] is True
    # the director then puts the volunteer on the case team; nobody saves the team list again
    assert client.post(f"/kerkesa/{team['kerkesa_id']}/ekipi", headers=team["headers"]["director"],
                       json={"inspektori_id": outsider.id}).status_code == 200
    complete(client, team, pv["id"])
    confirmed = client.post(f"/procesverbal/{pv['id']}/perfundo", headers=team["headers"]["first"]).json()
    assert [r["vullnetar"] for r in confirmed["inspektoret"]] == [False, False, False]
    db.commit()
    assert db.scalar(select(ProcesverbalInspektor.vullnetar).where(
        ProcesverbalInspektor.procesverbal_id == pv["id"], ProcesverbalInspektor.inspektori_id == outsider.id)) is False


def test_a_member_removed_from_the_team_is_printed_as_voluntary(client, db, team):  # noqa: F811
    pv = create(client, team).json()
    second = team["people"]["second"]
    assert client.delete(f"/kerkesa/{team['kerkesa_id']}/ekipi/{second.id}",
                         headers=team["headers"]["director"]).status_code == 200
    complete(client, team, pv["id"])
    confirmed = client.post(f"/procesverbal/{pv['id']}/perfundo", headers=team["headers"]["first"]).json()
    flags = {r["inspektori_id"]: r["vullnetar"] for r in confirmed["inspektoret"]}
    assert flags == {team["people"]["first"].id: False, second.id: True}  # on the form, no longer on the team


# --- other cross-feature orders (expected behaviour, now pinned by tests) -------------------------------------

def test_a_decision_before_the_procesverbal_locks_the_draft_and_the_articles(client, db, team):  # noqa: F811
    pv = create(client, team).json()
    assert decide_in_register(client, team, "hedhur_poshte").status_code == 200
    response = patch(client, team, pv["id"], gjetjet="x")
    assert response.status_code == 409 and response.json()["code"] == "case_not_active"
    locked = client.post(f"/kerkesa/{team['kerkesa_id']}/nenet/120", headers=team["headers"]["first"])
    assert locked.status_code == 409 and locked.json()["code"] == "nenet_case_closed"
    # a decided case cannot be cancelled or reassigned
    assert client.post(f"/kerkesa/{team['kerkesa_id']}/anulo", headers=team["headers"]["director"],
                       json={"arsyeja": "x"}).status_code == 409
    assert client.post(f"/kerkesa/{team['kerkesa_id']}/cakto", headers=team["headers"]["director"],
                       json={"inspektori_id": team["people"]["second"].id}).status_code == 409


def test_a_cancelled_case_leaves_the_register_and_the_alerts(client, db, team):  # noqa: F811
    from app.services import afatet

    assert client.post(f"/kerkesa/{team['kerkesa_id']}/anulo", headers=team["headers"]["director"],
                       json={"arsyeja": "Dublikatë"}).status_code == 200
    rows = client.get("/evidenca", headers=team["headers"]["director"]).json()["rreshtat"]
    assert team["kerkesa_id"] not in [r["id"] for r in rows if r["burimi"] == "kerkese"]
    db.commit()
    assert team["kerkesa_id"] not in [c.id for c in afatet.open_cases(db)]
    edit = client.patch(f"/evidenca/kerkese/{team['kerkesa_id']}", headers=team["headers"]["director"],
                        json={"numri_protokollit": "1/1/26"})
    assert edit.status_code == 409 and edit.json()["code"] == "lenda_cancelled"


# --- G20: a procesverbal's PDF cannot be fetched around its access rule ------------------------------------

def test_the_procesverbal_pdf_attachment_follows_the_procesverbal_access(client, db, team, make_user, login,  # noqa: F811
                                                                         auth_header):
    pv = confirmed_pv(client, team)
    attachment_id = client.get(f"/procesverbal/{pv['id']}", headers=team["headers"]["first"]).json()["pdf_attachment_id"]
    url = f"/attachments/{attachment_id}/download"
    # an inspector neither on the team nor on the form: refused, as on /procesverbal/{id}/pdf
    assert client.get(f"/procesverbal/{pv['id']}/pdf", headers=team["headers"]["outsider"]).status_code == 403
    response = client.get(url, headers=team["headers"]["outsider"])
    assert response.status_code == 403 and response.json()["code"] == "forbidden"
    # the team, the director and the admin may
    admin = auth_header(login(make_user("admin").email)["access_token"])
    for headers in (team["headers"]["first"], team["headers"]["second"], team["headers"]["director"], admin):
        got = client.get(url, headers=headers)
        assert got.status_code == 200 and got.content.startswith(b"%PDF")
    assert client.get(url).status_code == 401
