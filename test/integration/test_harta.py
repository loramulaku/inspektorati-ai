"""Integration tests (STEP 32): the map of complaints on the real API and the MySQL test database.

- the citizen form's optional pin: both or neither, numbers, inside the municipality, saved exact;
- without a pin: the location text is matched offline (approximate) or the case is unlocated;
- /harta/rastet: every filter, the role scoping (director all, inspector own + team, admin 403,
  no login 401), and ONLY the map's fields: never the complainant's identity;
- the director's "Pa vendndodhje" list and placing a case by hand (validated, audited);
- locate_missing for old rows; the case page's vendndodhja; the public /harta/vendet.
"""

import json
from pathlib import Path
from datetime import datetime, timedelta

import pytest
from sqlalchemy import select

from app.db.models import AuditLog, Kategori, Kerkese, KerkesaInspektor, Lokacion
from app.services import harta
from helpers import PASSWORD

TOWN = (42.8236, 20.9675)
PRISHTINA = (42.6629, 21.1655)
FORM = {
    "lloji": "ankese", "emri": "Arben", "mbiemri": "Krasniqi", "numri_personal": "1234567890",
    "email": "arben@example.com", "telefoni": "+383 44 123 456", "adresa": "Rruga e Ibrit 7, Vushtrri",
    "lokacioni": "fshati Pantina", "pershkrimi": "Uji rrjedh në rrugë prej tri ditësh.", "deklarata_pranuar": "true",
}
IDENTITY = ["Arben", "Krasniqi", "1234567890", "arben@example.com", "+383 44 123 456", "Rruga e Ibrit",
            "Uji rrjedh", "fshati Pantina"]
MAP_FIELDS = {"id", "numri", "nenkategoria", "status", "data", "lat", "lng", "perafert", "vendbanimi",
              "inspektori_id", "inspektori", "burimi"}  # burimi: where the point came from (STEP 33)


def submit(client, **changes):
    data = {k: v for k, v in {**FORM, **changes}.items() if v is not None}
    return client.post("/kerkesa", data=data)


def errors(response):
    return {e["loc"][1]: e["msg"].removeprefix("Value error, ") for e in response.json()["detail"]}


@pytest.fixture
def people(make_user):
    return {"director": make_user("drejtor"), "first": make_user("inspektor"), "second": make_user("inspektor"),
            "admin": make_user("admin")}


@pytest.fixture
def headers(client, people):
    def _headers(who):
        response = client.post("/auth/login", json={"email": people[who].email, "password": PASSWORD})
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    return _headers


@pytest.fixture
def subcategory(db, sector):
    def _get(name):
        found = db.scalar(select(Kategori).where(Kategori.emri == name, Kategori.parent_id == sector.id))
        db.commit()
        return found

    return _get


def case(client, db, *, lat=None, lng=None, text="fshati Pantina", status="e_re", inspector=None, category=None,
         created=None):
    """A complaint through the public form, then its state set straight in the DB."""
    point = {"latitude": str(lat), "longitude": str(lng)} if lat is not None else {}
    response = submit(client, lokacioni=text, **point)
    assert response.status_code == 201, response.text
    kerkese = db.scalar(select(Kerkese).where(Kerkese.numri_gjurmimit == response.json()["numri_gjurmimit"]))
    kerkese.status = status
    kerkese.inspektori_id = inspector.id if inspector else None
    kerkese.kategori_id = category.id if category else None
    if created:
        kerkese.created_at = created
    db.commit()
    return kerkese


def location_of(db, kerkese):
    db.commit()
    return db.get(Lokacion, kerkese.lokacion_id, populate_existing=True)  # the session keeps objects after commit


def map_ids(client, headers, who="director", **params):
    response = client.get("/harta/rastet", headers=headers(who), params=params)
    assert response.status_code == 200, response.text
    return {item["id"] for item in response.json()["rastet"]}


# --- the citizen form's pin -----------------------------------------------------------------------------------------

def test_a_pin_inside_the_municipality_is_saved_exact(client, db):
    kerkese = case(client, db, lat=TOWN[0], lng=TOWN[1], text="afër shkollës")
    lokacion = location_of(db, kerkese)
    assert (float(lokacion.latitude), float(lokacion.longitude)) == TOWN
    assert (lokacion.saktesia, lokacion.vendbanimi) == ("e_sakte", "Vushtrri")
    assert lokacion.pershkrimi == "afër shkollës"  # the text field stays as the citizen wrote it


def test_without_a_pin_the_text_gives_an_approximate_point(client, db):
    lokacion = location_of(db, case(client, db, text="fshati Pantina, afër shkollës"))
    assert (lokacion.saktesia, lokacion.vendbanimi) == ("e_perafert", "Pantinë")
    assert harta.inside_municipality(float(lokacion.latitude), float(lokacion.longitude))


def test_text_that_matches_nothing_is_unlocated(client, db):
    lokacion = location_of(db, case(client, db, text="afër shkollës së mesme"))
    assert lokacion.saktesia == "pa_vendndodhje"
    assert lokacion.latitude is None and lokacion.vendbanimi is None


def test_empty_coordinates_count_as_no_pin(client, db):
    response = submit(client, latitude="", longitude="")
    assert response.status_code == 201, response.text


@pytest.mark.parametrize("point", [
    {"latitude": "42.82"},                                # one without the other
    {"longitude": "20.96"},
    {"latitude": "abc", "longitude": "20.96"},           # not a number
    {"latitude": "42.82", "longitude": "nan"},
    {"latitude": "91", "longitude": "20.96"},            # out of range
    {"latitude": "42.82", "longitude": "-181"},
])
def test_invalid_coordinates_are_rejected(client, db, point):
    response = submit(client, **point)
    assert response.status_code == 422
    assert set(errors(response).values()) == {"Koordinatat e vendit nuk janë të vlefshme"}
    db.commit()
    assert db.scalar(select(Kerkese)) is None  # nothing saved


def test_a_pin_outside_the_municipality_is_rejected(client, db):
    response = submit(client, latitude=str(PRISHTINA[0]), longitude=str(PRISHTINA[1]))
    assert response.status_code == 422
    assert errors(response) == {"longitude": "Vendi i zgjedhur është jashtë Komunës së Vushtrrisë"}
    db.commit()
    assert db.scalar(select(Kerkese)) is None


# --- the map API: what it returns --------------------------------------------------------------------------------

def test_the_map_returns_only_the_map_fields_never_the_identity(client, db, people, headers, subcategory):
    exact = case(client, db, lat=TOWN[0], lng=TOWN[1], status="ne_terren", inspector=people["first"],
                 category=subcategory("Ujë & Kanalizim"))
    approximate = case(client, db, text="fshati Pantina")
    case(client, db, text="afër shkollës së mesme")  # unlocated: not on the map
    response = client.get("/harta/rastet", headers=headers("director"))
    assert response.status_code == 200
    body = response.json()
    by_id = {item["id"]: item for item in body["rastet"]}
    assert set(by_id) == {exact.id, approximate.id}
    for item in body["rastet"]:
        assert set(item) == MAP_FIELDS
    assert by_id[exact.id] | {"data": None} == {
        "id": exact.id, "numri": exact.numri_gjurmimit, "nenkategoria": "uje", "status": "ne_terren", "data": None,
        "lat": TOWN[0], "lng": TOWN[1], "perafert": False, "vendbanimi": "Vushtrri", "burimi": "qytetari",
        "inspektori_id": people["first"].id, "inspektori": f"{people['first'].emri} {people['first'].mbiemri}"}
    assert by_id[approximate.id]["perafert"] is True
    assert by_id[approximate.id]["nenkategoria"] == "tjera"  # not categorized yet
    assert body["pa_vendndodhje"] == 1
    assert {"id": people["first"].id, "emri": f"{people['first'].emri} {people['first'].mbiemri}"} in body["inspektoret"]
    text = json.dumps(body, ensure_ascii=False)
    for value in IDENTITY:
        assert value not in text, value


def test_the_unlocated_list_never_shows_the_identity(client, db, people, headers):
    kerkese = case(client, db, text="afër shkollës së mesme")
    response = client.get("/harta/pa-vendndodhje", headers=headers("director"))
    assert response.status_code == 200
    assert response.json() == [{"id": kerkese.id, "numri": kerkese.numri_gjurmimit, "status": "e_re",
                                "data": response.json()[0]["data"], "nenkategoria": "tjera",
                                "lokacioni": "afër shkollës së mesme"}]
    text = json.dumps(response.json(), ensure_ascii=False)
    for value in ["Arben", "Krasniqi", "1234567890", "arben@example.com", "+383 44 123 456", "Uji rrjedh"]:
        assert value not in text


# --- the filters ---------------------------------------------------------------------------------------------------

def test_filter_by_subcategory(client, db, people, headers, subcategory):
    water = case(client, db, category=subcategory("Ujë & Kanalizim"))
    waste = case(client, db, category=subcategory("Mbeturina & Pastërti"))
    other = case(client, db)
    assert map_ids(client, headers, nenkategoria=["uje"]) == {water.id}
    assert map_ids(client, headers, nenkategoria=["uje", "mbeturina"]) == {water.id, waste.id}
    assert map_ids(client, headers, nenkategoria=["tjera"]) == {other.id}


def test_filter_by_status_group(client, db, people, headers):
    waiting = case(client, db, status="per_caktim")
    working = case(client, db, status="procesverbal")
    closed = case(client, db, status="mbyllur")
    cancelled = case(client, db, status="anuluar")
    assert map_ids(client, headers, statusi=["pritje"]) == {waiting.id}
    assert map_ids(client, headers, statusi=["proces"]) == {working.id}
    assert map_ids(client, headers, statusi=["mbyllur", "anuluar"]) == {closed.id, cancelled.id}
    assert map_ids(client, headers, statusi=["e_panjohur"]) == set()
    assert map_ids(client, headers) == {waiting.id, working.id, closed.id, cancelled.id}


def test_filter_by_period_and_custom_dates(client, db, people, headers):
    now = datetime.now()
    recent = case(client, db, created=now - timedelta(days=3))
    month = case(client, db, created=now - timedelta(days=20))
    half_year = case(client, db, created=now - timedelta(days=120))
    old = case(client, db, created=now - timedelta(days=400))
    assert map_ids(client, headers, periudha="7d") == {recent.id}
    assert map_ids(client, headers, periudha="30d") == {recent.id, month.id}
    assert map_ids(client, headers, periudha="6m") == {recent.id, month.id, half_year.id}
    assert map_ids(client, headers, periudha="") == {recent.id, month.id, half_year.id, old.id}
    start, end = (now - timedelta(days=130)).date(), (now - timedelta(days=10)).date()
    assert map_ids(client, headers, periudha="custom", nga=start.isoformat(), deri=end.isoformat()) == {month.id, half_year.id}
    assert map_ids(client, headers, periudha="custom", deri=(now - timedelta(days=300)).date().isoformat()) == {old.id}


def test_filter_by_village_and_inspector(client, db, people, headers):
    town = case(client, db, lat=TOWN[0], lng=TOWN[1], inspector=people["first"])
    pantine = case(client, db, text="fshati Pantina", inspector=people["second"])
    assert map_ids(client, headers, vendbanimi="Vushtrri") == {town.id}
    assert map_ids(client, headers, vendbanimi="Pantinë") == {pantine.id}
    assert map_ids(client, headers, inspektori_id=people["second"].id) == {pantine.id}
    assert map_ids(client, headers, inspektori_id=people["first"].id, vendbanimi="Pantinë") == set()


def test_the_search_narrows_the_map_and_keeps_the_other_filters(client, db, people, headers):
    """STEP 39: q = the search of "Caktimi i rasteve" (ë = e, ç = c, capitals do not matter)."""
    people["first"].emri, people["first"].mbiemri = "Dritëro", "Çeku"
    db.commit()
    town = case(client, db, lat=TOWN[0], lng=TOWN[1], text="Rruga e Çarshisë", inspector=people["first"])
    pantine = case(client, db, text="fshati Pantina", inspector=people["second"])
    assert map_ids(client, headers, q="carshise") == {town.id}
    assert map_ids(client, headers, q="CEKU") == {town.id}  # the inspector
    assert map_ids(client, headers, q="pantine") == {pantine.id}  # the village (ë)
    assert map_ids(client, headers, q=pantine.numri_gjurmimit.lower()) == {pantine.id}
    assert map_ids(client, headers, q="carshise", vendbanimi="Pantinë") == set()  # with the other filters
    assert map_ids(client, headers, q="asnjëgjë") == set()
    assert map_ids(client, headers, q="") == {town.id, pantine.id}
    # an inspector's search never reaches past their own cases
    assert map_ids(client, headers, "second", q="carshise") == set()
    response = client.get("/harta/rastet", headers=headers("director"), params={"q": "x" * 201})
    assert response.status_code == 422


# --- role scoping ---------------------------------------------------------------------------------------------------

def test_an_inspector_sees_only_own_and_team_cases(client, db, people, headers):
    own = case(client, db, inspector=people["first"])
    team = case(client, db, inspector=people["second"])
    removed = case(client, db, inspector=people["second"])
    others = case(client, db, inspector=people["second"])
    unassigned = case(client, db)
    db.add(KerkesaInspektor(kerkesa_id=team.id, inspektori_id=people["first"].id, aktiv=True))
    db.add(KerkesaInspektor(kerkesa_id=removed.id, inspektori_id=people["first"].id, aktiv=False))
    db.commit()
    assert map_ids(client, headers, "first") == {own.id, team.id}
    # the inspector filter is the director's: an inspector cannot widen their scope with it
    assert map_ids(client, headers, "first", inspektori_id=people["second"].id) == {own.id, team.id}
    assert map_ids(client, headers, "director") == {own.id, team.id, removed.id, others.id, unassigned.id}
    body = client.get("/harta/rastet", headers=headers("first")).json()
    assert "inspektoret" not in body and "pa_vendndodhje" not in body


def test_access_guards(client, db, people, headers):
    kerkese = case(client, db, text="afër shkollës së mesme")
    for path in ("/harta/rastet", "/harta/pa-vendndodhje"):
        assert client.get(path).status_code == 401
        assert client.get(path, headers=headers("admin")).status_code == 403
    assert client.get("/harta/pa-vendndodhje", headers=headers("first")).status_code == 403
    put = f"/harta/rastet/{kerkese.id}/vendndodhja"
    assert client.put(put, json={"lat": TOWN[0], "lng": TOWN[1]}).status_code == 401
    for who in ("first", "admin"):
        assert client.put(put, json={"lat": TOWN[0], "lng": TOWN[1]}, headers=headers(who)).status_code == 403
    assert location_of(db, kerkese).saktesia == "pa_vendndodhje"


# --- the director places a case by hand ---------------------------------------------------------------------------

def test_the_director_places_an_unlocated_case(client, db, people, headers):
    kerkese = case(client, db, text="afër shkollës së mesme")
    response = client.put(f"/harta/rastet/{kerkese.id}/vendndodhja", json={"lat": TOWN[0], "lng": TOWN[1]},
                          headers=headers("director"))
    assert response.status_code == 200, response.text
    assert response.json() == {"lat": TOWN[0], "lng": TOWN[1], "perafert": False, "vendbanimi": "Vushtrri",
                               "burimi": "drejtori"}
    lokacion = location_of(db, kerkese)
    assert (lokacion.saktesia, lokacion.vendbanimi) == ("e_sakte", "Vushtrri")
    assert lokacion.pershkrimi == "afër shkollës së mesme"
    audit = db.scalar(select(AuditLog).where(AuditLog.veprimi == "vendndodhja_vendosur"))
    assert (audit.perdoruesi_id, audit.kerkesa_id) == (people["director"].id, kerkese.id)
    assert audit.vlera_vjeter == {"lat": None, "lng": None, "saktesia": "pa_vendndodhje", "burimi": None}
    assert audit.vlera_re == {"lat": TOWN[0], "lng": TOWN[1], "saktesia": "e_sakte", "vendbanimi": "Vushtrri",
                              "burimi": "drejtori"}
    assert client.get("/harta/pa-vendndodhje", headers=headers("director")).json() == []
    assert kerkese.id in map_ids(client, headers)


def test_the_director_can_correct_an_approximate_point(client, db, people, headers):
    kerkese = case(client, db, text="fshati Pantina")
    village = next(v for v in harta.villages() if v["emri"] == "Pestovë")
    lng, lat = village["qendra"]
    response = client.put(f"/harta/rastet/{kerkese.id}/vendndodhja", json={"lat": lat, "lng": lng},
                          headers=headers("director"))
    assert response.status_code == 200
    assert response.json()["vendbanimi"] == "Pestovë"
    assert location_of(db, kerkese).saktesia == "e_sakte"


@pytest.mark.parametrize("point, code", [
    ({"lat": PRISHTINA[0], "lng": PRISHTINA[1]}, "location_outside"),
    ({"lat": 95, "lng": 20.9}, "location_invalid"),
])
def test_placing_outside_or_invalid_is_rejected(client, db, people, headers, point, code):
    kerkese = case(client, db, text="afër shkollës së mesme")
    response = client.put(f"/harta/rastet/{kerkese.id}/vendndodhja", json=point, headers=headers("director"))
    assert response.status_code == 422
    assert response.json()["code"] == code
    assert location_of(db, kerkese).saktesia == "pa_vendndodhje"
    db.commit()
    assert db.scalar(select(AuditLog).where(AuditLog.veprimi == "vendndodhja_vendosur")) is None


def test_placing_an_unknown_case_is_404(client, people, headers):
    response = client.put("/harta/rastet/999999/vendndodhja", json={"lat": TOWN[0], "lng": TOWN[1]},
                          headers=headers("director"))
    assert response.status_code == 404


# --- old rows, the case page, the public places -------------------------------------------------------------------

def test_locations_from_before_the_map_are_located_once(client, db, people, headers):
    matched, unmatched = case(client, db, text="Rruga Adem Jashari, Vushtrri"), case(client, db, text="te ura")
    for kerkese in (matched, unmatched):  # as before STEP 32: no point, never tried
        lokacion = location_of(db, kerkese)
        lokacion.latitude = lokacion.longitude = lokacion.saktesia = lokacion.vendbanimi = None
    db.commit()
    assert map_ids(client, headers) == {matched.id}
    assert (location_of(db, matched).saktesia, location_of(db, matched).vendbanimi) == ("e_perafert", "Vushtrri")
    assert location_of(db, unmatched).saktesia == "pa_vendndodhje"
    assert harta.locate_missing(db) == 0  # idempotent: nothing left to try


def test_the_case_page_has_the_point(client, db, people, headers):
    exact = case(client, db, lat=TOWN[0], lng=TOWN[1], inspector=people["first"])
    unlocated = case(client, db, text="afër shkollës së mesme", inspector=people["first"])
    detail = client.get(f"/kerkesa/{exact.id}", headers=headers("first")).json()
    assert detail["vendndodhja"] == {"lat": TOWN[0], "lng": TOWN[1], "perafert": False, "vendbanimi": "Vushtrri",
                                     "burimi": "qytetari"}
    assert client.get(f"/kerkesa/{unlocated.id}", headers=headers("first")).json()["vendndodhja"] is None


def test_every_map_starts_at_the_municipality_building_of_the_osm_data(client):
    """STEP 37: the map data names the municipality building (the OSM townhall of the local data, not
    a point typed in by hand); it lies inside the municipality, in the town."""
    body = client.get("/harta/vendet").json()
    landmarks = json.loads((Path(harta.__file__).parents[2] / "data" / "harta" / "pikat_referimit.geojson").read_text(encoding="utf-8"))
    townhall = next(f for f in landmarks["features"] if f["properties"]["emri"] == "Komuna e Vushtrrisë")
    assert townhall["properties"]["lloji"] == "ndertese_publike"
    assert body["komuna"] == {"emri": "Komuna e Vushtrrisë", "qendra": townhall["geometry"]["coordinates"]}
    lng, lat = body["komuna"]["qendra"]
    assert harta.inside_municipality(lat, lng)
    assert harta.nearest(lat, lng)["fshati"] == "Vushtrri"


def test_the_places_are_public_cached_and_gzipped(client):
    response = client.get("/harta/vendet", headers={"Accept-Encoding": "gzip"})
    assert response.status_code == 200
    assert response.headers["content-encoding"] == "gzip"
    assert "max-age" in response.headers["cache-control"]
    body = response.json()  # the test client un-gzips it
    assert {"kufiri", "fshatrat", "rruget"} <= set(body)
    assert "OpenStreetMap" in json.dumps(body)
    again = client.get("/harta/vendet", headers={"If-None-Match": response.headers["etag"]})
    assert again.status_code == 304
