"""Integration tests (STEP 22, part 1): submission types and their legal deadlines.

The seed (7/10/15/30/45/60 + Ankesë 30, 45 = default for kërkesa, Ankesë for ankesa),
CRUD by the admin, read-only for the director, 403 for the inspector, the default moving,
and a type in use: deactivated, never deleted. New cases get the default type.
"""

from datetime import date

import pytest
from sqlalchemy import select

from app.db.models import Kerkese, LlojParashtrese
from helpers import PASSWORD


def headers(client, user):
    token = client.post("/auth/login", json={"email": user.email, "password": PASSWORD}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def admin(client, make_user):
    return headers(client, make_user("admin"))


def by_name(client, h, name):
    return next(t for t in client.get("/llojet-parashtreses?te_gjitha=true", headers=h).json() if t["emri"] == name)


def test_the_seed_and_the_defaults(client, admin):
    types = client.get("/llojet-parashtreses", headers=admin).json()
    # the 7 of migration 0010 + the information-request type of migration 0014 (7 days)
    assert sorted(t["afati_dite"] for t in types) == [7, 7, 10, 15, 30, 30, 45, 60]
    defaults = {t["parazgjedhur_per"]: t for t in types if t["parazgjedhur_per"]}
    assert defaults["kerkese"]["afati_dite"] == 45 and "98.2" in defaults["kerkese"]["baza_ligjore"]
    assert defaults["ankese"]["afati_dite"] == 30 and "127" in defaults["ankese"]["baza_ligjore"]
    assert all(t["baza_ligjore"] for t in types) and all(t["aktiv"] for t in types)
    assert all(t["pershkrimi"] for t in types)  # the AI reads each type's description (STEP 26)
    info = next(t for t in types if t["emri"] == "Kërkesë për qasje në dokumente publike / informatë")
    assert info["afati_dite"] == 7 and "06/L-081" in info["baza_ligjore"] and info["parazgjedhur_per"] is None


def test_the_admin_edits_a_type_description(client, admin):
    kind = by_name(client, admin, "Afat i përgjithshëm (45 ditë)")
    response = client.patch(f"/llojet-parashtreses/{kind['id']}", headers=admin, json={"pershkrimi": "  Përshkrim i ri.  "})
    assert response.status_code == 200 and response.json()["pershkrimi"] == "Përshkrim i ri."
    created = client.post("/llojet-parashtreses", headers=admin,
                          json={"emri": "Lloj me përshkrim", "afati_dite": 20, "pershkrimi": "Për testim."})
    assert created.status_code == 201 and created.json()["pershkrimi"] == "Për testim."


def test_admin_crud(client, admin):
    response = client.post("/llojet-parashtreses", headers=admin,
                           json={"emri": "Leje ndërtimi", "afati_dite": 20, "baza_ligjore": "Ligji për ndërtim"})
    assert response.status_code == 201
    created = response.json()
    assert created["afati_dite"] == 20 and created["parazgjedhur_per"] is None and created["ne_perdorim"] == 0
    edited = client.patch(f"/llojet-parashtreses/{created['id']}", headers=admin, json={"afati_dite": 25}).json()
    assert edited["afati_dite"] == 25 and edited["emri"] == "Leje ndërtimi"
    assert client.delete(f"/llojet-parashtreses/{created['id']}", headers=admin).status_code == 204
    assert client.patch(f"/llojet-parashtreses/{created['id']}", headers=admin, json={"aktiv": False}).status_code == 404


@pytest.mark.parametrize("payload", [{"emri": "X", "afati_dite": 10}, {"emri": "Lloj", "afati_dite": 0},
                                     {"emri": "Lloj", "afati_dite": 400}])
def test_invalid_types(client, admin, payload):
    assert client.post("/llojet-parashtreses", headers=admin, json=payload).status_code == 422


def test_the_default_moves_and_cannot_be_removed(client, admin):
    sixty = by_name(client, admin, "Afat 60 ditë")
    general = by_name(client, admin, "Afat i përgjithshëm (45 ditë)")
    assert client.delete(f"/llojet-parashtreses/{general['id']}", headers=admin).json()["code"] == "lloji_default"
    assert client.patch(f"/llojet-parashtreses/{general['id']}", headers=admin,
                        json={"aktiv": False}).json()["code"] == "lloji_default"
    moved = client.patch(f"/llojet-parashtreses/{sixty['id']}", headers=admin, json={"parazgjedhur_per": "kerkese"})
    assert moved.json()["parazgjedhur_per"] == "kerkese"
    assert by_name(client, admin, "Afat i përgjithshëm (45 ditë)")["parazgjedhur_per"] is None
    assert client.patch(f"/llojet-parashtreses/{general['id']}", headers=admin, json={"aktiv": False}).status_code == 200


def test_a_type_in_use_is_deactivated_not_deleted(client, admin, db):
    assert client.post("/kerkesa", data={
        "lloji": "kerkese", "emri": "Arta", "mbiemri": "Berisha", "numri_personal": "1234567890",
        "telefoni": "+383 44 111 222", "lokacioni": "Qendra", "deklarata_pranuar": "true",
        "pershkrimi": "Kërkoj informacion për lejen e punimeve në rrugën tonë."}).status_code == 201
    general = by_name(client, admin, "Afat i përgjithshëm (45 ditë)")
    assert general["ne_perdorim"] == 1
    seven = by_name(client, admin, "Afat 7 ditë")
    case = db.scalar(select(Kerkese))
    case.lloji_parashtreses_id = seven["id"]
    db.commit()
    assert client.delete(f"/llojet-parashtreses/{seven['id']}", headers=admin).json()["code"] == "lloji_in_use"
    response = client.patch(f"/llojet-parashtreses/{seven['id']}", headers=admin, json={"aktiv": False})
    assert response.status_code == 200 and response.json()["aktiv"] is False
    assert all(t["id"] != seven["id"] for t in client.get("/llojet-parashtreses", headers=admin).json())
    assert db.get(LlojParashtrese, seven["id"]) is not None


def test_new_cases_get_the_default_type_and_today(client, db):
    form = {"emri": "Arta", "mbiemri": "Berisha", "numri_personal": "1234567890", "telefoni": "+383 44 111 222",
            "lokacioni": "Qendra", "deklarata_pranuar": "true",
            "pershkrimi": "Mbeturinat nuk janë mbledhur prej dy javësh në lagjen tonë."}
    for lloji in ("kerkese", "ankese"):
        assert client.post("/kerkesa", data={**form, "lloji": lloji}).status_code == 201
    db.commit()
    cases = {c.lloji: c for c in db.scalars(select(Kerkese))}
    assert cases["kerkese"].afati_dite == 45 and cases["ankese"].afati_dite == 30
    assert cases["kerkese"].data_fillimit == date.today() and cases["kerkese"].rezultati == "ne_proces"
    assert db.get(LlojParashtrese, cases["ankese"].lloji_parashtreses_id).parazgjedhur_per == "ankese"


def test_access(client, make_user, admin):
    director = headers(client, make_user("drejtor"))
    inspector = headers(client, make_user("inspektor"))
    assert client.get("/llojet-parashtreses", headers=director).status_code == 200
    assert client.post("/llojet-parashtreses", headers=director, json={"emri": "Lloj", "afati_dite": 9}).status_code == 403
    assert client.get("/llojet-parashtreses", headers=inspector).status_code == 403
    assert client.get("/llojet-parashtreses").status_code == 401
