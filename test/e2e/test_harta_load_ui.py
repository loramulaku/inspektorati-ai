"""Selenium: the map pages never hang on "Duke u ngarkuar…" — every way the map can fail to load
is named on the page, with "Provo përsëri", and trying again loads it.

The bug: /harta stayed on an endless spinner when the backend still ran code from before the map
(its routes answered 404). The page showed "Rifreskoni faqen" — which could never help — an empty map
area and a list that spun forever. Here such a backend is reproduced exactly: the browser's requests
to /harta/... go to a path the test backend does not have, so FastAPI answers its own 404.

- a backend without the map (director and inspector): the cause in words, no spinner, then
  "Provo përsëri" loads the map with the cases;
- a backend that does not answer, the basemap file, MapLibre's worker (the timeout), no WebGL;
- the director's "Pa vendndodhje" list, the case page's mini-map, the citizen's picker;
- the map's code chunk failing to load (never a blank page).
"""

import time
import uuid

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from conftest import App, _new_driver
from test_harta_ui import TOWN, map_settled, near, row_ids, submit, update_case

STALE = """
window.__stale = %s;
const open = XMLHttpRequest.prototype.open;
XMLHttpRequest.prototype.open = function (method, url, ...rest) {
  const target = new URL(url, location.href);
  // a backend that does not know the route: FastAPI answers {"detail": "Not Found"}
  if ((window.__stale || []).some((path) => target.pathname.startsWith(path))) target.pathname = '/nuk-ekziston' + target.pathname;
  return open.call(this, method, target.toString(), ...rest);
};
"""
SPINNER = "[data-testid=map-page] [aria-busy=true]"


def stale_backend(driver, *paths):
    """From the next page load on, the backend 'does not have' these routes (until fixed())."""
    driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source": STALE % list(paths)})


def fixed(driver):
    """The backend has its routes again (the user restarted it)."""
    driver.execute_script("window.__stale = []")


def block(driver, *patterns):
    """The browser cannot reach these URLs (an empty list lifts the block)."""
    driver.execute_cdp_cmd("Network.enable", {})
    driver.execute_cdp_cmd("Network.setBlockedURLs", {"urls": list(patterns)})


def problem(app, kind, within="[data-testid=map-page]"):
    error = app.find(f"{within} [data-testid=map-error][data-problem={kind}]")
    return error.find_element(By.CSS_SELECTOR, "[data-testid=map-error-text]").text


def no_spinner(app):
    app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, SPINNER), "a spinner is still turning")


@pytest.mark.parametrize("role, panel", [("drejtor", "/drejtor"), ("inspektor", "/inspektor")])
def test_a_backend_without_the_map_says_so_and_try_again_loads_it(app, api, seed_users, role, panel):
    kerkesa_id, _ = submit(api, point=near(*TOWN, spread=0.0005))
    user = seed_users[role] if role == "drejtor" else api.create_user("inspektor", emri="Ngarkim")
    if role == "inspektor":
        update_case(kerkesa_id, inspektori_id=user["id"], status="caktuar")
    app.login(user["email"], user["password"], expect_path=panel)
    stale_backend(app.driver, "/harta/")
    app.open("/harta")

    text = problem(app, "outdated")
    assert "Riniseni serverin" in text
    assert app.find("[data-testid=map-error]").text.startswith("Harta nuk u ngarkua")
    assert "Rifreskoni faqen" not in app.find("[data-testid=map-page]").text
    # nothing keeps turning: the list says the cases did not load
    no_spinner(app)
    assert app.find("[data-testid=list-error]").text == "Rastet nuk u ngarkuan."
    time.sleep(1)
    assert not app.driver.find_elements(By.CSS_SELECTOR, SPINNER)

    fixed(app.driver)
    app.find("[data-testid=map-retry]").click()
    app.find("[data-testid=map-page][data-loaded=true]")
    map_settled(app)
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=map-error]")
    app.wait(lambda d: kerkesa_id in row_ids(app), "the case is not on the map after trying again")
    no_spinner(app)


def test_a_backend_that_does_not_answer(app, seed_users):
    director = seed_users["drejtor"]
    app.login(director["email"], director["password"], expect_path="/drejtor")
    block(app.driver, "*/harta/rastet*")
    app.open("/harta")
    assert "Serveri nuk po përgjigjet" in problem(app, "offline")
    no_spinner(app)

    block(app.driver)
    app.find("[data-testid=map-retry]").click()
    app.find("[data-testid=map-page][data-loaded=true]")
    map_settled(app)
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=map-error]")


def test_the_basemap_file_failing_to_load(app, seed_users):
    director = seed_users["drejtor"]
    app.login(director["email"], director["password"], expect_path="/drejtor")
    block(app.driver, "*vushtrri.pmtiles*")
    app.open("/harta")
    assert "Harta bazë" in problem(app, "tiles")

    block(app.driver)
    app.find("[data-testid=map-retry]").click()
    map_settled(app)
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=map-error]")
    assert app.driver.execute_script("return document.querySelector('[data-testid=map]').dataset.status") == "ready"


DEAD_WORKER = """
// MapLibre's worker never starts (a worker file that fails to load answers nothing at all)
if (sessionStorage.getItem('dead-worker')) {
  window.Worker = class {
    postMessage() {}
    terminate() {}
    addEventListener() {}
    removeEventListener() {}
  };
}
"""


def test_maplibres_worker_never_starting_ends_in_a_timeout_not_an_endless_spinner(app, seed_users):
    director = seed_users["drejtor"]
    app.login(director["email"], director["password"], expect_path="/drejtor")
    app.driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source": DEAD_WORKER})
    app.driver.execute_script("sessionStorage.setItem('dead-worker', '1')")
    app.open("/harta")
    app.find("[data-testid=map-loading]")
    started = time.monotonic()
    # the map gives up after MAP_TIMEOUT (25 s), longer than a usual wait
    error = WebDriverWait(app.driver, 45).until(
        lambda d: d.find_element(By.CSS_SELECTOR, "[data-testid=map-error][data-problem=timeout]"), "no timeout message")
    assert "vonon shumë" in error.text and 20 < time.monotonic() - started < 40
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=map-loading]")

    # the worker pool lives with the page: "Provo përsëri" loads the page again, and the map starts
    app.driver.execute_script("sessionStorage.removeItem('dead-worker')")
    app.find("[data-testid=map-retry]").click()
    app.find("[data-testid=map-page][data-loaded=true]")
    map_settled(app)
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=map-error]")


def test_without_webgl_the_map_says_so(servers, seed_users):
    driver = _new_driver(extra_args=("--disable-webgl", "--disable-3d-apis"))
    try:
        app = App(driver, servers["web"])
        director = seed_users["drejtor"]
        app.login(director["email"], director["password"], expect_path="/drejtor")
        app.open("/harta")
        assert "WebGL" in problem(app, "webgl")
        # trying again cannot help without WebGL: no button, and no spinner
        assert not driver.find_elements(By.CSS_SELECTOR, "[data-testid=map-retry]")
        no_spinner(app)
    finally:
        driver.quit()


def test_the_unlocated_list_failing_is_not_an_empty_list(app, api, seed_users):
    kerkesa_id, _ = submit(api, lokacioni=f"diku pa emër {uuid.uuid4().hex[:6]}")
    director = seed_users["drejtor"]
    app.login(director["email"], director["password"], expect_path="/drejtor")
    app.open("/harta")
    app.find("[data-testid=map-page][data-loaded=true]")
    block(app.driver, "*/harta/pa-vendndodhje*")
    app.find("[data-testid=unlocated-pill]").click()
    error = app.find("[data-testid=unlocated-error]")
    assert "Lista nuk u ngarkua." in error.text
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=unlocated-empty]")

    block(app.driver)
    app.find("[data-testid=unlocated-retry]").click()
    app.find(f"[data-testid=unlocated-item][data-id='{kerkesa_id}']")


def test_the_mini_map_and_the_citizens_picker_recover(app, api, seed_users):
    # the citizen's picker (public page)
    stale_backend(app.driver, "/harta/vendet")
    app.open("/kerkese")
    app.find("[data-testid=map-pick-open]").click()
    assert "Riniseni serverin" in problem(app, "outdated", "[data-testid=picker]")
    fixed(app.driver)
    app.find("[data-testid=picker] [data-testid=map-retry]").click()
    map_settled(app)
    app.wait(lambda d: "Vushtrri" in app.find("[data-testid=picker-near]").text, "the picker did not load")

    # the case page's mini-map (every new page starts with the backend 'without' /harta/vendet again)
    kerkesa_id, _ = submit(api, point=near(*TOWN))
    director = seed_users["drejtor"]
    app.login(director["email"], director["password"], expect_path="/drejtor")
    app.open(f"/kerkesat/{kerkesa_id}/kategorizim")
    problem(app, "outdated", "[data-testid=mini-map]")
    fixed(app.driver)
    app.find("[data-testid=mini-map] [data-testid=map-retry]").click()
    map_settled(app)
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=mini-map] [data-testid=map-error]")


def test_the_map_code_failing_to_load_is_never_a_blank_page(app, seed_users):
    director = seed_users["drejtor"]
    app.login(director["email"], director["password"], expect_path="/drejtor")
    block(app.driver, "*HartaAnkesave*")
    app.open("/harta")
    assert app.find("[data-testid=part-load-error]").text.startswith("Kjo pjesë e faqes nuk u ngarkua.")

    block(app.driver)
    app.find("[data-testid=part-load-retry]").click()
    app.find("[data-testid=map-page][data-loaded=true]")
    map_settled(app)
