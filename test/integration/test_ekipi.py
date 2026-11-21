"""Integration tests (STEP 20, part 1): a case assigned to MORE THAN ONE inspector.

Round-robin still proposes one primary; the director adds / removes extra
inspectors; "Ricakto" changes the primary; kerkesat.inspektori_id stays in sync.
"""

from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.db.models import AuditLog, KerkesaInspektor, Kerkese, Njoftim, Pushim

FORM = {
    "lloji": "ankese", "emri": "Arben", "mbiemri": "Krasniqi", "numri_personal": "1234567890",
    "telefoni": "+383 44 123 456", "lokacioni": "Rruga Dëshmorët",
    "pershkrimi": "Kontejnerët nuk janë zbrazur prej dy javësh.", "deklarata_pranuar": "true",
}


@pytest.fixture
def people(make_user, login, auth_header):
    def person(role):
        user = make_user(role)
        return user, auth_header(login(user.email)["access_token"])

    return {name: person(role) for name, role in
            (("director", "drejtor"), ("first", "inspektor"), ("second", "inspektor"), ("third", "inspektor"),
             ("admin", "admin"))}


@pytest.fixture
def assigned(client, db, people):
    """A complaint assigned to the first inspector (the primary)."""
    assert client.post("/kerkesa", data=FORM).status_code == 201
    db.commit()
    kerkesa_id = db.scalar(select(Kerkese.id).order_by(Kerkese.id.desc()))
    response = client.post(f"/kerkesa/{kerkesa_id}/cakto", headers=people["director"][1],
                           json={"inspektori_id": people["first"][0].id})
    assert response.status_code == 200, response.text
    return kerkesa_id


def rows(db, kerkesa_id):
    db.commit()
    db.expire_all()  # see what the API wrote
    return {r.inspektori_id: r for r in db.scalars(select(KerkesaInspektor).where(KerkesaInspektor.kerkesa_id == kerkesa_id))}


def add(client, people, kerkesa_id, who, as_="director"):
    return client.post(f"/kerkesa/{kerkesa_id}/ekipi", headers=people[as_][1], json={"inspektori_id": people[who][0].id})


def test_assignment_creates_the_primary_team_row(db, people, assigned):
    team = rows(db, assigned)
    first = people["first"][0]
    assert list(team) == [first.id]
    assert team[first.id].kryesor and team[first.id].aktiv
    assert team[first.id].caktuar_nga == people["director"][0].id and team[first.id].caktuar_at is not None


def test_director_adds_extra_inspectors(client, db, people, assigned):
    response = add(client, people, assigned, "second")
    assert response.status_code == 200, response.text
    body = response.json()
    assert [(m["id"], m["kryesor"]) for m in body["ekipi"]] == [(people["first"][0].id, True), (people["second"][0].id, False)]
    assert people["second"][0].id not in {i["id"] for i in body["te_lire"]}
    assert people["third"][0].id in {i["id"] for i in body["te_lire"]}
    add(client, people, assigned, "third")
    team = rows(db, assigned)
    assert {i: (r.kryesor, r.aktiv) for i, r in team.items()} == {
        people["first"][0].id: (True, True), people["second"][0].id: (False, True), people["third"][0].id: (False, True)}
    db.commit()
    assert db.get(Kerkese, assigned).inspektori_id == people["first"][0].id  # the primary pointer is unchanged


def test_adding_is_audited_and_notifies_the_inspector(client, db, people, assigned):
    add(client, people, assigned, "second")
    db.commit()
    audit = db.scalars(select(AuditLog).where(AuditLog.kerkesa_id == assigned).order_by(AuditLog.id)).all()[-1]
    assert audit.veprimi == "inspektor_shtuar" and audit.vlera_re == {"inspektori_id": people["second"][0].id}
    assert audit.perdoruesi_id == people["director"][0].id
    notes = db.scalars(select(Njoftim).where(Njoftim.perdoruesi_id == people["second"][0].id)).all()
    assert [n.kodi for n in notes] == ["ekip_shtuar"] and notes[0].kerkesa_id == assigned


def test_removing_an_extra_inspector(client, db, people, assigned):
    add(client, people, assigned, "second")
    second = people["second"][0]
    response = client.delete(f"/kerkesa/{assigned}/ekipi/{second.id}", headers=people["director"][1])
    assert response.status_code == 200
    assert [m["id"] for m in response.json()["ekipi"]] == [people["first"][0].id]
    assert rows(db, assigned)[second.id].aktiv is False  # kept as history
    db.commit()
    assert db.scalars(select(AuditLog.veprimi).where(AuditLog.kerkesa_id == assigned)).all()[-1] == "inspektor_hequr"
    assert [n.kodi for n in db.scalars(select(Njoftim).where(Njoftim.perdoruesi_id == second.id))] == [
        "ekip_shtuar", "ekip_hequr"]
    # a removed inspector may be added again
    assert add(client, people, assigned, "second").status_code == 200
    assert rows(db, assigned)[second.id].aktiv is True


def test_the_primary_cannot_be_removed(client, people, assigned):
    response = client.delete(f"/kerkesa/{assigned}/ekipi/{people['first'][0].id}", headers=people["director"][1])
    assert response.status_code == 409 and response.json()["code"] == "cannot_remove_primary"


def test_removing_someone_not_on_the_team_is_404(client, people, assigned):
    response = client.delete(f"/kerkesa/{assigned}/ekipi/{people['third'][0].id}", headers=people["director"][1])
    assert response.status_code == 404 and response.json()["code"] == "not_in_team"


def test_adding_twice_is_refused(client, people, assigned):
    add(client, people, assigned, "second")
    for who in ("second", "first"):
        response = add(client, people, assigned, who)
        assert response.status_code == 409 and response.json()["code"] == "already_in_team"


def test_an_inspector_on_leave_or_inactive_cannot_be_added(client, db, people, assigned, make_user):
    second = people["second"][0]
    db.add(Pushim(inspektori_id=second.id, lloji="vjetor", data_fillimit=date.today(),
                  data_parashikuar_kthimit=date.today() + timedelta(days=3)))
    db.commit()
    response = add(client, people, assigned, "second")
    assert response.status_code == 409 and response.json()["code"] == "inspector_unavailable"
    inactive = make_user("inspektor", aktiv=False)
    response = client.post(f"/kerkesa/{assigned}/ekipi", headers=people["director"][1], json={"inspektori_id": inactive.id})
    assert response.status_code == 409
    response = client.post(f"/kerkesa/{assigned}/ekipi", headers=people["director"][1],
                           json={"inspektori_id": people["director"][0].id})
    assert response.status_code == 404 and response.json()["code"] == "inspector_not_found"


def test_team_changes_need_an_assigned_case(client, db, people):
    assert client.post("/kerkesa", data=FORM).status_code == 201
    db.commit()
    kerkesa_id = db.scalar(select(Kerkese.id).order_by(Kerkese.id.desc()))
    response = add(client, people, kerkesa_id, "second")
    assert response.status_code == 409 and response.json()["code"] == "team_case_not_assigned"


def test_ricakto_changes_the_primary_and_keeps_the_pointer_in_sync(client, db, people, assigned):
    add(client, people, assigned, "second")
    first, second, third = people["first"][0], people["second"][0], people["third"][0]
    # to an extra member: they become the primary; the old primary leaves the team
    assert client.post(f"/kerkesa/{assigned}/cakto", headers=people["director"][1],
                       json={"inspektori_id": second.id}).status_code == 200
    team = rows(db, assigned)
    assert {i: (r.kryesor, r.aktiv) for i, r in team.items()} == {first.id: (False, False), second.id: (True, True)}
    assert db.get(Kerkese, assigned).inspektori_id == second.id
    # to someone new
    client.post(f"/kerkesa/{assigned}/cakto", headers=people["director"][1], json={"inspektori_id": third.id})
    team = rows(db, assigned)
    assert [i for i, r in team.items() if r.kryesor] == [third.id]
    assert [i for i, r in team.items() if r.aktiv] == [third.id]
    db.commit()
    assert db.get(Kerkese, assigned).inspektori_id == third.id


def test_get_team(client, people, assigned):
    add(client, people, assigned, "second")
    for who in ("director", "admin"):
        body = client.get(f"/kerkesa/{assigned}/ekipi", headers=people[who][1]).json()
        assert [m["kryesor"] for m in body["ekipi"]] == [True, False]


def test_admin_may_manage_the_team(client, people, assigned):
    assert add(client, people, assigned, "second", as_="admin").status_code == 200


def test_inspectors_cannot_manage_the_team(client, people, assigned):
    assert add(client, people, assigned, "second", as_="first").status_code == 403
    assert client.get(f"/kerkesa/{assigned}/ekipi", headers=people["first"][1]).status_code == 403
    assert client.get(f"/kerkesa/{assigned}/ekipi").status_code == 401


def test_an_extra_member_sees_the_case_in_their_list(client, people, assigned):
    assert client.get("/kerkesa/te-miat", headers=people["second"][1]).json() == []
    add(client, people, assigned, "second")
    cases = client.get("/kerkesa/te-miat", headers=people["second"][1]).json()
    assert [c["id"] for c in cases] == [assigned]
    assert [(m["id"], m["kryesor"]) for m in cases[0]["ekipi"]] == [
        (people["first"][0].id, True), (people["second"][0].id, False)]
    client.delete(f"/kerkesa/{assigned}/ekipi/{people['second'][0].id}", headers=people["director"][1])
    assert client.get("/kerkesa/te-miat", headers=people["second"][1]).json() == []


def test_the_directors_assigned_list_shows_the_team(client, people, assigned):
    add(client, people, assigned, "second")
    case = client.get("/kerkesa/te-caktuara", headers=people["director"][1]).json()[0]
    assert [m["id"] for m in case["ekipi"]] == [people["first"][0].id, people["second"][0].id]
    assert case["procesverbal_id"] is None


def test_a_case_assigned_before_teams_existed_still_has_its_primary(client, db, people):
    """Rows assigned before migration 0007 without a team row (the migration backfills them;
    this covers a pointer set directly)."""
    assert client.post("/kerkesa", data=FORM).status_code == 201
    db.commit()
    kerkese = db.scalars(select(Kerkese).order_by(Kerkese.id.desc())).first()
    kerkese.inspektori_id, kerkese.status = people["first"][0].id, "caktuar"
    db.commit()
    body = client.get(f"/kerkesa/{kerkese.id}/ekipi", headers=people["director"][1]).json()
    assert [(m["id"], m["kryesor"]) for m in body["ekipi"]] == [(people["first"][0].id, True)]
    assert add(client, people, kerkese.id, "second").status_code == 200
