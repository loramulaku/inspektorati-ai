"""Integration tests (STEP 33): the system finds the complaint's location by itself, on the real API,
the real gateway (DbStore) with a fake Gemini model, and the MySQL test database.

- the place the categorization answer extracts is stored and resolved offline (source ai, precision);
  a place the text does not mention is dropped; the citizen's pin survives the AI;
- the director or the case's PRIMARY inspector places / corrects a point (a team member or another
  inspector: 403) and the location phrase is learned (who + when, audited); a later complaint with a
  similar phrase is placed from it (source mesuar); a village-only phrase is not learned;
- the director's list of learned aliases: see, edit, delete (validated, audited, director only);
- AI off / budget used up: the offline text match stays, the re-analysis after the reset improves it;
- still exactly ONE Gemini request per complaint.
"""

import copy
import json
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.ai import gateway
from app.core import config
from app.db.models import AuditLog, Kerkese, KerkeseAI, KerkesaInspektor, Lokacion, VendMesuar
from app.services import harta, kategorizim
from helpers import PASSWORD

TOWN = (42.8236, 20.9675)
PRISHTINA = (42.6629, 21.1655)
ANSWER = {
    "kategoria_propozuar": "Mbeturina & Pastërti", "lokacioni_nxjerre": "", "subjekti_nxjerre": "",
    "kohezgjatja": "", "urgjenca_propozuar": "mesme", "info_mungon": [], "besueshmeria": 0.9,
    "permbledhja": "Hedhja e mbeturinave në hapësirë publike.",
    "vendi": {"fshati": "", "rruga": "", "numri": "", "pika_referimit": ""},
}
PER_DAY_429 = gateway.google_errors.ResourceExhausted(
    "429 Quota exceeded … quotaId: GenerateRequestsPerDayPerProjectPerModel-FreeTier, limit: 20.")


class FakeModel:
    """Answers every categorization with `answer` (set per test); counts the requests."""

    def __init__(self):
        self.calls, self.errors, self.answer = [], [], copy.deepcopy(ANSWER)

    def generate_content(self, request, request_options=None):
        self.calls.append(request)
        if self.errors:
            raise self.errors.pop(0)
        return SimpleNamespace(text=json.dumps(self.answer))

    def says(self, phrase="", **place):
        self.answer["lokacioni_nxjerre"] = phrase
        self.answer["vendi"] = {**ANSWER["vendi"], **place}


@pytest.fixture
def model(monkeypatch):
    fake = FakeModel()
    monkeypatch.setattr(config, "AI_ENABLED", True)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(config, "GEMINI_LIMITI_DITOR", 20)
    monkeypatch.setattr(gateway, "store", gateway.DbStore())
    monkeypatch.setattr(gateway, "throttle", gateway.Throttle(limit=1000))
    monkeypatch.setattr(gateway, "sleep", lambda seconds: None)
    monkeypatch.setattr(gateway, "_model", lambda *args: fake)
    return fake


@pytest.fixture
def people(make_user):
    return {"director": make_user("drejtor"), "primary": make_user("inspektor"), "team": make_user("inspektor"),
            "other": make_user("inspektor"), "admin": make_user("admin")}


@pytest.fixture
def headers(client, people):
    def _headers(who):
        response = client.post("/auth/login", json={"email": people[who].email, "password": PASSWORD})
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    return _headers


def submit(client, db, text, lokacioni, lat=None, lng=None):
    """A citizen's complaint; the categorization (and with it the place) runs right after the answer."""
    form = {"lloji": "ankese", "emri": "Arben", "mbiemri": "Krasniqi", "numri_personal": "1234567890",
            "telefoni": "+383 44 123 456", "lokacioni": lokacioni, "pershkrimi": text, "deklarata_pranuar": "true"}
    if lat is not None:
        form.update(latitude=str(lat), longitude=str(lng))
    response = client.post("/kerkesa", data=form)
    assert response.status_code == 201, response.text
    db.commit()
    return db.scalar(select(Kerkese).where(Kerkese.numri_gjurmimit == response.json()["numri_gjurmimit"]))


def location_of(db, kerkese):
    db.commit()
    kerkese = db.get(Kerkese, kerkese.id, populate_existing=True)
    return db.get(Lokacion, kerkese.lokacion_id, populate_existing=True)


def mosque_of(village):
    return next(p for p in harta.landmarks() if p["lloji"] == "xhami" and p["fshati"] == village)


def with_inspectors(db, kerkese, people):
    """The case assigned: `primary` is the primary inspector, `team` an active team member."""
    kerkese = db.get(Kerkese, kerkese.id)
    kerkese.inspektori_id, kerkese.status = people["primary"].id, "caktuar"
    db.add(KerkesaInspektor(kerkesa_id=kerkese.id, inspektori_id=people["primary"].id, kryesor=True, aktiv=True))
    db.add(KerkesaInspektor(kerkesa_id=kerkese.id, inspektori_id=people["team"].id, kryesor=False, aktiv=True))
    db.commit()
    return kerkese


# --- the AI's place on a new complaint ------------------------------------------------------------------------------

def test_the_ai_place_gives_the_point_its_source_and_precision(client, db, model, people, headers):
    model.says("te xhamia e Pantinës", fshati="Pantinë", pika_referimit="xhamia")
    kerkese = submit(client, db, "Mbeturina të hedhura te xhamia e Pantinës.", "Pantinë")
    lokacion = location_of(db, kerkese)
    mosque = mosque_of("Pantinë")
    assert (float(lokacion.latitude), float(lokacion.longitude)) == (mosque["qendra"][1], mosque["qendra"][0])
    assert (lokacion.saktesia, lokacion.burimi, lokacion.vendbanimi) == ("e_sakte", "ai", "Pantinë")
    row = db.scalar(select(KerkeseAI).where(KerkeseAI.kerkesa_id == kerkese.id))
    assert (row.vendi_fshati, row.vendi_rruga, row.vendi_numri, row.vendi_pika) == ("Pantinë", None, None, "xhamia")
    detail = client.get(f"/kerkesa/{kerkese.id}", headers=headers("director")).json()
    assert detail["vendndodhja"]["burimi"] == "ai" and detail["vendndodhja"]["perafert"] is False
    assert detail["mund_korrigjoj_vendin"] is True
    items = client.get("/harta/rastet", headers=headers("director")).json()["rastet"]
    assert next(item for item in items if item["id"] == kerkese.id)["burimi"] == "ai"


def test_a_village_only_is_approximate_and_a_street_with_a_number_is_the_house(client, db, model):
    model.says("në Pestovë", fshati="Pestovë")
    village = location_of(db, submit(client, db, "Kanali i bllokuar në Pestovë.", "Pestovë"))
    assert (village.saktesia, village.burimi, village.vendbanimi) == ("e_perafert", "ai", "Pestovë")
    model.says("rruga Adem Jashari nr. 34", rruga="Adem Jashari", numri="34")
    house = location_of(db, submit(client, db, "Kontejneri plot para shtëpisë, rruga Adem Jashari nr. 34.", "qendër"))
    lng, lat = harta.addresses()[harta.street_key("Adem Jashari")]["Vushtrri"]["34"]
    assert (float(house.latitude), float(house.longitude), house.saktesia, house.burimi) == (lat, lng, "e_sakte", "ai")


def test_a_place_the_text_does_not_mention_is_never_used(client, db, model):
    model.says("Stanoc", fshati="Stanoc i Epërm", rruga="Adem Jashari")  # nothing of it is in the text
    kerkese = submit(client, db, "Qentë endacakë te parku i lagjes.", "Lagjja e re")
    row = db.scalar(select(KerkeseAI).where(KerkeseAI.kerkesa_id == kerkese.id))
    assert (row.vendi_fshati, row.vendi_rruga) == (None, None)
    lokacion = location_of(db, kerkese)
    assert (lokacion.saktesia, lokacion.burimi, lokacion.latitude) == ("pa_vendndodhje", None, None)


def test_the_citizens_pin_survives_the_ai(client, db, model, headers):
    model.says("te xhamia e Pantinës", fshati="Pantinë", pika_referimit="xhamia")
    kerkese = submit(client, db, "Mbeturina te xhamia e Pantinës.", "Pantinë", lat=TOWN[0], lng=TOWN[1])
    lokacion = location_of(db, kerkese)
    assert (float(lokacion.latitude), float(lokacion.longitude), lokacion.burimi) == (TOWN[0], TOWN[1], "qytetari")
    # "Analizo përsëri" does not move it either
    assert client.post(f"/kerkesa/{kerkese.id}/analyze", headers=headers("director")).status_code == 200
    assert location_of(db, kerkese).burimi == "qytetari"
    assert db.scalar(select(VendMesuar)) is None  # a citizen's pin is never learned


# --- staff corrections and the learned aliases ----------------------------------------------------------------------

def test_the_directors_correction_is_learned_and_reused_on_a_similar_phrase(client, db, model, people, headers):
    model.says("te ura e vjetër në Pantinë", fshati="Pantinë")
    first = submit(client, db, "Mbeturina poshtë urës, te ura e vjetër në Pantinë.", "Pantinë")
    assert location_of(db, first).burimi == "ai"  # only the village: approximate
    point = {"lat": 42.8352, "lng": 20.9061}
    response = client.put(f"/harta/rastet/{first.id}/vendndodhja", json=point, headers=headers("director"))
    assert response.status_code == 200, response.text
    assert response.json()["burimi"] == "drejtori" and response.json()["perafert"] is False

    db.commit()  # a fresh snapshot: the request committed in its own session
    alias = db.scalar(select(VendMesuar))
    assert (alias.fraza, float(alias.latitude), float(alias.longitude)) == ("te ura e vjetër në Pantinë", 42.8352, 20.9061)
    assert (alias.krijuar_nga_id, alias.kerkesa_id, alias.created_at is not None) == (people["director"].id, first.id, True)
    audit = db.scalar(select(AuditLog).where(AuditLog.veprimi == "vendndodhja_mesuar"))
    assert (audit.perdoruesi_id, audit.kerkesa_id, audit.entitet_id) == (people["director"].id, first.id, alias.id)
    assert audit.vlera_vjeter is None and audit.vlera_re["fraza"] == "te ura e vjetër në Pantinë"

    # the next complaint writes it a little differently, and the AI is not even needed for it
    model.says("")
    second = submit(client, db, "Prapë mbeturina nën urë.", "Tek ura e vjeter ne Pantine")
    lokacion = location_of(db, second)
    assert (float(lokacion.latitude), float(lokacion.longitude)) == (42.8352, 20.9061)
    assert (lokacion.saktesia, lokacion.burimi) == ("e_sakte", "mesuar")
    detail = client.get(f"/kerkesa/{second.id}", headers=headers("director")).json()
    assert detail["vendndodhja"]["burimi"] == "mesuar"


def test_the_primary_inspector_may_correct_a_team_member_or_another_may_not(client, db, model, people, headers):
    model.says("pranë shkollës Mustaf Shyti", pika_referimit="shkolla Mustaf Shyti")
    kerkese = with_inspectors(db, submit(client, db, "Gropë e madhe pranë shkollës Mustaf Shyti.", "Oshlan"), people)
    put = f"/harta/rastet/{kerkese.id}/vendndodhja"
    point = {"lat": 42.8079, "lng": 20.8710}
    for who in ("team", "other", "admin"):
        assert client.put(put, json=point, headers=headers(who)).status_code == 403
    assert client.put(put, json=point).status_code == 401
    db.commit()
    assert db.scalar(select(VendMesuar)) is None
    for who, allowed in (("primary", True), ("team", False), ("director", True)):
        detail = client.get(f"/kerkesa/{kerkese.id}", headers=headers(who))
        assert detail.status_code == 200 and detail.json()["mund_korrigjoj_vendin"] is allowed
    assert client.get(f"/kerkesa/{kerkese.id}", headers=headers("other")).status_code == 403  # not their case

    response = client.put(put, json=point, headers=headers("primary"))
    assert response.status_code == 200 and response.json()["burimi"] == "inspektori"
    db.commit()
    alias = db.scalar(select(VendMesuar))
    assert (alias.fraza, alias.krijuar_nga_id) == ("pranë shkollës Mustaf Shyti", people["primary"].id)


def test_a_phrase_that_names_only_a_village_is_not_learned(client, db, model, headers):
    model.says("Pantinë", fshati="Pantinë")
    kerkese = submit(client, db, "Ndriçimi nuk punon në Pantinë.", "Pantinë")
    response = client.put(f"/harta/rastet/{kerkese.id}/vendndodhja", json={"lat": 42.8352, "lng": 20.9061},
                          headers=headers("director"))
    assert response.status_code == 200
    db.commit()
    assert db.scalar(select(VendMesuar)) is None
    assert db.scalar(select(AuditLog).where(AuditLog.veprimi == "vendndodhja_mesuar")) is None


def test_the_director_sees_edits_and_deletes_the_learned_aliases(client, db, model, people, headers):
    model.says("te ura e vjetër në Pantinë", fshati="Pantinë")
    first = submit(client, db, "Mbeturina te ura e vjetër në Pantinë.", "Pantinë")
    client.put(f"/harta/rastet/{first.id}/vendndodhja", json={"lat": 42.8352, "lng": 20.9061}, headers=headers("director"))
    model.says("pranë xhamisë së Pestovës", fshati="Pestovë")
    second = submit(client, db, "Kafshë të ngordhura pranë xhamisë së Pestovës.", "Pestovë")
    pestove = next(v for v in harta.villages() if v["emri"] == "Pestovë")["qendra"]
    client.put(f"/harta/rastet/{second.id}/vendndodhja", json={"lat": pestove[1], "lng": pestove[0]},
               headers=headers("director"))

    listed = client.get("/harta/vendet-e-mesuara", headers=headers("director")).json()
    assert [item["fraza"] for item in listed] == ["pranë xhamisë së Pestovës", "te ura e vjetër në Pantinë"]
    item = listed[1]
    assert item["krijuar_nga"] == f"{people['director'].emri} {people['director'].mbiemri}"
    assert item["numri"] == first.numri_gjurmimit and item["vendbanimi"] == "Pantinë" and item["created_at"]
    for who in ("primary", "admin"):
        assert client.get("/harta/vendet-e-mesuara", headers=headers(who)).status_code == 403
    assert client.get("/harta/vendet-e-mesuara").status_code == 401

    path = f"/harta/vendet-e-mesuara/{item['id']}"
    edited = client.patch(path, json={"fraza": "te ura e gurit në Pantinë", "lat": TOWN[0], "lng": TOWN[1]},
                          headers=headers("director"))
    assert edited.status_code == 200, edited.text
    assert (edited.json()["fraza"], edited.json()["vendbanimi"], edited.json()["lat"]) == (
        "te ura e gurit në Pantinë", "Vushtrri", TOWN[0])
    assert edited.json()["ndryshuar_nga"] == item["krijuar_nga"]
    db.commit()
    audit = db.scalar(select(AuditLog).where(AuditLog.veprimi == "vendndodhja_mesuar_ndryshuar"))
    assert audit.vlera_vjeter["fraza"] == "te ura e vjetër në Pantinë" and audit.vlera_re["lat"] == TOWN[0]

    for body, status, code in (({"fraza": "Pranë xhamisë së Pestovës"}, 409, "alias_exists"),
                               ({"lat": PRISHTINA[0], "lng": PRISHTINA[1]}, 422, "location_outside"),
                               ({"lat": TOWN[0]}, 422, "location_invalid"),
                               ({"fraza": " , "}, 422, "phrase_invalid")):
        response = client.patch(path, json=body, headers=headers("director"))
        assert (response.status_code, response.json()["code"]) == (status, code), body
    assert client.patch(path, json={"fraza": "x y"}, headers=headers("primary")).status_code == 403

    assert client.delete(path, headers=headers("primary")).status_code == 403
    assert client.delete(path, headers=headers("director")).status_code == 204
    assert client.delete(path, headers=headers("director")).status_code == 404
    assert [i["id"] for i in client.get("/harta/vendet-e-mesuara", headers=headers("director")).json()] == [listed[0]["id"]]
    db.commit()
    deleted = db.scalar(select(AuditLog).where(AuditLog.veprimi == "vendndodhja_mesuar_fshire"))
    assert deleted.perdoruesi_id == people["director"].id and deleted.vlera_vjeter["fraza"] == "te ura e gurit në Pantinë"


# --- AI off, the budget used up, and one call per complaint ---------------------------------------------------------

def test_with_ai_off_the_text_match_stays_and_analyze_improves_it(client, db, model, headers, monkeypatch):
    """AI off: no request at all, the offline text match places the complaint; like the categorization,
    a person's "Analizo" later (it may run with AI off, STEP 31) brings the AI's place."""
    monkeypatch.setattr(config, "AI_ENABLED", False)
    model.says("te xhamia e Pantinës", fshati="Pantinë", pika_referimit="xhamia")
    kerkese = submit(client, db, "Mbeturina te xhamia e Pantinës.", "fshati Pantina")
    lokacion = location_of(db, kerkese)
    assert (lokacion.saktesia, lokacion.burimi, lokacion.vendbanimi) == ("e_perafert", "tekst", "Pantinë")
    assert model.calls == []
    detail = client.get(f"/kerkesa/{kerkese.id}", headers=headers("director")).json()
    assert (detail["vendndodhja"]["burimi"], detail["vendndodhja"]["perafert"]) == ("tekst", True)

    assert client.post(f"/kerkesa/{kerkese.id}/analyze", headers=headers("director")).status_code == 200
    lokacion = location_of(db, kerkese)
    assert (lokacion.saktesia, lokacion.burimi) == ("e_sakte", "ai")
    assert len(model.calls) == 1


def test_after_the_daily_quota_the_complaint_is_located_after_the_reset(client, db, model, monkeypatch):
    model.errors.append(PER_DAY_429)
    model.says("rruga Adem Jashari nr. 34", rruga="Adem Jashari", numri="34")
    kerkese = submit(client, db, "Kontejneri plot, rruga Adem Jashari nr. 34.", "rruga Adem Jashari")
    assert location_of(db, kerkese).burimi == "tekst"  # the street's midpoint, approximate
    reset = gateway.next_reset()
    monkeypatch.setattr(gateway, "now_utc", lambda: reset.replace(minute=1))
    assert kategorizim.reanalyze_pending(db) == 1
    lokacion = location_of(db, kerkese)
    assert (lokacion.saktesia, lokacion.burimi) == ("e_sakte", "ai")  # now the house itself


def test_still_exactly_one_gemini_request_per_complaint(client, db, model, headers):
    model.says("te xhamia e Pantinës", fshati="Pantinë", pika_referimit="xhamia")
    kerkese = submit(client, db, "Mbeturina te xhamia e Pantinës.", "Pantinë")
    assert len(model.calls) == 1
    # the case page, the map, the director's correction and the learning: no further request
    client.get(f"/kerkesa/{kerkese.id}", headers=headers("director"))
    client.get("/harta/rastet", headers=headers("director"))
    client.get("/harta/pa-vendndodhje", headers=headers("director"))
    client.put(f"/harta/rastet/{kerkese.id}/vendndodhja", json={"lat": TOWN[0], "lng": TOWN[1]},
               headers=headers("director"))
    client.get("/harta/vendet-e-mesuara", headers=headers("director"))
    assert len(model.calls) == 1
    second = submit(client, db, "Prapë mbeturina te xhamia e Pantinës.", "Pantinë")
    assert len(model.calls) == 2 and location_of(db, second).burimi == "mesuar"
