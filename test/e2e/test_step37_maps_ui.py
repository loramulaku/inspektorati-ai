"""Selenium (STEP 37): every map starts at the municipality building, and every "Hap në Google Maps"
is the route from it to the case.

- /harta, the citizen's picker and the case page's mini-map open on "Komuna e Vushtrrisë" (the OSM
  townhall of the map data, GET /harta/vendet → komuna) at the town's zoom; the mini-map of a located
  case shows both the building and the case. Each has "Qendro te Komuna", which flies back there.
- The route: origin = the building, destination = the case (exact or approximate), from the mini-map,
  the map's case panel and the procesverbal. A case without a location has the button disabled, with
  the reason; clicking it opens nothing.
"""

import json
import urllib.request

from selenium.webdriver.common.by import By

from test_harta_ui import TOWN, VILLAGES, location, map_settled, near, open_map, run, submit, update_case

KOMUNA_ZOOM = 14


def komuna(api):
    with urllib.request.urlopen(api.base + "/harta/vendet", timeout=10) as response:
        return json.loads(response.read())["komuna"]


def centre(app):
    return run(app, "const c = map.getCenter(); return [c.lng, c.lat, map.getZoom()]")


def in_view(app, lng, lat):
    return run(app, "return map.getBounds().contains([arguments[0], arguments[1]])", lng, lat)


def at_komuna(app, seat):
    lng, lat, zoom = centre(app)
    return abs(lng - seat["qendra"][0]) < 1e-5 and abs(lat - seat["qendra"][1]) < 1e-5 and abs(zoom - KOMUNA_ZOOM) < 0.01


def catch_window_open(app):
    app.driver.execute_script("window.__opened = []; window.open = (url) => { window.__opened.push(url) }")


def opened(app):
    return app.driver.execute_script("return window.__opened")


def stored(kerkesa_id):
    """The case's point as the database keeps it (lng, lat): what the API and the route use."""
    lokacion = location(kerkesa_id)
    return float(lokacion.longitude), float(lokacion.latitude)


def route(seat, lng, lat):
    return (f"https://www.google.com/maps/dir/?api=1&origin={seat['qendra'][1]},{seat['qendra'][0]}"
            f"&destination={lat},{lng}&travelmode=driving")


def fly_away_and_back(app, button_css, seat):
    run(app, "map.jumpTo({center: [20.90, 42.86], zoom: 12})")
    app.wait(lambda d: not at_komuna(app, seat), "the map did not move away")
    app.find(button_css).click()
    app.wait(lambda d: at_komuna(app, seat) and not run(app, "return map.isMoving()"), "the button did not fly back to the Komuna")


def test_the_map_page_starts_at_the_komuna_and_comes_back_there(app, api, seed_users):
    seat = komuna(api)
    assert seat["emri"] == "Komuna e Vushtrrisë"
    open_map(app, seed_users["drejtor"], "/drejtor")
    assert at_komuna(app, seat), centre(app)
    assert app.find("[data-testid=komuna-marker]").get_attribute("aria-label") == "Komuna e Vushtrrisë"
    home = app.find("[data-testid=home]")
    assert home.get_attribute("aria-label") == "Qendro te Komuna"
    fly_away_and_back(app, "[data-testid=home]", seat)


def test_the_citizen_picker_starts_at_the_komuna(app, api):
    seat = komuna(api)
    app.open("/kerkese")
    app.by_text("Ankesë", "span").click()
    app.find("[data-testid=map-pick-open]").click()
    app.find("[data-testid=picker]")
    map_settled(app)
    assert at_komuna(app, seat), centre(app)
    assert app.find("[data-testid=picker] [data-testid=komuna-center]").get_attribute("aria-label") == "Qendro te Komuna"
    fly_away_and_back(app, "[data-testid=picker] [data-testid=komuna-center]", seat)


def test_the_mini_map_shows_the_komuna_and_the_case_and_the_route_between_them(app, api, seed_users):
    seat = komuna(api)
    far = VILLAGES["Pantinë"]["qendra"]  # a village away from the town: both must still be in sight
    point = near(*far, spread=0.0005)
    kerkesa_id, _ = submit(api, point=point)
    unlocated_id, _ = submit(api, lokacioni="diku pa adresë të njohur")
    director = seed_users["drejtor"]
    app.login(director["email"], director["password"], expect_path="/drejtor")

    app.open(f"/kerkesat/{kerkesa_id}/kategorizim")
    app.find("[data-testid=mini-map] [data-testid=map]")
    map_settled(app)
    assert in_view(app, *seat["qendra"]) and in_view(app, *point), centre(app)
    assert app.find("[data-testid=mini-map] [data-testid=komuna-marker]")
    catch_window_open(app)
    button = app.find("[data-testid=mini-map-navigate]")
    assert button.text == "Hap në Google Maps" and button.get_attribute("aria-disabled") is None
    button.click()
    assert opened(app) == [route(seat, *stored(kerkesa_id))]
    fly_away_and_back(app, "[data-testid=mini-map] [data-testid=komuna-center]", seat)

    # no location: the button is there, disabled, with the reason; a click opens nothing
    app.open(f"/kerkesat/{unlocated_id}/kategorizim")
    app.find("[data-testid=mini-map-none]")
    catch_window_open(app)
    button = app.find("[data-testid=mini-map-navigate]")
    assert button.get_attribute("aria-disabled") == "true"
    reason = "Rasti nuk ka vendndodhje në hartë, prandaj nuk ka rrugë për të hapur."
    wrapper = button.find_element(By.XPATH, "..")
    assert wrapper.get_attribute("title") == reason
    described = app.driver.find_element(By.ID, button.get_attribute("aria-describedby"))
    assert described.get_attribute("textContent") == reason
    button.click()
    assert opened(app) == []


def test_the_map_panel_and_the_procesverbal_open_the_route_from_the_komuna(app, api, seed_users):
    seat = komuna(api)
    point = near(*TOWN)
    kerkesa_id, numri = submit(api, point=point)
    update_case(kerkesa_id, status="per_caktim")
    inspector = api.create_user("inspektor", emri="Rruga")
    api.assign(kerkesa_id, seed_users, inspector_id=inspector["id"])
    status, pv = api._call("POST", f"/kerkesa/{kerkesa_id}/procesverbal", token=api.token(inspector))
    assert status == 201, pv

    director = seed_users["drejtor"]
    open_map(app, director, "/drejtor")
    app.open(f"/harta?rasti={kerkesa_id}")
    assert app.find("[data-testid=drawer-number]").text == f"#{numri}"
    catch_window_open(app)
    app.find("[data-testid=drawer-directions]").click()
    assert opened(app) == [route(seat, *stored(kerkesa_id))]
    app.logout()

    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
    app.open(f"/procesverbal/{pv['id']}")
    catch_window_open(app)
    button = app.find("[data-testid=pv-directions]")
    assert button.get_attribute("aria-disabled") is None
    button.click()
    assert opened(app) == [route(seat, *stored(kerkesa_id))]
