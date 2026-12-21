"""Unit tests (STEP 33): the place the categorization call extracts and how it is resolved OFFLINE —
the extraction fields parsed and cleaned, the no-invented-places guard, the precision of a landmark /
house / street / village, the order of precedence (the citizen's pin always wins), the learned aliases
and which phrases are learned. No database (a tiny fake one for the aliases), no network: only the
files in backend/data/harta and a fake Gemini model behind the gateway."""

import json
from datetime import datetime
from types import SimpleNamespace

import pytest

from app.ai import gateway, gemini
from app.ai.prompt import INSTRUCTIONS, PLACE_FIELDS, RESPONSE_SCHEMA
from app.core import config
from app.services import harta

EMPTY = {"fshati": None, "rruga": None, "numri": None, "pika_referimit": None}


def landmark(name, kind):
    return next(p for p in harta.landmarks() if p["emri"] == name and p["lloji"] == kind)


def village(name):
    return next(v for v in harta.villages() if v["emri"] == name)


def street(name, settlement):
    return next(s for s in harta.streets() if s["emri"] == name and s["fshati"] == settlement)


def location(text, **values):
    fields = dict(pershkrimi=text, latitude=None, longitude=None, saktesia=None, burimi=None, vendbanimi=None)
    return SimpleNamespace(**{**fields, **values})


def ai_row(phrase=None, **place):
    return SimpleNamespace(lokacioni_nxjerre=phrase, vendi_fshati=place.get("fshati"), vendi_rruga=place.get("rruga"),
                           vendi_numri=place.get("numri"), vendi_pika=place.get("pika_referimit"))


class FakeDb:
    """Only what learned_match() asks for: every learned alias."""

    def __init__(self, *aliases):
        self.aliases = list(aliases)

    def scalars(self, _query):
        return SimpleNamespace(all=lambda: self.aliases)


def alias(phrase, lat, lng, settlement, updated=datetime(2026, 12, 1), id_=1):
    return SimpleNamespace(id=id_, fraza=phrase, fraza_norm=harta.phrase_key(phrase), latitude=lat, longitude=lng,
                           vendbanimi=settlement, updated_at=updated, created_at=updated)


# --- the data -------------------------------------------------------------------------------------------------------

def test_the_landmarks_and_house_numbers_are_there():
    kinds = {p["lloji"] for p in harta.landmarks()}
    assert kinds == {"shkolle", "xhami", "kishe", "ure", "treg", "shendetesi", "ndertese_publike"}
    assert len(harta.landmarks()) > 200
    assert all(harta.inside_municipality(p["qendra"][1], p["qendra"][0]) for p in harta.landmarks())
    assert sum(len(n) for v in harta.addresses().values() for n in v.values()) > 15000


# --- 1) the extraction: parsed, cleaned, never invented -------------------------------------------------------------

def test_the_schema_asks_for_the_place_in_the_same_answer():
    place = RESPONSE_SCHEMA["properties"]["vendi"]
    assert set(place["properties"]) == set(place["required"]) == set(PLACE_FIELDS)
    assert "vendi" in RESPONSE_SCHEMA["required"]
    assert "11. vendi" in INSTRUCTIONS and "Mos e hamendëso fshatin" in INSTRUCTIONS


def test_the_extraction_fields_are_parsed_and_trimmed():
    cleaned = gemini.clean_place({"fshati": " Pantinë ", "rruga": "", "numri": "12", "pika_referimit": "x" * 400})
    assert cleaned == {"fshati": "Pantinë", "rruga": None, "numri": "12", "pika_referimit": "x" * 160}
    assert gemini.clean_place(None) == EMPTY
    assert gemini.clean_place("Pantinë") == EMPTY  # not an object
    assert gemini.clean_result({})["vendi"] == EMPTY


def test_a_place_the_text_does_not_mention_is_dropped():
    source = "Te xhamia në fshatin Pantinës ka mbeturina prej dy javësh"
    cleaned = gemini.clean_place({"fshati": "Pantinë", "rruga": "Adem Jashari", "numri": "12",
                                  "pika_referimit": "xhamia"}, source)
    # the village (another ending) and the landmark are in the text; the street and the number are invented
    assert cleaned == {"fshati": "Pantinë", "rruga": None, "numri": None, "pika_referimit": "xhamia"}
    assert gemini.clean_place({"fshati": "Stanoc"}, source)["fshati"] is None
    # a word added to a real name is an invention too: "shkolla Mustaf Shyti" is not "Mustafa Bakija"
    assert gemini.clean_place({"pika_referimit": "shkolla Mustaf Bakija"}, "afër shkollës Mustaf Shyti")[
        "pika_referimit"] is None


def test_small_typos_endings_and_written_house_numbers_are_kept():
    source = "Rruga Adem Jasharri nr. 34/A, para shkollës fillore, Vushtrri"
    cleaned = gemini.clean_place({"fshati": "Vushtrri", "rruga": "Adem Jashari", "numri": "34/A",
                                  "pika_referimit": "shkolla fillore"}, source)
    assert cleaned == {"fshati": "Vushtrri", "rruga": "Adem Jashari", "numri": "34/A",
                       "pika_referimit": "shkolla fillore"}
    assert not harta.mentioned("35", source, number=True)
    assert not harta.mentioned("pa numër", source, number=True)


class OneAnswer:
    def __init__(self, answer):
        self.answer, self.calls = answer, 0

    def generate_content(self, request, request_options=None):
        self.calls += 1
        return SimpleNamespace(text=json.dumps(self.answer))


def test_classify_extracts_the_place_in_the_one_categorization_call(monkeypatch):
    monkeypatch.setattr(gateway, "store", gateway.MemoryStore())
    monkeypatch.setattr(gateway, "throttle", gateway.Throttle(limit=1000))
    monkeypatch.setattr(config, "AI_ENABLED", True)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    model = OneAnswer({"kategoria_propozuar": "Mbeturina & Pastërti", "urgjenca_propozuar": "mesme",
                       "vendi": {"fshati": "Pantinë", "rruga": "", "numri": "",
                                 "pika_referimit": "ura e vjetër"}})
    monkeypatch.setattr(gateway, "_model", lambda *args: model)
    result = gemini.classify("Mbeturina poshtë urës", lokacioni="Pantinë")
    assert model.calls == 1
    # the village is in the form's location field; "ura e vjetër" adds "vjetër", which nobody wrote
    assert result["vendi"] == {"fshati": "Pantinë", "rruga": None, "numri": None, "pika_referimit": None}


# --- 2) resolved offline: the precision levels ----------------------------------------------------------------------

def test_a_named_landmark_is_a_precise_point():
    found = harta.resolve_ai({"pika_referimit": "afër shkollës Mustaf Shyti"})
    school = landmark('Shkolla fillore "Mustaf Shyti"', "shkolle")
    assert found == {"lat": school["qendra"][1], "lng": school["qendra"][0], "fshati": school["fshati"],
                     "saktesia": "e_sakte", "niveli": "pika_referimit"}


def test_only_the_kind_of_landmark_is_enough_when_the_village_has_just_one():
    mosque = next(p for p in harta.landmarks() if p["lloji"] == "xhami" and p["fshati"] == "Pantinë")
    found = harta.resolve_ai({"fshati": "Pantinës", "pika_referimit": "pranë xhamisë"})
    assert (found["lat"], found["lng"], found["saktesia"]) == (mosque["qendra"][1], mosque["qendra"][0], "e_sakte")
    # without a village, or where there are many, "te tregu" names no landmark: the village centre at most
    assert harta.resolve_ai({"pika_referimit": "xhamia"}) is None
    town = harta.resolve_ai({"fshati": "Vushtrri", "pika_referimit": "te tregu"})
    assert (town["niveli"], town["saktesia"]) == ("fshati", "e_perafert")


def test_a_street_with_a_house_number_is_the_house():
    found = harta.resolve_ai({"rruga": "Adem Jashari", "numri": "34"})
    lng, lat = harta.addresses()[harta.street_key("Adem Jashari")]["Vushtrri"]["34"]
    assert found == {"lat": lat, "lng": lng, "fshati": "Vushtrri", "saktesia": "e_sakte", "niveli": "adresa"}


def test_a_street_alone_is_a_precise_point_on_it():
    found = harta.resolve_ai({"rruga": "Adem Jashari"})
    lng, lat = street("Adem Jashari", "Vushtrri")["mesi"]
    assert found == {"lat": lat, "lng": lng, "fshati": "Vushtrri", "saktesia": "e_sakte", "niveli": "rruga"}
    # a house number the data does not have: still the street
    assert harta.resolve_ai({"rruga": "Adem Jashari", "numri": "9999"})["niveli"] == "rruga"


def test_a_village_alone_is_its_centre_and_approximate():
    found = harta.resolve_ai({"fshati": "Pantinë"})
    lng, lat = village("Pantinë")["qendra"]
    assert found == {"lat": lat, "lng": lng, "fshati": "Pantinë", "saktesia": "e_perafert", "niveli": "fshati"}
    # a street named in a village that has no such street: not the town's street, the village
    elsewhere = harta.resolve_ai({"fshati": "Smrekonicë", "rruga": "Adem Jashari"})
    assert (elsewhere["fshati"], elsewhere["niveli"]) == ("Smrekonicë", "fshati")


@pytest.mark.parametrize("place", [{}, None, EMPTY, {"fshati": "Atlantis"}, {"pika_referimit": "diku"}])
def test_nothing_usable_gives_no_point(place):
    assert harta.resolve_ai(place) is None


# --- 3) the order of precedence -------------------------------------------------------------------------------------

TOWN = (42.8236, 20.9675)


def test_the_citizens_pin_always_wins():
    pinned = location("afër urës së vjetër", latitude=TOWN[0], longitude=TOWN[1], saktesia="e_sakte",
                      burimi="qytetari", vendbanimi="Vushtrri")
    db = FakeDb(alias("afër urës së vjetër", 42.83, 20.90, "Pantinë"))
    harta.locate_case(db, pinned, ai_row("afër urës së vjetër", fshati="Pantinë", pika_referimit="xhamia"))
    assert (pinned.latitude, pinned.longitude, pinned.burimi) == (TOWN[0], TOWN[1], "qytetari")


@pytest.mark.parametrize("source", ["drejtori", "inspektori"])
def test_a_staff_placement_is_never_replaced_automatically(source):
    placed = location("Pantinë", latitude=TOWN[0], longitude=TOWN[1], saktesia="e_sakte", burimi=source)
    harta.locate_case(FakeDb(), placed, ai_row(fshati="Pantinë", pika_referimit="xhamia"))
    assert (placed.latitude, placed.burimi) == (TOWN[0], source)


def test_a_learned_alias_comes_before_the_ai():
    lokacion = location("te ura e vjetër, Pantinë")
    harta.locate_case(FakeDb(alias("te ura e vjeter Pantine", 42.835, 20.905, "Pantinë")), lokacion,
                      ai_row(fshati="Pantinë", pika_referimit="xhamia"))
    assert (lokacion.latitude, lokacion.longitude) == (42.835, 20.905)
    assert (lokacion.saktesia, lokacion.burimi, lokacion.vendbanimi) == ("e_sakte", "mesuar", "Pantinë")


def test_the_ai_wins_when_it_is_more_specific_or_equal():
    lokacion = location("Pantinë")
    harta.locate_case(FakeDb(), lokacion, ai_row(fshati="Pantinë", pika_referimit="xhamia"))
    assert (lokacion.saktesia, lokacion.burimi) == ("e_sakte", "ai")
    tie = location("Pantinë")
    harta.locate_case(FakeDb(), tie, ai_row(fshati="Pantinë"))
    assert (tie.saktesia, tie.burimi) == ("e_perafert", "ai")


def test_the_text_match_stays_when_the_ai_says_less():
    lokacion = location("rruga Adem Jashari, Vushtrri")
    harta.locate_case(FakeDb(), lokacion, ai_row(fshati="Vushtrri"))
    assert (lokacion.saktesia, lokacion.burimi) == ("e_perafert", "tekst")
    lng, lat = street("Adem Jashari", "Vushtrri")["mesi"]
    assert (lokacion.latitude, lokacion.longitude) == (lat, lng)


def test_without_ai_the_offline_text_match_runs_and_nothing_means_unlocated():
    found = location("fshati Pantina")
    harta.locate_case(FakeDb(), found)
    assert (found.saktesia, found.burimi, found.vendbanimi) == ("e_perafert", "tekst", "Pantinë")
    nothing = location("afër shkollës së mesme")
    harta.locate_case(FakeDb(), nothing, ai_row())
    assert (nothing.saktesia, nothing.burimi, nothing.latitude) == ("pa_vendndodhje", None, None)


# --- 4) the learned aliases -----------------------------------------------------------------------------------------

def test_the_same_or_a_very_similar_phrase_matches_a_learned_alias():
    learned = alias("te ura e vjetër në Pantinë", 42.835, 20.905, "Pantinë")
    db = FakeDb(learned)
    assert harta.learned_match(db, ["Te ura e vjeter ne Pantine"]) is learned  # the same, written otherwise
    assert harta.learned_match(db, [None, "tek ura e vjetra në Pantin"]) is learned  # a typo and another ending
    assert harta.learned_match(db, ["Pantinë"]) is None  # a part of it is not the phrase
    assert harta.learned_match(db, ["te ura e re në Stanoc"]) is None
    assert harta.learned_match(db, [None, ""]) is None


def test_the_closest_alias_wins_then_the_newest():
    old = alias("te ura e vjetër në Pantinë", 1, 1, "Pantinë", updated=datetime(2026, 1, 1), id_=1)
    new = alias("te ura e vjetër në Pantinë!", 2, 2, "Pantinë", updated=datetime(2026, 6, 1), id_=2)
    assert harta.learned_match(FakeDb(old, new), ["te ura e vjetër në Pantinë"]) is new
    closer = alias("te ura e vjetër në Pantinës", 3, 3, "Pantinë", updated=datetime(2025, 1, 1), id_=3)
    exact = alias("te ura e gurit", 4, 4, "Vushtrri", updated=datetime(2025, 1, 1), id_=4)
    assert harta.learned_match(FakeDb(closer, exact), ["te ura e gurit"]) is exact


@pytest.mark.parametrize("phrase, learned", [
    ("te ura e vjetër në Pantinë", True),
    ("pranë shkollës Mustaf Shyti", True),
    ("rruga Adem Jashari 34", True),
    ("Pantinë", False),
    ("fshati Pantina", False),
    ("Vushtrri, Kosovë", False),
    ("në qendër të Vushtrrisë", False),
    ("xhamia e Pantinës", True),  # a kind of landmark in a named village: one spot
    ("te ura", False),  # any bridge
    ("Lagjja e re", False),  # no word of its own
    ("", False),
])
def test_a_phrase_that_names_only_a_village_is_not_learned(phrase, learned):
    assert harta.learnable(phrase) is learned
