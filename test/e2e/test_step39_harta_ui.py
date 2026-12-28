"""Selenium (STEP 39, part 2): the search on "Harta e ankesave".

- the list AND the map show only the results (the server's search: ë = e, ç = c, any case); the text is kept
  in the URL and after a reload;
- choosing a result flies the map to the case and opens its details;
- a village or a street name flies the map there (the places the page already has; no geocoding service);
- "no results" and the clear (×) button.
"""

import random
import string
import time
from urllib.parse import parse_qs, urlparse

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

from test_harta_ui import TOWN, VILLAGES, map_settled, near, open_map, row_ids, run, submit


def tag():
    """A made-up word that no other case of the run has."""
    return "".join(random.choices(string.ascii_lowercase, k=7))


def map_ids(app):
    """The cases drawn on the map (its GeoJSON source), not only those in the list."""
    return set(run(app, "return (map.getSource('rastet').serialize().data.features || []).map((f) => f.properties.id)"))


def url_q(app):
    return parse_qs(urlparse(app.driver.current_url).query).get("q", [""])[0]


def search(app, text):
    box = app.find("[data-testid=harta-kerko]")
    box.send_keys(Keys.CONTROL, "a")  # (clear() does not reach React: the old text would stay)
    box.send_keys(Keys.DELETE)
    box.send_keys(text)


def at(app, lng, lat, tolerance=0.002):
    centre = run(app, "const c = map.getCenter(); return [c.lng, c.lat, map.getZoom(), map.isMoving()]")
    return not centre[3] and abs(centre[0] - lng) < tolerance and abs(centre[1] - lat) < tolerance, centre[2]


def test_the_search_filters_the_list_and_the_map_and_opens_a_case(app, api, seed_users):
    word = tag()
    found_point, other_point = near(*VILLAGES["Pantinë"]["qendra"]), near(*TOWN)
    found_id, found_numri = submit(api, lokacioni=f"Çarshia e Vjetër, te dyqani {word}ë", point=found_point)
    other_id, _ = submit(api, lokacioni="te ura e vjetër", point=other_point)
    open_map(app, seed_users["drejtor"], "/drejtor")
    app.wait(lambda d: {found_id, other_id} <= map_ids(app), "the new cases are not on the map")

    # typed without the Albanian letters, in capitals
    search(app, f"CARSHIA {word.upper()}E")
    app.wait(lambda d: map_ids(app) == {found_id}, "the map does not show only the result")
    app.wait(lambda d: row_ids(app) == {found_id}, "the list does not show only the result")
    assert url_q(app) == f"CARSHIA {word.upper()}E"

    # the result in the box: the map flies to the case and opens its details
    result = app.find(f"[data-testid=harta-rezultat-rast][data-id='{found_id}']")
    assert f"#{found_numri}" in result.text
    result.click()
    assert app.find("[data-testid=drawer-number]").text == f"#{found_numri}"
    app.wait(lambda d: at(app, *found_point)[0] and at(app, *found_point)[1] >= 15, "the map did not fly to the case")

    # kept after a reload
    app.driver.refresh()
    app.find("[data-testid=map-page][data-loaded=true]")
    map_settled(app)
    assert app.find("[data-testid=harta-kerko]").get_attribute("value") == f"CARSHIA {word.upper()}E"
    app.wait(lambda d: map_ids(app) == {found_id}, "the search is lost after a reload")

    # × clears it: every case is back, and the URL has no q
    app.find("[data-testid=harta-kerko-pastro]").click()
    app.wait(lambda d: {found_id, other_id} <= map_ids(app), "the cases did not come back")
    assert url_q(app) == ""
    assert app.find("[data-testid=harta-kerko]").get_attribute("value") == ""


def test_no_results_and_the_clear_button_of_the_list(app, api, seed_users):
    some_id, _ = submit(api, point=near(*TOWN))
    open_map(app, seed_users["drejtor"], "/drejtor")
    search(app, f"zz{tag()}")
    app.find("[data-testid=harta-pa-raste]")
    app.find("[data-testid=list-no-results]")
    app.wait(lambda d: map_ids(app) == set(), "the map still shows cases")
    app.find("[data-testid=list-no-results]").click()  # a click outside closes the box; the search stays
    app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, "[data-testid=harta-kerko-lista]"), "the box stayed open")
    app.find("[data-testid=list-clear-search]").click()
    app.wait(lambda d: some_id in map_ids(app), "the cases did not come back")
    assert url_q(app) == ""


def test_a_village_or_a_street_flies_the_map_there(app, seed_users):
    open_map(app, seed_users["drejtor"], "/drejtor")
    run(app, "map.jumpTo({center: [20.9675, 42.8236], zoom: 16})")
    map_settled(app)

    search(app, "pantine")
    village = app.find("[data-testid=harta-rezultat-vend][data-kind=fshat][data-name='Pantinë']")
    village.click()
    lng, lat = VILLAGES["Pantinë"]["qendra"]
    app.wait(lambda d: at(app, lng, lat)[0], "the map did not fly to the village")
    assert abs(at(app, lng, lat)[1] - 13.5) < 0.1  # the whole village in view, even from closer

    search(app, "mbreteresha teute")
    # (the box shows the earlier search's places until the typing pauses: wait for this one's)
    street = app.find("[data-testid=harta-rezultat-vend][data-kind=rruge][data-name='Mbretëresha Teutë']")
    street.click()
    time.sleep(0.2)
    app.wait(lambda d: not run(app, "return map.isMoving()") and run(app, "return map.getZoom()") > 16, "the map did not fly to the street")
    # choosing a place closes the box
    assert app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=harta-kerko-lista]") == []
