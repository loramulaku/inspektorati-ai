"""Selenium (STEP 32): "Harta e ankesave", the citizen's "Shëno vendin në hartë" and the case
mini-map, in a real browser on the test stack.

- the director's map: markers, hover tooltip, marker → drawer (never the identity) → "Hap rastin",
  the list in sync with the map, clusters, heatmap, villages (hover + click filter, computed
  borders), the legend, the filters and the counts;
- an inspector sees only their own cases; the admin cannot open the map;
- the citizen picker: search, drag, GPS (CDP geolocation), outside refused, preview, submitted;
- "Pa vendndodhje": the director places a case; the case page's mini-map; "Printo hartën";
- the phone's bottom sheets; English and Serbian;
- the CDP network log: not one request leaves this computer;
- performance: 500 cases on the map in under ~2 s.

The browser reaches nothing but this computer (conftest._new_driver) and the map is fully local.
"""

import json
import random
import re
import time
import urllib.request
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode, urlparse

import pytest
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from sqlalchemy import delete, select

from app.db.models import AuditLog, Kategori, Kerkese, Lokacion
from app.db.session import SessionLocal
from conftest import App, _new_driver

DATA = Path(__file__).resolve().parents[2] / "backend" / "data" / "harta"
VILLAGES = {f["properties"]["emri"]: f["properties"] for f in json.loads((DATA / "fshatrat.geojson").read_text(encoding="utf-8"))["features"]}
TOWN = (20.9675, 42.8236)  # (lng, lat)
PRISHTINA = (21.1655, 42.6629)
IDENTITY = ["Arben", "Krasniqi", "1234567890", "+383 44 123 456"]


# --- helpers ---------------------------------------------------------------------------------------------------------

def near(lng, lat, spread=0.0015):
    """A point close to (lng, lat), so the cases of different tests do not sit on each other."""
    return lng + random.uniform(-spread, spread), lat + random.uniform(-spread, spread)


def submit(api, text="Uji rrjedh në rrugë.", lokacioni="te ura e vjetër", point=None):
    """A complaint through the public form API (with the pin when given); returns (id, numri)."""
    form = {"lloji": "ankese", "emri": "Arben", "mbiemri": "Krasniqi", "numri_personal": "1234567890",
            "telefoni": "+383 44 123 456", "lokacioni": lokacioni, "pershkrimi": text, "deklarata_pranuar": "true"}
    if point:
        form.update(longitude=str(point[0]), latitude=str(point[1]))
    request = urllib.request.Request(api.base + "/kerkesa", data=urlencode(form).encode(), method="POST")
    with urllib.request.urlopen(request, timeout=10) as response:
        numri = json.loads(response.read())["numri_gjurmimit"]
    with SessionLocal() as db:
        return db.scalar(select(Kerkese.id).where(Kerkese.numri_gjurmimit == numri)), numri


def update_case(kerkesa_id, **fields):
    with SessionLocal() as db:
        kerkese = db.get(Kerkese, kerkesa_id)
        if "subcategory" in fields:
            kerkese.kategori_id = db.scalar(select(Kategori.id).where(Kategori.emri == fields.pop("subcategory")))
        for key, value in fields.items():
            setattr(kerkese, key, value)
        db.commit()


def location(kerkesa_id):
    with SessionLocal() as db:
        return db.get(Lokacion, db.get(Kerkese, kerkesa_id).lokacion_id)


def map_settled(app):
    """The map has drawn its data and loaded the tiles of the view."""
    app.wait(lambda d: d.execute_script(
        "const m = document.querySelector('[data-testid=map]');"
        "return m && m.dataset.ready === 'true' && m.harta && m.harta.loaded() && m.harta.areTilesLoaded() && !m.harta.isMoving()"),
        "the map did not settle")
    time.sleep(0.3)


def open_map(app, user, panel):
    app.login(user["email"], user["password"], expect_path=panel)
    app.driver.execute_script("['harta.shtresa', 'harta.tema', 'harta.filtrat'].forEach((k) => localStorage.removeItem(k))")
    app.open("/harta")
    app.find("[data-testid=map-page][data-loaded=true]")
    map_settled(app)


def run(app, script, *args):
    return app.driver.execute_script("const map = document.querySelector('[data-testid=map]').harta;" + script, *args)


def jump(app, lng, lat, zoom):
    run(app, "map.jumpTo({center: [arguments[0], arguments[1]], zoom: arguments[2]})", lng, lat, zoom)
    map_settled(app)


def pixel(app, lng, lat):
    """Where (lng, lat) is on the map canvas, as an offset from the canvas centre (Selenium 4)."""
    canvas = app.find("[data-testid=map] canvas")
    x, y = run(app, "const p = map.project([arguments[0], arguments[1]]); return [p.x, p.y]", lng, lat)
    return canvas, int(x - canvas.size["width"] / 2), int(y - canvas.size["height"] / 2)


def hover(app, lng, lat):
    canvas, dx, dy = pixel(app, lng, lat)
    ActionChains(app.driver).move_to_element_with_offset(canvas, dx, dy).perform()


def click_map(app, lng, lat):
    canvas, dx, dy = pixel(app, lng, lat)
    ActionChains(app.driver).move_to_element_with_offset(canvas, dx, dy).click().perform()


def layer(app, key):
    app.find("[data-testid=layers-button]").click()
    app.find(f"[data-testid=layer-{key}]").click()
    map_settled(app)


def visible(app, layer_id):
    return run(app, "return map.getLayoutProperty(arguments[0], 'visibility') !== 'none'", layer_id)


def row_ids(app):
    return {int(e.get_attribute("data-id")) for e in app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=case-row]")}


def wait_rows(app, condition, message):
    app.wait(lambda d: condition(row_ids(app)), message)


def tooltip(app):
    return app.wait(lambda d: d.find_element(By.CSS_SELECTOR, ".harta-tooltip").text, "no tooltip")


# --- the director's map ----------------------------------------------------------------------------------------------

def test_markers_tooltip_drawer_and_open_case(app, api, seed_users):
    point = near(*TOWN)
    kerkesa_id, numri = submit(api, point=point)
    update_case(kerkesa_id, subcategory="Ujë & Kanalizim", status="caktuar")
    open_map(app, seed_users["drejtor"], "/drejtor")
    jump(app, *point, 17)

    hover(app, *point)
    text = tooltip(app)
    assert f"#{numri}" in text and "Ujë & Kanalizim" in text

    click_map(app, *point)
    assert app.find("[data-testid=drawer-number]").text == f"#{numri}"
    drawer = app.find("[data-testid=drawer]").text
    assert "Në proces" in drawer or "Caktuar" in drawer
    for value in IDENTITY:
        assert value not in drawer
    # the selected marker is drawn larger with a ring
    assert run(app, "return JSON.stringify(map.getFilter('rastet-zgjedhur'))") == json.dumps(["==", ["get", "id"], kerkesa_id], separators=(",", ":"))

    app.find("[data-testid=drawer-open]").click()
    app.wait_path(f"/kerkesat/{kerkesa_id}/kategorizim")


def test_the_list_follows_the_map_and_flies_to_a_case(app, api, seed_users):
    town_point, village_point = near(*TOWN), near(*VILLAGES["Pantinë"]["qendra"])
    town_id, _ = submit(api, point=town_point)
    village_id, village_numri = submit(api, point=village_point)
    open_map(app, seed_users["drejtor"], "/drejtor")
    jump(app, *town_point, 15)
    wait_rows(app, lambda ids: town_id in ids and village_id not in ids, "the list does not follow the view")
    assert int(app.find("[data-testid=kpi-total]").text) == len(row_ids(app))

    jump(app, *village_point, 15)
    wait_rows(app, lambda ids: village_id in ids and town_id not in ids, "the list does not follow the view")
    jump(app, *village_point, 13.5)
    app.find(f"[data-testid=case-row][data-id='{village_id}']").click()
    assert app.find("[data-testid=drawer-number]").text == f"#{village_numri}"
    app.wait(lambda d: run(app, "return map.getZoom() >= 15 && !map.isMoving()"), "the map did not fly to the case")
    app.find("[data-testid=drawer-back]").click()
    app.find("[data-testid=case-list]")


def test_clusters_heatmap_and_layers(app, api, seed_users):
    for _ in range(4):
        submit(api, point=near(*TOWN, spread=0.003))
    open_map(app, seed_users["drejtor"], "/drejtor")
    jump(app, *TOWN, 11.5)

    layer(app, "grumbuj")
    assert visible(app, "grumbuj-pika") and not visible(app, "rastet")
    cluster = app.find("[data-testid=cluster]")
    assert int(cluster.get_attribute("data-count")) >= 2
    zoom = run(app, "return map.getZoom()")
    cluster.click()
    app.wait(lambda d: run(app, "return map.getZoom() > arguments[0] + 0.5 && !map.isMoving()", zoom), "a cluster click did not zoom in")

    layer(app, "nxehtesia")
    assert visible(app, "nxehtesia") and not visible(app, "grumbuj-pika")
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=cluster]")

    layer(app, "pikat")
    assert visible(app, "rastet") and not visible(app, "nxehtesia")
    app.driver.refresh()  # the layer is remembered
    app.find("[data-testid=map-page][data-loaded=true]")
    map_settled(app)
    assert visible(app, "rastet")


def test_villages_layer_hover_click_and_computed_borders(app, api, seed_users):
    pantine = VILLAGES["Pantinë"]
    kerkesa_id, _ = submit(api, point=near(*pantine["qendra"], spread=0.0005))
    town_id, _ = submit(api, point=near(*TOWN))
    open_map(app, seed_users["drejtor"], "/drejtor")
    layer(app, "fshatrat")
    assert visible(app, "fshatrat-fill") and visible(app, "fshatrat-line-llogaritur")
    assert app.find("[data-testid=legend-computed]").is_displayed()

    jump(app, *pantine["qendra"], 12.5)
    hover(app, *pantine["qendra"])
    text = tooltip(app)
    assert text.startswith("Pantinë\n") and re.search(r"\n\d+ ankes", text)  # the name, the count, the top subcategory
    assert "Më e shpeshta:" in text
    computed = next(v for v in VILLAGES.values() if v["burimi"] == "llogaritur")
    jump(app, *computed["qendra"], 12.5)
    hover(app, *computed["qendra"])
    app.wait(lambda d: "Kufi i përafërt (i llogaritur)" in tooltip(app), "a computed village is not marked")

    jump(app, *pantine["qendra"], 12.5)
    click_map(app, *pantine["qendra"])
    app.find("[data-testid=filters-open]").click()
    app.wait(lambda d: app.find("[data-testid=filter-village]").get_attribute("value") == "Pantinë", "the village filter was not set")
    layer(app, "pikat")
    wait_rows(app, lambda ids: kerkesa_id in ids and town_id not in ids, "the village filter did not apply")


def test_filters_change_the_cases_and_the_counts(app, api, seed_users):
    closed_point, waiting_point, old_point = near(*TOWN), near(*TOWN), near(*TOWN)
    closed, _ = submit(api, point=closed_point)
    waiting, _ = submit(api, point=waiting_point)
    old, _ = submit(api, point=old_point)
    update_case(closed, status="mbyllur", subcategory="Parkim")
    update_case(old, created_at=datetime.now() - timedelta(days=60))
    open_map(app, seed_users["drejtor"], "/drejtor")
    jump(app, *TOWN, 14)
    wait_rows(app, lambda ids: {closed, waiting, old} <= ids, "the cases are not in the list")

    app.find("[data-testid=filters-open]").click()
    app.find("[data-testid=filter-status-mbyllur]").click()
    wait_rows(app, lambda ids: closed in ids and waiting not in ids, "the status filter did not apply")
    assert int(app.find("[data-testid=kpi-mbyllur] b").text) == int(app.find("[data-testid=kpi-total]").text)
    assert int(app.find("[data-testid=kpi-pritje] b").text) == 0

    app.find("[data-testid=filter-status-mbyllur]").click()
    app.find("[data-testid=filter-sub-parkim]").click()
    wait_rows(app, lambda ids: closed in ids and waiting not in ids and old not in ids, "the subcategory filter did not apply")
    app.find("[data-testid=filters-clear]").click()
    app.find("[data-testid=period-30d]").click()
    wait_rows(app, lambda ids: {closed, waiting} <= ids and old not in ids, "the period filter did not apply")
    app.find("[data-testid=filters-clear]").click()
    wait_rows(app, lambda ids: {closed, waiting, old} <= ids, "clearing the filters did not bring the cases back")


def test_an_inspector_sees_only_their_own_cases(app, api, seed_users):
    inspector = api.create_user("inspektor", emri="Hartë")
    own_point = near(*TOWN)
    own, _ = submit(api, point=own_point)
    other, _ = submit(api, point=near(*TOWN))
    update_case(own, inspektori_id=inspector["id"], status="caktuar")
    open_map(app, inspector, "/inspektor")
    jump(app, *TOWN, 13.5)
    wait_rows(app, lambda ids: ids == {own}, "the inspector does not see exactly their own case")
    app.find("[data-testid=filters-open]").click()
    app.find("[data-testid=map-filters]")
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=filter-inspector]")
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=unlocated-pill]")
    assert other not in row_ids(app)


def test_the_admin_has_no_map(app, seed_users):
    admin = seed_users["admin"]
    app.login(admin["email"], admin["password"], expect_path="/admin")
    app.open("/harta")
    app.wait(lambda d: urlparse(d.current_url).path != "/harta", "the admin reached the map")
    app.wait_path("/admin")
    assert "Harta e ankesave" not in app.driver.find_element(By.TAG_NAME, "body").text


# --- the citizen's pin ------------------------------------------------------------------------------------------------

def set_gps(app, lng, lat):
    app.driver.execute_cdp_cmd("Browser.grantPermissions", {"permissions": ["geolocation"], "origin": app.base})
    app.driver.execute_cdp_cmd("Emulation.setGeolocationOverride", {"latitude": lat, "longitude": lng, "accuracy": 5})


def test_citizen_picks_the_place_on_the_map(app, api):
    app.open("/kerkese")
    app.by_text("Ankesë", "span").click()
    for field, value in (("#emri", "Arben"), ("#mbiemri", "Krasniqi"), ("#numri_personal", "1234567890"),
                         ("#telefoni", "+383 44 123 456"), ("#lokacioni", "afër shkollës"),
                         ("#pershkrimi", f"Gropë e madhe në rrugë ({uuid.uuid4().hex[:6]}).")):
        app.type(field, value)

    app.find("[data-testid=map-pick-open]").click()
    app.find("[data-testid=picker]")
    map_settled(app)
    app.wait(lambda d: "Vushtrri" in app.find("[data-testid=picker-near]").text, "the pin does not start in the town")

    # the local search moves the pin
    app.type("[data-testid=picker-search]", "pantin")
    app.find("[data-testid=picker-results] button").click()
    app.wait(lambda d: "Pantinë" in app.find("[data-testid=picker-near]").text, "the search did not move the pin")

    # dragging the pin changes the place under it
    map_settled(app)
    pin = app.find("[data-testid=map-pin]")
    before = pin.location
    ActionChains(app.driver).click_and_hold(pin).move_by_offset(120, 60).release().perform()
    after = app.find("[data-testid=map-pin]").location
    assert (after["x"] - before["x"], after["y"] - before["y"]) == (120, 60)
    assert app.find("[data-testid=picker-near]").text  # the place under the moved pin

    # GPS outside the municipality: refused
    set_gps(app, *PRISHTINA)
    app.find("[data-testid=picker-gps]").click()
    app.find("[data-testid=picker-outside]")
    assert app.find("[data-testid=picker-gps-error]").text == "Vendndodhja juaj është jashtë Komunës së Vushtrrisë."
    assert not app.find("[data-testid=picker-confirm]").is_enabled()

    # GPS in the town: confirmed, shown as a preview on the form
    gps = near(*TOWN, spread=0.0003)
    set_gps(app, *gps)
    app.find("[data-testid=picker-gps]").click()
    app.wait(lambda d: app.find("[data-testid=picker-confirm]").is_enabled(), "a place inside was not accepted")
    app.find("[data-testid=picker-confirm]").click()
    app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, "[data-testid=picker]"), "the picker stayed open")
    assert "Vushtrri" in app.find("[data-testid=picker-preview-text]").text
    app.find("[data-testid=picker-preview] [data-testid=map-pin]")

    app.by_text("Pajtohem me deklaratën e mësipërme dhe konfirmoj saktësinë e të dhënave.", "span").click()
    app.by_text("Konfirmo dhe dërgo", "button").click()
    app.wait(lambda d: "/kerkese/konfirmim/" in d.current_url, "the complaint was not sent")
    numri = app.path.rsplit("/", 1)[1]
    with SessionLocal() as db:
        kerkese = db.scalar(select(Kerkese).where(Kerkese.numri_gjurmimit == numri))
        lokacion = db.get(Lokacion, kerkese.lokacion_id)
    assert (lokacion.saktesia, lokacion.vendbanimi, lokacion.pershkrimi) == ("e_sakte", "Vushtrri", "afër shkollës")
    assert abs(float(lokacion.longitude) - gps[0]) < 1e-5 and abs(float(lokacion.latitude) - gps[1]) < 1e-5


def test_the_picker_can_be_cancelled_and_the_pin_removed(app):
    app.open("/kerkese")
    app.find("[data-testid=map-pick-open]").click()
    app.find("[data-testid=picker]")
    map_settled(app)
    app.find("[data-testid=picker-cancel]").click()
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=picker-preview]")
    app.find("[data-testid=map-pick-open]").click()
    map_settled(app)
    app.find("[data-testid=picker-confirm]").click()
    app.find("[data-testid=picker-preview]")
    app.find("[data-testid=picker-remove]").click()
    app.find("[data-testid=map-pick-open]")


# --- "Pa vendndodhje", the case page, print -----------------------------------------------------------------------------

def test_the_director_places_an_unlocated_case(app, api, seed_users):
    kerkesa_id, numri = submit(api, lokacioni=f"te ura e vjetër {uuid.uuid4().hex[:6]}")
    assert location(kerkesa_id).saktesia == "pa_vendndodhje"
    open_map(app, seed_users["drejtor"], "/drejtor")
    app.find("[data-testid=unlocated-pill]").click()
    item = app.find(f"[data-testid=unlocated-item][data-id='{kerkesa_id}']")
    assert "te ura e vjetër" in item.text and "Arben" not in item.text
    item.find_element(By.CSS_SELECTOR, "[data-testid=unlocated-place]").click()
    app.find("[data-testid=placement-bar]")
    assert not app.find("[data-testid=placement-save]").is_enabled()

    point = near(*TOWN, spread=0.0005)
    jump(app, *point, 16)
    click_map(app, *point)
    app.wait(lambda d: "Vushtrri" in app.find("[data-testid=placement-status]").text, "the place under the pin is not shown")
    app.find("[data-testid=placement-save]").click()
    app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, "[data-testid=placement-bar]"), "the placement did not finish")
    assert app.find("[data-testid=drawer-number]").text == f"#{numri}"

    saved = location(kerkesa_id)
    assert (saved.saktesia, saved.vendbanimi) == ("e_sakte", "Vushtrri")
    with SessionLocal() as db:
        assert db.scalar(select(AuditLog).where(AuditLog.veprimi == "vendndodhja_vendosur", AuditLog.kerkesa_id == kerkesa_id))
    app.find("[data-testid=drawer-back]").click()
    app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, f"[data-testid=unlocated-item][data-id='{kerkesa_id}']"),
             "the placed case is still in the list")


def test_case_page_mini_map_open_on_map_and_navigation(app, api, seed_users):
    point = near(*TOWN)
    kerkesa_id, numri = submit(api, point=point)
    unlocated_id, _ = submit(api, lokacioni=f"diku larg {uuid.uuid4().hex[:6]}")
    director = seed_users["drejtor"]
    app.login(director["email"], director["password"], expect_path="/drejtor")

    app.open(f"/kerkesat/{unlocated_id}/kategorizim")
    app.find("[data-testid=mini-map-none]")

    app.open(f"/kerkesat/{kerkesa_id}/kategorizim")
    assert app.find("[data-testid=mini-map-place]").text == "Vushtrri"
    app.find("[data-testid=mini-map] [data-testid=map]")
    map_settled(app)
    # "Hap në Google Maps" leaves the app only on a click: the route from the municipality building
    # (STEP 37; test_step37_maps_ui checks the exact origin and destination)
    app.driver.execute_script("window.__opened = []; window.open = (url) => { window.__opened.push(url) }")
    app.find("[data-testid=mini-map-navigate]").click()
    opened = app.driver.execute_script("return window.__opened")
    assert len(opened) == 1 and opened[0].startswith("https://www.google.com/maps/dir/?api=1&origin=42.82199,20.96404&destination=42.")

    app.find("[data-testid=mini-map-open]").click()
    app.wait_path("/harta")
    assert app.find("[data-testid=drawer-number]").text == f"#{numri}"
    app.wait(lambda d: "rasti" not in d.current_url, "the case id stayed in the address")


def test_the_drawer_actions_are_reachable_on_a_laptop_screen(app, api, seed_users):
    """At 1366 x 768 the details of an approximate case (with its amber note) are taller than the
    panel: they scroll, and "Hap rastin" / "Korrigjo vendin" stay in view — they were cut off."""
    kerkesa_id, numri = submit(api, lokacioni=f"në Pantinë {uuid.uuid4().hex[:6]}")
    assert location(kerkesa_id).saktesia == "e_perafert"
    app.driver.set_window_size(1366, 768)
    director = seed_users["drejtor"]
    app.login(director["email"], director["password"], expect_path="/drejtor")
    app.open(f"/harta?rasti={kerkesa_id}")
    assert app.find("[data-testid=drawer-number]").text == f"#{numri}"
    app.find("[data-testid=drawer] [role=status]")  # the "Vendndodhje e përafërt" note

    for testid in ("drawer-open", "drawer-correct"):
        button = app.find(f"[data-testid={testid}]")
        inside, on_top = app.driver.execute_script(
            "const b = arguments[0].getBoundingClientRect();"
            "const hit = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2);"
            "return [b.top >= 0 && b.bottom <= window.innerHeight, !!hit && arguments[0].contains(hit)]", button)
        assert inside and on_top, f"{testid} is not reachable on a 1366 x 768 screen"
    # the page itself never scrolls (the map fills the screen); the details do when needed
    assert app.driver.execute_script("return document.documentElement.scrollHeight <= window.innerHeight + 1")
    app.find("[data-testid=drawer-open]").click()
    app.wait_path(f"/kerkesat/{kerkesa_id}/kategorizim")


def test_print_the_map(app, api, seed_users):
    submit(api, point=near(*TOWN))
    open_map(app, seed_users["drejtor"], "/drejtor")
    app.driver.execute_script("window.__printed = 0; window.print = () => { window.__printed += 1 }")
    app.find("[data-testid=filters-open]").click()
    app.find("[data-testid=period-30d]").click()
    map_settled(app)
    app.find("[data-testid=print]").click()
    app.wait(lambda d: d.execute_script("return window.__printed") == 1, "the print dialog was not opened")
    image = app.find("[data-testid=print-image]").get_attribute("src")
    assert image.startswith("data:image/png;base64,") and len(image) > 20000  # the map, not a blank canvas
    assert "Periudha: 30 ditë" in app.driver.execute_script("return document.querySelector('[data-testid=print-filters]').textContent")
    assert app.driver.execute_script("return document.querySelector('[data-testid=print-sheet] [data-testid=legend-icons]') !== null")


# --- the phone, the languages ---------------------------------------------------------------------------------------

def test_phone_bottom_sheets(app, api, seed_users):
    point = near(*TOWN)
    kerkesa_id, numri = submit(api, point=point)
    app.driver.set_window_size(390, 844)
    open_map(app, seed_users["drejtor"], "/drejtor")
    app.find("[data-testid=open-filters]").click()
    sheet = app.find("[data-testid=sheet-filters]")
    assert "Statusi" in sheet.get_attribute("textContent")
    app.find("[data-testid=sheet-close]").click()
    app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, "[data-testid=sheet-filters]"), "the sheet did not close")

    jump(app, *point, 15)
    app.find("[data-testid=open-list]").click()
    app.find(f"[data-testid=sheet-list] [data-testid=case-row][data-id='{kerkesa_id}']").click()
    details = app.find("[data-testid=sheet-details]")
    assert f"#{numri}" in details.text
    ActionChains(app.driver).send_keys("\ue00c").perform()  # Esc closes it
    app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, "[data-testid=sheet-details]"), "Esc did not close the sheet")


@pytest.mark.parametrize("language, title, layers", [("en", "Complaints map", "Map layers"), ("sr", "Mapa pritužbi", "Slojevi mape")])
def test_the_map_in_english_and_serbian(app, seed_users, language, title, layers):
    director = seed_users["drejtor"]
    app.login(director["email"], director["password"], expect_path="/drejtor")
    app.driver.execute_script("localStorage.setItem('gjuha', arguments[0])", language)
    app.open("/harta")
    app.find("[data-testid=map-page][data-loaded=true]")
    app.wait_text(title)
    assert app.find("[data-testid=layers-button]").get_attribute("aria-label") == layers
    app.driver.execute_script("localStorage.setItem('gjuha', 'sq')")


# --- nothing leaves this computer ----------------------------------------------------------------------------------

def test_no_request_leaves_this_computer(servers, seed_users, api):
    """CDP's network log of a whole session with the map, every layer, dark mode, the picker
    and the mini-map: every request goes to localhost (data: / blob: are in-page)."""
    driver = _new_driver(network_log=True)
    try:
        app = App(driver, servers["web"])
        kerkesa_id, _ = submit(api, point=near(*TOWN))
        open_map(app, seed_users["drejtor"], "/drejtor")
        for key in ("grumbuj", "nxehtesia", "fshatrat", "pikat"):
            layer(app, key)
        app.find("[data-testid=theme]").click()
        map_settled(app)
        jump(app, *TOWN, 16)
        app.open(f"/kerkesat/{kerkesa_id}/kategorizim")
        app.find("[data-testid=mini-map] [data-testid=map]")
        map_settled(app)
        app.open("/kerkese")
        app.find("[data-testid=map-pick-open]").click()
        map_settled(app)
        app.type("[data-testid=picker-search]", "adem")
        app.find("[data-testid=picker-results] button").click()
        map_settled(app)

        urls = []
        for entry in driver.get_log("performance"):
            message = json.loads(entry["message"])["message"]
            if message["method"] == "Network.requestWillBeSent":
                urls.append(message["params"]["request"]["url"])
        assert len(urls) > 50  # the log really recorded the session
        assert any("vushtrri.pmtiles" in url for url in urls) and any("/map/fonts/" in url for url in urls)
        outside = sorted({url for url in urls if urlparse(url).scheme not in ("data", "blob")
                          and urlparse(url).hostname not in ("localhost", "127.0.0.1")})
        assert outside == [], outside
    finally:
        driver.quit()


# --- performance -----------------------------------------------------------------------------------------------------

@pytest.fixture
def five_hundred_cases(api):
    """500 located cases straight into the test database (copies of one real complaint);
    removed afterwards."""
    template_id, _ = submit(api, point=near(*TOWN))
    tag = uuid.uuid4().hex[:6].upper()
    names = list(VILLAGES)
    ids = []
    with SessionLocal() as db:
        template = db.get(Kerkese, template_id)
        columns = [c.key for c in Kerkese.__table__.columns if c.key not in ("id", "numri_gjurmimit", "lokacion_id")]
        statuses = ["e_re", "per_caktim", "caktuar", "ne_terren", "mbyllur", "anuluar"]
        for i in range(500):
            village = VILLAGES[names[i % len(names)]]
            lng, lat = near(*village["qendra"], spread=0.004)
            lokacion = Lokacion(pershkrimi="perf", latitude=round(lat, 6), longitude=round(lng, 6), saktesia="e_sakte",
                                vendbanimi=village["emri"])
            db.add(lokacion)
            db.flush()
            kerkese = Kerkese(**{c: getattr(template, c) for c in columns}, numri_gjurmimit=f"PF{tag}{i:04d}", lokacion_id=lokacion.id)
            kerkese.status = statuses[i % len(statuses)]
            db.add(kerkese)
            db.flush()
            ids.append((kerkese.id, lokacion.id))
        db.commit()
    yield len(ids)
    with SessionLocal() as db:
        db.execute(delete(Kerkese).where(Kerkese.id.in_([k for k, _ in ids])))
        db.execute(delete(Lokacion).where(Lokacion.id.in_([lok for _, lok in ids])))
        db.commit()


# From the first byte of the page: when the map exists, when the 500+ cases are in its source (data
# ready) and when it is idle after that (drawn). Injected before the page's own scripts run.
MAP_TIMELINE = r"""
window.__harta = {};
const mark = (key) => { if (!(key in window.__harta)) window.__harta[key] = performance.now(); };
const tick = setInterval(() => {
  const element = document.querySelector('[data-testid=map]');
  const map = element && element.harta;
  if (!map) return;
  mark('created');
  const source = element.dataset.ready === 'true' && map.getSource('rastet');
  const count = source ? (source.serialize().data.features || []).length : 0;
  if (count < 500) return;
  clearInterval(tick);
  mark('data');
  window.__harta.count = count;
  const drawn = () => mark('idle');
  if (map.loaded() && !map.isMoving()) requestAnimationFrame(drawn); else map.once('idle', drawn);
}, 5);
"""

# The budgets of one load (ms). The 2 s is the requirement; the parts say where a slow load went.
TOTAL_MS, API_MS, MAP_MS, DRAW_MS = 2000, 500, 1000, 1000


def test_500_cases_render_in_under_two_seconds(app, seed_users, five_hundred_cases):
    """500+ cases on the map: from the start of the page load until they are in the map and drawn,
    in under 2 s. Each part has its own budget: the API answer, the map from its creation until the
    data is in it (style, overlays, marker images), and from the data until the map is idle (drawn).
    Measured three times (the best counts); a failure prints every part of every run."""
    open_map(app, seed_users["drejtor"], "/drejtor")  # once: the dev server prepares the modules
    total = app.driver.execute_script("return [...document.querySelectorAll('[data-testid=kpi-total]')][0].textContent")
    assert int(total) >= 1
    app.driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source": MAP_TIMELINE})
    runs = []
    for _ in range(3):
        app.driver.refresh()
        app.wait(lambda d: d.execute_script("return !!(window.__harta && 'idle' in window.__harta)"),
                 "the 500 cases were never drawn", timeout=30)
        runs.append(app.driver.execute_script("""
            const t = window.__harta;
            const api = performance.getEntriesByType('resource').find((e) => e.name.includes('/harta/rastet'));
            const modules = performance.getEntriesByType('resource').filter((e) => e.name.includes('/src/'))
              .map((e) => e.duration).sort((a, b) => a - b);
            return {
              total: t.idle, count: t.count,
              boot: t.created,                      // the app until the map exists (dev server modules, login check)
              api: api ? api.duration : null,       // GET /harta/rastet
              map: t.data - t.created,              // style, overlays, marker images, the data in the source
              draw: t.idle - t.data,                // tiles and the 500 markers drawn
              module_median: modules.length ? modules[Math.floor(modules.length / 2)] : null,
            };"""))
    report = "; ".join(", ".join(f"{k} {round(v)}" for k, v in run.items() if v is not None) for run in runs)
    print(f"\n500-case map (ms): {report}")
    best = min(runs, key=lambda run: run["total"])
    assert best["count"] >= five_hundred_cases
    assert best["api"] is not None and best["api"] < API_MS, f"GET /harta/rastet is slow: {report}"
    assert best["map"] < MAP_MS, f"the map took long to take the data: {report}"
    assert best["draw"] < DRAW_MS, f"the map took long to draw the 500 cases: {report}"
    assert best["total"] < TOTAL_MS, f"the map took {best['total']:.0f} ms: {report}"
