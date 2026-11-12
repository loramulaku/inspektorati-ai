"""Integration tests: the admin dashboard API (users of every role, categories and
subcategories, statistics, audit log) and its role guards."""

from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.db.models import AuditLog, Kategori, Kerkese, Perdorues, TitullPozite
from helpers import PASSWORD

FORM = {
    "lloji": "ankese", "emri": "Arben", "mbiemri": "Krasniqi", "numri_personal": "1234567890",
    "telefoni": "+383 44 123 456", "lokacioni": "Qendra",
    "pershkrimi": "Mbeturina të hedhura pranë shkollës.", "deklarata_pranuar": "true",
}


@pytest.fixture
def admin(make_user, login, auth_header):
    user = make_user("admin")
    return auth_header(login(user.email)["access_token"]), user


@pytest.fixture
def title_id(db):
    return db.scalar(select(TitullPozite.id))


def new_user(**extra):
    return {"emri": "Drita", "mbiemri": "Gashi", "email": "drita.gashi@example.com", "password": PASSWORD,
            "role": "drejtor", **extra}


# --- users -------------------------------------------------------------------------------------

def test_admin_creates_a_director_who_can_log_in(client, admin, login):
    headers, _ = admin
    response = client.post("/admin/perdorues", headers=headers, json=new_user(email="Drita.Gashi@Example.com"))
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["role"] == "drejtor" and body["aktiv"] is True and body["email"] == "drita.gashi@example.com"
    assert login("drita.gashi@example.com")["user"]["role"] == "drejtor"
    listed = client.get("/admin/perdorues", headers=headers).json()
    assert {"drejtor", "admin"} <= {u["role"] for u in listed}


def test_an_inspector_needs_a_job_title(client, admin, title_id):
    headers, _ = admin
    missing = client.post("/admin/perdorues", headers=headers, json=new_user(role="inspektor"))
    assert missing.status_code == 422 and missing.json()["code"] == "title_required"
    unknown = client.post("/admin/perdorues", headers=headers, json=new_user(role="inspektor", titull_id=999999))
    assert unknown.status_code == 422 and unknown.json()["code"] == "title_not_found"
    ok = client.post("/admin/perdorues", headers=headers, json=new_user(role="inspektor", titull_id=title_id))
    assert ok.status_code == 201
    assert ok.json()["titull_id"] == title_id and ok.json()["titulli"] == "Inspektor i Shërbimeve Publike"


def test_email_must_be_unique(client, admin, make_user):
    headers, _ = admin
    existing = make_user("inspektor")
    response = client.post("/admin/perdorues", headers=headers, json=new_user(email=existing.email))
    assert response.status_code == 409 and response.json()["code"] == "email_taken"


def test_admin_edits_deactivates_and_reactivates(client, db, admin, make_user, login, title_id):
    headers, _ = admin
    target = make_user("inspektor")
    edited = client.patch(f"/admin/perdorues/{target.id}", headers=headers,
                          json={"emri": "Agron", "titull_id": title_id, "telefoni": "044 111 222"})
    assert edited.status_code == 200
    assert (edited.json()["emri"], edited.json()["titull_id"]) == ("Agron", title_id)

    off = client.patch(f"/admin/perdorues/{target.id}", headers=headers, json={"aktiv": False})
    assert off.json()["aktiv"] is False
    assert client.post("/auth/login", json={"email": target.email, "password": PASSWORD}).status_code == 403
    on = client.patch(f"/admin/perdorues/{target.id}", headers=headers, json={"aktiv": True})
    assert on.json()["aktiv"] is True
    assert login(target.email)["access_token"]


def test_admin_promotes_an_inspector_to_director_and_back_needs_a_title(client, admin, make_user):
    headers, _ = admin
    target = make_user("inspektor")
    assert client.patch(f"/admin/perdorues/{target.id}", headers=headers, json={"role": "drejtor"}).status_code == 200
    back = client.patch(f"/admin/perdorues/{target.id}", headers=headers, json={"role": "inspektor"})
    assert back.status_code == 422 and back.json()["code"] == "title_required"


def test_admin_cannot_demote_deactivate_or_delete_themselves(client, admin):
    headers, me = admin
    assert client.patch(f"/admin/perdorues/{me.id}", headers=headers, json={"role": "drejtor"}).json()["code"] == \
        "cannot_demote_self"
    assert client.patch(f"/admin/perdorues/{me.id}", headers=headers, json={"aktiv": False}).json()["code"] == \
        "cannot_disable_self"
    assert client.delete(f"/admin/perdorues/{me.id}", headers=headers).json()["code"] == "cannot_delete_self"


def test_delete_is_blocked_by_history_and_allowed_when_clean(client, db, admin, make_user):
    headers, _ = admin
    clean = make_user("drejtor")
    assert client.delete(f"/admin/perdorues/{clean.id}", headers=headers).status_code == 204
    db.commit()
    assert db.scalar(select(Perdorues.id).where(Perdorues.id == clean.id)) is None

    busy = make_user("inspektor")
    assert client.post("/kerkesa", data=FORM).status_code == 201
    db.commit()
    db.scalar(select(Kerkese).order_by(Kerkese.id.desc())).inspektori_id = busy.id  # has a case
    db.commit()
    blocked = client.delete(f"/admin/perdorues/{busy.id}", headers=headers)
    assert blocked.status_code == 409 and blocked.json()["code"] == "user_has_history"
    db.commit()
    assert db.scalar(select(Perdorues.id).where(Perdorues.id == busy.id)) == busy.id  # nothing broken: deactivate instead

    audited = make_user("drejtor")
    db.add(AuditLog(perdoruesi_id=audited.id, veprimi="test", eshte_ai=False))
    db.commit()
    assert client.delete(f"/admin/perdorues/{audited.id}", headers=headers).status_code == 409
    assert client.delete("/admin/perdorues/999999", headers=headers).status_code == 404


# --- categories & subcategories ------------------------------------------------------------------

def test_categories_list_the_sector_with_its_13_protected_subcategories(client, admin):
    headers, _ = admin
    sectors = client.get("/admin/kategorite", headers=headers).json()
    assert [s["emri"] for s in sectors] == ["Shërbime Publike"]
    assert sectors[0]["mbrojtur"] is True
    assert len(sectors[0]["nenkategorite"]) == 13 and all(s["mbrojtur"] for s in sectors[0]["nenkategorite"])


def test_admin_adds_edits_and_deletes_a_new_category_and_subcategory(client, admin):
    headers, _ = admin
    created = client.post("/admin/kategorite", headers=headers, json={"emri": "Ndërtimi", "pershkrimi": "Leje"})
    assert created.status_code == 201
    sector_id = created.json()["id"]
    assert client.post("/admin/kategorite", headers=headers, json={"emri": "Ndërtimi"}).json()["code"] == "category_exists"

    sub = client.post("/admin/nenkategorite", headers=headers, json={"emri": "Ndërtim pa leje", "parent_id": sector_id})
    assert sub.status_code == 201 and sub.json()["mbrojtur"] is False
    sub_id = sub.json()["id"]
    renamed = client.patch(f"/admin/nenkategorite/{sub_id}", headers=headers, json={"emri": "Ndërtime pa leje"})
    assert renamed.json()["emri"] == "Ndërtime pa leje"
    assert client.patch(f"/admin/kategorite/{sector_id}", headers=headers,
                        json={"emri": "Ndërtimi & Urbanizmi"}).json()["emri"] == "Ndërtimi & Urbanizmi"

    # the sector still has a subcategory: in use
    in_use = client.delete(f"/admin/kategorite/{sector_id}", headers=headers)
    assert in_use.status_code == 409 and in_use.json()["code"] == "category_in_use"
    assert client.delete(f"/admin/nenkategorite/{sub_id}", headers=headers).status_code == 204
    assert client.delete(f"/admin/kategorite/{sector_id}", headers=headers).status_code == 204
    assert client.get("/admin/nenkategorite", headers=headers).status_code == 200


def test_subcategory_used_by_a_complaint_cannot_be_deleted(client, db, admin):
    headers, _ = admin
    sector_id = client.get("/admin/kategorite", headers=headers).json()[0]["id"]
    sub_id = client.post("/admin/nenkategorite", headers=headers,
                         json={"emri": "Tregu i kafshëve", "parent_id": sector_id}).json()["id"]
    assert client.post("/kerkesa", data=FORM).status_code == 201
    db.commit()
    db.scalar(select(Kerkese).order_by(Kerkese.id.desc())).kategori_id = sub_id
    db.commit()
    blocked = client.delete(f"/admin/nenkategorite/{sub_id}", headers=headers)
    assert blocked.status_code == 409 and blocked.json()["code"] == "category_in_use"
    listed = {s["id"]: s for s in client.get("/admin/nenkategorite", headers=headers).json()}
    assert listed[sub_id]["ne_perdorim"] == 1


def test_seeded_categories_are_protected(client, db, admin):
    headers, _ = admin
    sector = client.get("/admin/kategorite", headers=headers).json()[0]
    parking = next(s for s in sector["nenkategorite"] if s["emri"] == "Parkim")
    for call in (
        client.patch(f"/admin/nenkategorite/{parking['id']}", headers=headers, json={"emri": "Parkimi"}),
        client.delete(f"/admin/nenkategorite/{parking['id']}", headers=headers),
        client.patch(f"/admin/kategorite/{sector['id']}", headers=headers, json={"emri": "Shërbimet"}),
        client.delete(f"/admin/kategorite/{sector['id']}", headers=headers),
    ):
        assert call.status_code == 409 and call.json()["code"] == "category_protected"
    # the description may change
    edited = client.patch(f"/admin/nenkategorite/{parking['id']}", headers=headers, json={"pershkrimi": "Parkim i gabuar"})
    assert edited.status_code == 200 and edited.json()["pershkrimi"] == "Parkim i gabuar"
    db.get(Kategori, parking["id"]).pershkrimi = parking["pershkrimi"]
    db.commit()


def test_invalid_category_requests(client, admin):
    headers, _ = admin
    sector_id = client.get("/admin/kategorite", headers=headers).json()[0]["id"]
    sub_id = client.get("/admin/kategorite", headers=headers).json()[0]["nenkategorite"][0]["id"]
    assert client.post("/admin/nenkategorite", headers=headers, json={"emri": "Xx", "parent_id": 999999}).status_code == 422
    assert client.post("/admin/nenkategorite", headers=headers, json={"emri": "Xx", "parent_id": sub_id}).status_code == 422
    assert client.post("/admin/kategorite", headers=headers, json={"emri": "X"}).status_code == 422  # too short
    assert client.patch(f"/admin/kategorite/{sub_id}", headers=headers, json={"pershkrimi": "x"}).status_code == 404
    assert client.patch(f"/admin/nenkategorite/{sector_id}", headers=headers, json={"pershkrimi": "x"}).status_code == 404


# --- statistics & audit --------------------------------------------------------------------------------

def test_statistics_numbers(client, db, admin, make_user):
    headers, _ = admin
    inspector = make_user("inspektor")
    make_user("inspektor", aktiv=False)
    for _ in range(3):
        assert client.post("/kerkesa", data=FORM).status_code == 201
    db.commit()
    rows = db.scalars(select(Kerkese).order_by(Kerkese.id)).all()
    parking = db.scalar(select(Kategori).where(Kategori.emri == "Parkim"))
    rows[0].status, rows[0].inspektori_id, rows[0].kategori_id = "caktuar", inspector.id, parking.id
    rows[1].status, rows[1].inspektori_id = "anuluar", inspector.id
    db.commit()

    stats = client.get("/admin/statistika", headers=headers).json()
    assert stats["gjithsej"] == 3
    assert stats["sipas_statusit"] == {"caktuar": 1, "anuluar": 1, "per_caktim": 1}
    assert stats["inspektore_aktive"] == 1 and stats["te_anuluara"] == 1
    mine = next(i for i in stats["sipas_inspektorit"] if i["id"] == inspector.id)
    assert (mine["gjithsej"], mine["aktive"]) == (2, 1)
    by_category = {(c["sektori"], c["nenkategoria"]): c["numri"] for c in stats["sipas_kategorise"]}
    assert by_category[("Shërbime Publike", "Parkim")] == 1 and by_category[(None, None)] == 2


def test_audit_log_filters_and_pages(client, db, admin, make_user):
    headers, me = admin
    other = make_user("drejtor")
    for i in range(30):
        db.add(AuditLog(perdoruesi_id=me.id if i % 2 else other.id, veprimi="caktim_propozuar" if i < 20 else "anulim",
                        entiteti="kerkesa", entitet_id=i, eshte_ai=False))
    db.add(AuditLog(perdoruesi_id=None, veprimi="ai_kategorizim", entiteti="kerkesa", eshte_ai=True))
    db.commit()

    first = client.get("/admin/audit?per_page=10", headers=headers).json()
    assert first["total"] == 31 and len(first["rreshtat"]) == 10 and first["page"] == 1
    assert first["rreshtat"][0]["veprimi"] == "ai_kategorizim" and first["rreshtat"][0]["perdoruesi"] is None
    last = client.get("/admin/audit?per_page=10&page=4", headers=headers).json()
    assert len(last["rreshtat"]) == 1
    assert {"anulim", "caktim_propozuar", "ai_kategorizim"} <= set(first["filtrat"]["veprimet"])
    assert first["filtrat"]["entitetet"] == ["kerkesa"]

    by_action = client.get("/admin/audit?veprimi=anulim", headers=headers).json()
    assert by_action["total"] == 10 and {r["veprimi"] for r in by_action["rreshtat"]} == {"anulim"}
    by_user = client.get(f"/admin/audit?perdoruesi_id={other.id}&per_page=100", headers=headers).json()
    assert by_user["total"] == 15 and all(r["perdoruesi"]["id"] == other.id for r in by_user["rreshtat"])
    today = date.today().isoformat()
    assert client.get(f"/admin/audit?nga={today}&deri={today}", headers=headers).json()["total"] == 31
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    assert client.get(f"/admin/audit?nga={tomorrow}", headers=headers).json()["total"] == 0
    assert client.get("/admin/audit?per_page=101", headers=headers).status_code == 422


# --- role guards ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("method, path", [
    ("get", "/admin/perdorues"), ("post", "/admin/perdorues"), ("patch", "/admin/perdorues/1"),
    ("delete", "/admin/perdorues/1"), ("get", "/admin/kategorite"), ("post", "/admin/kategorite"),
    ("patch", "/admin/kategorite/1"), ("delete", "/admin/kategorite/1"), ("get", "/admin/nenkategorite"),
    ("post", "/admin/nenkategorite"), ("patch", "/admin/nenkategorite/1"), ("delete", "/admin/nenkategorite/1"),
    ("get", "/admin/statistika"), ("get", "/admin/audit"), ("get", "/admin/tituj"),
])
def test_only_the_admin_may_use_admin_routes(client, make_user, login, auth_header, method, path):
    kwargs = {"json": {}} if method in ("post", "patch") else {}
    assert getattr(client, method)(path, **kwargs).status_code == 401
    for role in ("inspektor", "drejtor"):
        headers = auth_header(login(make_user(role).email)["access_token"])
        assert getattr(client, method)(path, headers=headers, **kwargs).status_code == 403


def test_an_older_inspector_without_a_title_can_still_be_edited(client, admin, make_user, title_id):
    headers, _ = admin
    legacy = make_user("inspektor")  # created before titles existed: no title
    renamed = client.patch(f"/admin/perdorues/{legacy.id}", headers=headers, json={"emri": "Rregulluar", "titull_id": None})
    assert renamed.status_code == 200 and renamed.json()["emri"] == "Rregulluar"
    titled = client.patch(f"/admin/perdorues/{legacy.id}", headers=headers, json={"titull_id": title_id})
    assert titled.json()["titull_id"] == title_id
    # once an inspector has a title it cannot be removed
    removed = client.patch(f"/admin/perdorues/{legacy.id}", headers=headers, json={"titull_id": None})
    assert removed.status_code == 422 and removed.json()["code"] == "title_required"
