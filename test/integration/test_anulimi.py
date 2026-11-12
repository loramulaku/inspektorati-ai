"""Integration tests: reassignment ("Ricakto") and case cancellation
(the director cancels; the inspector requests, the director confirms or refuses)."""

import pytest
from sqlalchemy import select

from app.db.models import AuditLog, Kerkese, Njoftim

FORM = {
    "lloji": "ankese", "emri": "Arben", "mbiemri": "Krasniqi", "numri_personal": "1234567890",
    "telefoni": "+383 44 123 456", "lokacioni": "Rruga Dëshmorët",
    "pershkrimi": "Kontejnerët nuk janë zbrazur prej dy javësh.", "deklarata_pranuar": "true",
}


@pytest.fixture
def people(make_user, login, auth_header):
    """A director and two inspectors, each with their auth header."""
    def person(role):
        user = make_user(role)
        return user, auth_header(login(user.email)["access_token"])

    director, first, second = person("drejtor"), person("inspektor"), person("inspektor")
    return {"director": director, "first": first, "second": second}


@pytest.fixture
def assigned(client, db, people):
    """A complaint assigned by the director to the first inspector; returns its id."""
    assert client.post("/kerkesa", data=FORM).status_code == 201
    db.commit()
    kerkesa_id = db.scalar(select(Kerkese.id).order_by(Kerkese.id.desc()))
    (_, dheaders), (first, _) = people["director"], people["first"]
    response = client.post(f"/kerkesa/{kerkesa_id}/cakto", headers=dheaders, json={"inspektori_id": first.id})
    assert response.status_code == 200, response.text
    return kerkesa_id


def notes(db, user):
    db.commit()
    return db.scalars(select(Njoftim).where(Njoftim.perdoruesi_id == user.id).order_by(Njoftim.id)).all()


def actions(db, kerkesa_id):
    db.commit()
    return [a for a in db.scalars(select(AuditLog).where(AuditLog.kerkesa_id == kerkesa_id).order_by(AuditLog.id))]


def kerkese(db, kerkesa_id):
    db.commit()
    return db.get(Kerkese, kerkesa_id)


# --- reassign -------------------------------------------------------------------------------------

def test_reassign_moves_the_case_and_notifies_both_inspectors(client, db, people, assigned, outbox):
    (_, dheaders), (first, _), (second, _) = people["director"], people["first"], people["second"]
    response = client.post(f"/kerkesa/{assigned}/cakto", headers=dheaders, json={"inspektori_id": second.id})
    assert response.status_code == 200
    assert kerkese(db, assigned).inspektori_id == second.id
    assert actions(db, assigned)[-1].veprimi == "rikaktim"
    assert [n.kodi for n in notes(db, second)] == ["kerkesa_caktuar"]
    assert [n.kodi for n in notes(db, first)] == ["kerkesa_caktuar", "kerkesa_larguar"]
    assert [m["to"] for m in outbox] == [first.email, second.email]


def test_reassign_to_the_same_inspector_is_refused(client, people, assigned):
    (_, dheaders), (first, _) = people["director"], people["first"]
    response = client.post(f"/kerkesa/{assigned}/cakto", headers=dheaders, json={"inspektori_id": first.id})
    assert response.status_code == 409 and response.json()["code"] == "already_assigned_to_inspector"


def test_reassign_clears_a_pending_cancellation_request(client, db, people, assigned):
    (_, dheaders), (_, iheaders), (second, _) = people["director"], people["first"], people["second"]
    client.post(f"/kerkesa/{assigned}/kerko-anulim", headers=iheaders, json={"arsyeja": "Dublikatë"})
    client.post(f"/kerkesa/{assigned}/cakto", headers=dheaders, json={"inspektori_id": second.id})
    row = kerkese(db, assigned)
    assert row.anulim_kerkuar_nga is None and row.status == "caktuar"
    assert actions(db, assigned)[-1].vlera_re["kerkesa_anulimi_u_hoq"] is True


# --- path 1: the director cancels --------------------------------------------------------------------

def test_director_cancels_directly(client, db, people, assigned):
    (director, dheaders), (first, iheaders) = people["director"], people["first"]
    response = client.post(f"/kerkesa/{assigned}/anulo", headers=dheaders, json={"arsyeja": "  Kërkesë e dyfishtë  "})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "anuluar" and body["anulimi"]["arsyeja"] == "Kërkesë e dyfishtë"
    assert body["anulimi"]["nga"]["id"] == director.id and body["inspektori"]["id"] == first.id

    row = kerkese(db, assigned)
    assert (row.status, row.anuluar_nga, row.arsyeja_anulimit) == ("anuluar", director.id, "Kërkesë e dyfishtë")
    assert row.anuluar_at is not None and row.inspektori_id == first.id  # the original inspector is kept
    audit = actions(db, assigned)[-1]
    assert (audit.veprimi, audit.eshte_ai, audit.vlera_re["pas_kerkeses"]) == ("anulim", False, False)
    cancelled = notes(db, first)[-1]
    assert (cancelled.lloji, cancelled.kodi, cancelled.shenim) == ("anulim", "kerkesa_anuluar", "Kërkesë e dyfishtë")
    # no longer active work for the inspector; listed as cancelled
    assert client.get("/kerkesa/te-miat", headers=iheaders).json() == []
    assert [k["id"] for k in client.get("/kerkesa/anuluara", headers=iheaders).json()] == [assigned]
    assert client.get("/kerkesa/te-caktuara", headers=dheaders).json() == []


def test_a_waiting_complaint_can_be_cancelled_too(client, db, people):
    (_, dheaders) = people["director"]
    assert client.post("/kerkesa", data=FORM).status_code == 201
    db.commit()
    kerkesa_id = db.scalar(select(Kerkese.id).order_by(Kerkese.id.desc()))
    assert client.post(f"/kerkesa/{kerkesa_id}/anulo", headers=dheaders, json={"arsyeja": "Jashtë kompetencës"}).json()[
        "status"] == "anuluar"
    assert client.get("/kerkesa/per-caktim", headers=dheaders).json()["kerkesat"] == []


def test_cancel_needs_a_reason_and_an_open_case(client, people, assigned):
    (_, dheaders) = people["director"]
    for payload in ({}, {"arsyeja": "   "}):
        response = client.post(f"/kerkesa/{assigned}/anulo", headers=dheaders, json=payload)
        assert response.status_code == 422 and response.json()["code"] == "reason_required"
    assert client.post(f"/kerkesa/{assigned}/anulo", headers=dheaders, json={"arsyeja": "X"}).status_code == 200
    again = client.post(f"/kerkesa/{assigned}/anulo", headers=dheaders, json={"arsyeja": "X"})
    assert again.status_code == 409 and again.json()["code"] == "kerkesa_already_closed"
    assert client.post("/kerkesa/999999/anulo", headers=dheaders, json={"arsyeja": "X"}).status_code == 404


# --- path 2: the inspector requests --------------------------------------------------------------------

def test_request_then_director_confirms_keeping_the_inspectors_reason(client, db, people, assigned):
    (director, dheaders), (first, iheaders) = people["director"], people["first"]
    requested = client.post(f"/kerkesa/{assigned}/kerko-anulim", headers=iheaders, json={"arsyeja": "Problemi u zgjidh"})
    assert requested.status_code == 200
    body = requested.json()
    assert body["status"] == "caktuar" and body["anulim_kerkuar"]["arsyeja"] == "Problemi u zgjidh"
    assert body["anulim_kerkuar"]["nga"]["id"] == first.id
    assert actions(db, assigned)[-1].veprimi == "anulim_kerkese"
    assert notes(db, director)[-1].kodi == "anulim_kerkuar"
    pending = client.get("/kerkesa/te-caktuara", headers=dheaders).json()
    assert pending[0]["id"] == assigned and pending[0]["anulim_kerkuar"]
    # the detail screen shows the badge data
    assert client.get(f"/kerkesa/{assigned}", headers=iheaders).json()["anulim_kerkuar"]["arsyeja"] == "Problemi u zgjidh"

    confirmed = client.post(f"/kerkesa/{assigned}/anulo", headers=dheaders, json={})
    assert confirmed.json()["status"] == "anuluar"
    row = kerkese(db, assigned)
    assert row.arsyeja_anulimit == "Problemi u zgjidh" and row.anulim_kerkuar_nga is None
    assert actions(db, assigned)[-1].vlera_re["pas_kerkeses"] is True
    assert notes(db, first)[-1].kodi == "kerkesa_anuluar"


def test_request_then_director_refuses(client, db, people, assigned):
    (_, dheaders), (first, iheaders) = people["director"], people["first"]
    client.post(f"/kerkesa/{assigned}/kerko-anulim", headers=iheaders, json={"arsyeja": "Nuk ka shkelje"})
    refused = client.post(f"/kerkesa/{assigned}/refuzo-anulim", headers=dheaders,
                          json={"arsyeja": "Kontrolloni sërish në terren"})
    assert refused.status_code == 200
    assert refused.json()["status"] == "caktuar" and refused.json()["anulim_kerkuar"] is None
    assert kerkese(db, assigned).anulim_kerkuar_nga is None
    assert actions(db, assigned)[-1].veprimi == "anulim_refuzuar"
    note = notes(db, first)[-1]
    assert (note.kodi, note.shenim) == ("anulim_refuzuar", "Kontrolloni sërish në terren")
    # nothing pending any more
    again = client.post(f"/kerkesa/{assigned}/refuzo-anulim", headers=dheaders, json={})
    assert again.status_code == 409 and again.json()["code"] == "no_cancellation_request"
    # the inspector may ask again later
    assert client.post(f"/kerkesa/{assigned}/kerko-anulim", headers=iheaders, json={"arsyeja": "Sërish"}).status_code == 200


def test_request_rules(client, db, people, assigned):
    (_, dheaders), (_, first_headers), (_, second_headers) = people["director"], people["first"], people["second"]
    not_mine = client.post(f"/kerkesa/{assigned}/kerko-anulim", headers=second_headers, json={"arsyeja": "X"})
    assert not_mine.status_code == 403 and not_mine.json()["code"] == "not_your_case"
    assert client.post(f"/kerkesa/{assigned}/kerko-anulim", headers=first_headers, json={}).json()["code"] == \
        "reason_required"
    assert client.post(f"/kerkesa/{assigned}/kerko-anulim", headers=first_headers, json={"arsyeja": "X"}).status_code == 200
    twice = client.post(f"/kerkesa/{assigned}/kerko-anulim", headers=first_headers, json={"arsyeja": "Y"})
    assert twice.status_code == 409 and twice.json()["code"] == "cancellation_already_requested"
    client.post(f"/kerkesa/{assigned}/anulo", headers=dheaders, json={})
    closed = client.post(f"/kerkesa/{assigned}/kerko-anulim", headers=first_headers, json={"arsyeja": "Z"})
    assert closed.status_code == 409 and closed.json()["code"] == "not_assigned"


def test_inspector_cannot_cancel_or_refuse_and_admin_cannot_request(client, make_user, login, auth_header, people,
                                                                    assigned):
    (_, iheaders) = people["first"]
    assert client.post(f"/kerkesa/{assigned}/anulo", headers=iheaders, json={"arsyeja": "X"}).status_code == 403
    assert client.post(f"/kerkesa/{assigned}/refuzo-anulim", headers=iheaders, json={}).status_code == 403
    admin = auth_header(login(make_user("admin").email)["access_token"])
    assert client.post(f"/kerkesa/{assigned}/kerko-anulim", headers=admin, json={"arsyeja": "X"}).status_code == 403
    assert client.post(f"/kerkesa/{assigned}/anulo", headers=admin, json={"arsyeja": "X"}).status_code == 403
    assert client.post(f"/kerkesa/{assigned}/anulo", json={"arsyeja": "X"}).status_code == 401


# --- lists -------------------------------------------------------------------------------------------------

def test_cancelled_list_full_for_director_and_admin_own_for_the_inspector(client, db, make_user, login, auth_header,
                                                                          people, assigned):
    (_, dheaders), (second, second_headers) = people["director"], people["second"]
    client.post(f"/kerkesa/{assigned}/anulo", headers=dheaders, json={"arsyeja": "Dyfishtë"})
    admin = auth_header(login(make_user("admin").email)["access_token"])
    for headers in (dheaders, admin):
        listed = client.get("/kerkesa/anuluara", headers=headers).json()
        assert [k["id"] for k in listed] == [assigned]
        assert listed[0]["anulimi"]["arsyeja"] == "Dyfishtë" and listed[0]["inspektori"]
    assert client.get("/kerkesa/anuluara", headers=second_headers).json() == []  # not theirs


def test_my_cases_and_assigned_lists(client, people, assigned):
    (_, dheaders), (first, first_headers), (_, second_headers) = people["director"], people["first"], people["second"]
    mine = client.get("/kerkesa/te-miat", headers=first_headers).json()
    assert [k["id"] for k in mine] == [assigned] and mine[0]["inspektori"]["id"] == first.id
    assert client.get("/kerkesa/te-miat", headers=second_headers).json() == []
    assert [k["id"] for k in client.get("/kerkesa/te-caktuara", headers=dheaders).json()] == [assigned]
    assert client.get("/kerkesa/te-caktuara", headers=first_headers).status_code == 403
    assert client.get("/kerkesa/te-miat", headers=dheaders).status_code == 403


def test_citizen_sees_a_cancelled_case_as_closed_without_the_reason(client, db, people, assigned):
    (_, dheaders) = people["director"]
    client.post(f"/kerkesa/{assigned}/anulo", headers=dheaders, json={"arsyeja": "Shënim i brendshëm sekret"})
    numri = kerkese(db, assigned).numri_gjurmimit
    response = client.get(f"/kerkesa/gjurmo/{numri}")
    assert response.status_code == 200
    assert response.json()["status"] == "anuluar"
    assert all(step["gjendja"] == "kryer" for step in response.json()["timeline"])
    assert "sekret" not in response.text
