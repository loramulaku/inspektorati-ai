"""Integration tests: case assignment (director-in-the-loop), leave, inspector
registration, job titles and notifications.

AI is disabled in tests, so a new complaint goes straight to the director's
queue (status 'per_caktim'). Email is never sent: it is captured (fixture outbox).
"""

from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.db.models import AuditLog, Kerkese, Njoftim, Perdorues, Pushim, TitullPozite
from helpers import PASSWORD

TODAY = date.today()
FORM = {
    "lloji": "ankese", "emri": "Arben", "mbiemri": "Krasniqi", "numri_personal": "1234567890",
    "telefoni": "+383 44 123 456", "lokacioni": "Rruga Dëshmorët",
    "pershkrimi": "Kontejnerët e mbeturinave nuk janë zbrazur prej dy javësh dhe kundërmojnë.",
    "deklarata_pranuar": "true",
}


@pytest.fixture
def director(make_user, login, auth_header):
    user = make_user("drejtor")
    return auth_header(login(user.email)["access_token"]), user


@pytest.fixture
def inspectors(make_user):
    """Four active inspectors, ordered by id."""
    return [make_user("inspektor") for _ in range(4)]


@pytest.fixture
def new_kerkesa(client, db):
    def _new():
        assert client.post("/kerkesa", data=FORM).status_code == 201
        db.commit()
        return db.scalar(select(Kerkese.id).order_by(Kerkese.id.desc()))
    return _new


def proposed(client, headers):
    body = client.get("/kerkesa/per-caktim", headers=headers).json()
    return body["propozuar"]["id"] if body["propozuar"] else None


def assign(client, headers, kerkesa_id, inspector_id):
    return client.post(f"/kerkesa/{kerkesa_id}/cakto", headers=headers, json={"inspektori_id": inspector_id})


def leave(db, inspector, start=TODAY, end=TODAY + timedelta(days=5), returned=None):
    row = Pushim(inspektori_id=inspector.id, lloji="vjetor", data_fillimit=start,
                 data_parashikuar_kthimit=end, data_reale_kthimit=returned)
    db.add(row)
    db.commit()
    return row


# --- the queue -----------------------------------------------------------------------------------

def test_new_complaint_waits_in_the_directors_queue(client, director, inspectors, new_kerkesa):
    headers, _ = director
    kerkesa_id = new_kerkesa()
    body = client.get("/kerkesa/per-caktim", headers=headers).json()
    assert [k["id"] for k in body["kerkesat"]] == [kerkesa_id]
    item = body["kerkesat"][0]
    assert item["numri_gjurmimit"].startswith("VU-") and item["teksti"].startswith("Kontejnerët")
    assert item["lokacioni"] == "Rruga Dëshmorët"
    assert [i["id"] for i in body["te_lire"]] == [i.id for i in inspectors]
    assert body["propozuar"]["id"] == inspectors[0].id  # no history yet: the first one


# --- round-robin proposal ----------------------------------------------------------------------------

def test_round_robin_proposes_the_next_in_turn_and_wraps(client, director, inspectors, new_kerkesa):
    headers, _ = director
    seen = []
    for _ in range(5):
        kerkesa_id = new_kerkesa()
        next_id = proposed(client, headers)
        seen.append(next_id)
        assert assign(client, headers, kerkesa_id, next_id).status_code == 200
    ids = [i.id for i in inspectors]
    assert seen == ids + [ids[0]]  # 1, 2, 3, 4, then back to 1


def test_override_moves_the_rotation_pointer(client, db, director, inspectors, new_kerkesa):
    headers, _ = director
    first = new_kerkesa()
    assert proposed(client, headers) == inspectors[0].id
    # the director picks inspector 3 instead ("Zgjidh tjetër")
    response = assign(client, headers, first, inspectors[2].id)
    assert response.status_code == 200 and response.json()["override"] is True
    new_kerkesa()
    # the next proposal follows the ACTUAL assignment (3), not the proposal (1)
    assert proposed(client, headers) == inspectors[3].id


def test_an_inspector_on_leave_is_skipped(client, db, director, inspectors, new_kerkesa):
    headers, _ = director
    leave(db, inspectors[0])
    new_kerkesa()
    body = client.get("/kerkesa/per-caktim", headers=headers).json()
    assert body["propozuar"]["id"] == inspectors[1].id
    assert inspectors[0].id not in [i["id"] for i in body["te_lire"]]


def test_next_after_last_assigned_skips_someone_who_went_on_leave(client, db, director, inspectors, new_kerkesa):
    headers, _ = director
    assign(client, headers, new_kerkesa(), inspectors[0].id)
    leave(db, inspectors[1])  # goes on leave before the next assignment
    new_kerkesa()
    assert proposed(client, headers) == inspectors[2].id


def test_last_assigned_inspector_no_longer_available_still_continues(client, db, director, inspectors, new_kerkesa):
    headers, _ = director
    assign(client, headers, new_kerkesa(), inspectors[3].id)
    leave(db, inspectors[3])
    new_kerkesa()
    assert proposed(client, headers) == inspectors[0].id  # wraps past the missing one


def test_inactive_inspectors_and_other_roles_are_not_candidates(client, make_user, director, new_kerkesa):
    headers, _ = director
    make_user("inspektor", aktiv=False)
    active = make_user("inspektor")
    make_user("admin")
    new_kerkesa()
    body = client.get("/kerkesa/per-caktim", headers=headers).json()
    assert [i["id"] for i in body["te_lire"]] == [active.id]
    assert body["propozuar"]["id"] == active.id  # a single inspector is always proposed


def test_future_or_finished_leave_does_not_exclude(client, db, director, inspectors, new_kerkesa):
    headers, _ = director
    leave(db, inspectors[0], start=TODAY + timedelta(days=3), end=TODAY + timedelta(days=9))
    leave(db, inspectors[1], start=TODAY - timedelta(days=9), end=TODAY - timedelta(days=1))  # expected back
    leave(db, inspectors[2], start=TODAY - timedelta(days=2), end=TODAY + timedelta(days=2), returned=TODAY)
    new_kerkesa()
    te_lire = [i["id"] for i in client.get("/kerkesa/per-caktim", headers=headers).json()["te_lire"]]
    assert te_lire == [i.id for i in inspectors]


def test_no_available_inspector(client, db, make_user, director, new_kerkesa):
    headers, user = director
    alone = make_user("inspektor")
    leave(db, alone)
    kerkesa_id = new_kerkesa()
    body = client.get("/kerkesa/per-caktim", headers=headers).json()
    assert body["propozuar"] is None and body["te_lire"] == []
    assert [k["id"] for k in body["kerkesat"]] == [kerkesa_id]
    # the director was notified when the complaint entered the queue
    notes = client.get("/njoftimet", headers=headers).json()
    assert notes[0]["kodi"] == "pa_inspektor" and notes[0]["kerkesa_id"] == kerkesa_id
    # nobody can be assigned while on leave
    assert assign(client, headers, kerkesa_id, alone.id).status_code == 409


def test_category_check_filters_by_title(client, db, make_user, director, new_kerkesa):
    """One category today, but the check is live: a title of another category excludes."""
    headers, _ = director
    sector_title = db.scalar(select(TitullPozite))
    other = TitullPozite(emri="Inspektor ndërtimi", kategori_id=None)
    db.add(other)
    db.commit()
    match, untitled, mismatch = make_user("inspektor"), make_user("inspektor"), make_user("inspektor")
    db.get(Perdorues, match.id).titull_id = sector_title.id
    db.get(Perdorues, mismatch.id).titull_id = other.id
    db.commit()
    new_kerkesa()
    te_lire = [i["id"] for i in client.get("/kerkesa/per-caktim", headers=headers).json()["te_lire"]]
    assert te_lire == [match.id, untitled.id]


# --- the director's decision ---------------------------------------------------------------------------

def test_confirm_assigns_the_proposed_inspector(client, db, director, inspectors, new_kerkesa, outbox):
    headers, user = director
    kerkesa_id = new_kerkesa()
    response = assign(client, headers, kerkesa_id, proposed(client, headers))
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "caktuar" and body["override"] is False
    assert body["inspektori"]["id"] == inspectors[0].id and body["caktuar_nga"] == user.id

    db.commit()
    kerkese = db.get(Kerkese, kerkesa_id)
    assert (kerkese.status, kerkese.inspektori_id, kerkese.caktuar_nga) == ("caktuar", inspectors[0].id, user.id)
    assert kerkese.caktuar_at is not None
    audit = db.scalars(select(AuditLog).where(AuditLog.kerkesa_id == kerkesa_id)).all()[-1]
    assert (audit.veprimi, audit.eshte_ai, audit.perdoruesi_id) == ("caktim_propozuar", False, user.id)
    assert audit.vlera_re == {"inspektori_id": inspectors[0].id, "propozuar_id": inspectors[0].id,
                              "override": False, "status": "caktuar"}
    # email captured, never sent
    assert len(outbox) == 1
    assert outbox[0]["to"] == inspectors[0].email
    assert kerkese.numri_gjurmimit in outbox[0]["subject"]
    assert f"/kerkesat/{kerkesa_id}/kategorizim" in outbox[0]["body"]
    # in-app notification for the inspector
    note = db.scalar(select(Njoftim).where(Njoftim.perdoruesi_id == inspectors[0].id))
    assert note.lloji == "caktim" and note.kerkesa_id == kerkesa_id
    # it left the queue
    assert client.get("/kerkesa/per-caktim", headers=headers).json()["kerkesat"] == []


def test_choose_another_is_recorded_as_override(client, db, director, inspectors, new_kerkesa):
    headers, _ = director
    kerkesa_id = new_kerkesa()
    response = assign(client, headers, kerkesa_id, inspectors[1].id)
    assert response.json()["override"] is True
    db.commit()
    audit = db.scalars(select(AuditLog).where(AuditLog.kerkesa_id == kerkesa_id)).all()[-1]
    assert audit.veprimi == "caktim_ndryshuar"
    assert audit.vlera_re["propozuar_id"] == inspectors[0].id and audit.vlera_re["inspektori_id"] == inspectors[1].id


def test_assigned_case_stays_unless_the_director_reassigns(client, db, director, inspectors, new_kerkesa):
    headers, _ = director
    kerkesa_id = new_kerkesa()
    assign(client, headers, kerkesa_id, inspectors[0].id)
    assert assign(client, headers, kerkesa_id, inspectors[2].id).status_code == 200
    db.commit()
    assert db.get(Kerkese, kerkesa_id).inspektori_id == inspectors[2].id
    assert db.scalars(select(AuditLog).where(AuditLog.kerkesa_id == kerkesa_id)).all()[-1].veprimi == "rikaktim"


def test_inspector_who_inspects_other_status_cannot_be_assigned(client, db, director, inspectors, new_kerkesa):
    headers, _ = director
    kerkesa_id = new_kerkesa()
    db.get(Kerkese, kerkesa_id).status = "ne_terren"
    db.commit()
    response = assign(client, headers, kerkesa_id, inspectors[0].id)
    assert response.status_code == 409 and response.json()["code"] == "not_awaiting_assignment"


@pytest.mark.parametrize("who", ["unknown", "drejtor", "inactive"])
def test_invalid_inspector_is_refused(client, make_user, director, new_kerkesa, who):
    headers, user = director
    kerkesa_id = new_kerkesa()
    target = {"unknown": 999999, "drejtor": user.id, "inactive": make_user("inspektor", aktiv=False).id}[who]
    response = assign(client, headers, kerkesa_id, target)
    assert response.status_code == {"unknown": 404, "drejtor": 404, "inactive": 409}[who]


def test_unknown_complaint_is_404(client, director, inspectors):
    headers, _ = director
    response = assign(client, headers, 999999, inspectors[0].id)
    assert response.status_code == 404 and response.json()["code"] == "kerkesa_not_found"


@pytest.mark.parametrize("call", [
    lambda c, h: c.get("/kerkesa/per-caktim", headers=h),
    lambda c, h: c.post("/kerkesa/1/cakto", headers=h, json={"inspektori_id": 1}),
    lambda c, h: c.get("/inspektore", headers=h),
    lambda c, h: c.get("/pushimet", headers=h),
    lambda c, h: c.post("/inspektore/1/pushim", headers=h, json={}),
    lambda c, h: c.patch("/pushim/1/kthim", headers=h, json={}),
    lambda c, h: c.post("/drejtor/inspektore", headers=h, json={}),
])
def test_only_the_director_may_assign_and_manage(client, make_user, login, auth_header, call):
    assert call(client, {}).status_code == 401
    for role in ("inspektor", "admin"):
        headers = auth_header(login(make_user(role).email)["access_token"])
        assert call(client, headers).status_code == 403


# --- leave -----------------------------------------------------------------------------------------------

def test_setting_leave_excludes_from_proposals_and_pick_list(client, director, inspectors, new_kerkesa):
    headers, user = director
    response = client.post(f"/inspektore/{inspectors[0].id}/pushim", headers=headers, json={
        "lloji": "mjekesor", "data_fillimit": TODAY.isoformat(),
        "data_parashikuar_kthimit": (TODAY + timedelta(days=3)).isoformat(),
    })
    assert response.status_code == 201, response.text
    assert response.json()["ne_kohe"] is None and response.json()["data_reale_kthimit"] is None
    new_kerkesa()
    body = client.get("/kerkesa/per-caktim", headers=headers).json()
    assert body["propozuar"]["id"] == inspectors[1].id
    assert inspectors[0].id not in [i["id"] for i in body["te_lire"]]
    listed = {i["id"]: i for i in client.get("/inspektore", headers=headers).json()}
    assert listed[inspectors[0].id]["i_lire"] is False and listed[inspectors[0].id]["pushimi"]["lloji"] == "mjekesor"


def test_return_on_time_gets_a_tick_and_rejoins_the_rotation(client, db, director, inspectors, new_kerkesa):
    headers, _ = director
    row = leave(db, inspectors[0], start=TODAY - timedelta(days=2), end=TODAY + timedelta(days=2))
    response = client.patch(f"/pushim/{row.id}/kthim", headers=headers, json={"data_reale_kthimit": TODAY.isoformat()})
    assert response.status_code == 200
    assert response.json()["ne_kohe"] is True and response.json()["verejtje"] is None
    new_kerkesa()
    assert proposed(client, headers) == inspectors[0].id


def test_late_return_gets_a_warning(client, db, director, inspectors):
    headers, _ = director
    row = leave(db, inspectors[0], start=TODAY - timedelta(days=10), end=TODAY - timedelta(days=3))
    response = client.patch(f"/pushim/{row.id}/kthim", headers=headers, json={"data_reale_kthimit": TODAY.isoformat()})
    body = response.json()
    assert body["ne_kohe"] is False and body["verejtje"] == "Kthim me vonesë: 3 ditë"
    # the director's own note is kept
    row2 = leave(db, inspectors[1], start=TODAY - timedelta(days=5), end=TODAY - timedelta(days=1))
    body2 = client.patch(f"/pushim/{row2.id}/kthim", headers=headers,
                         json={"data_reale_kthimit": TODAY.isoformat(), "verejtje": "Pa njoftim paraprak"}).json()
    assert body2["ne_kohe"] is False and body2["verejtje"] == "Pa njoftim paraprak"


def test_leave_rules(client, db, director, inspectors):
    headers, user = director
    base = {"lloji": "vjetor", "data_fillimit": TODAY.isoformat(),
            "data_parashikuar_kthimit": (TODAY + timedelta(days=5)).isoformat()}
    assert client.post(f"/inspektore/{inspectors[0].id}/pushim", headers=headers, json=base).status_code == 201
    overlap = client.post(f"/inspektore/{inspectors[0].id}/pushim", headers=headers, json=base)
    assert overlap.status_code == 409 and overlap.json()["code"] == "leave_overlap"
    backwards = {**base, "data_parashikuar_kthimit": (TODAY - timedelta(days=1)).isoformat()}
    assert client.post(f"/inspektore/{inspectors[1].id}/pushim", headers=headers, json=backwards).status_code == 422
    assert client.post(f"/inspektore/{user.id}/pushim", headers=headers, json=base).status_code == 404  # not an inspector

    row = db.scalar(select(Pushim).where(Pushim.inspektori_id == inspectors[0].id))
    early = client.patch(f"/pushim/{row.id}/kthim", headers=headers,
                         json={"data_reale_kthimit": (TODAY - timedelta(days=1)).isoformat()})
    assert early.status_code == 422 and early.json()["code"] == "return_before_start"
    assert client.patch(f"/pushim/{row.id}/kthim", headers=headers,
                        json={"data_reale_kthimit": TODAY.isoformat()}).status_code == 200
    again = client.patch(f"/pushim/{row.id}/kthim", headers=headers, json={"data_reale_kthimit": TODAY.isoformat()})
    assert again.status_code == 409 and again.json()["code"] == "leave_already_returned"
    assert client.patch("/pushim/999999/kthim", headers=headers,
                        json={"data_reale_kthimit": TODAY.isoformat()}).status_code == 404
    db.commit()
    actions = [a.veprimi for a in db.scalars(select(AuditLog).where(AuditLog.entiteti == "pushim"))]
    assert actions == ["pushim_caktuar", "pushim_kthim"]
    listed = client.get("/pushimet", headers=headers).json()
    assert listed[0]["inspektori"] == f"{inspectors[0].emri} {inspectors[0].mbiemri}"


# --- STEP 29: the planned return day is the first day back; the inspector's own leaves ---------------------

def test_on_the_planned_return_day_the_inspector_can_be_proposed_again(client, db, director, inspectors, new_kerkesa):
    """Bug: the planned return day still counted as leave (not proposed, not pickable, "on leave")."""
    headers, _ = director
    leave(db, inspectors[0], start=TODAY - timedelta(days=4), end=TODAY)  # back today
    leave(db, inspectors[1], start=TODAY - timedelta(days=4), end=TODAY + timedelta(days=1))  # back tomorrow
    new_kerkesa()
    body = client.get("/kerkesa/per-caktim", headers=headers).json()
    te_lire = [i["id"] for i in body["te_lire"]]
    assert inspectors[0].id in te_lire and inspectors[1].id not in te_lire
    assert body["propozuar"]["id"] == inspectors[0].id
    listed = {i["id"]: i for i in client.get("/inspektore", headers=headers).json()}
    assert listed[inspectors[0].id]["pushimi"] is None and listed[inspectors[0].id]["i_lire"] is True
    assert listed[inspectors[1].id]["pushimi"]["data_parashikuar_kthimit"] == (TODAY + timedelta(days=1)).isoformat()


def test_a_new_leave_may_start_on_the_return_day_of_the_previous_one(client, director, inspectors):
    """Bug: a leave starting on another one's planned return day was refused as an overlap."""
    headers, _ = director
    url = f"/inspektore/{inspectors[0].id}/pushim"
    first = {"lloji": "vjetor", "data_fillimit": TODAY.isoformat(),
             "data_parashikuar_kthimit": (TODAY + timedelta(days=5)).isoformat()}
    assert client.post(url, headers=headers, json=first).status_code == 201
    after = {"lloji": "mjekesor", "data_fillimit": (TODAY + timedelta(days=5)).isoformat(),
             "data_parashikuar_kthimit": (TODAY + timedelta(days=8)).isoformat()}
    assert client.post(url, headers=headers, json=after).status_code == 201
    inside = {**after, "data_fillimit": (TODAY + timedelta(days=4)).isoformat(),
              "data_parashikuar_kthimit": (TODAY + timedelta(days=5)).isoformat()}
    response = client.post(url, headers=headers, json=inside)  # the last day of the first leave
    assert response.status_code == 409 and response.json()["code"] == "leave_overlap"


def test_a_return_in_the_future_is_refused(client, db, director, inspectors):
    """Bug: a future return date closed the leave at once and made the inspector available today."""
    headers, _ = director
    row = leave(db, inspectors[0], start=TODAY - timedelta(days=2), end=TODAY + timedelta(days=3))
    response = client.patch(f"/pushim/{row.id}/kthim", headers=headers,
                            json={"data_reale_kthimit": (TODAY + timedelta(days=1)).isoformat()})
    assert response.status_code == 422 and response.json()["code"] == "return_in_future"
    db.expire_all()
    assert db.get(Pushim, row.id).data_reale_kthimit is None
    today = client.patch(f"/pushim/{row.id}/kthim", headers=headers, json={"data_reale_kthimit": TODAY.isoformat()})
    assert today.status_code == 200 and today.json()["ne_kohe"] is True


def test_an_inspector_sees_only_their_own_leaves(client, db, login, auth_header, director, inspectors):
    headers, boss = director
    response = client.post(f"/inspektore/{inspectors[0].id}/pushim", headers=headers, json={
        "lloji": "vjetor", "data_fillimit": TODAY.isoformat(), "data_parashikuar_kthimit": (TODAY + timedelta(days=4)).isoformat()})
    assert response.json()["regjistruar_nga"] == f"{boss.emri} {boss.mbiemri}"
    leave(db, inspectors[0], start=TODAY - timedelta(days=30), end=TODAY - timedelta(days=20), returned=TODAY - timedelta(days=19))
    leave(db, inspectors[1], start=TODAY - timedelta(days=3), end=TODAY + timedelta(days=3))

    mine = auth_header(login(inspectors[0].email)["access_token"])
    rows = client.get("/pushimet/te-mia", headers=mine).json()
    assert len(rows) == 2 and {r["inspektori_id"] for r in rows} == {inspectors[0].id}
    assert rows[0]["data_fillimit"] == TODAY.isoformat() and rows[0]["regjistruar_nga"] == f"{boss.emri} {boss.mbiemri}"
    other = auth_header(login(inspectors[1].email)["access_token"])
    assert {r["inspektori_id"] for r in client.get("/pushimet/te-mia", headers=other).json()} == {inspectors[1].id}
    assert client.get("/pushimet/te-mia", headers=auth_header(login(inspectors[2].email)["access_token"])).json() == []
    # an inspector never gets the director's list; the director sees everyone's
    assert client.get("/pushimet", headers=mine).status_code == 403
    assert {r["inspektori_id"] for r in client.get("/pushimet", headers=headers).json()} >= {inspectors[0].id, inspectors[1].id}
    assert client.get("/pushimet/te-mia", headers=headers).status_code == 403
    assert client.get("/pushimet/te-mia").status_code == 401


# --- STEP 36: no leave in the past; cancelling a planned leave ------------------------------------------------

def test_a_new_leave_starts_today_or_later_and_returns_after_its_start(client, director, inspectors):
    headers, _ = director
    url = f"/inspektore/{inspectors[0].id}/pushim"
    past = {"lloji": "vjetor", "data_fillimit": (TODAY - timedelta(days=1)).isoformat(),
            "data_parashikuar_kthimit": (TODAY + timedelta(days=3)).isoformat()}
    response = client.post(url, headers=headers, json=past)
    assert response.status_code == 422 and response.json()["code"] == "leave_start_past"
    same_day = {**past, "data_fillimit": TODAY.isoformat(), "data_parashikuar_kthimit": TODAY.isoformat()}
    response = client.post(url, headers=headers, json=same_day)  # the return day is the first day back
    assert response.status_code == 422 and "pas datës së fillimit" in response.text
    ok = {**same_day, "data_parashikuar_kthimit": (TODAY + timedelta(days=1)).isoformat()}
    assert client.post(url, headers=headers, json=ok).status_code == 201


def test_a_planned_leave_is_cancelled_audited_notified_and_counts_nowhere(client, db, login, auth_header, director,
                                                                           inspectors):
    headers, boss = director
    url = f"/inspektore/{inspectors[0].id}/pushim"
    planned = {"lloji": "vjetor", "data_fillimit": (TODAY + timedelta(days=3)).isoformat(),
               "data_parashikuar_kthimit": (TODAY + timedelta(days=8)).isoformat()}
    leave_id = client.post(url, headers=headers, json=planned).json()["id"]
    mine = auth_header(login(inspectors[0].email)["access_token"])
    assert client.post(f"/pushim/{leave_id}/anulo", headers=mine, json={}).status_code == 403  # the director only

    response = client.post(f"/pushim/{leave_id}/anulo", headers=headers, json={"arsyeja": "U shty për në janar"})
    assert response.status_code == 200, response.text
    assert response.json()["anuluar_me"] and response.json()["arsyeja_anulimit"] == "U shty për në janar"
    again = client.post(f"/pushim/{leave_id}/anulo", headers=headers, json={})
    assert again.status_code == 409 and again.json()["code"] == "leave_already_cancelled"
    # gone from the calendar and the inspector's list, no overlap any more, no return to record
    assert leave_id not in [r["id"] for r in client.get("/pushimet", headers=headers).json()]
    assert client.get("/pushimet/te-mia", headers=mine).json() == []
    assert client.post(url, headers=headers, json=planned).status_code == 201
    assert client.patch(f"/pushim/{leave_id}/kthim", headers=headers,
                        json={"data_reale_kthimit": TODAY.isoformat()}).status_code == 404
    db.commit()
    row = db.get(Pushim, leave_id)
    assert row.anuluar_nga == boss.id and row.data_reale_kthimit is None
    audit = db.scalar(select(AuditLog).where(AuditLog.veprimi == "pushim_anuluar"))
    assert audit.perdoruesi_id == boss.id and audit.entitet_id == leave_id
    assert audit.vlera_re["arsyeja"] == "U shty për në janar"
    note = db.scalar(select(Njoftim).where(Njoftim.perdoruesi_id == inspectors[0].id, Njoftim.lloji == "pushim"))
    assert note.kodi == "pushim_anuluar" and note.shenim == "U shty për në janar"
    assert note.parametrat == {"fillimi": (TODAY + timedelta(days=3)).strftime("%d.%m.%Y"),
                               "kthimi": (TODAY + timedelta(days=8)).strftime("%d.%m.%Y")}
    # the reason is optional; a leave that has started can no longer be cancelled
    other = client.post(f"/inspektore/{inspectors[1].id}/pushim", headers=headers, json=planned).json()["id"]
    assert client.post(f"/pushim/{other}/anulo", headers=headers, json={}).status_code == 200
    started = client.post(f"/inspektore/{inspectors[2].id}/pushim", headers=headers, json={
        **planned, "data_fillimit": TODAY.isoformat()}).json()["id"]
    response = client.post(f"/pushim/{started}/anulo", headers=headers, json={})
    assert response.status_code == 409 and response.json()["code"] == "leave_started"
    assert client.post("/pushim/999999/anulo", headers=headers, json={}).status_code == 404


def test_a_cancelled_leave_does_not_take_the_inspector_out_of_the_rotation(client, db, director, inspectors,
                                                                            new_kerkesa):
    headers, _ = director
    row = leave(db, inspectors[0], start=TODAY, end=TODAY + timedelta(days=4))
    row.anuluar_me = date.today()  # the director cancelled it before it began
    db.commit()
    new_kerkesa()
    body = client.get("/kerkesa/per-caktim", headers=headers).json()
    assert inspectors[0].id in [i["id"] for i in body["te_lire"]]
    listed = {i["id"]: i for i in client.get("/inspektore", headers=headers).json()}
    assert listed[inspectors[0].id]["pushimi"] is None


# --- registering inspectors ------------------------------------------------------------------------------

def test_director_registers_an_inspector_who_joins_the_rotation(client, db, login, director, new_kerkesa):
    headers, _ = director
    title = client.get("/tituj", headers=headers).json()[0]
    response = client.post("/drejtor/inspektore", headers=headers, json={
        "emri": "Blerta", "mbiemri": "Hoxha", "email": "Blerta.Hoxha@example.com",
        "password": PASSWORD, "titull_id": title["id"],
    })
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["role"] == "inspektor" and body["aktiv"] is True and body["titull_id"] == title["id"]
    assert body["email"] == "blerta.hoxha@example.com"
    assert login("blerta.hoxha@example.com")["access_token"]
    new_kerkesa()
    assert proposed(client, headers) == body["id"]


@pytest.mark.parametrize("change, code", [
    ({"titull_id": 999999}, 422),
    ({"password": "short"}, 422),
    ({"email": "not-an-email"}, 422),
])
def test_invalid_registration(client, director, change, code):
    headers, _ = director
    title = client.get("/tituj", headers=headers).json()[0]
    payload = {"emri": "A", "mbiemri": "B", "email": "a.b@example.com", "password": PASSWORD,
               "titull_id": title["id"], **change}
    assert client.post("/drejtor/inspektore", headers=headers, json=payload).status_code == code


def test_registering_an_existing_email_is_409(client, make_user, director):
    headers, _ = director
    existing = make_user("inspektor")
    title = client.get("/tituj", headers=headers).json()[0]
    response = client.post("/drejtor/inspektore", headers=headers, json={
        "emri": "A", "mbiemri": "B", "email": existing.email, "password": PASSWORD, "titull_id": title["id"]})
    assert response.status_code == 409 and response.json()["code"] == "email_taken"


# --- job titles (admin) ----------------------------------------------------------------------------------

def test_admin_manages_job_titles(client, make_user, login, auth_header, db):
    headers = auth_header(login(make_user("admin").email)["access_token"])
    seeded = client.get("/admin/tituj", headers=headers).json()
    assert [t["emri"] for t in seeded] == ["Inspektor i Shërbimeve Publike"]
    sector_id = seeded[0]["kategori_id"]
    assert sector_id is not None

    created = client.post("/admin/tituj", headers=headers,
                          json={"emri": "Inspektor i tregjeve", "kategori_id": sector_id})
    assert created.status_code == 201
    title_id = created.json()["id"]
    edited = client.patch(f"/admin/tituj/{title_id}", headers=headers, json={"pershkrimi": "Tregjet e qytetit"})
    assert edited.json()["pershkrimi"] == "Tregjet e qytetit"
    assert client.post("/admin/tituj", headers=headers, json={"emri": "X Y", "kategori_id": 999999}).status_code == 422

    holder = make_user("inspektor")
    db.get(Perdorues, holder.id).titull_id = title_id
    db.commit()
    in_use = client.delete(f"/admin/tituj/{title_id}", headers=headers)
    assert in_use.status_code == 409 and in_use.json()["code"] == "title_in_use"
    db.get(Perdorues, holder.id).titull_id = None
    db.commit()
    assert client.delete(f"/admin/tituj/{title_id}", headers=headers).status_code == 204
    assert client.delete(f"/admin/tituj/{title_id}", headers=headers).status_code == 404


def test_titles_roles(client, make_user, login, auth_header):
    inspector = auth_header(login(make_user("inspektor").email)["access_token"])
    director = auth_header(login(make_user("drejtor").email)["access_token"])
    assert client.get("/tituj", headers=director).status_code == 200
    assert client.get("/tituj", headers=inspector).status_code == 403
    assert client.get("/admin/tituj", headers=director).status_code == 403
    assert client.post("/admin/tituj", headers=director, json={"emri": "X Y"}).status_code == 403


# --- notifications ------------------------------------------------------------------------------------------

def test_inspector_sees_the_assignment_notification(client, login, auth_header, director, inspectors, new_kerkesa):
    headers, _ = director
    kerkesa_id = new_kerkesa()
    assign(client, headers, kerkesa_id, inspectors[0].id)
    mine = client.get("/njoftimet", headers=auth_header(login(inspectors[0].email)["access_token"])).json()
    assert len(mine) == 1
    assert mine[0]["kodi"] == "kerkesa_caktuar" and mine[0]["kerkesa_id"] == kerkesa_id
    assert mine[0]["numri_gjurmimit"].startswith("VU-") and mine[0]["lexuar"] is False
    other = client.get("/njoftimet", headers=auth_header(login(inspectors[1].email)["access_token"])).json()
    assert other == []
