"""Fixtures for the Selenium (end-to-end) tests.

The tests start their OWN servers, so they never touch your real database or
the servers you run while developing:
    backend   http://localhost:8001  (uvicorn, database `inspektorati_test`)
    frontend  http://localhost:5180  (Vite, calls the backend on 8001)
The three seed users (admin / inspektor / drejtor) are created in the test
database first, and the backend searches the small RAG test index (rag_index,
in the temporary CHROMA_DIR). Every test gets a fresh browser (empty localStorage).

Browser: Microsoft Edge, headless. Selenium downloads the matching driver
by itself on the first run (needs internet once).
    E2E_BROWSER=chrome   use Chrome instead of Edge
    E2E_HEADED=1         show the browser window while the tests run
    E2E_LIVE=1           REAL services: the real app with AI_ENABLED=true (real
                         Gemini, uses quota) and the full index backend/data/chroma
                         (only for test_live_journey.py)
"""

import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from urllib.parse import urlencode, urlparse

import pytest
from selenium import webdriver
from selenium.common.exceptions import (
    ElementClickInterceptedException,
    NoSuchElementException,
    StaleElementReferenceException,
)
from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support.ui import WebDriverWait

from helpers import BACKEND_DIR, FRONTEND_DIR, PASSWORD, TEST_DB_NAME

# STEP 37: WebDriver clicks an element that is inside the window as it is, even when the sticky header (or a
# page's sticky bar) covers it, and fails "click intercepted" (the full run: a team row moved under the header
# after the picker above it closed). A person scrolls it out first; so does every click here: only when a
# sticky/fixed bar at the top covers the element's centre (or it is above the window), it is scrolled just below
# the bars. Elements below the window (WebDriver scrolls them itself) or under a dialog's overlay: unchanged.
_UNCOVER = """
const el = arguments[0];
// above the window: WebDriver would align it with the top edge, under the header; this way the page's
// scroll-padding (index.css) stops it below the header and the page's bar
if (el.getBoundingClientRect().top < 0) el.scrollIntoView({block: 'nearest', behavior: 'instant'});
for (let round = 0; round < 4; round++) {  // the header, then a page's bar under it
  const r = el.getBoundingClientRect();
  const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
  if (!hit || el.contains(hit)) return;
  let bar = null;
  for (let n = hit; n && n !== document.body && !bar; n = n.parentElement) {
    if (['sticky', 'fixed'].includes(getComputedStyle(n).position)) bar = n;
  }
  const bottom = bar && bar.getBoundingClientRect().bottom;
  if (!bar || bottom > window.innerHeight / 2) return;
  window.scrollBy({top: r.top - bottom - 12, behavior: 'instant'});
}"""
_click = WebElement.click


def _click_uncovered(self):
    try:
        self.parent.execute_script(_UNCOVER, self)
    except Exception:  # a stale element and the like: the click itself says so
        pass
    _click(self)


WebElement.click = _click_uncovered

# E2E_PORT_OFFSET (e.g. 10, with its own TEST_DB_NAME) runs a second browser-test run at the same time: every port
# below + the offset, and its own e-mail file and Vite cache
PORT_OFFSET = int(os.getenv("E2E_PORT_OFFSET") or 0)
API_PORT = 8001 + PORT_OFFSET
WEB_PORT = 5180 + PORT_OFFSET
API_URL = f"http://localhost:{API_PORT}"
WEB_URL = f"http://localhost:{WEB_PORT}"
# the production build served by `vite preview` (STEP 37, test_step37_perf_ui.py): also allowed by CORS
PROD_PORT = 5181 + PORT_OFFSET
# Generous: on a first run Vite may still be pre-bundling packages.
WAIT_SECONDS = 30
LIVE = os.getenv("E2E_LIVE") == "1"
# The test backend appends every captured (never sent) email here, one JSON per line.
EMAIL_FILE = Path(tempfile.gettempdir()) / f"inspektorati-e2e-emails{PORT_OFFSET or ''}.jsonl"
DEGRADED_PORT = 8002 + PORT_OFFSET


def _port_in_use(port):
    with socket.socket() as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def _wait_until_up(url, process, log_path, name):
    deadline = time.time() + 60
    while time.time() < deadline:
        if process.poll() is not None:
            break
        try:
            urllib.request.urlopen(url, timeout=2)
            return
        except Exception:
            time.sleep(0.5)
    log = log_path.read_text(encoding="utf-8", errors="replace")[-2000:]
    pytest.fail(f"{name} did not start at {url}. Last log lines:\n{log}")


def _warm_up_frontend():
    """Load the app once in a browser before the tests, so Vite finishes
    pre-bundling its packages (which can briefly reload the page) up front."""
    browser = _new_driver()
    try:
        browser.get(f"{WEB_URL}/kerkese")
        WebDriverWait(browser, 60).until(
            lambda d: "Paraqit kërkesë ose ankesë" in d.find_element(By.TAG_NAME, "body").text
        )
    finally:
        browser.quit()


def _warm_up_rag(inspektor):
    """One search before the tests, so the backend loads the embedding model
    before any browser waits for it. A cold start (importing torch) can take
    a few minutes on a laptop, hence the long timeout."""
    def post(path, body, token=None):
        request = urllib.request.Request(API_URL + path, data=json.dumps(body).encode(), method="POST")
        request.add_header("Content-Type", "application/json")
        if token:
            request.add_header("Authorization", f"Bearer {token}")
        with urllib.request.urlopen(request, timeout=600) as response:
            return json.loads(response.read())

    token = post("/auth/login", {"email": inspektor["email"], "password": inspektor["password"]})["access_token"]
    post("/ligji/kerko", {"query": "ndriçimi publik"}, token)


def _stop(process):
    if process.poll() is None:
        if os.name == "nt":
            # npm / uvicorn start child processes; /T stops the whole tree.
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
        else:
            process.terminate()
        process.wait(timeout=15)


@pytest.fixture(scope="session")
def seed_users(test_database):
    """Create the seed accounts in the test database; returns them by role."""
    from scripts.seed_users import TEST_USERS, main as seed

    seed()
    return {user["role"]: user for user in TEST_USERS}


@pytest.fixture(scope="session")
def servers(seed_users, rag_index, legal_kb, tmp_path_factory):
    for port in (API_PORT, WEB_PORT):
        if _port_in_use(port):
            pytest.fail(f"Port {port} is already in use; the Selenium tests need it free.")

    logs = tmp_path_factory.mktemp("server-logs")
    api_log, web_log = logs / "backend.log", logs / "frontend.log"

    api_env = {**os.environ, "DB_NAME": TEST_DB_NAME, "FRONTEND_ORIGIN": f"{WEB_URL},http://localhost:{PROD_PORT}",
               "EMAIL_CAPTURE_FILE": str(EMAIL_FILE),
               # STEP 44: the automatic decision draft only for the files that test it (E2E_VENDIM_AUTO=1); the
               # others generate the decision themselves, each with its own scenario
               "VENDIM_AUTO": "true" if os.getenv("E2E_VENDIM_AUTO") == "1" else "false",
               "AI_LOKAL": "false"}
    EMAIL_FILE.write_text("", encoding="utf-8")
    if LIVE:
        # the real app: real Gemini in the background, the full RAG index
        api_env.update(AI_ENABLED="true", CHROMA_DIR=str(BACKEND_DIR / "data" / "chroma"))
        app_args = ["app.main:app"]
    else:
        # fake_ai_app = the real app with a fake Gemini (no real API calls in tests)
        app_args = ["fake_ai_app:app", "--app-dir", str(Path(__file__).parent)]
    api = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", *app_args, "--port", str(API_PORT)],
        cwd=BACKEND_DIR, env=api_env, stdout=api_log.open("w"), stderr=subprocess.STDOUT,
    )
    # its own Vite cache: Vite 8 refuses a second dev server sharing one (the user's 5173)
    web_env = {**os.environ, "VITE_API_URL": API_URL, "VITE_CACHE_DIR": f"node_modules/.vite-e2e{PORT_OFFSET or ''}"}
    npm = "npm.cmd" if os.name == "nt" else "npm"
    web = subprocess.Popen(
        [npm, "run", "dev", "--", "--port", str(WEB_PORT), "--strictPort"],
        cwd=FRONTEND_DIR, env=web_env, stdout=web_log.open("w"), stderr=subprocess.STDOUT,
    )
    try:
        _wait_until_up(f"{API_URL}/docs", api, api_log, "Backend")
        _warm_up_rag(seed_users["inspektor"])
        _wait_until_up(f"{WEB_URL}/", web, web_log, "Frontend")
        _warm_up_frontend()
        yield {"api": API_URL, "web": WEB_URL}
    finally:
        _stop(web)
        _stop(api)


@pytest.fixture(scope="session")
def degraded_api(seed_users, tmp_path_factory):
    """A second real backend (port 8002) where things are broken on purpose: an invalid
    GEMINI_API_KEY (the AI fails, no quota used) and an empty CHROMA_DIR (no index).
    Returns an Api helper for it."""
    if _port_in_use(DEGRADED_PORT):
        pytest.fail(f"Port {DEGRADED_PORT} is already in use.")
    log_path = tmp_path_factory.mktemp("degraded-log") / "backend.log"
    env = {**os.environ, "DB_NAME": TEST_DB_NAME, "AI_ENABLED": "true", "GEMINI_API_KEY": "invalid-test-key",
           "CHROMA_DIR": str(tmp_path_factory.mktemp("empty-chroma"))}
    process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(DEGRADED_PORT)],
        cwd=BACKEND_DIR, env=env, stdout=log_path.open("w"), stderr=subprocess.STDOUT,
    )
    url = f"http://localhost:{DEGRADED_PORT}"
    try:
        _wait_until_up(f"{url}/docs", process, log_path, "Degraded backend")
        yield Api(url, seed_users["admin"])
    finally:
        _stop(process)


def _new_driver(network_log=False, extra_args=(), console_log=False):
    headed = os.getenv("E2E_HEADED") == "1"
    if os.getenv("E2E_BROWSER", "edge").lower() == "chrome":
        options = webdriver.ChromeOptions()
        factory = webdriver.Chrome
    else:
        options = webdriver.EdgeOptions()
        factory = webdriver.Edge
    if not headed:
        options.add_argument("--headless=new")
    options.add_argument("--window-size=1440,1024")
    options.add_argument("--disable-gpu")
    # WebGL without a GPU (software rendering) for the map page (STEP 32)
    options.add_argument("--enable-unsafe-swiftshader")
    # The browser reaches nothing but this computer: the app must work offline, and a slow
    # connection must not fail a test.
    options.add_argument("--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1")
    for argument in extra_args:
        options.add_argument(argument)
    prefs = {}
    if network_log:
        # every request the browser makes, its workers too (the map's CDP network check, STEP 32)
        prefs["performance"] = "ALL"
    if console_log:  # the page's console (STEP 37: no errors or warnings on any page)
        prefs["browser"] = "ALL"
    if prefs:
        options.set_capability("ms:loggingPrefs" if factory is webdriver.Edge else "goog:loggingPrefs", prefs)
    return factory(options=options)


@pytest.fixture
def driver(servers):
    browser = _new_driver()
    yield browser
    browser.quit()


class App:
    """Small helper around the WebDriver so the tests read like user steps."""

    def __init__(self, driver, base_url):
        self.driver = driver
        self.base = base_url

    # navigation -------------------------------------------------------------
    def open(self, path):
        self.driver.get(self.base + path)

    @property
    def path(self):
        return urlparse(self.driver.current_url).path

    def wait(self, condition, message="", timeout=None):
        # stale = React replaced the element between finding it and reading it: look again
        return WebDriverWait(self.driver, timeout or WAIT_SECONDS,
                             ignored_exceptions=[StaleElementReferenceException]).until(condition, message)

    def wait_path(self, path):
        self.wait(lambda d: urlparse(d.current_url).path == path, f"URL path never became {path}")

    # page content -----------------------------------------------------------
    def text(self):
        return self.driver.find_element(By.TAG_NAME, "body").text

    def wait_text(self, text):
        self.wait(lambda d: text in d.find_element(By.TAG_NAME, "body").text, f"Text never appeared: {text}")

    def wait_text_gone(self, text):
        self.wait(lambda d: text not in d.find_element(By.TAG_NAME, "body").text, f"Text never went away: {text}")

    def find(self, css):
        return self.wait(lambda d: d.find_element(By.CSS_SELECTOR, css))

    def viewport(self, width=None, height=None):
        """Emulate exactly this screen size (a phone below 600 px), or go back to the window with none. A real
        window cannot be narrower than ~500 px on Windows, so set_window_size(390, …) is not a phone."""
        if width is None:
            self.driver.execute_cdp_cmd("Emulation.clearDeviceMetricsOverride", {})
            return
        self.driver.execute_cdp_cmd("Emulation.setDeviceMetricsOverride",
                                    {"width": width, "height": height, "deviceScaleFactor": 1, "mobile": width < 600})

    def by_text(self, text, tag="*"):
        """The element whose visible text is exactly `text`."""
        xpath = f"//{tag}[normalize-space()={json.dumps(text, ensure_ascii=False)}]"
        return self.wait(lambda d: d.find_element(By.XPATH, xpath))

    def click_text(self, text, tag="*"):
        """Click the element with this text. If React re-renders it right at that
        moment (stale element / covered), look it up again and retry."""
        xpath = f"//{tag}[normalize-space()={json.dumps(text, ensure_ascii=False)}]"

        def click(d):
            try:
                d.find_element(By.XPATH, xpath).click()
                return True
            except (StaleElementReferenceException, ElementClickInterceptedException, NoSuchElementException):
                return False

        self.wait(click, f"Could not click: {text}")

    def type(self, css, value):
        self.find(css).send_keys(value)

    def confirm(self):
        """STEP 27: accept the app's "are you sure?" dialog (it replaced the browser's confirm)."""
        self.find("[data-testid=confirm-dialog] [data-testid=confirm-ok]").click()
        self.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, "[data-testid=confirm-dialog]"), "confirm dialog stayed open")

    def create_procesverbal(self, kerkesa_id):
        """"Krijo procesverbal" on a request of "Kërkesat e mia". Without a chosen article the app reminds to use
        "Gjej nenin" first (STEP 40); these tests go on without one ("Krijo pa nen"). Returns the procesverbal id."""
        self.find(f"[data-testid=aktive] li[data-id='{kerkesa_id}'] [data-testid=krijo-procesverbal]").click()
        self.wait(lambda d: "/procesverbal/" in d.current_url or d.find_elements(By.CSS_SELECTOR, "[data-testid=pa-nen-dialog]"),
                  "neither the procesverbal nor the reminder")
        if "/procesverbal/" not in self.driver.current_url:
            self.find("[data-testid=pa-nen-dialog] [data-testid=krijo-pa-nen]").click()
        self.wait(lambda d: "/procesverbal/" in d.current_url, "the editor never opened")
        return int(self.path.rsplit("/", 1)[1])

    def local_storage(self, key):
        return self.driver.execute_script("return window.localStorage.getItem(arguments[0])", key)

    # user actions -----------------------------------------------------------
    def login(self, email, password, expect_path=None):
        self.open("/kycu")
        self.type("#email", email)
        self.type("#password", password)
        self.find("button[type=submit]").click()
        if expect_path:
            self.wait_path(expect_path)

    def logout(self):
        # a full-screen view (the fine decision, STEP 37; the director's read-only one, STEP 42) has no app header:
        # log out from the panel
        decision = re.compile(r"^/(vendim-gjobe|drejtor/vendimet)/\d+$")
        if decision.match(self.path):
            self.find("[data-testid=mbyll]").click()
            self.wait(lambda d: not decision.match(urlparse(d.current_url).path), "Mbyll did not leave the decision")
        self.click_text("Dil", "button")
        self.wait_path("/kycu")


@pytest.fixture
def app(driver, servers):
    return App(driver, servers["web"])


class Api:
    """Direct calls to the test backend, to prepare data quickly."""

    def __init__(self, base_url, admin):
        self.base = base_url
        self.admin = admin

    def _call(self, method, path, body=None, token=None):
        request = urllib.request.Request(
            self.base + path, data=json.dumps(body).encode() if body is not None else None, method=method
        )
        request.add_header("Content-Type", "application/json")
        if token:
            request.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, json.loads(response.read() or "null")
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read() or "null")

    def admin_token(self):
        status, body = self._call("POST", "/auth/login", {"email": self.admin["email"], "password": self.admin["password"]})
        assert status == 200, body
        return body["access_token"]

    def create_user(self, role="inspektor", emri="Test"):
        """Create a staff user through the admin API; returns its data + password."""
        email = f"e2e.{role}.{uuid.uuid4().hex[:8]}@example.com"
        status, body = self._call(
            "POST", "/admin/users",
            {"emri": emri, "mbiemri": "Selenium", "email": email, "password": PASSWORD, "role": role},
            token=self.admin_token(),
        )
        assert status == 201, body
        return {**body, "password": PASSWORD}

    def create_kerkesa(self, text, lokacioni="Lagjja e re"):
        """Submit a citizen complaint through the public form API; returns its database id."""
        from sqlalchemy import select

        from app.db.models import Kerkese
        from app.db.session import SessionLocal

        form = {
            "lloji": "ankese", "emri": "Arben", "mbiemri": "Krasniqi", "numri_personal": "1234567890",
            "telefoni": "+383 44 123 456", "lokacioni": lokacioni, "pershkrimi": text, "deklarata_pranuar": "true",
        }
        request = urllib.request.Request(self.base + "/kerkesa", data=urlencode(form).encode(), method="POST")
        with urllib.request.urlopen(request, timeout=10) as response:
            numri = json.loads(response.read())["numri_gjurmimit"]
        with SessionLocal() as db:
            return db.scalar(select(Kerkese.id).where(Kerkese.numri_gjurmimit == numri))

    def token(self, user):
        status, body = self._call("POST", "/auth/login", {"email": user["email"], "password": user["password"]})
        assert status == 200, body
        return body["access_token"]

    def assign(self, kerkesa_id, seed_users, inspector_id=None):
        """The director assigns the complaint (to the proposed inspector by default)."""
        token = self.token(seed_users["drejtor"])
        if inspector_id is None:
            status, queue = self._call("GET", "/kerkesa/per-caktim", token=token)
            assert status == 200 and queue["propozuar"], queue
            inspector_id = queue["propozuar"]["id"]
        status, body = self._call("POST", f"/kerkesa/{kerkesa_id}/cakto", {"inspektori_id": inspector_id}, token=token)
        assert status == 200, body
        return body


def captured_emails():
    """The emails the test backend captured so far (oldest first)."""
    lines = EMAIL_FILE.read_text(encoding="utf-8").splitlines() if EMAIL_FILE.exists() else []
    return [json.loads(line) for line in lines if line.strip()]


@pytest.fixture
def emails(servers):
    return captured_emails


@pytest.fixture
def api(servers, seed_users):
    return Api(servers["api"], seed_users["admin"])
