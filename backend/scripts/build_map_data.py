"""Build the map data of Vushtrri ONCE from an OpenStreetMap extract (STEP 32).

Run by hand, never by the app. Needs `osmium` (pyosmium) and `shapely`, which are NOT
backend requirements: install them in a separate venv, only for this script.

    python build_map_data.py kosovo-latest.osm.pbf ../data/harta

Input: Geofabrik's Kosovo extract (https://download.geofabrik.de/europe/kosovo.html).
Output (GeoJSON, © OpenStreetMap contributors, ODbL):
  kufiri.geojson   the municipality boundary (OSM relation 1332164, admin_level 6)
  fshatrat.geojson the town and the villages: name, other names, centre, polygon.
                   The polygon is OSM's own boundary where OSM has one (admin_level 8/9,
                   burimi "osm"); for the villages without one, the area OSM leaves uncovered
                   is shared among their centres (Voronoi cells, burimi "llogaritur").
  rruget.geojson   named streets inside the municipality: one feature per name and village,
                   with a midpoint.
  pikat_referimit.geojson (STEP 33) the named landmarks inside the municipality: schools,
                   mosques, churches, bridges, markets, health centres, public buildings;
                   name, other names, kind (lloji) and village.
  adresat.json     (STEP 33) the house numbers: {street as tagged: {village: [[number, lng, lat]]}},
                   read only by the backend (street + house number → the house).
"""
import json
import sys
from pathlib import Path

import osmium
import shapely
import shapely.prepared
import shapely.wkb
from shapely.geometry import MultiPoint, Point, mapping
from shapely.ops import linemerge, unary_union, voronoi_diagram

MUNICIPALITY = 1332164
SETTLEMENT_LEVELS = ("8", "9")
VILLAGE_PLACES = ("town", "village")
HAMLET_PLACES = ("hamlet",)
SERBIAN_ONLY = "čćšžđČĆŠŽĐ"
SIMPLIFY = 0.00004  # degrees, about 3–4 m
DIGITS = 5          # about 1 m
BBOX = (20.84, 42.68, 21.12, 42.95)  # around the municipality: streets outside it are skipped early
SAME_PLACE = 0.001  # degrees, about 100 m: one landmark mapped twice (node + area, two carriageways)

# STEP 33: the landmark kinds (lloji) by OSM tag
SCHOOLS = ("school", "kindergarten", "college", "university")
HEALTH = ("clinic", "hospital", "doctors")
PUBLIC = ("townhall", "police", "fire_station", "post_office", "courthouse", "community_centre", "theatre")
MARKETS = ("supermarket", "mall")


def landmark_kind(tags):
    """The kind of a named landmark, or None for anything else."""
    amenity, building, name = tags.get("amenity"), tags.get("building"), first_name(tags).lower()
    if amenity in SCHOOLS or building == "school":
        return "shkolle"
    if amenity == "place_of_worship" or building in ("mosque", "church"):
        religion = tags.get("religion")
        if religion == "muslim" or building == "mosque" or name.startswith("xham"):
            return "xhami"
        if religion == "christian" or building == "church" or name.startswith("kish"):
            return "kishe"
        return None
    if tags.get("man_made") == "bridge" or (tags.get("historic") and name.startswith("ura")):
        return "ure"
    if amenity == "marketplace" or tags.get("shop") in MARKETS:
        return "treg"
    if amenity in HEALTH or building == "hospital" or tags.get("healthcare") in ("centre", "clinic", "hospital"):
        return "shendetesi"
    if amenity in PUBLIC or tags.get("tourism") == "museum" or building in ("public", "civic", "government"):
        return "ndertese_publike"
    return None


def is_bridge(tags):
    """A road or railway on a bridge (its name: bridge:name, else the street's own name)."""
    return (tags.get("bridge") not in (None, "no") and ("highway" in tags or "railway" in tags)
            and bool(tags.get("bridge:name") or tags.get("name")))


def house_number(tags):
    """The house number as written on the house: "Nr.36" → "36"."""
    number = (tags.get("addr:housenumber") or "").strip()
    for prefix in ("nr.", "nr", "no.", "no"):
        if number.lower().startswith(prefix):
            number = number[len(prefix):].strip()
            break
    return number


def first_name(tags):
    """The Albanian name: name:sq, else the first part of a bilingual "A / B" name."""
    name = tags.get("name:sq") or tags.get("name") or ""
    return name.split("/")[0].strip()


def other_names(tags):
    names = set()
    for key in ("name", "name:sq", "name:sr-Latn", "name:sr", "alt_name", "alt_name:sq", "old_name",
                "old_name:sq", "short_name", "official_name", "loc_name"):
        for part in (tags.get(key) or "").replace(";", "/").split("/"):
            part = part.strip()
            if part:
                names.add(part)
    return names


class Reader(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.factory = osmium.geom.WKBFactory()
        self.municipality = None
        self.settlements = []   # (tags, polygon)
        self.places = []        # (tags, lng, lat)
        self.streets = []       # (tags, line)
        self.landmarks = []     # (tags, kind, point) STEP 33
        self.addresses = []     # (street, number, point) STEP 33

    def _inside_bbox(self, lng, lat):
        return BBOX[0] <= lng <= BBOX[2] and BBOX[1] <= lat <= BBOX[3]

    def _point_of(self, tags, lng, lat):
        """A landmark or a house number at this point (STEP 33)."""
        if not self._inside_bbox(lng, lat):
            return
        kind = landmark_kind(tags) if first_name(tags) else None
        if kind:
            self.landmarks.append((tags, kind, Point(lng, lat)))
        number = house_number(tags)
        if number and tags.get("addr:street"):
            self.addresses.append((tags["addr:street"].strip(), number, Point(lng, lat)))

    def area(self, area):
        tags = dict(area.tags)
        if tags.get("boundary") != "administrative":
            if (first_name(tags) and landmark_kind(tags)) or tags.get("addr:housenumber"):
                try:
                    geometry = shapely.wkb.loads(self.factory.create_multipolygon(area), hex=True)
                except Exception:
                    return
                point = geometry.representative_point()
                self._point_of(tags, point.x, point.y)
            return
        try:
            geometry = shapely.wkb.loads(self.factory.create_multipolygon(area), hex=True)
        except Exception:  # an incomplete relation in the extract
            return
        if not area.from_way() and area.orig_id() == MUNICIPALITY:
            self.municipality = geometry
        elif tags.get("admin_level") in SETTLEMENT_LEVELS:
            self.settlements.append((tags, geometry))

    def node(self, node):
        place = node.tags.get("place")
        if place in VILLAGE_PLACES + HAMLET_PLACES:
            self.places.append((dict(node.tags), node.location.lon, node.location.lat))
        elif node.tags.get("name") or node.tags.get("addr:housenumber"):
            self._point_of(dict(node.tags), node.location.lon, node.location.lat)

    def way(self, way):
        if "highway" in way.tags and "name" in way.tags:
            try:
                line = shapely.wkb.loads(self.factory.create_linestring(way), hex=True)
            except Exception:
                return
            minx, miny, maxx, maxy = line.bounds
            if maxx >= BBOX[0] and minx <= BBOX[2] and maxy >= BBOX[1] and miny <= BBOX[3]:
                self.streets.append((dict(way.tags), line))
        tags = dict(way.tags)
        if is_bridge(tags):
            try:
                line = shapely.wkb.loads(self.factory.create_linestring(way), hex=True)
            except Exception:
                return
            middle = line.interpolate(0.5, normalized=True)
            if self._inside_bbox(middle.x, middle.y):
                name = tags.get("bridge:name") or first_name(tags)
                self.landmarks.append(({**tags, "name": name, "name:sq": name}, "ure", middle))


def merge_lines(lines):
    """One (Multi)LineString from line parts, joined where they touch."""
    union = unary_union(lines)
    return linemerge(union) if union.geom_type == "MultiLineString" else union


def rounded(geometry):
    return shapely.set_precision(geometry, 10 ** -DIGITS)


def point_list(point):
    return [round(point.x, DIGITS), round(point.y, DIGITS)]


def build(pbf, out):
    reader = Reader()
    reader.apply_file(str(pbf), locations=True)
    municipality = reader.municipality
    if municipality is None:
        raise SystemExit("the municipality relation is not in this extract")
    municipality_simple = municipality.simplify(SIMPLIFY, preserve_topology=True)

    # places inside the municipality
    villages, hamlets = [], []
    for tags, lng, lat in reader.places:
        point = Point(lng, lat)
        if municipality.contains(point):
            (villages if tags["place"] in VILLAGE_PLACES else hamlets).append((tags, point))

    # OSM's own settlement polygons inside the municipality
    polygons = [(tags, geometry.intersection(municipality)) for tags, geometry in reader.settlements
                if municipality.contains(geometry.representative_point())]

    features = {}
    for tags, point in villages:
        name = first_name(tags)
        features[name] = {"emri": name, "emri_sr": tags.get("name:sr-Latn") or tags.get("name:sr") or "",
                          "emrat": other_names(tags), "lloji": tags["place"], "qendra": point,
                          "poligoni": None, "burimi": "llogaritur", "pikat": []}
    # each OSM polygon belongs to the village whose centre lies in it
    for tags, geometry in polygons:
        owners = [f for f in features.values() if geometry.contains(f["qendra"])]
        if not owners:
            continue
        owner = min(owners, key=lambda f: f["qendra"].distance(geometry.centroid))
        owner["poligoni"] = geometry
        owner["burimi"] = "osm"
        owner["emrat"] |= other_names(tags)

    # a village point inside another village's OSM polygon has no area of its own: like a hamlet,
    # its names lead to that village
    for name, f in list(features.items()):
        if f["poligoni"] is None:
            for other in features.values():
                if other["poligoni"] is not None and other["poligoni"].contains(f["qendra"]):
                    other["pikat"].append({"emri": f["emri"], "emrat": f["emrat"], "qendra": f["qendra"]})
                    print(f"{f['emri']} lies inside {other['emri']}: kept as a named point of it")
                    del features[name]
                    break

    covered = unary_union([f["poligoni"] for f in features.values() if f["poligoni"] is not None])
    rest = municipality.difference(covered)
    missing = [f for f in features.values() if f["poligoni"] is None]
    if missing:
        cells = voronoi_diagram(MultiPoint([f["qendra"] for f in missing]), envelope=municipality.envelope)
        for cell in cells.geoms:
            for f in missing:
                if cell.contains(f["qendra"]):
                    f["poligoni"] = cell.intersection(rest)

    # hamlets: named points of the village they lie in
    for tags, point in hamlets:
        for f in features.values():
            if f["poligoni"] is not None and f["poligoni"].contains(point):
                names = other_names(tags)
                f["pikat"].append({"emri": first_name(tags), "emrat": names, "qendra": point})

    # a node without name:sq may carry the Serbian spelling as its name ("Karače"): use the
    # Albanian spelling among its other names instead ("Karaçë")
    for f in features.values():
        if any(ch in f["emri"] for ch in SERBIAN_ONLY):
            albanian = [n for n in f["emrat"]
                        if not any(ch in n for ch in SERBIAN_ONLY) and any(ch in n for ch in "ëçËÇ")]
            if albanian:
                f["emrat"].add(f["emri"])
                f["emri"] = sorted(albanian, key=len)[0]

    village_features = []
    for f in sorted(features.values(), key=lambda f: f["emri"]):
        polygon = rounded(f["poligoni"].simplify(SIMPLIFY, preserve_topology=True))
        f["emrat"].discard(f["emri"])
        village_features.append({"type": "Feature", "geometry": mapping(polygon), "properties": {
            "emri": f["emri"], "emri_sr": f["emri_sr"], "emrat": sorted(f["emrat"]), "lloji": f["lloji"],
            "qendra": point_list(f["qendra"]), "burimi": f["burimi"],
            "pikat": [{"emri": p["emri"], "emrat": sorted(p["emrat"] - {p["emri"]}), "qendra": point_list(p["qendra"])}
                      for p in sorted(f["pikat"], key=lambda p: p["emri"])]}})

    def village_of(point):
        for f in features.values():
            if f["poligoni"].contains(point):
                return f["emri"]
        return min(features.values(), key=lambda f: f["qendra"].distance(point))["emri"]

    # streets: merged per name and village
    groups = {}
    for tags, line in reader.streets:
        if not municipality.intersects(line):
            continue
        clipped = line.intersection(municipality)
        parts = [g for g in getattr(clipped, "geoms", [clipped]) if g.geom_type in ("LineString", "MultiLineString")]
        if not parts:
            continue
        line = merge_lines(parts)
        name = first_name(tags)
        village = village_of(line.interpolate(0.5, normalized=True))
        group = groups.setdefault((name, village), {"lines": [], "emrat": set()})
        group["lines"].append(line)
        group["emrat"] |= other_names(tags)
    street_features = []
    for (name, village), group in sorted(groups.items()):
        merged = merge_lines(group["lines"])
        if merged.is_empty:
            continue
        longest = max(getattr(merged, "geoms", [merged]), key=lambda g: g.length)
        group["emrat"].discard(name)
        street_features.append({"type": "Feature",
                                "geometry": mapping(rounded(merged.simplify(SIMPLIFY))),
                                "properties": {"emri": name, "emrat": sorted(group["emrat"]), "fshati": village,
                                               "mesi": point_list(longest.interpolate(0.5, normalized=True))}})

    # STEP 33: the named landmarks inside the municipality, one per name, kind and place
    prepared = [(f["emri"], shapely.prepared.prep(f["poligoni"])) for f in features.values()]

    def village_fast(point):
        for name, polygon in prepared:
            if polygon.contains(point):
                return name
        return village_of(point)

    landmark_features = []
    for tags, kind, point in sorted(reader.landmarks, key=lambda item: (item[1], first_name(item[0]),
                                                                       item[2].x, item[2].y)):
        if not municipality.contains(point):
            continue
        name = first_name(tags)
        twin = next((f for f in landmark_features if f["lloji"] == kind and f["emri"] == name
                     and abs(f["_p"].x - point.x) < SAME_PLACE and abs(f["_p"].y - point.y) < SAME_PLACE), None)
        if twin is not None:
            twin["emrat"] |= other_names(tags)
            continue
        landmark_features.append({"emri": name, "emrat": other_names(tags), "lloji": kind,
                                  "fshati": village_fast(point), "_p": point})
    landmark_features = [{"type": "Feature", "geometry": mapping(Point(point_list(f["_p"]))), "properties": {
        "emri": f["emri"], "emrat": sorted(f["emrat"] - {f["emri"]}), "lloji": f["lloji"], "fshati": f["fshati"],
        "qendra": point_list(f["_p"])}} for f in landmark_features]

    # STEP 33: the house numbers by street (as tagged) and village
    addresses = {}
    for street, number, point in reader.addresses:
        if municipality.contains(point):
            houses = addresses.setdefault(street, {}).setdefault(village_fast(point), [])
            entry = [number, *point_list(point)]
            if entry not in houses:
                houses.append(entry)
    for villages_ in addresses.values():
        for houses in villages_.values():
            houses.sort()

    out.mkdir(parents=True, exist_ok=True)
    note = "© OpenStreetMap contributors, ODbL 1.0 — https://www.openstreetmap.org/copyright"

    def write(name, features_):
        data = {"type": "FeatureCollection", "attribution": note, "features": features_}
        (out / name).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    write("kufiri.geojson", [{"type": "Feature", "geometry": mapping(rounded(municipality_simple)),
                              "properties": {"emri": "Komuna e Vushtrrisë", "osm_id": MUNICIPALITY}}])
    write("fshatrat.geojson", village_features)
    write("rruget.geojson", street_features)
    write("pikat_referimit.geojson", landmark_features)
    (out / "adresat.json").write_text(json.dumps({"attribution": note, "adresat": dict(sorted(addresses.items()))},
                                                 ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    osm = sum(1 for f in village_features if f["properties"]["burimi"] == "osm")
    print(f"villages {len(village_features)} (osm polygons {osm}), streets {len(street_features)}, "
          f"bounds {[round(v, 4) for v in municipality.bounds]}")
    kinds = {}
    for f in landmark_features:
        kinds[f["properties"]["lloji"]] = kinds.get(f["properties"]["lloji"], 0) + 1
    print(f"landmarks {len(landmark_features)} {kinds}, house numbers "
          f"{sum(len(h) for v in addresses.values() for h in v.values())} on {len(addresses)} streets")


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]))
