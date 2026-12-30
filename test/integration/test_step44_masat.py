"""STEP 44: "Masat" is full CRUD for the admin.

Add (validated: a name of 2–80 letters, unique; a date label when it asks for a date), edit, deactivate (no longer
offered in a new procesverbal, kept where it was picked), delete only an unused added one; every change audited.
The 4 escalation steps (rendi 1–4, which "Kompetenca & shkallëzimi" relies on) are edited only.
"""

import pytest
from sqlalchemy import delete, select

from app.db.models import AuditLog, MaseShkallezimi
from test_procesverbal import create, patch, team  # noqa: F401 (fixtures)
from test_procesverbal_konfigurimi import admin, by_name, options  # noqa: F401 (fixtures)


@pytest.fixture(autouse=True)
def only_the_four_steps(db):
    """masat_shkallezimi is not emptied between tests: the added measures are removed after each one."""
    yield
    db.rollback()
    db.execute(delete(MaseShkallezimi).where(MaseShkallezimi.rendi > 4))
    db.commit()


def audits(db, veprimi):
    db.rollback()  # a fresh snapshot (MySQL repeatable read)
    return db.scalars(select(AuditLog).where(AuditLog.veprimi == veprimi)).all()


def test_the_admin_adds_edits_deactivates_and_deletes_a_measure(client, db, admin):  # noqa: F811
    body = client.post("/admin/masat", headers=admin, json={"emri": "Mbyllje e përkohshme", "pershkrimi": "Deri në 30 ditë"})
    assert body.status_code == 201, body.text
    masa = body.json()
    assert (masa["rendi"], masa["aktiv"], masa["baze"], masa["ne_perdorim"]) == (5, True, False, False)
    assert [m["emri"] for m in client.get("/admin/masat", headers=admin).json()][-1] == "Mbyllje e përkohshme"
    assert audits(db, "masa_krijuar")[-1].vlera_re["emri"] == "Mbyllje e përkohshme"

    edited = client.patch(f"/admin/masat/{masa['id']}", headers=admin,
                          json={"emri": "Mbyllje e objektit", "kerkon_date": True, "emri_dates": "Mbyllur deri më"}).json()
    assert (edited["emri"], edited["emri_dates"]) == ("Mbyllje e objektit", "Mbyllur deri më")
    assert audits(db, "masa_ndryshuar")[-1].vlera_vjeter["emri"] == "Mbyllje e përkohshme"

    off = client.patch(f"/admin/masat/{masa['id']}", headers=admin, json={"aktiv": False}).json()
    assert off["aktiv"] is False
    assert client.delete(f"/admin/masat/{masa['id']}", headers=admin).status_code == 204
    assert masa["id"] not in [m["id"] for m in client.get("/admin/masat", headers=admin).json()]
    assert audits(db, "masa_fshire")[-1].entitet_id == masa["id"]


def test_validation(client, admin):  # noqa: F811
    assert client.post("/admin/masat", headers=admin, json={"emri": "X"}).status_code == 422
    assert client.post("/admin/masat", headers=admin, json={"emri": "gjobë"}).json()["code"] == "masa_exists"
    assert client.post("/admin/masat", headers=admin, json={"emri": "Me datë", "kerkon_date": True}).json()["code"] == (
        "masa_date_label_required")
    added = client.post("/admin/masat", headers=admin, json={"emri": "Konfiskim"}).json()
    assert client.patch(f"/admin/masat/{added['id']}", headers=admin, json={"emri": "Vërejtje"}).json()["code"] == "masa_exists"
    assert client.post("/admin/masat", headers=admin, json={"emri": "Konfiskim", "extra": 1}).status_code == 422


def test_the_four_steps_are_edited_only(client, admin):  # noqa: F811
    steps = client.get("/admin/masat", headers=admin).json()[:4]
    assert all(m["baze"] for m in steps)
    gjobe = by_name(steps, "Gjobë")
    assert client.delete(f"/admin/masat/{gjobe['id']}", headers=admin).json()["code"] == "masa_protected"
    assert client.patch(f"/admin/masat/{gjobe['id']}", headers=admin, json={"aktiv": False}).json()["code"] == "masa_protected"
    assert client.delete("/admin/masat/999999", headers=admin).status_code == 404


def test_a_measure_in_use_is_deactivated_not_deleted_and_no_longer_offered(client, db, admin, team):  # noqa: F811
    added = client.post("/admin/masat", headers=admin, json={"emri": "Pezullim aktiviteti"}).json()
    used = create(client, team).json()
    assert by_name(options(client, team, used)["masat"], "Pezullim aktiviteti")
    assert patch(client, team, used["id"], masa_id=added["id"]).status_code == 200
    assert client.get("/admin/masat", headers=admin).json()[-1]["ne_perdorim"] is True
    assert client.delete(f"/admin/masat/{added['id']}", headers=admin).json()["code"] == "masa_in_use"
    client.patch(f"/admin/masat/{added['id']}", headers=admin, json={"aktiv": False})
    # kept on the procesverbal that picked it (offered there, still saved), not offered to a new choice elsewhere
    assert by_name(options(client, team, used)["masat"], "Pezullim aktiviteti")
    assert patch(client, team, used["id"], masa_id=added["id"]).status_code == 200
    assert patch(client, team, used["id"], masa_id=None).status_code == 200
    refused = patch(client, team, used["id"], masa_id=added["id"])
    assert refused.status_code == 422 and refused.json()["code"] == "measure_not_found"
