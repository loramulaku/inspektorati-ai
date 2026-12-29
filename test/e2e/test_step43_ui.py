"""STEP 43 — quick fixes, one test per item, on the tests' own stack (never the real database):

1. "Lloji dhe miratimi" is back as it was before STEP 42: the type as a dropdown, "Me miratim / Pa miratim", the
   reason without approval, the deviation;
2. "Rrethanat e inspektimit": one compact row per question with a small Jo/Po switch — "Jo" the calm default, "Po"
   amber and opening what goes with it right under it; keyboard; the same saved values;
3. the inspector: the procesverbal → "Gjenero vendim" → the decision → issued → printed;
4. the director: the procesverbal and the decision read-only (view, print), no "Gjenero vendim", the API refuses.
"""

import urllib.request
from datetime import date

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import Select

from app.db.models import Procesverbal, VendimGjobe
from test_procesverbal_ui import db_get, wait_saved
from test_step40_flow_ui import create_decision_from_list, pv_row
from test_vendim_gjobe_ui import confirmed_procesverbal, printed

AMBER = "rgb(180, 83, 9)"  # --color-warning (light)


def login(app, user, panel):
    app.login(user["email"], user["password"], expect_path=panel)


def draft(app, api, seed_users, emri):
    inspector, kerkesa_id, pv_id = confirmed_procesverbal(api, seed_users, confirm=False, emri=emri)
    login(app, inspector, "/inspektor")
    app.open(f"/procesverbal/{pv_id}")
    app.find("[data-testid=seksioni-lloji]")
    return inspector, pv_id


def checked(app, field):
    return app.find(f"#pv-{field} button[aria-checked=true]").get_attribute("data-value")


def row(app, field):
    return app.find(f"[data-testid=rrethane][data-field={field}]")


# --- 1. "Lloji dhe miratimi" as before STEP 42 ---------------------------------------------------------------------

def test_the_lloji_dhe_miratimi_box_is_back(app, api, seed_users):
    _, pv_id = draft(app, api, seed_users, "Lloji")
    box = app.find("[data-testid=seksioni-lloji]")
    assert "Lloji dhe miratimi" in box.text
    kind = Select(app.find("#pv-lloji_inspektimit"))  # a dropdown again, not the STEP 42 cards
    assert kind.first_selected_option.text == "Inspektim sipas ankesës/parashtresës"
    for gone in ("lloji-opsion", "lloji-statusi", "lloji-sugjeruar", "ruaj-llojin"):
        assert not app.driver.find_elements(By.CSS_SELECTOR, f"[data-testid={gone}]"), gone
    assert checked(app, "me_miratim") == "true"
    assert not app.driver.find_elements(By.ID, "pv-arsyeja_pa_miratim")
    app.find("#pv-me_miratim button[data-value='false']").click()
    app.find("#pv-arsyeja_pa_miratim").send_keys("Rrezik i menjëhershëm")
    kind.select_by_visible_text("Riinspektim")
    Select(app.find("#pv-devijimi_arsyeja")).select_by_index(1)
    wait_saved(app)
    pv = db_get(Procesverbal, pv_id)
    assert (pv.me_miratim, pv.arsyeja_pa_miratim) == (False, "Rrezik i menjëhershëm")
    assert pv.lloji_inspektimit_id is not None and pv.devijimi_arsyeja_id is not None
    app.logout()


# --- 2. "Rrethanat e inspektimit" ----------------------------------------------------------------------------------

def test_the_circumstances_are_compact_rows_with_a_jo_po_switch(app, api, seed_users):
    _, pv_id = draft(app, api, seed_users, "Rrethana")
    rows = app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=rrethanat] [data-testid=rrethane]")
    assert [r.get_attribute("data-field") for r in rows] == ["pranimi_refuzuar", "munguar_perfaqesuesi", "miratimi_fizikisht"]
    for r in rows:  # "Jo" is the default: no row opened, nothing amber
        assert r.get_attribute("data-on") == "false" and not r.find_elements(By.CSS_SELECTOR, "[data-testid=rrethane-detaji]")
        assert checked(app, r.get_attribute("data-field")) == "false"
        assert r.size["height"] < 60, r.size  # one compact row, not the old tall block
    jo = app.find("#pv-pranimi_refuzuar button[data-value='false']")
    assert app.driver.execute_script("return getComputedStyle(arguments[0]).backgroundColor", jo) != AMBER

    # the keyboard: one tab stop, the arrows move the choice; "Po" here opens a note on where to write it
    jo2 = app.find("#pv-munguar_perfaqesuesi button[data-value='false']")
    assert jo2.get_attribute("tabindex") == "0"
    assert app.find("#pv-munguar_perfaqesuesi button[data-value='true']").get_attribute("tabindex") == "-1"
    app.driver.execute_script("arguments[0].focus()", jo2)
    app.driver.switch_to.active_element.send_keys(Keys.ARROW_RIGHT)
    app.wait(lambda d: checked(app, "munguar_perfaqesuesi") == "true", "the arrow did not choose Po")
    assert app.driver.switch_to.active_element.get_attribute("data-value") == "true"
    assert row(app, "munguar_perfaqesuesi").find_element(By.CSS_SELECTOR, "[data-testid=rrethane-shenim]").is_displayed()
    app.driver.switch_to.active_element.send_keys(Keys.ARROW_LEFT)
    app.wait(lambda d: checked(app, "munguar_perfaqesuesi") == "false", "the arrow did not go back to Jo")

    # "Po" on the refusal: amber, and its description right under it; it saves the same values as before
    po = app.find("#pv-pranimi_refuzuar button[data-value='true']")
    po.click()
    app.wait(lambda d: row(app, "pranimi_refuzuar").get_attribute("data-on") == "true", "the row did not open")
    app.wait(lambda d: d.execute_script("return getComputedStyle(arguments[0]).backgroundColor", po) == AMBER,
             "Po did not turn amber")  # after the colour transition
    detail = row(app, "pranimi_refuzuar").find_element(By.CSS_SELECTOR, "[data-testid=rrethane-detaji] #pv-pranimi_refuzuar_pershkrimi")
    detail.send_keys("Menaxheri nuk lejoi hyrjen.")
    app.find("#pv-miratimi_fizikisht button[data-value='true']").click()
    wait_saved(app)
    pv = db_get(Procesverbal, pv_id)
    assert (pv.pranimi_refuzuar, pv.pranimi_refuzuar_pershkrimi, pv.munguar_perfaqesuesi, pv.miratimi_fizikisht) == (
        True, "Menaxheri nuk lejoi hyrjen.", False, True)
    app.driver.refresh()
    assert row(app, "pranimi_refuzuar").get_attribute("data-on") == "true"
    assert app.find("#pv-pranimi_refuzuar_pershkrimi").get_attribute("value") == "Menaxheri nuk lejoi hyrjen."

    # back to "Jo": the description goes with it, as before
    app.find("#pv-pranimi_refuzuar button[data-value='false']").click()
    app.wait(lambda d: not d.find_elements(By.ID, "pv-pranimi_refuzuar_pershkrimi"), "the description stayed")
    wait_saved(app)
    pv = db_get(Procesverbal, pv_id)
    assert (pv.pranimi_refuzuar, pv.pranimi_refuzuar_pershkrimi) == (False, None)

    # a phone: the rows fit, nothing scrolls sideways
    app.viewport(390, 844)
    app.driver.execute_script("arguments[0].scrollIntoView({block: 'center'})", row(app, "miratimi_fizikisht"))
    assert app.driver.execute_script("return document.documentElement.scrollWidth <= window.innerWidth")
    switch = app.find("#pv-miratimi_fizikisht")
    assert switch.rect["x"] + switch.rect["width"] <= 390
    app.viewport(1366, 900)
    app.logout()


# --- 3. the inspector: procesverbal → "Gjenero vendim" → decision → print --------------------------------------------

def test_the_inspector_generates_the_decision_from_the_procesverbal_and_prints_it(app, api, seed_users):
    inspector, _, pv_id = confirmed_procesverbal(api, seed_users, emri="Gjeneruesi")
    login(app, inspector, "/inspektor")
    app.open(f"/procesverbal/{pv_id}")
    assert app.find("[data-testid=gjenero-vendim]").is_enabled()  # on the procesverbal itself
    vendim_id = create_decision_from_list(app, pv_id, "A")  # and on its row in "Procesverbalet"
    token = api.token(inspector)
    status, body = api._call("PATCH", f"/vendim-gjobe/{vendim_id}",
                             {"pala": {"nr_personal": "1006543229", "vendbanimi": "Vushtrri", "rruga": "Dëshmorët"}}, token=token)
    assert status == 200, body
    app.driver.refresh()
    app.find("[data-testid=vendim-form]")
    app.wait(lambda d: app.find("[data-testid=lesho]").is_enabled(), "Lësho stayed disabled")  # nothing missing
    app.find("[data-testid=lesho]").click()
    app.confirm()
    app.find("[data-testid=vendim-statusi][data-status=leshuar]")
    assert db_get(VendimGjobe, vendim_id).statusi == "leshuar"
    for testid in ("korrigjo", "anulo"):
        app.find(f"[data-testid={testid}]")
    content, reader = printed(app)
    assert content.startswith(b"%PDF-") and "Kundër" in reader.pages[0].extract_text()
    app.open("/inspektor/procesverbalet?tab=perfunduar")
    assert pv_row(app, pv_id).get_attribute("data-decision") == "open"
    app.logout()


# --- 4. the director only views and prints ---------------------------------------------------------------------------

def test_the_director_only_views_and_prints(app, api, seed_users):
    inspector, _, pv_id = confirmed_procesverbal(api, seed_users, emri="Lexuesi")
    token = api.token(inspector)
    status, body = api._call("POST", f"/procesverbal/{pv_id}/vendim-gjobe", {"skenari": "A"}, token=token)
    assert status in (200, 201), body
    vendim_id = body["id"]
    api._call("PATCH", f"/vendim-gjobe/{vendim_id}",
              {"pala": {"nr_personal": "1006543229", "vendbanimi": "Vushtrri", "rruga": "Dëshmorët"}}, token=token)
    status, body = api._call("POST", f"/vendim-gjobe/{vendim_id}/lesho", token=token)
    assert status == 200, body
    director = api.token(seed_users["drejtor"])

    login(app, seed_users["drejtor"], "/drejtor")
    app.open(f"/procesverbal/{pv_id}")
    app.find("[data-testid=seksioni-lloji]")
    assert not app.find("#pv-lloji_inspektimit").is_enabled()
    assert not app.find("#pv-pranimi_refuzuar button[data-value='true']").is_enabled()
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=gjenero-vendim]")
    for gone in ("konfirmo", "rihap", "ruaj-draft"):
        assert not app.driver.find_elements(By.CSS_SELECTOR, f"[data-testid={gone}]"), gone

    # the decision: the same page as before STEP 42, read-only for the director; the STEP 42 address still opens it
    app.open(f"/drejtor/vendimet/{vendim_id}")
    app.wait_path(f"/vendim-gjobe/{vendim_id}")
    app.find("[data-testid=vendim-preview]")
    assert app.find("[data-testid=printo]").is_enabled()
    for testid in ("korrigjo", "anulo", "lesho", "ruaj-dorezimin", "ruaj-pagesen"):
        assert not app.driver.find_elements(By.CSS_SELECTOR, f"[data-testid={testid}]"), testid
    content, _ = printed(app)
    assert content.startswith(b"%PDF-")
    for method, path, payload in [
        ("POST", f"/procesverbal/{pv_id}/vendim-gjobe", {"skenari": "A"}),
        ("PATCH", f"/vendim-gjobe/{vendim_id}", {"pala": {"rruga": "x"}}),
        ("POST", f"/vendim-gjobe/{vendim_id}/korrigjo", {"arsyeja": "x", "ndryshimet": {"pala": {"rruga": "x"}}}),
        ("POST", f"/vendim-gjobe/{vendim_id}/anulo", {"arsyeja": "x"}),
        ("POST", f"/vendim-gjobe/{vendim_id}/dorezimi", {"data": date.today().isoformat()}),
        ("POST", f"/procesverbal/{pv_id}/rihap", None),
    ]:
        status, body = api._call(method, path, payload, token=director)
        assert status == 403, (path, status, body)
    pdf = urllib.request.Request(api.base + f"/vendim-gjobe/{vendim_id}/pdf", headers={"Authorization": f"Bearer {director}"})
    with urllib.request.urlopen(pdf, timeout=20) as response:  # the director downloads the issued decision
        assert response.status == 200 and response.read(5) == b"%PDF-"
    assert db_get(VendimGjobe, vendim_id).statusi == "leshuar"
    app.logout()
