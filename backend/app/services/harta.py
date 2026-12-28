"""The map of Vushtrri (STEP 32): the municipality boundary, the villages and the named streets,
taken ONCE from OpenStreetMap (scripts/build_map_data.py) and stored in data/harta/.

Everything here is offline and pure Python: is a point inside the municipality, which village
is it in, what is near it, and where does a typed location ("rruga Adem Jashari, Vushtrri")
probably lie. No geocoding service is ever called.

STEP 33: the place the categorization call extracted (village, street, house number, landmark) is
resolved here against the same local data plus the named landmarks (pikat_referimit.geojson) and the
house numbers (adresat.json); staff corrections are learned as aliases (vendet_e_mesuara). Where a
point came from is lokacionet.burimi; locate_case() holds the order of precedence."""

import difflib
import gzip
import hashlib
import json
import math
import re
import unicodedata
from datetime import datetime, time, timedelta
from functools import lru_cache

from sqlalchemy import or_, select

from app.core import config
from app.db.models import AuditLog, Kategori, Kerkese, KerkeseAI, Lokacion, Perdorues, VendMesuar

DATA_DIR = config.BACKEND_DIR / "data" / "harta"
TOWN = "Vushtrri"
# STEP 37: every map starts at the municipality building and every route starts there. Its point is
# taken from the local OSM data (amenity=townhall), never typed in by hand.
KOMUNA = "Komuna e Vushtrrisë"
NEAR_STREET_METRES = 250
FUZZY = 0.85
MIN_NAME = 3

EXACT = "e_sakte"
APPROXIMATE = "e_perafert"
UNLOCATED = "pa_vendndodhje"

# where a point came from (lokacionet.burimi, STEP 33)
CITIZEN, AI, LEARNED, DIRECTOR, INSPECTOR, TEXT = "qytetari", "ai", "mesuar", "drejtori", "inspektori", "tekst"
SOURCES = (CITIZEN, AI, LEARNED, DIRECTOR, INSPECTOR, TEXT)
FIXED = (CITIZEN, DIRECTOR, INSPECTOR)  # a person chose the point: never replaced automatically
# how specific a found place is: the more specific one wins (AI vs the text match)
LEVELS = {"adresa": 4, "pika_referimit": 3, "rruga": 3, "lagje": 2, "fshati": 1}
ALIAS_SIMILARITY = 0.88

# words around a place name that are not part of it ("fshati Pantinë", "te rruga X", "afër sheshit")
STOPWORDS = {
    "fshati", "fshatin", "fshatit", "fshat", "rruga", "rrugen", "rruges", "rr", "lagjja", "lagja", "lagjen",
    "lagjes", "lagje", "sheshi", "sheshit", "sheshin", "te", "tek", "afer", "prane", "ne", "me", "dhe", "per",
    "ka", "mbi", "nr", "numer", "qyteti", "qytetin", "qytetit", "komuna", "komunes", "afersi", "afersisht",
    "prej", "nga", "deri", "ulica", "selo", "kod",
}
# Albanian definite / indefinite endings: Pantinë ~ Pantina, Vushtrri ~ Vushtrria ~ Vushtrrisë
SUFFIXES = ("ave", "ise", "ve", "se", "it", "in", "es", "ja", "ia", "ut", "un", "a", "e", "i", "u")
LETTERS = str.maketrans({"ë": "e", "ç": "c", "č": "c", "ć": "c", "š": "s", "ž": "z", "đ": "dj"})


# ---------------------------------------------------------------- data

def _read(name):
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def boundary():
    """The municipality as a list of polygons, each a list of rings of (lng, lat)."""
    return _polygons(_read("kufiri.geojson")["features"][0]["geometry"])


@lru_cache(maxsize=1)
def villages():
    result = []
    for feature in _read("fshatrat.geojson")["features"]:
        props = feature["properties"]
        result.append({**props, "polygons": _polygons(feature["geometry"]),
                       "bbox": _bbox(_polygons(feature["geometry"]))})
    return result


@lru_cache(maxsize=1)
def streets():
    result = []
    for feature in _read("rruget.geojson")["features"]:
        geometry = feature["geometry"]
        lines = [geometry["coordinates"]] if geometry["type"] == "LineString" else geometry["coordinates"]
        lines = [line for line in lines if len(line) >= 2]
        if not lines:
            continue
        boxes = [[min(p[0] for p in line), min(p[1] for p in line), max(p[0] for p in line), max(p[1] for p in line)]
                 for line in lines]
        result.append({**feature["properties"], "lines": lines, "bboxes": boxes})
    return result


@lru_cache(maxsize=1)
def landmarks():
    """The named landmarks (STEP 33): emri, emrat, lloji, fshati, qendra."""
    return [feature["properties"] for feature in _read("pikat_referimit.geojson")["features"]]


@lru_cache(maxsize=1)
def komuna():
    """The municipality building: {"emri", "qendra": [lng, lat]} from the OSM landmarks (the townhall);
    the town centre only if the data has no such landmark."""
    for landmark in landmarks():
        if landmark["lloji"] == "ndertese_publike" and landmark["emri"] == KOMUNA:
            return {"emri": KOMUNA, "qendra": landmark["qendra"]}
    return {"emri": KOMUNA, "qendra": town_centre()}


@lru_cache(maxsize=1)
def addresses():
    """The house numbers (STEP 33): {street key: {village: {number key: (lng, lat)}}}."""
    index = {}
    for street, by_village in _read("adresat.json")["adresat"].items():
        key = street_key(street)
        if not key:
            continue
        for village, houses in by_village.items():
            numbers = index.setdefault(key, {}).setdefault(village, {})
            for number, lng, lat in houses:
                numbers.setdefault(number_key(number), (lng, lat))
    return index


@lru_cache(maxsize=1)
def bbox():
    return _bbox(boundary())


@lru_cache(maxsize=1)
def public_payload():
    """GET /harta/vendet: the boundary, villages and streets in one JSON, gzipped once, with an ETag."""
    body = json.dumps({
        "kufiri": _read("kufiri.geojson"),
        "fshatrat": _read("fshatrat.geojson"),
        "rruget": _read("rruget.geojson"),
        "qendra": town_centre(),
        "komuna": komuna(),
        "kufijte": bbox(),
    }, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return gzip.compress(body, 6), body, '"' + hashlib.sha256(body).hexdigest()[:20] + '"'


def town_centre():
    for village in villages():
        if village["emri"] == TOWN:
            return village["qendra"]
    lng0, lat0, lng1, lat1 = bbox()
    return [(lng0 + lng1) / 2, (lat0 + lat1) / 2]


def _polygons(geometry):
    if geometry["type"] == "Polygon":
        return [geometry["coordinates"]]
    if geometry["type"] == "MultiPolygon":
        return geometry["coordinates"]
    return []


def _bbox(polygons):
    xs = [x for polygon in polygons for x, _ in polygon[0]]
    ys = [y for polygon in polygons for _, y in polygon[0]]
    return [min(xs), min(ys), max(xs), max(ys)] if xs else [0, 0, 0, 0]


# ---------------------------------------------------------------- geometry

def _in_ring(lng, lat, ring):
    """Ray casting: is the point inside this ring (lng, lat pairs)?"""
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > lat) != (yj > lat) and lng < (xj - xi) * (lat - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def in_polygons(lng, lat, polygons):
    """Inside the outer ring of one of the polygons and not inside any of its holes."""
    for polygon in polygons:
        if polygon and _in_ring(lng, lat, polygon[0]) and not any(_in_ring(lng, lat, hole) for hole in polygon[1:]):
            return True
    return False


def valid_coordinates(lat, lng):
    return (isinstance(lat, (int, float)) and isinstance(lng, (int, float))
            and math.isfinite(lat) and math.isfinite(lng) and -90 <= lat <= 90 and -180 <= lng <= 180)


def inside_municipality(lat, lng):
    if not valid_coordinates(lat, lng):
        return False
    lng0, lat0, lng1, lat1 = bbox()
    return lng0 <= lng <= lng1 and lat0 <= lat <= lat1 and in_polygons(lng, lat, boundary())


def village_at(lat, lng):
    """The village (or the town) whose area holds the point; None outside them all."""
    for village in villages():
        x0, y0, x1, y1 = village["bbox"]
        if x0 <= lng <= x1 and y0 <= lat <= y1 and in_polygons(lng, lat, village["polygons"]):
            return village["emri"]
    return None


def _metres(lat, lng, other_lat, other_lng):
    """Equirectangular distance: exact enough inside one municipality."""
    x = math.radians(other_lng - lng) * math.cos(math.radians((lat + other_lat) / 2))
    y = math.radians(other_lat - lat)
    return 6371000 * math.hypot(x, y)


def _to_segment(lat, lng, a, b):
    """Metres from the point to the segment a-b (lng, lat pairs)."""
    scale = math.cos(math.radians(lat))
    px, py = lng * scale, lat
    ax, ay, bx, by = a[0] * scale, a[1], b[0] * scale, b[1]
    dx, dy = bx - ax, by - ay
    t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return _metres(lat, lng, ay + t * dy, (ax + t * dx) / scale)


def nearest(lat, lng):
    """{fshati, rruga, metra}: the village the point is in (else the nearest centre) and the
    nearest named street within NEAR_STREET_METRES (else None)."""
    village = village_at(lat, lng)
    if village is None:
        village = min(villages(), key=lambda v: _metres(lat, lng, v["qendra"][1], v["qendra"][0]))["emri"]
    best, best_distance = None, NEAR_STREET_METRES
    margin_lat = NEAR_STREET_METRES / 111000
    margin_lng = margin_lat / max(math.cos(math.radians(lat)), 0.1)
    for street in streets():
        for line, (x0, y0, x1, y1) in zip(street["lines"], street["bboxes"]):
            if lng < x0 - margin_lng or lng > x1 + margin_lng or lat < y0 - margin_lat or lat > y1 + margin_lat:
                continue
            for a, b in zip(line, line[1:]):
                distance = _to_segment(lat, lng, a, b)
                if distance < best_distance:
                    best, best_distance = street, distance
    return {"fshati": village, "rruga": best["emri"] if best else None,
            "metra": round(best_distance) if best else None}


# ---------------------------------------------------------------- text matching

def normalize(text):
    """Lowercase, ë→e, ç→c, Serbian letters folded, accents and punctuation removed."""
    text = (text or "").lower().translate(LETTERS)
    text = "".join(ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9а-яё]+", " ", text).strip()


def stem(token):
    """Fold the Albanian definite / indefinite endings so that both forms compare equal."""
    for _ in range(2):
        for suffix in SUFFIXES:
            if token.endswith(suffix) and len(token) - len(suffix) >= 3 and not token.isdigit():
                token = token[: -len(suffix)]
                break
        else:
            break
    return token


def words(text):
    """The normalised words without the stop words: (as written, stemmed) pairs."""
    return [(word, stem(word)) for word in normalize(text).split() if word not in STOPWORDS]


def tokens(text):
    return [stemmed for _, stemmed in words(text)]


@lru_cache(maxsize=1)
def _candidates():
    """Every name variant of every village and street as stemmed tokens."""
    result = []
    for village in villages():
        for name in {village["emri"], *village.get("emrat", []), village.get("emri_sr") or ""}:
            _add(result, "fshati", name, village)
        for point in village.get("pikat", []):
            for name in {point["emri"], *point.get("emrat", [])}:
                _add(result, "pika", name, {**point, "fshati": village["emri"]})
    for street in streets():
        for name in {street["emri"], *street.get("emrat", [])}:
            _add(result, "rruga", name, street)
    return result


def _add(result, kind, name, item):
    pairs = words(name)
    stemmed = tuple(s for _, s in pairs)
    if stemmed and len("".join(stemmed)) >= MIN_NAME:
        result.append((kind, (" ".join(w for w, _ in pairs), " ".join(stemmed), len(pairs)), item))


def _found(name, text_words):
    """Score of the name in the text: its length if it is there exactly (the endings folded), a
    little less if it is there with a small spelling difference, 0 if not. The spelling difference
    is measured on the words as written too: the folded endings can make a typo look further off
    ("pantinn" against "pant", but "pantinn" against "pantine")."""
    written, target, n = name
    best = 0.0
    for i in range(len(text_words) - n + 1):
        window = text_words[i:i + n]
        if " ".join(s for _, s in window) == target:
            return float(len(target))
        if len(target) >= 4:
            ratio = max(difflib.SequenceMatcher(None, " ".join(s for _, s in window), target).ratio(),
                        difflib.SequenceMatcher(None, " ".join(w for w, _ in window), written).ratio())
            if ratio >= FUZZY:
                best = max(best, len(target) - 0.5)
    return best


def match_text(text):
    """Where a typed location probably lies: {lat, lng, fshati, rruga, saktesia} or None.
    The most precise place named wins: a street in a village also named in the text, then a
    street, then a named point inside a village (a hamlet), then a village."""
    text_words = words(text)
    if not text_words:
        return None
    found_villages, found_points, found_streets = {}, [], []
    for kind, name, item in _candidates():
        score = _found(name, text_words)
        if not score:
            continue
        if kind == "fshati":
            found_villages[item["emri"]] = max(found_villages.get(item["emri"], 0), score)
        elif kind == "pika":
            found_points.append((score, item))
        else:
            found_streets.append((score, item))
    if found_streets:
        def rank(entry):
            score, street = entry
            return (street["fshati"] in found_villages, street["fshati"] == TOWN, score)
        street = max(found_streets, key=rank)[1]
        lng, lat = street["mesi"]
        return {"lat": lat, "lng": lng, "fshati": street["fshati"], "rruga": street["emri"], "saktesia": APPROXIMATE,
                "niveli": "rruga"}
    if found_points:
        point = max(found_points, key=lambda entry: entry[0])[1]
        lng, lat = point["qendra"]
        return {"lat": lat, "lng": lng, "fshati": point["fshati"], "rruga": None, "saktesia": APPROXIMATE,
                "niveli": "lagje"}
    if found_villages:
        name = max(found_villages, key=lambda key: (found_villages[key], key != TOWN))
        village = next(v for v in villages() if v["emri"] == name)
        lng, lat = village["qendra"]
        return {"lat": lat, "lng": lng, "fshati": name, "rruga": None, "saktesia": APPROXIMATE, "niveli": "fshati"}
    return None


# ---------------------------------------------------------------- the AI's place (STEP 33)

# the words that say what kind of landmark it is ("afër shkollës", "te ura", "pranë xhamisë"),
# as written after normalize(): exact forms, and stems for the long words
KIND_FORMS = {
    "ure": {"ura", "ure", "ures", "uren", "urat", "urave", "urash"},
    "treg": {"treg", "tregu", "tregut", "tregun", "tregje", "tregjet", "tregjeve"},
    "kishe": {"kisha", "kishe", "kishes", "kishen", "kishat"},
    "ndertese_publike": {"posta", "postes", "posten", "komuna", "komunes", "komunen"},
}
KIND_PREFIXES = {
    "shkoll": "shkolle", "gjimnaz": "shkolle", "kopsht": "shkolle", "cerdh": "shkolle", "qerdh": "shkolle",
    "xhami": "xhami", "market": "treg", "supermarket": "treg", "ambulant": "shendetesi", "qkmf": "shendetesi",
    "amf": "shendetesi", "spital": "shendetesi", "klinik": "shendetesi", "ordinanc": "shendetesi",
    "polici": "ndertese_publike", "gjykat": "ndertese_publike", "muze": "ndertese_publike",
}
# words of a landmark's name that do not tell one from another ("Shkolla fillore ...", "Ura e ...")
LINK_WORDS = {"e", "i", "se", "te", "fillore", "mesme", "mesem", "nr"}
# words around a place that never make a phrase specific enough to learn
GENERIC_PLACE_WORDS = ("kosova", "kosove", "kosovo", "komuna", "komune", "qyteti", "qendra", "qender", "qendres")
STREET_PREFIXES = {"boulevardi", "bulevardi", "bulevardit", "bulevard", "bul", "sheshi"}


def kind_of_word(word):
    """The landmark kind a normalised word names, or None."""
    for kind, forms in KIND_FORMS.items():
        if word in forms:
            return kind
    for prefix, kind in KIND_PREFIXES.items():
        if word.startswith(prefix) and len(word) <= len(prefix) + 4:
            return kind
    return None


def distinctive(text):
    """The words of a landmark phrase that name THIS landmark: without the kind words and the links."""
    return [(word, stemmed) for word, stemmed in words(text) if word not in LINK_WORDS and not kind_of_word(word)]


def street_key(name):
    """A street name to compare: its stemmed words without "rruga", "bulevardi", "sheshi"."""
    return " ".join(stemmed for word, stemmed in words(name) if word not in STREET_PREFIXES)


def number_key(number):
    """A house number to compare: "Nr. 12 A" → "12a"."""
    key = normalize(number).replace(" ", "")
    for prefix in ("numer", "nr", "no"):
        if key.startswith(prefix) and key[len(prefix):][:1].isdigit():
            key = key[len(prefix):]
    return key


def _word_in(word, stemmed, text_words):
    """Is one word (as written, stemmed) in the text: the same stem, or a small spelling difference."""
    for other, other_stemmed in text_words:
        if stemmed == other_stemmed or word == other:
            return True
        if (len(stemmed) >= 4 and not stemmed.isdigit()
                and max(difflib.SequenceMatcher(None, stemmed, other_stemmed).ratio(),
                        difflib.SequenceMatcher(None, word, other).ratio()) >= FUZZY):
            return True
    return False


def mentioned(value, source, number=False):
    """The no-invented-places guard: does the complaint (`source`: its text and location field) really
    mention this extracted value? Every word of it must be there (the endings folded, small typos
    allowed; the links "e", "fillore"… may be added); a house number must be written as such."""
    if number:
        key = number_key(value)
        tokens = normalize(source).split()
        written = set(tokens) | {a + b for a, b in zip(tokens, tokens[1:])}
        written |= {number_key(token) for token in written}
        return bool(key) and any(ch.isdigit() for ch in key) and key in written
    text_words = [(word, stem(word)) for word in normalize(source).split()]
    value_words = [(word, stem(word)) for word in normalize(value).split()
                   if word not in STOPWORDS and word not in LINK_WORDS]
    return bool(value_words) and all(_word_in(word, stemmed, text_words) for word, stemmed in value_words)


@lru_cache(maxsize=1)
def _landmark_candidates():
    """Every name variant of every landmark, as its distinctive words."""
    result = []
    for landmark in landmarks():
        for name in {landmark["emri"], *landmark.get("emrat", [])}:
            pairs = distinctive(name)
            stemmed = [s for _, s in pairs]
            if stemmed and len("".join(stemmed)) >= MIN_NAME:
                result.append(((" ".join(w for w, _ in pairs), " ".join(stemmed), len(pairs)), landmark))
    return result


def _village_named(text):
    """("fshati", village) or ("pika", hamlet) for a village / neighbourhood name, or None."""
    text_words = words(text)
    best = None
    for kind, name, item in _candidates():
        if kind == "rruga":
            continue
        score = _found(name, text_words)
        if score and (best is None or (score, kind == "fshati") > best[0]):
            best = ((score, kind == "fshati"), kind, item)
    return (best[1], best[2]) if best else None


def _landmark(phrase, village=None):
    """The landmark a phrase names: by its own name (the same kind when the phrase says one, those in
    the village first), else — "te ura", "pranë xhamisë" — the only landmark of that kind in the village."""
    kinds = {kind_of_word(word) for word in normalize(phrase).split()} - {None}
    text_words = distinctive(phrase)
    found = []
    if text_words:
        for name, landmark in _landmark_candidates():
            if kinds and landmark["lloji"] not in kinds:
                continue
            score = _found(name, text_words)
            if score:
                found.append(((landmark["fshati"] == village, score, name[2]), landmark))
    if found:
        return max(found, key=lambda entry: entry[0])[1]
    if kinds and village:
        here = [p for p in landmarks() if p["lloji"] in kinds and p["fshati"] == village]
        if len(here) == 1:
            return here[0]
    return None


def _street(text, village=None):
    """The street named: only in the village when one is given, else the town's first."""
    text_words = words(text)
    found = []
    for kind, name, street in _candidates():
        if kind != "rruga" or (village and street["fshati"] != village):
            continue
        score = _found(name, text_words)
        if score:
            found.append(((name[2] == len(text_words), street["fshati"] == TOWN, score), street))
    return max(found, key=lambda entry: entry[0])[1] if found else None


def _house(names, number, village=None):
    """(lng, lat, village) of the house with this number on a street with one of these names."""
    key = number_key(number)
    for name in names:
        by_village = addresses().get(street_key(name)) or {}
        places = [village] if village else list(by_village)
        hits = [(where, by_village[where][key]) for where in places if key in by_village.get(where, {})]
        if len(hits) == 1 or (hits and village):
            where, (lng, lat) = hits[0]
            return lng, lat, where
    return None


def _point(lng, lat, village, precision, level):
    return {"lat": lat, "lng": lng, "fshati": village, "saktesia": precision, "niveli": level}


def resolve_ai(vendi):
    """The AI's extraction {fshati, rruga, numri, pika_referimit} → a point from the LOCAL data:
    a landmark, a house or a street → exact; a village (or neighbourhood) only → its centre,
    approximate; nothing usable → None."""
    vendi = vendi or {}
    named = _village_named(vendi["fshati"]) if vendi.get("fshati") else None
    village = None
    if named:
        village = named[1]["fshati"] if named[0] == "pika" else named[1]["emri"]
    if vendi.get("pika_referimit"):
        landmark = _landmark(vendi["pika_referimit"], village)
        if landmark:
            return _point(*landmark["qendra"], landmark["fshati"], EXACT, "pika_referimit")
    if vendi.get("rruga"):
        street = _street(vendi["rruga"], village)
        number = vendi.get("numri")
        if street:
            house = _house([street["emri"], *street.get("emrat", [])], number, street["fshati"]) if number else None
            if house:
                return _point(*house, EXACT, "adresa")
            return _point(*street["mesi"], street["fshati"], EXACT, "rruga")
        house = _house([vendi["rruga"]], number, village) if number else None
        if house:
            return _point(*house, EXACT, "adresa")
    if named:
        kind, item = named
        if kind == "pika":
            return _point(*item["qendra"], item["fshati"], APPROXIMATE, "lagje")
        return _point(*item["qendra"], item["emri"], APPROXIMATE, "fshati")
    return None


def ai_place(row):
    """The stored extraction of a kerkesa_ai row as resolve_ai() takes it."""
    if row is None:
        return None
    return {"fshati": row.vendi_fshati, "rruga": row.vendi_rruga, "numri": row.vendi_numri,
            "pika_referimit": row.vendi_pika}


# ---------------------------------------------------------------- learned aliases (STEP 33)

def phrase_key(text):
    """A location phrase as it is compared: normalised, without the stop words, endings folded."""
    return " ".join(stemmed for _, stemmed in words(text))[:300]


@lru_cache(maxsize=1)
def _place_name_tokens():
    return {token for kind, name, _ in _candidates() if kind != "rruga" for token in name[1].split()}


def learnable(text):
    """A phrase is worth learning only if it names one spot: a word of its own ("te ura e vjetër",
    "shkolla Mustaf Shyti"), or a kind of landmark in a named village ("xhamia e Pantinës"). "Pantinë",
    "Vushtrri, Kosovë", "Lagjja e re" or a bare "te ura" learned as one spot would move every such
    complaint there."""
    generic = {stem(word) for word in GENERIC_PLACE_WORDS}
    places = _place_name_tokens()
    has_place = has_kind = False
    for word, stemmed in words(text):
        if stemmed in places:
            has_place = True
        elif kind_of_word(word):
            has_kind = True
        elif stemmed not in generic and word not in LINK_WORDS and len(stemmed) >= 3:
            return True
    return has_kind and has_place


def learned_match(db, phrases):
    """The learned alias for any of these phrases: the same phrase, or a very similar whole phrase
    (difflib ≥ ALIAS_SIMILARITY); the closest wins, the newest on a tie."""
    keys = [key for key in (phrase_key(p) for p in phrases if p) if key]
    if not keys:
        return None
    best = None
    for row in db.scalars(select(VendMesuar)).all():
        for key in keys:
            ratio = 1.0 if row.fraza_norm == key else difflib.SequenceMatcher(None, row.fraza_norm, key).ratio()
            if ratio >= ALIAS_SIMILARITY:
                rank = (ratio, row.updated_at or row.created_at or datetime.min, row.id)
                if best is None or rank > best[0]:
                    best = (rank, row)
    return best[1] if best else None


def alias_out(row, people=None):
    people = people or {}
    return {"id": row.id, "fraza": row.fraza, "lat": float(row.latitude), "lng": float(row.longitude),
            "vendbanimi": row.vendbanimi, "kerkesa_id": row.kerkesa_id,
            "krijuar_nga": people.get(row.krijuar_nga_id), "ndryshuar_nga": people.get(row.ndryshuar_nga_id),
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "updated_at": row.updated_at.isoformat() if row.updated_at else None}


def _alias_values(row):
    return {"fraza": row.fraza, "lat": float(row.latitude), "lng": float(row.longitude), "vendbanimi": row.vendbanimi}


def _alias_audit(db, veprimi, row, user, old=None, new=None, kerkesa_id=None):
    db.add(AuditLog(perdoruesi_id=user.id, veprimi=veprimi, entiteti="vend_mesuar", entitet_id=row.id,
                    kerkesa_id=kerkesa_id, vlera_vjeter=old, vlera_re=new, eshte_ai=False))


def learn(db, kerkese, lokacion, user):
    """A director / primary inspector placed this case: remember its location phrase → that point.
    The phrase is the AI's extracted location, else the citizen's location text; a phrase that names
    only a village is not learned. The same phrase learned again moves the alias. The caller commits."""
    ai_row = db.scalar(select(KerkeseAI).where(KerkeseAI.kerkesa_id == kerkese.id))
    candidates = [ai_row.lokacioni_nxjerre if ai_row else None, lokacion.pershkrimi]
    phrase = next((p.strip() for p in candidates if p and p.strip() and learnable(p)), None)
    if phrase is None:
        return None
    key = phrase_key(phrase)
    row = db.scalar(select(VendMesuar).where(VendMesuar.fraza_norm == key))
    old = _alias_values(row) if row else None
    if row is None:
        row = VendMesuar(fraza=phrase[:300], fraza_norm=key, krijuar_nga_id=user.id)
        db.add(row)
    else:
        row.ndryshuar_nga_id = user.id
    row.latitude, row.longitude, row.vendbanimi = lokacion.latitude, lokacion.longitude, lokacion.vendbanimi
    row.kerkesa_id = kerkese.id
    db.flush()
    _alias_audit(db, "vendndodhja_mesuar", row, user, old=old, new=_alias_values(row), kerkesa_id=kerkese.id)
    return row


def aliases(db):
    """The director's list "Vendet e mësuara", newest first, with who learned / changed each one."""
    rows = db.scalars(select(VendMesuar).order_by(VendMesuar.updated_at.desc(), VendMesuar.id.desc())).all()
    ids = {i for row in rows for i in (row.krijuar_nga_id, row.ndryshuar_nga_id) if i}
    people = {p.id: f"{p.emri} {p.mbiemri}" for p in db.scalars(select(Perdorues).where(Perdorues.id.in_(ids)))} \
        if ids else {}
    numbers = dict(db.execute(select(Kerkese.id, Kerkese.numri_gjurmimit)
                              .where(Kerkese.id.in_({row.kerkesa_id for row in rows if row.kerkesa_id})))
                   .all()) if rows else {}
    return [{**alias_out(row, people), "numri": numbers.get(row.kerkesa_id)} for row in rows]


def update_alias(db, row, user, fraza=None, lat=None, lng=None):
    """The director edits an alias: its phrase and / or its point (already checked). Returns False
    when another alias already has that phrase."""
    old = _alias_values(row)
    if fraza is not None:
        key = phrase_key(fraza)
        other = db.scalar(select(VendMesuar).where(VendMesuar.fraza_norm == key, VendMesuar.id != row.id))
        if other is not None:
            return False
        row.fraza, row.fraza_norm = fraza.strip()[:300], key
    if lat is not None and lng is not None:
        row.latitude, row.longitude = round(lat, 6), round(lng, 6)
        row.vendbanimi = village_at(lat, lng) or nearest(lat, lng)["fshati"]
    row.ndryshuar_nga_id = user.id
    _alias_audit(db, "vendndodhja_mesuar_ndryshuar", row, user, old=old, new=_alias_values(row),
                 kerkesa_id=row.kerkesa_id)
    db.commit()
    return True


def delete_alias(db, row, user):
    _alias_audit(db, "vendndodhja_mesuar_fshire", row, user, old=_alias_values(row), kerkesa_id=row.kerkesa_id)
    db.delete(row)
    db.commit()


# ---------------------------------------------------------------- complaints on the map

# the four status groups of the map (the app's status colours, STEP 27)
STATUS_GROUPS = {
    "pritje": ("e_re", "kategorizuar", "per_caktim"),
    "proces": ("caktuar", "ne_terren", "procesverbal", "vendim_propozuar", "vendim_miratuar", "mase_aktive",
               "riinspektim", "ankese"),
    "mbyllur": ("mbyllur",),
    "anuluar": ("anuluar",),
}
# the 13 subcategories (migration 0003) by their stored name → the key the map uses
SUBCATEGORY_KEYS = {
    "Ujë & Kanalizim": "uje", "Mbeturina & Pastërti": "mbeturina", "Rrugë & Trotuar / Gërmime": "rruge",
    "Gjelbërim & Parqe": "gjelberim", "Kafshë & Qarkullim": "kafshe", "Parkim": "parkim",
    "Transport publik": "transport", "Reklama & Dekor": "reklama", "Varreza": "varreza",
    "Ngrohje qendrore": "ngrohje", "Ndriçim publik": "ndricim", "Tregje": "tregje", "Të tjera": "tjera",
}
OTHER = "tjera"
PERIOD_DAYS = {"7d": 7, "30d": 30, "6m": 182}
LOCATED = (EXACT, APPROXIMATE)


def _set(lokacion, lat, lng, precision, source, village):
    lokacion.latitude, lokacion.longitude = round(lat, 6), round(lng, 6)
    lokacion.saktesia, lokacion.burimi, lokacion.vendbanimi = precision, source, village


def _unlocated(lokacion):
    lokacion.latitude = lokacion.longitude = lokacion.vendbanimi = lokacion.burimi = None
    lokacion.saktesia = UNLOCATED


def locate(lokacion, lat=None, lng=None, source=CITIZEN):
    """Fill the location's point: a pin (exact; the citizen's unless `source` says staff) or, without
    one, the offline match of its text (approximate, source tekst); nothing found → pa_vendndodhje."""
    if lat is not None and lng is not None:
        _set(lokacion, lat, lng, EXACT, source, village_at(lat, lng) or nearest(lat, lng)["fshati"])
        return lokacion
    found = match_text(lokacion.pershkrimi)
    if found is None:
        _unlocated(lokacion)
    else:
        _set(lokacion, found["lat"], found["lng"], APPROXIMATE, TEXT, found["fshati"])
    return lokacion


def fixed(lokacion):
    """A person chose this point (the citizen's pin, a staff placement): nothing automatic replaces it."""
    return lokacion.latitude is not None and (
        lokacion.burimi in FIXED or (lokacion.burimi is None and lokacion.saktesia == EXACT))


def locate_case(db, lokacion, ai_row=None):
    """Where a complaint lies, in this order (STEP 33):
    1. the citizen's pin and 2. a staff placement are kept as they are;
    3. a learned alias of its location text or of the AI's extracted location (exact, mesuar);
    4. the AI's extracted place resolved offline (ai) and 5. the STEP 32 text match (tekst): the more
       specific of the two wins (house / landmark / street > neighbourhood > village), the AI on a tie;
    6. else pa_vendndodhje. The caller commits."""
    if fixed(lokacion):
        return lokacion
    alias = learned_match(db, [lokacion.pershkrimi, ai_row.lokacioni_nxjerre if ai_row else None])
    if alias is not None:
        _set(lokacion, float(alias.latitude), float(alias.longitude), EXACT, LEARNED, alias.vendbanimi)
        return lokacion
    found_ai = resolve_ai(ai_place(ai_row)) if ai_row is not None else None
    found_text = match_text(lokacion.pershkrimi)
    if found_ai and (found_text is None or LEVELS[found_ai["niveli"]] >= LEVELS[found_text["niveli"]]):
        _set(lokacion, found_ai["lat"], found_ai["lng"], found_ai["saktesia"], AI, found_ai["fshati"])
    elif found_text:
        _set(lokacion, found_text["lat"], found_text["lng"], APPROXIMATE, TEXT, found_text["fshati"])
    else:
        _unlocated(lokacion)
    return lokacion


def locate_missing(db):
    """The complaints' locations never located (from before STEP 32, or added another way): located
    once (locate_case). Idempotent: a location already tried is never tried again."""
    rows = db.execute(select(Lokacion, Kerkese.id).join(Kerkese, Kerkese.lokacion_id == Lokacion.id)
                      .where(Lokacion.saktesia.is_(None))).all()
    for lokacion, kerkesa_id in rows:
        locate_case(db, lokacion, db.scalar(select(KerkeseAI).where(KerkeseAI.kerkesa_id == kerkesa_id)))
    if rows:
        db.commit()
    return len(rows)


def subcategory_key(name):
    return SUBCATEGORY_KEYS.get(name or "", OTHER)


def status_group(status):
    for group, statuses in STATUS_GROUPS.items():
        if status in statuses:
            return group
    return "proces"


def _scope(query, user):
    """The director sees every case; an inspector only the cases where they are the primary
    inspector or an active team member."""
    if user.role == "drejtor":
        return query
    from app.services import ekipi  # ekipi → assignment → kategorizim, which imports this module

    return query.where(or_(Kerkese.inspektori_id == user.id, Kerkese.id.in_(ekipi.member_case_ids(user.id))))


def map_cases(db, user, *, subcategories=(), groups=(), period="", start=None, end=None, inspector_id=None,
              village=None, q=None, now=None):
    """The located cases for the map, filtered. ONLY the map's fields: never the complainant's
    identity, contact, address, text or the location text. q (STEP 39): the same search as
    "Caktimi i rasteve" (number, protocol, complainant, address / village, subcategory, inspector, party);
    it only narrows the cases the user may see anyway (_scope)."""
    query = (select(Kerkese.id, Kerkese.numri_gjurmimit, Kerkese.status, Kerkese.created_at, Lokacion.latitude,
                    Lokacion.longitude, Lokacion.saktesia, Lokacion.vendbanimi, Kategori.emri, Kerkese.inspektori_id,
                    Perdorues.emri, Perdorues.mbiemri, Lokacion.burimi)
             .join(Lokacion, Kerkese.lokacion_id == Lokacion.id)
             .outerjoin(Kategori, Kerkese.kategori_id == Kategori.id)
             .outerjoin(Perdorues, Kerkese.inspektori_id == Perdorues.id)
             .where(Lokacion.saktesia.in_(LOCATED), Lokacion.latitude.is_not(None)))
    query = _scope(query, user)
    statuses = [s for group in groups for s in STATUS_GROUPS.get(group, ())]
    if groups:
        query = query.where(Kerkese.status.in_(statuses or ["-"]))
    now = now or datetime.now()
    if period in PERIOD_DAYS:
        query = query.where(Kerkese.created_at >= now - timedelta(days=PERIOD_DAYS[period]))
    elif period == "custom":
        if start:
            query = query.where(Kerkese.created_at >= datetime.combine(start, time.min))
        if end:
            query = query.where(Kerkese.created_at <= datetime.combine(end, time.max))
    if inspector_id and user.role == "drejtor":
        query = query.where(Kerkese.inspektori_id == inspector_id)
    if village:
        query = query.where(Lokacion.vendbanimi == village)
    if q:
        from app.services.caktimi_lista import search_condition  # it imports assignment → kategorizim → this module

        search = search_condition(q)
        if search is not None:
            query = query.where(search)
    wanted = set(subcategories)
    result = []
    for (id_, number, status, created, lat, lng, precision, settlement, category, inspector, first, last,
         source) in db.execute(
            query.order_by(Kerkese.created_at.desc(), Kerkese.id.desc())):
        key = subcategory_key(category)
        if wanted and key not in wanted:
            continue
        result.append({
            "id": id_, "numri": number, "nenkategoria": key, "status": status,
            "data": created.isoformat() if created else None, "lat": float(lat), "lng": float(lng),
            "perafert": precision == APPROXIMATE, "vendbanimi": settlement, "burimi": source,
            "inspektori_id": inspector, "inspektori": f"{first} {last}" if first else None,
        })
    return result


def unlocated(db):
    """The director's "Pa vendndodhje" list: the cases with no point, newest first, with the
    location text the citizen wrote (to place them by hand)."""
    rows = db.execute(select(Kerkese.id, Kerkese.numri_gjurmimit, Kerkese.status, Kerkese.created_at, Kategori.emri,
                             Lokacion.pershkrimi)
                      .join(Lokacion, Kerkese.lokacion_id == Lokacion.id)
                      .outerjoin(Kategori, Kerkese.kategori_id == Kategori.id)
                      .where(Lokacion.saktesia == UNLOCATED)
                      .order_by(Kerkese.created_at.desc(), Kerkese.id.desc()))
    return [{"id": id_, "numri": number, "status": status, "data": created.isoformat() if created else None,
             "nenkategoria": subcategory_key(category), "lokacioni": text}
            for id_, number, status, created, category, text in rows]


def can_place(user, kerkese):
    """Who may place / correct a case's location (and so teach an alias): the director, and the
    case's primary inspector."""
    return user.role == "drejtor" or (user.role == "inspektor" and kerkese.inspektori_id == user.id)


def place(db, kerkese, lat, lng, user):
    """The director or the case's primary inspector puts the case on the map by hand: an exact
    point, audited, and its location phrase learned (learn())."""
    lokacion = db.get(Lokacion, kerkese.lokacion_id) if kerkese.lokacion_id else None
    if lokacion is None:
        lokacion = Lokacion(pershkrimi=None)
        db.add(lokacion)
        db.flush()
        kerkese.lokacion_id = lokacion.id
    old = {"lat": float(lokacion.latitude) if lokacion.latitude is not None else None,
           "lng": float(lokacion.longitude) if lokacion.longitude is not None else None,
           "saktesia": lokacion.saktesia, "burimi": lokacion.burimi}
    locate(lokacion, lat, lng, source=DIRECTOR if user.role == "drejtor" else INSPECTOR)
    db.add(AuditLog(perdoruesi_id=user.id, veprimi="vendndodhja_vendosur", entiteti="kerkesa", entitet_id=kerkese.id,
                    kerkesa_id=kerkese.id, vlera_vjeter=old,
                    vlera_re={"lat": float(lokacion.latitude), "lng": float(lokacion.longitude), "saktesia": EXACT,
                              "vendbanimi": lokacion.vendbanimi, "burimi": lokacion.burimi}, eshte_ai=False))
    learn(db, kerkese, lokacion, user)
    db.commit()
    return lokacion


def case_location(lokacion):
    """The case page's mini-map: {lat, lng, perafert, vendbanimi, burimi}, or None without a point."""
    if lokacion is None or lokacion.latitude is None or lokacion.saktesia not in LOCATED:
        return None
    return {"lat": float(lokacion.latitude), "lng": float(lokacion.longitude),
            "perafert": lokacion.saktesia == APPROXIMATE, "vendbanimi": lokacion.vendbanimi,
            "burimi": lokacion.burimi}
