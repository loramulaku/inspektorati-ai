"""QA suite of STEP 27 (navigation + clarity), walked through the REAL UI (Edge) against the test
backend and the MySQL test database.

    backend\\venv\\Scripts\\python.exe -m pytest test\\e2e\\test_qa_step27.py -v

1. "← Kthehu" with history goes to the previous page; opened by a direct link it goes to the
   page's logical parent (staff and public pages); dashboards have no back button.
2. The breadcrumb: its crumbs, links and current page, and a click on a crumb.
3. The inspector's step indicator: 1. Gjej dhe konfirmo nenin → 2. Procesverbal → 3. Konfirmo përfundimin.
4. The confirm dialog: Cancel / Esc keep the item, confirm deletes it.
5. No internal codes (per_caktim, e_larte, …) in the text of the main pages.
"""

import re
import uuid

from selenium.common.exceptions import ElementClickInterceptedException, NoSuchElementException, StaleElementReferenceException
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from sqlalchemy import select

from app.db.models import Kerkese, Perdorues
from app.db.session import SessionLocal
from conftest import WEB_PORT


def login(app, user, path):
    app.login(user["email"], user["password"], expect_path=path)


def assigned_case(api, seed_users, inspector):
    kerkesa_id = api.create_kerkesa(f"Ndriçimi publik në rrugë nuk punon, llambat janë djegur (rasti {uuid.uuid4().hex[:6]}).")
    api.assign(kerkesa_id, seed_users, inspector_id=inspector["id"])
    with SessionLocal() as db:
        return kerkesa_id, db.get(Kerkese, kerkesa_id).numri_gjurmimit


def click(app, css):
    """Click `css`; if React re-renders it at that moment, look it up again."""
    def attempt(d):
        try:
            d.find_element(By.CSS_SELECTOR, css).click()
            return True
        except (StaleElementReferenceException, ElementClickInterceptedException, NoSuchElementException):
            return False
    app.wait(attempt, f"could not click {css}")


def back(app, expected):
    click(app, "[data-testid=kthehu]")
    app.wait_path(expected)


def crumbs(app):
    """[(text, href or None, aria-current)] of the breadcrumb."""
    app.wait(lambda d: d.find_elements(By.CSS_SELECTOR, "[data-testid=breadcrumb] li"), "the breadcrumb")
    out = []
    for li in app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=breadcrumb] li"):
        links = li.find_elements(By.TAG_NAME, "a")
        current = li.find_elements(By.CSS_SELECTOR, "[aria-current=page]")
        out.append((li.text.strip(), links[0].get_attribute("href").split(str(WEB_PORT))[-1] if links else None, bool(current)))
    return out


def step_states(app):
    app.find("[data-testid=hapat]")
    return {li.get_attribute("data-step"): li.get_attribute("data-state")
            for li in app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=hapat] li[data-step]")}


def create_procesverbal(api, user, kerkesa_id):
    status, body = api._call("POST", f"/kerkesa/{kerkesa_id}/procesverbal", {}, token=api.token(user))
    assert status in (200, 201), body
    return body["id"]


# --- 1. back button ------------------------------------------------------------------------------

def test_back_with_history_returns_to_the_previous_page(app, api, seed_users):
    inspector = api.create_user("inspektor", emri="Kthimi")
    kerkesa_id, _ = assigned_case(api, seed_users, inspector)
    login(app, inspector, "/inspektor")
    assert app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=kthehu]") == []  # the dashboard has none

    click(app, "[data-testid=shkurtore]")  # dashboard → Kërkesat e mia (the first shortcut)
    app.wait_path("/inspektor/kerkesat")
    click(app, f"[data-testid=aktive] li[data-id='{kerkesa_id}'] a")
    app.wait_path(f"/kerkesat/{kerkesa_id}/kategorizim")
    back(app, "/inspektor/kerkesat")  # back where the user came from, not the logical parent
    back(app, "/inspektor")

    # Kërkesat e mia → create the procesverbal (no article yet: STEP 40 reminds first) → Kthehu goes back to the list
    click(app, "[data-testid=shkurtore]")
    click(app, f"[data-testid=aktive] li[data-id='{kerkesa_id}'] [data-testid=krijo-procesverbal]")
    click(app, "[data-testid=pa-nen-dialog] [data-testid=krijo-pa-nen]")
    app.wait(lambda d: d.current_url.split(str(WEB_PORT))[-1].startswith("/procesverbal/"), "the procesverbal page")
    back(app, "/inspektor/kerkesat")


def test_back_without_history_goes_to_the_logical_parent(app, api, seed_users):
    inspector = api.create_user("inspektor", emri="Lidhja")
    kerkesa_id, numri = assigned_case(api, seed_users, inspector)
    pv_id = create_procesverbal(api, inspector, kerkesa_id)
    login(app, inspector, "/inspektor")

    for opened, parent in [
        (f"/procesverbal/{pv_id}", f"/kerkesat/{kerkesa_id}/kategorizim"),  # the procesverbal → its request
        (f"/kerkesat/{kerkesa_id}/kategorizim", "/inspektor/kerkesat"),  # the request → the inspector's cases
        ("/inspektor/procesverbalet", "/inspektor"),
        ("/inspektor/vendimet", "/inspektor"),
        ("/njoftimet", "/inspektor"),
    ]:
        app.open(opened)  # a direct link: a fresh page load, no in-app history
        back(app, parent)
    app.logout()

    login(app, seed_users["drejtor"], "/drejtor")
    for opened, parent in [
        (f"/kerkesat/{kerkesa_id}/kategorizim", "/drejtor/caktimi"),  # the director's list of cases
        ("/evidenca", "/drejtor"),
        ("/drejtor/procesverbalet", "/drejtor"),
        (f"/baza-ligjore?kerkesa={kerkesa_id}", f"/kerkesat/{kerkesa_id}/kategorizim"),
    ]:
        app.open(opened)
        back(app, parent)
    app.logout()

    for opened, parent in [("/kerkese", "/"), (f"/gjurmo/{numri}", "/gjurmo"), ("/gjurmo", "/"), ("/kycu", "/")]:
        app.open(opened)
        back(app, parent)


def test_while_the_procesverbal_loads_back_never_goes_to_the_wrong_page(app, api, seed_users):
    """Bug (found by the full run, under load): while the procesverbal loaded, "←" pointed to the list of
    procesverbals; a quick click left for the wrong page instead of the case. Its answer is held back
    here for 3 s: no "←" while it loads, then "←" goes to the case."""
    inspector = api.create_user("inspektor", emri="Ngadale")
    kerkesa_id, _ = assigned_case(api, seed_users, inspector)
    pv_id = create_procesverbal(api, inspector, kerkesa_id)
    login(app, inspector, "/inspektor")
    app.driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source": """
        const open = XMLHttpRequest.prototype.open, send = XMLHttpRequest.prototype.send;
        XMLHttpRequest.prototype.open = function (method, url, ...rest) { this.__url = String(url); return open.call(this, method, url, ...rest) };
        XMLHttpRequest.prototype.send = function (...args) {
          if (/\\/procesverbal\\/\\d+$/.test(this.__url)) { setTimeout(() => send.apply(this, args), 3000); return }
          return send.apply(this, args)
        };"""})
    app.open(f"/procesverbal/{pv_id}")
    app.find("main [role=status][aria-busy=true]")  # still loading
    assert app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=kthehu]") == []
    back(app, f"/kerkesat/{kerkesa_id}/kategorizim")  # appears once loaded, and goes to the case


# --- 2. breadcrumb -------------------------------------------------------------------------------

def test_breadcrumb_shows_where_the_user_is_and_navigates(app, api, seed_users):
    inspector = api.create_user("inspektor", emri="Gjurma")
    kerkesa_id, numri = assigned_case(api, seed_users, inspector)
    pv_id = create_procesverbal(api, inspector, kerkesa_id)
    with SessionLocal() as db:
        from app.db.models import Procesverbal
        serial = db.get(Procesverbal, pv_id).numri_serik

    login(app, inspector, "/inspektor")
    app.open(f"/kerkesat/{kerkesa_id}/kategorizim")
    app.wait_text(numri)
    assert crumbs(app) == [
        ("Paneli", "/inspektor", False),
        ("Kërkesat e mia", "/inspektor/kerkesat", False),
        (numri, None, True),  # the current page: not a link
    ]
    nav = app.find("[data-testid=breadcrumb]")
    assert nav.tag_name == "nav" and nav.get_attribute("aria-label") == "Ku ndodheni"

    app.open(f"/procesverbal/{pv_id}")
    app.wait_text(serial)
    trail = crumbs(app)
    # STEP 40: a procesverbal sits under the inspector's "Procesverbalet", then its request
    assert [c[0] for c in trail] == ["Paneli", "Procesverbalet", numri, f"Procesverbal {serial}"]
    assert trail[1][1] == "/inspektor/procesverbalet"
    assert trail[2][1] == f"/kerkesat/{kerkesa_id}/kategorizim" and trail[3] == (f"Procesverbal {serial}", None, True)
    app.driver.find_element(By.XPATH, f"//*[@data-testid='breadcrumb']//a[normalize-space()='{numri}']").click()
    app.wait_path(f"/kerkesat/{kerkesa_id}/kategorizim")
    app.driver.find_element(By.XPATH, "//*[@data-testid='breadcrumb']//a[normalize-space()='Paneli']").click()
    app.wait_path("/inspektor")
    app.logout()

    login(app, seed_users["drejtor"], "/drejtor")
    app.open(f"/kerkesat/{kerkesa_id}/kategorizim")
    app.wait_text(numri)
    assert [c[:2] for c in crumbs(app)] == [("Paneli", "/drejtor"), ("Caktimi i kërkesave", "/drejtor/caktimi"), (numri, None)]
    app.open("/evidenca")
    assert crumbs(app) == [("Paneli", "/drejtor", False), ("Evidenca e lëndëve", None, True)]


# --- 3. the inspector's steps --------------------------------------------------------------------

def test_the_step_indicator_highlights_the_next_step(app, api, seed_users):
    inspector = api.create_user("inspektor", emri="Hapat")
    kerkesa_id, _ = assigned_case(api, seed_users, inspector)
    login(app, inspector, "/inspektor")
    app.open(f"/kerkesat/{kerkesa_id}/kategorizim")
    assert step_states(app) == {"nenet": "current", "procesverbal": "upcoming", "perfundimi": "upcoming"}
    current = app.find("[data-testid=hapat] li[aria-current=step]")
    assert current.get_attribute("data-step") == "nenet" and "Hapi i radhës" in current.text

    # step 1's action is "Gjej nenin" (STEP 40: the proposals in a dialog); its "Kërko vetë" opens the legal
    # search for this case; "Kthehu te rasti" leads back
    click(app, "[data-testid=hapi-veprimi]")
    app.find("[data-testid=gjej-nenin-dialog][data-loaded=true]")
    click(app, "[data-testid=kerko-vete]")
    app.wait_path("/baza-ligjore")
    click(app, "[data-testid=kthehu-te-rasti]")
    app.wait_path(f"/kerkesat/{kerkesa_id}/kategorizim")

    token = api.token(inspector)
    status, nenet = api._call("GET", f"/kerkesa/{kerkesa_id}/nenet", token=token)
    assert status == 200 and nenet["rezultatet"], nenet
    status, body = api._call("POST", f"/kerkesa/{kerkesa_id}/nenet/{nenet['rezultatet'][0]['nr']}", token=token)
    assert status == 201, body
    app.driver.refresh()
    app.wait(lambda d: step_states(app)["procesverbal"] == "current", "step 2 never became current")
    assert step_states(app)["nenet"] == "done"

    click(app, "[data-testid=hapi-veprimi] [data-testid=krijo-procesverbal]")  # step 2: create it
    app.wait(lambda d: d.current_url.split(str(WEB_PORT))[-1].startswith("/procesverbal/"), "the procesverbal page")
    back(app, f"/kerkesat/{kerkesa_id}/kategorizim")
    app.wait(lambda d: step_states(app)["perfundimi"] == "current", "step 3 never became current")
    assert app.find("[data-testid=hapi-veprimi]").text == "Hap procesverbalin"
    app.logout()

    login(app, seed_users["drejtor"], "/drejtor")  # the director sees the steps, without the actions
    app.open(f"/kerkesat/{kerkesa_id}/kategorizim")
    assert step_states(app) == {"nenet": "done", "procesverbal": "done", "perfundimi": "current"}
    assert app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=hapi-veprimi]") == []


# --- 4. confirm dialog ---------------------------------------------------------------------------

def test_the_confirm_dialog_keeps_the_item_on_cancel_and_deletes_on_confirm(app, api, seed_users):
    user = api.create_user("drejtor", emri="Dialogu")
    login(app, seed_users["admin"], "/admin")
    app.open("/admin/perdoruesit")

    def delete_button():
        return app.find(f"tr[data-email='{user['email']}']").find_element(By.XPATH, ".//button[@aria-label='Fshi']")

    def exists():
        with SessionLocal() as db:
            return db.scalar(select(Perdorues.id).where(Perdorues.email == user["email"])) is not None

    delete_button().click()
    dialog = app.find("[data-testid=confirm-dialog]")
    assert dialog.get_attribute("role") == "alertdialog"
    assert app.driver.switch_to.active_element.get_attribute("data-testid") == "confirm-ok"  # focus on the action
    click(app, "[data-testid=confirm-cancel]")
    app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, "[data-testid=confirm-dialog]"), "the dialog stayed open")
    assert exists()

    delete_button().click()
    app.find("[data-testid=confirm-dialog]")
    app.driver.switch_to.active_element.send_keys(Keys.ESCAPE)  # Esc cancels too
    app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, "[data-testid=confirm-dialog]"), "Esc did not close it")
    assert exists()

    delete_button().click()
    app.confirm()
    app.wait_text("Llogaria e Dialogu Selenium u fshi.")
    assert app.find("[data-testid=toast]").get_attribute("role") == "status"  # success = a toast
    assert not exists()


# --- 5. no internal codes ------------------------------------------------------------------------

CODE = re.compile(r"\b(?:e_re|per_caktim|ne_terren|ne_proces|vendim_propozuar|vendim_miratuar|mase_aktive|hedhur_poshte"
                  r"|e_larte|e_ulet|kategorizuar|rag_nenet|nenet_konfirmuar|nenet_hequr|lloji_konfirmuar|evidenca_ndryshuar"
                  r"|ai_kategorizim\w*|caktim_\w+|procesverbal_\w+|permbledhja_ai|teksti_qytetarit|kategoria_ai"
                  r"|urgjenca_\w+|data_\w+)\b")


def test_main_pages_show_no_internal_codes(app, api, seed_users):
    inspector = api.create_user("inspektor", emri="Kodet")
    kerkesa_id, _ = assigned_case(api, seed_users, inspector)
    api._call("POST", f"/kerkesa/{kerkesa_id}/analyze", {}, token=api.token(seed_users["inspektor"]))

    def check(path, ready):
        app.open(path)
        app.wait_text(ready)
        app.wait(lambda d: "Duke u ngarkuar" not in d.find_element(By.TAG_NAME, "body").text, f"{path} loading")
        found = CODE.findall(app.text())
        assert not found, f"{path}: {sorted(set(found))}"

    login(app, seed_users["drejtor"], "/drejtor")
    check("/drejtor/caktimi", "Caktimi i kërkesave")
    check(f"/kerkesat/{kerkesa_id}/kategorizim", "Hapat e inspektimit")
    check("/evidenca", "Evidenca e lëndëve")
    check("/drejtor/procesverbalet", "Procesverbalet e përfunduara")
    check("/drejtor/vendimet", "Vendimet e përfunduara")
    app.logout()

    login(app, seed_users["admin"], "/admin")
    check("/admin", "Përmbledhja")
    check("/admin/audit", "Auditimi")
    app.logout()

    login(app, inspector, "/inspektor")
    check("/inspektor/kerkesat", "Kërkesat e mia")
    check("/inspektor/procesverbalet", "Procesverbalet")
    check("/inspektor/vendimet", "Vendimet")
