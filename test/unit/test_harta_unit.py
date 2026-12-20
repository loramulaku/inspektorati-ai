"""Unit tests (STEP 32): the offline map service — point in the municipality boundary, the nearest
village / street, the text matching (ë / ç, definite forms, spelling variants, typos), the
approximate flag, and how a new location is filled. No database, no network: only the GeoJSON
files in backend/data/harta."""

from types import SimpleNamespace

import pytest

from app.services import harta

TOWN = (42.8236, 20.9675)  # the centre of Vushtrri
PRISHTINA = (42.6629, 21.1655)
MITROVICA = (42.8914, 20.8660)


# --- the data -----------------------------------------------------------------------------------------------------

def test_the_generated_data_is_there():
    polygons = harta.boundary()  # the municipality: polygons of rings of (lng, lat)
    assert polygons and len(polygons[0][0]) > 100
    names = {v["emri"] for v in harta.villages()}
    assert {"Vushtrri", "Pantinë", "Stanofc i Ulët", "Karaçë"} <= names
    assert len(harta.villages()) >= 60
    assert len(harta.streets()) > 1000


def test_the_public_payload_is_gzipped_and_has_an_etag():
    zipped, plain, etag = harta.public_payload()
    assert len(zipped) < len(plain)
    assert etag.startswith('"') and etag.endswith('"')
    assert b"OpenStreetMap" in plain  # the attribution travels with the data


# --- point in the boundary ----------------------------------------------------------------------------------------

def test_the_town_is_inside_the_municipality():
    assert harta.inside_municipality(*TOWN)


@pytest.mark.parametrize("point", [PRISHTINA, MITROVICA, (42.70, 20.70), (0.0, 0.0)])
def test_points_outside_the_municipality(point):
    assert not harta.inside_municipality(*point)


@pytest.mark.parametrize("lat, lng", [(91, 20.9), (42.8, 181), (float("nan"), 20.9), (42.8, float("inf")),
                                      ("42.8", 20.9), (None, 20.9)])
def test_invalid_coordinates_are_never_inside(lat, lng):
    assert not harta.valid_coordinates(lat, lng)
    assert not harta.inside_municipality(lat, lng)


def test_every_village_centre_is_inside_the_municipality():
    for village in harta.villages():
        lng, lat = village["qendra"]
        assert harta.inside_municipality(lat, lng), village["emri"]


def test_village_at_finds_the_village_of_its_own_centre():
    for village in harta.villages():
        lng, lat = village["qendra"]
        assert harta.village_at(lat, lng) == village["emri"]


# --- the nearest village / street ---------------------------------------------------------------------------------

def test_nearest_in_the_town_names_the_town_and_a_close_street():
    found = harta.nearest(*TOWN)
    assert found["fshati"] == "Vushtrri"
    assert found["rruga"]
    assert 0 <= found["metra"] <= harta.NEAR_STREET_METRES


def test_nearest_far_from_any_street_gives_no_street():
    village = next(v for v in harta.villages() if v["emri"] == "Pantinë")
    lng, lat = village["qendra"]
    found = harta.nearest(lat + 0.02, lng - 0.02)  # in the fields, about 2 km away
    assert found["fshati"]
    assert found["rruga"] is None or found["metra"] <= harta.NEAR_STREET_METRES


# --- normalising and matching the text ----------------------------------------------------------------------------

@pytest.mark.parametrize("text, expected", [
    ("Pantinë", "pantine"),
    ("KARAÇË", "karace"),
    ("Stanovc, Vushtrri.", "stanovc vushtrri"),
    ("Đakovica Čačak Šabac Žabar", "djakovica cacak sabac zabar"),
])
def test_normalize_folds_letters_case_and_punctuation(text, expected):
    assert harta.normalize(text) == expected


@pytest.mark.parametrize("text, village", [
    ("fshati Pantinë", "Pantinë"),
    ("fshati Pantina, afër shkollës", "Pantinë"),       # the definite form
    ("Pantine", "Pantinë"),                              # ë written as e
    ("Karace", "Karaçë"),                                # ç written as c
    ("karaçë", "Karaçë"),
    ("Stanoci i Ulet", "Stanofc i Ulët"),                # a spelling variant + no ë
    ("Mavriq", "Pestovë"),                               # a hamlet inside Pestovë
    ("në Vushtrri", "Vushtrri"),
    ("Vushtrria", "Vushtrri"),
])
def test_villages_are_found_with_letters_forms_and_variants(text, village):
    found = harta.match_text(text)
    assert found is not None, text
    assert found["fshati"] == village
    assert found["saktesia"] == harta.APPROXIMATE
    assert harta.inside_municipality(found["lat"], found["lng"])


def test_a_street_with_its_village_wins_over_the_village_alone():
    found = harta.match_text("Rruga Adem Jashari, Vushtrri")
    assert (found["fshati"], found["rruga"]) == ("Vushtrri", "Adem Jashari")
    village = next(v for v in harta.villages() if v["emri"] == "Vushtrri")
    assert [found["lng"], found["lat"]] != village["qendra"]  # the street's point, not the town centre


def test_an_abbreviated_street_name_is_found():
    found = harta.match_text("rr. 2 Korriku")
    assert (found["fshati"], found["rruga"]) == ("Vushtrri", "2 Korriku")


def test_a_small_typo_is_tolerated():
    found = harta.match_text("fshati Pantinnë")
    assert found and found["fshati"] == "Pantinë"


@pytest.mark.parametrize("text", ["diku në Prishtinë", "afër shkollës", "", None, "x", "rruga"])
def test_text_without_a_known_place_is_not_matched(text):
    assert harta.match_text(text) is None


# --- filling a location --------------------------------------------------------------------------------------------

def location(text):
    return SimpleNamespace(pershkrimi=text, latitude=None, longitude=None, saktesia=None, vendbanimi=None)


def test_a_pin_is_exact_and_names_its_village():
    filled = harta.locate(location("afër shkollës"), *TOWN)
    assert filled.saktesia == harta.EXACT
    assert filled.vendbanimi == "Vushtrri"
    assert (float(filled.latitude), float(filled.longitude)) == TOWN


def test_without_a_pin_the_text_gives_an_approximate_point():
    filled = harta.locate(location("fshati Pantina"))
    assert filled.saktesia == harta.APPROXIMATE
    assert filled.vendbanimi == "Pantinë"
    assert filled.latitude is not None and filled.longitude is not None


def test_text_that_matches_nothing_is_unlocated():
    filled = harta.locate(location("diku në Prishtinë"))
    assert filled.saktesia == harta.UNLOCATED
    assert filled.latitude is None and filled.longitude is None and filled.vendbanimi is None


def test_the_map_groups_and_subcategory_keys():
    assert harta.status_group("e_re") == "pritje"
    assert harta.status_group("ne_terren") == "proces"
    assert harta.status_group("mbyllur") == "mbyllur"
    assert harta.status_group("anuluar") == "anuluar"
    assert harta.subcategory_key("Ujë & Kanalizim") == "uje"
    assert harta.subcategory_key(None) == "tjera"
    assert harta.subcategory_key("E panjohur") == "tjera"
