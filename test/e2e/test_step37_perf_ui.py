"""Selenium (STEP 37, phase 4): how fast each main page is ready in the PRODUCTION build.

The frontend is built (`vite build`, the same as a real deployment) into a temporary folder and served by
`vite preview` on PROD_PORT, against the test backend (8001). Every page is opened 2 times to warm up,
then RUNS times; "ready" = the time from the start of the navigation until the page shows its title with
no spinner left (its first data has arrived and been drawn). Target: p95 < 1.5 s on every page.

The numbers are written to the test's output folder (perf_pages.json) and printed; docs/37 has the table.
Headless Edge has no GPU (software WebGL), so the map is slower here than in a real browser.
"""

import json
import re
import os
import statistics
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

import pytest

from conftest import FRONTEND_DIR, PROD_PORT, API_URL, App, _new_driver, _port_in_use, _stop, _wait_until_up
from test_step37_console import MONDAY
from test_vendim_gjobe_ui import confirmed_procesverbal

RUNS = int(os.getenv("PERF_RUNS", "20"))
TARGET_MS = 1500
PROD_URL = f"http://localhost:{PROD_PORT}"

READY = """
const done = arguments[arguments.length - 1];
const selector = arguments[0];
function ready() {
  return document.querySelector(selector) && !document.querySelector('[data-testid=loading], [aria-busy=true]');
}
(function poll() {
  if (ready()) done(performance.now());
  else if (performance.now() > 15000) done(-1);
  else requestAnimationFrame(poll);
})();
"""


@pytest.fixture(scope="module")
def production(servers, tmp_path_factory):
    if _port_in_use(PROD_PORT):
        pytest.fail(f"Port {PROD_PORT} is already in use.")
    out = tmp_path_factory.mktemp("dist")
    logs = tmp_path_factory.mktemp("prod-log")
    npm = "npm.cmd" if os.name == "nt" else "npm"
    env = {**os.environ, "VITE_API_URL": API_URL}
    build = subprocess.run([npm, "run", "build", "--", "--outDir", str(out), "--emptyOutDir"], cwd=FRONTEND_DIR, env=env,
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert build.returncode == 0, build.stdout[-2000:] + build.stderr[-2000:]
    log = (logs / "preview.log").open("w")
    web = subprocess.Popen([npm, "exec", "--", "vite", "preview", "--outDir", str(out), "--port", str(PROD_PORT),
                            "--strictPort"], cwd=FRONTEND_DIR, env=env, stdout=log, stderr=subprocess.STDOUT)
    try:
        _wait_until_up(f"{PROD_URL}/", web, logs / "preview.log", "Production preview")
        yield PROD_URL
    finally:
        _stop(web)


def pages(ids):
    """(role, path, the element that shows the page is drawn)."""
    title = "h1"
    return [
        ("qytetar", "/", title), ("qytetar", "/kerkese", "form"), ("qytetar", f"/gjurmo/{ids['numri']}", title),
        ("inspektor", "/inspektor", title), ("inspektor", "/inspektor/kerkesat", title),
        ("inspektor", f"/kerkesat/{ids['kerkesa']}/kategorizim", title), ("inspektor", "/biseda", "[data-testid=chat-list]"),
        ("inspektor", "/harta", ".maplibregl-canvas"), ("inspektor", f"/procesverbal/{ids['pv']}", title),
        ("inspektor", f"/vendim-gjobe/{ids['vendim']}", "[data-testid=vendim-faqe]"), ("inspektor", "/inspektor/vendimet", title),
        ("drejtor", "/drejtor", title), ("drejtor", "/drejtor/caktimi", title), ("drejtor", "/drejtor/pushimet/kalendari", title),
        ("drejtor", "/evidenca", title), ("drejtor", "/raportet", title), ("drejtor", f"/raportet/{ids['raport']}", title),
        ("admin", "/admin", title), ("admin", "/admin/perdoruesit", title), ("admin", "/admin/audit", title),
    ]


def percentile(values, p):
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, max(0, round(p / 100 * len(ordered) + 0.5) - 1))]


def test_every_main_page_is_ready_within_one_and_a_half_seconds(production, api, seed_users, tmp_path):
    inspector, kerkesa_id, pv_id = confirmed_procesverbal(api, seed_users)
    token = api.token(inspector)
    status, vendim = api._call("POST", f"/procesverbal/{pv_id}/vendim-gjobe", {"skenari": "A"}, token=token)
    assert status in (200, 201), vendim
    status, report = api._call("POST", "/raportet", {"lloji": "javor", "data": MONDAY.isoformat()}, token=token)
    assert status in (200, 201), report
    status, body = api._call("GET", f"/kerkesa/{kerkesa_id}", token=token)
    ids = {"kerkesa": kerkesa_id, "pv": pv_id, "vendim": vendim["id"], "raport": report["raport"]["id"],
           "numri": body["numri_gjurmimit"]}
    accounts = {"inspektor": inspector, "drejtor": seed_users["drejtor"], "admin": seed_users["admin"]}
    driver = _new_driver()
    results = {}
    try:
        app = App(driver, production)
        role_now = None
        for role, path, selector in pages(ids):
            if role != role_now:
                app.open("/kycu")
                driver.execute_script("window.localStorage.clear()")
                driver.delete_all_cookies()
                if role in accounts:
                    app.login(accounts[role]["email"], accounts[role]["password"])
                    app.wait(lambda d: urlparse(d.current_url).path != "/kycu", f"{role}: the login did not finish")
                role_now = role
            times = []
            for run in range(2 + RUNS):
                driver.get(production + path)
                ms = driver.execute_async_script(READY, selector)
                assert ms > 0, f"{role} {path}: {selector} never appeared"
                if run >= 2:
                    times.append(ms)
            key = re.sub(r"VU-\d{4}-\d+", "{numri}", re.sub(r"/\d+(?=/|$)", "/{id}", path))  # whole segments only
            results[f"{role} {key}"] = {
                "p50": round(statistics.median(times)), "p95": round(percentile(times, 95)), "max": round(max(times))}
    finally:
        driver.quit()
    (tmp_path / "perf_pages.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    out = os.getenv("PERF_PAGES_OUT")
    if out:
        Path(out).write_text(json.dumps(results, indent=1), encoding="utf-8")
    print(json.dumps(results, indent=1), file=sys.stderr)
    slow = {page: r for page, r in results.items() if r["p95"] >= TARGET_MS}
    assert slow == {}, slow
