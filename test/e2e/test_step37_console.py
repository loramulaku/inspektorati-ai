"""Selenium (STEP 37, phase 2): every page of every role, with no console error or warning and no unexpected
4xx / 5xx answer from the API.

Each role (inspector, director, admin, the citizen) opens every page of the inventory (docs/37) — the
pages with an id open a real case, procesverbal, decision and report of that role — and waits until the
page has settled. Collected automatically: the browser console (warnings and errors, React's included)
and every API answer of 400 or more (the browser's network log). Allowed only what is listed in ALLOWED,
each with its reason.
"""

import json
import time
from datetime import date, timedelta
from urllib.parse import urlparse

import pytest

from conftest import API_URL, App, _new_driver
from test_vendim_gjobe_ui import confirmed_procesverbal

MONDAY = date.today() - timedelta(days=date.today().weekday())

# (role, path) → the reason a console line / an answer is expected there
ALLOWED_CONSOLE = [
    # MapLibre in a browser without a GPU (SwiftShader): the driver's performance notes, not the app's
    ("GPU stall due to ReadPixels", "software WebGL in the headless test browser"),
    ("GL Driver Message", "software WebGL in the headless test browser"),
    ("Automatic fallback to software WebGL has been deprecated", "software WebGL in the headless test browser"),
]


def pages(ids):
    inspector = ["/inspektor", "/inspektor/kerkesat", "/inspektor/pushimet", "/inspektor/raportet",
                 f"/kerkesat/{ids['kerkesa']}/kategorizim", "/baza-ligjore", "/njoftimet", "/inspektor/procesverbalet",
                 f"/procesverbal/{ids['pv']}", "/biseda", "/harta", f"/raportet/{ids['raport']}",
                 f"/raportet/{ids['raport_gjashtemujor']}", "/inspektor/vendimet",
                 f"/vendim-gjobe/{ids['vendim']}"]
    director = ["/drejtor", "/drejtor/caktimi", "/drejtor/caktimi?tab=cancelled", "/drejtor/pushimet", "/drejtor/pushimet/kalendari",
                "/drejtor/inspektore", "/drejtor/baza-ligjore", "/harta/vendet-e-mesuara",
                f"/kerkesat/{ids['kerkesa']}/kategorizim", "/baza-ligjore", "/njoftimet", "/drejtor/procesverbalet",
                f"/procesverbal/{ids['pv']}", "/biseda", "/harta", "/evidenca", "/raporti", "/raportet",
                "/llojet-parashtreses", f"/raportet/{ids['raport']}", f"/raportet/{ids['raport_vjetor']}", "/drejtor/vendimet",
                f"/vendim-gjobe/{ids['vendim']}"]
    admin = ["/admin", "/admin/perdoruesit", "/admin/titujt", "/admin/kategorite", "/admin/audit", "/admin/baza-ligjore",
             "/admin/llojet-inspektimit", "/admin/arsyet-devijimit", "/admin/llojet-mostrave", "/admin/masat",
             "/admin/shablloni-vendimit", "/evidenca", "/raporti", "/raportet", "/llojet-parashtreses", "/vendimet-gjobe",
             f"/vendim-gjobe/{ids['vendim']}"]
    public = ["/", "/kerkese", "/gjurmo", f"/gjurmo/{ids['numri']}", f"/kerkese/konfirmim/{ids['numri']}", "/kycu"]
    return {"inspektor": inspector, "drejtor": director, "admin": admin, "qytetar": public}


def periodic_reports(api, inspector_token, seed_users):
    """STEP 42: an inspector's half-year report and the director's year report — they have the table of figures
    (its groups and rows once shared React keys: "two children with the same key" on every such report; the weekly
    one has no such table). The ids for pages()."""
    status, half = api._call("POST", "/raportet", {"lloji": "gjashtemujor", "data": MONDAY.isoformat()}, token=inspector_token)
    assert status in (200, 201), half
    status, year = api._call("POST", "/raportet/drejtoria", {"lloji": "vjetor", "data": MONDAY.isoformat()},
                             token=api.token(seed_users["drejtor"]))
    assert status in (200, 201), year
    return {"raport_gjashtemujor": half["raport"]["id"], "raport_vjetor": year["raport"]["id"]}


@pytest.fixture
def logged_driver(servers):
    browser = _new_driver(network_log=True, console_log=True)
    yield browser
    browser.quit()


def settle(app):
    """The page has loaded and stopped fetching (no spinner, the network idle for a moment)."""
    app.wait(lambda d: d.execute_script("return document.readyState") == "complete", "the page never loaded")
    deadline = time.time() + 8
    while time.time() < deadline:
        busy = app.driver.execute_script(
            "return document.querySelectorAll('[data-testid=loading], [aria-busy=true]').length")
        if not busy:
            break
        time.sleep(0.2)
    time.sleep(1.2)  # late requests (a second fetch, the chat socket) and their console lines


def problems(driver):
    console = []
    for entry in driver.get_log("browser"):
        if entry["level"] not in ("SEVERE", "WARNING"):
            continue
        if any(text in entry["message"] for text, _ in ALLOWED_CONSOLE):
            continue
        console.append(entry["message"][:300])
    answers = []
    for entry in driver.get_log("performance"):
        message = json.loads(entry["message"])["message"]
        if message["method"] != "Network.responseReceived":
            continue
        response = message["params"]["response"]
        if response["url"].startswith(API_URL) and response["status"] >= 400:
            answers.append(f"{response['status']} {urlparse(response['url']).path}")
    return console, answers


def test_no_page_logs_an_error_or_gets_an_unexpected_error_answer(logged_driver, servers, api, seed_users):
    inspector, kerkesa_id, pv_id = confirmed_procesverbal(api, seed_users)
    token = api.token(inspector)
    status, vendim = api._call("POST", f"/procesverbal/{pv_id}/vendim-gjobe", {"skenari": "A"}, token=token)
    assert status in (200, 201), vendim
    # issued: the director never sees a draft decision (STEP 40), so its page would answer 403
    status, body = api._call("PATCH", f"/vendim-gjobe/{vendim['id']}",
                             {"pala": {"nr_personal": "1006543229", "vendbanimi": "Vushtrri", "rruga": "Dëshmorët"}}, token=token)
    assert status == 200, body
    status, body = api._call("POST", f"/vendim-gjobe/{vendim['id']}/lesho", token=token)
    assert status == 200, body
    status, report = api._call("POST", "/raportet", {"lloji": "javor", "data": MONDAY.isoformat()}, token=token)
    assert status in (200, 201), report
    status, body = api._call("GET", f"/kerkesa/{kerkesa_id}", token=token)
    ids = {"kerkesa": kerkesa_id, "pv": pv_id, "vendim": vendim["id"], "raport": report["raport"]["id"],
           **periodic_reports(api, token, seed_users),
           "numri": body["numri_gjurmimit"]}
    app = App(logged_driver, servers["web"])
    accounts = {"inspektor": inspector, "drejtor": seed_users["drejtor"], "admin": seed_users["admin"]}
    found = {}
    for role, paths in pages(ids).items():
        if role in accounts:
            app.login(accounts[role]["email"], accounts[role]["password"])
            app.wait(lambda d: urlparse(d.current_url).path != "/kycu", f"{role}: the login did not finish")
        else:
            app.open("/kycu")
            app.driver.execute_script("window.localStorage.clear()")
        settle(app)
        problems(app.driver)  # the login's own lines are not a page's
        for path in paths:
            app.open(path)
            settle(app)
            console, answers = problems(app.driver)
            if console or answers:
                found[f"{role} {path}"] = {"console": console, "api": answers}
        if role in accounts:
            app.driver.execute_script("window.localStorage.clear()")
            app.driver.delete_all_cookies()
    assert found == {}, json.dumps(found, ensure_ascii=False, indent=1)
