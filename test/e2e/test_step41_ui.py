"""Selenium (STEP 41): "Kompetenca & shkallëzimi" and "Gjej nenin" are the inspector's; the list cards' outline.

- The team inspector of the assigned request chooses the urgency and the escalation step (the suggestion
  preselected, with its reason) and the articles; the step flows into the procesverbal's measure, and Gjobë
  into "Gjenero vendim".
- The director sees all of it read-only ("Zgjedhur nga inspektori") and has no "Gjej nenin" anywhere; the API
  refuses the director's edits.
- Every request / procesverbal / decision card has the 2px teal outline (one token, its own dark value),
  stronger on hover.
"""

import uuid

from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select
from sqlalchemy import select

from app.db.models import AuditLog, Kategori, Kerkese, KerkeseNen
from app.db.session import SessionLocal
from test_step40_flow_ui import (
    articles_count, browser, confirm_procesverbal, create_decision_from_list, fill_procesverbal, login, new_inspector,
    open_requests, pick_article, request_row,
)
from test_vendim_gjobe_ui import ARTICLE, confirmed_procesverbal

SUBCATEGORY = "Mbeturina & Pastërti"  # the tests' search index ties article 241 to it
TEAL, TEAL_STRONG, TEAL_DARK = "rgb(15, 118, 110)", "rgb(19, 78, 74)", "rgb(20, 184, 166)"


def assigned_request(api, seed_users, inspector):
    """A complaint analysed by the (fake) AI, its subcategory set by the director — only the subcategory: urgency
    and step are the inspector's — and assigned to `inspector`. Returns its id."""
    kerkesa_id = api.create_kerkesa(f"Mbeturina të hedhura në lumë pranë urës (rasti {uuid.uuid4().hex[:6]}).",
                                    lokacioni="Rruga Dëshmorët")
    status, body = api._call("POST", f"/kerkesa/{kerkesa_id}/analyze", token=api.token(seed_users["inspektor"]))
    assert status == 200, body
    with SessionLocal() as db:
        sub = db.scalar(select(Kategori.id).where(Kategori.emri == SUBCATEGORY))
    director = api.token(seed_users["drejtor"])
    status, body = api._call("PATCH", f"/kerkesa/{kerkesa_id}/kategorizim", {"kategori_id": sub}, token=director)
    assert status == 200, body
    api.assign(kerkesa_id, seed_users, inspector_id=inspector["id"])
    return kerkesa_id


def card(app):
    return app.find("[data-testid=kompetenca]")


def chosen_step(element):
    return [b.get_attribute("data-nivel") for b in element.find_elements(By.CSS_SELECTOR, "[data-group=shkallezimi] [role=radio]")
            if b.get_attribute("aria-checked") == "true"]


def chosen_urgency(element):
    return [b.get_attribute("data-value") for b in element.find_elements(By.CSS_SELECTOR, "[data-group=urgjenca] [role=radio]")
            if b.get_attribute("aria-checked") == "true"]


def no_gjej_nenin(app, where):
    """Neither the button nor its words anywhere on the page."""
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=gjej-nenin], [data-testid=hapi-veprimi], "
                                                         "[data-testid=pa-nen-gjej], [data-testid=konfirmo-nenin]"), where
    assert "Gjej nenin" not in app.find("body").text, where


def border(app, element, side="Top"):
    return app.driver.execute_script(
        f"const s = getComputedStyle(arguments[0]); return [s.border{side}Width, s.border{side}Color, s.border{side}Style]",
        element)


# --- the inspector chooses; it flows into the procesverbal and the decision ------------------------------------------

def test_the_inspector_chooses_and_it_flows_into_the_procesverbal_and_the_decision(app, api, seed_users):
    inspector = new_inspector(api)
    kerkesa_id = assigned_request(api, seed_users, inspector)
    login(app, inspector, "/inspektor")

    # 1) on the request: the suggestion preselected, with its reason; editable
    app.open(f"/kerkesat/{kerkesa_id}/kategorizim")
    box = card(app)
    assert (box.get_attribute("data-readonly"), box.get_attribute("data-chosen")) == ("false", "false")
    assert not box.find_elements(By.CSS_SELECTOR, "[data-testid=zgjedhur-nga-inspektori]")
    reasons = box.find_element(By.CSS_SELECTOR, "[data-testid=kompetenca-arsyet]").text
    assert "Urgjenca: AI propozon «Mesme»" in reasons and "fillohet me «1 · Vërejtje»" in reasons, reasons
    assert (chosen_urgency(box), chosen_step(box)) == (["mesme"], ["1"])
    assert "Drejtoria e Shërbimeve Publike" in box.find_element(By.CSS_SELECTOR, "[data-testid=kompetenca-drejtoria]").text
    # the inspector has "Gjej nenin" on the request
    assert app.find("[data-testid=gjej-nenin]").is_displayed()

    # 2) the inspector's choice: E lartë, 4 Gjobë — saved, with who and when
    box.find_element(By.CSS_SELECTOR, "[data-group=urgjenca] [data-value=e_larte]").click()
    box.find_element(By.CSS_SELECTOR, "[data-group=shkallezimi] [data-nivel='4']").click()
    save = box.find_element(By.CSS_SELECTOR, "[data-testid=ruaj-kompetencen]")
    assert save.text == "Konfirmo zgjedhjen"
    save.click()
    app.wait(lambda d: d.find_element(By.CSS_SELECTOR, "[data-testid=kompetenca]").get_attribute("data-chosen") == "true",
             "the choice was not saved")
    box = card(app)
    assert box.find_element(By.CSS_SELECTOR, "[data-testid=kompetenca-statusi]").text.startswith("Zgjedhur nga Blerim")
    assert (chosen_urgency(box), chosen_step(box)) == (["e_larte"], ["4"])
    with SessionLocal() as db:
        kerkese = db.get(Kerkese, kerkesa_id)
        assert (kerkese.urgjenca, kerkese.shkallezim_nivel, kerkese.kompetenca_zgjedhur_nga) == ("e_larte", 4, inspector["id"])
        audit = db.scalar(select(AuditLog).where(AuditLog.kerkesa_id == kerkesa_id, AuditLog.veprimi == "kompetenca_zgjedhur"))
        assert audit.perdoruesi_id == inspector["id"] and audit.vlera_re["shkallezim_nivel"] == 4
    app.driver.refresh()  # it stays after a reload
    assert chosen_step(card(app)) == ["4"]

    # 3) "Kërkesat e mia": the step's badge; "Gjej nenin" → the article
    open_requests(app)
    row = request_row(app, kerkesa_id)
    badge = row.find_element(By.CSS_SELECTOR, "[data-testid=shkallezimi-rresht]")
    assert (badge.get_attribute("data-chosen"), badge.get_attribute("data-nivel"), badge.text) == ("true", "4", "Shkallëzimi: 4 · Gjobë")
    row.find_element(By.CSS_SELECTOR, "[data-testid=gjej-nenin]").click()
    pick_article(app)
    app.wait(lambda d: articles_count(app, kerkesa_id) == 1, "the article count did not update")

    # 4) "Krijo procesverbal": the measure is the chosen step, the article is in it
    request_row(app, kerkesa_id).find_element(By.CSS_SELECTOR, "[data-testid=krijo-procesverbal]").click()
    app.wait(lambda d: "/procesverbal/" in d.current_url, "the procesverbal did not open")
    pv_id = int(app.path.rsplit("/", 1)[1])
    assert "Gjob" in Select(app.find("#pv-masa_id")).first_selected_option.text
    assert app.find(f"[data-testid=nenet-pv] [data-nr='{ARTICLE}']")
    fill_procesverbal(app, "Kafe Bar Dardania")
    assert "Gjob" in Select(app.find("#pv-masa_id")).first_selected_option.text
    confirm_procesverbal(app)

    # 5) Gjobë → "Gjenero vendim" is there, and makes the decision
    vendim_id = create_decision_from_list(app, pv_id, "A")
    assert vendim_id > 0

    # 6) after the confirmation the choice is locked (the case team may reopen)
    app.open(f"/kerkesat/{kerkesa_id}/kategorizim")
    box = card(app)
    assert box.get_attribute("data-readonly") == "true"
    assert not box.find_elements(By.CSS_SELECTOR, "[data-testid=ruaj-kompetencen]")


# --- the director: read-only, no "Gjej nenin" anywhere ----------------------------------------------------------------

def test_the_director_sees_it_read_only_and_never_finds_articles(app, api, seed_users):
    inspector = new_inspector(api)
    token = api.token(inspector)
    chosen = assigned_request(api, seed_users, inspector)
    assert api._call("PATCH", f"/kerkesa/{chosen}/kompetenca", {"urgjenca": "e_ulet", "shkallezim_nivel": 2}, token=token)[0] == 200
    assert api._call("POST", f"/kerkesa/{chosen}/nenet/{ARTICLE}", token=token)[0] == 201
    untouched = assigned_request(api, seed_users, inspector)
    _, _, pv_id = confirmed_procesverbal(api, seed_users, emri="Drita")
    login(app, seed_users["drejtor"], "/drejtor")

    # 1) the request the inspector worked on: the same card, read-only, labelled; the articles listed
    app.open(f"/kerkesat/{chosen}/kategorizim")
    box = card(app)
    assert (box.get_attribute("data-readonly"), box.get_attribute("aria-disabled")) == ("true", "true")
    assert box.find_element(By.CSS_SELECTOR, "[data-testid=zgjedhur-nga-inspektori]").text == "Zgjedhur nga inspektori"
    assert box.find_element(By.CSS_SELECTOR, "[data-testid=kompetenca-statusi]").text.startswith("Zgjedhur nga Blerim")
    assert (chosen_urgency(box), chosen_step(box)) == (["e_ulet"], ["2"])
    radios = box.find_elements(By.CSS_SELECTOR, "[role=radio]")
    assert len(radios) == 7 and not any(r.is_enabled() for r in radios)
    assert not box.find_elements(By.CSS_SELECTOR, "[data-testid=ruaj-kompetencen], [data-testid=kompetenca-arsyet]")
    articles = app.find("[data-testid=nenet-e-inspektorit]")
    item = articles.find_element(By.CSS_SELECTOR, f"[data-nr='{ARTICLE}']")
    assert "Neni 126.3" in item.text and "Rregullorja për Shërbimet Publike Komunale" in item.text
    assert "Hedhja e mbeturinave" in item.text  # its short text
    no_gjej_nenin(app, "the request")

    # 2) a request where the inspector chose nothing yet
    app.open(f"/kerkesat/{untouched}/kategorizim")
    box = card(app)
    assert box.find_element(By.CSS_SELECTOR, "[data-testid=kompetenca-statusi]").text.startswith("Inspektori ende s'e ka zgjedhur")
    assert (chosen_urgency(box), chosen_step(box)) == (["mesme"], [])  # the AI's urgency; no step yet, none pretended
    assert app.find("[data-testid=nenet-e-inspektorit] [data-testid=pa-nene]").text == "Inspektori ende s'ka zgjedhur nene"
    no_gjej_nenin(app, "an untouched request")

    # 3) the legal search opened for a request: only the inspector's articles, no search
    app.open(f"/baza-ligjore?kerkesa={chosen}")
    app.find(f"[data-testid=nenet-e-inspektorit] [data-nr='{ARTICLE}']")
    assert not app.driver.find_elements(By.CSS_SELECTOR, "form[role=search]")
    no_gjej_nenin(app, "baza-ligjore?kerkesa")
    app.open(f"/baza-ligjore?kerkesa={untouched}")
    assert app.find("[data-testid=pa-nene]").text == "Inspektori ende s'ka zgjedhur nene"

    # 4) "Caktimi": the chosen step on the card; the other pages
    app.open("/drejtor/caktimi?tab=assigned")
    badge = app.find(f"[data-testid=rast-caktuar][data-id='{chosen}'] [data-testid=shkallezimi-rresht]")
    assert (badge.get_attribute("data-nivel"), badge.text) == ("2", "Shkallëzimi: 2 · Afat")
    other = app.find(f"[data-testid=rast-caktuar][data-id='{untouched}'] [data-testid=shkallezimi-rresht]")
    assert (other.get_attribute("data-chosen"), other.text) == ("false", "Shkallëzimi pa zgjedhur")
    no_gjej_nenin(app, "caktimi")
    for path, ready in [("/drejtor", "[data-testid=paneli-hyrje]"),
                        ("/drejtor/procesverbalet", "[data-testid=procesverbalet][data-loaded=true]"),
                        ("/drejtor/vendimet", "[data-testid=vendimet-gjobe][data-loaded=true]"),
                        (f"/procesverbal/{pv_id}", "[data-testid=nenet-pv]"),
                        ("/baza-ligjore", "form[role=search]")]:
        app.open(path)
        app.find(ready)
        no_gjej_nenin(app, path)


def test_the_api_refuses_the_directors_edits(api, seed_users):
    inspector = new_inspector(api)
    kerkesa_id = assigned_request(api, seed_users, inspector)
    director = api.token(seed_users["drejtor"])
    status, body = api._call("PATCH", f"/kerkesa/{kerkesa_id}/kompetenca", {"urgjenca": "e_larte", "shkallezim_nivel": 4}, token=director)
    assert (status, body["code"]) == (403, "kompetenca_vetem_inspektori")
    for method in ("POST", "DELETE"):
        status, body = api._call(method, f"/kerkesa/{kerkesa_id}/nenet/{ARTICLE}", token=director)
        assert (status, body["code"]) == (403, "nenet_not_in_team"), method
    # the categorization: the director sets the subcategory only, never the urgency / step
    unassigned = api.create_kerkesa(f"Ndriçimi nuk punon (rasti {uuid.uuid4().hex[:6]}).")
    with SessionLocal() as db:
        sub = db.scalar(select(Kategori.id).where(Kategori.emri == SUBCATEGORY))
    status, body = api._call("PATCH", f"/kerkesa/{unassigned}/kategorizim", {"kategori_id": sub, "shkallezim_nivel": 4}, token=director)
    assert (status, body["code"]) == (403, "kompetenca_vetem_inspektori")
    with SessionLocal() as db:
        kerkese = db.get(Kerkese, kerkesa_id)
        assert (kerkese.shkallezim_nivel, kerkese.kompetenca_zgjedhur_nga) == (None, None)
        assert db.scalars(select(KerkeseNen).where(KerkeseNen.kerkesa_id == kerkesa_id)).all() == []
    # the inspector of the request may
    token = api.token(inspector)
    status, body = api._call("PATCH", f"/kerkesa/{kerkesa_id}/kompetenca", {"urgjenca": "e_larte", "shkallezim_nivel": 4}, token=token)
    assert status == 200 and body["kompetenca"]["zgjedhur"] is True


# --- the cards' outline --------------------------------------------------------------------------------------------------

def check_outline(app, css, color=TEAL):
    element = app.find(css)
    width, edge, style = border(app, element)
    assert (width, edge, style) == ("2px", color, "solid"), (css, width, edge, style)
    assert border(app, element, "Left")[:2] == ["2px", color], css
    return element


def test_every_list_card_has_the_teal_outline(app, api, seed_users):
    inspector, kerkesa_id, pv_id = confirmed_procesverbal(api, seed_users)
    waiting = api.create_kerkesa(f"Kontejneri është i djegur (rasti {uuid.uuid4().hex[:6]}).")
    token = api.token(inspector)
    status, body = api._call("POST", f"/procesverbal/{pv_id}/vendim-gjobe", {"skenari": "A"}, token=token)
    assert status in (200, 201), body

    director = browser(app)
    try:
        login(director, seed_users["drejtor"], "/drejtor")
        director.open("/drejtor/caktimi?tab=waiting")
        check_outline(director, f"[data-testid=kerkesa-caktim][data-id='{waiting}']")
        director.open("/drejtor/caktimi?tab=assigned")
        assigned = check_outline(director, f"[data-testid=rast-caktuar][data-id='{kerkesa_id}']")
        # stronger on hover; badges keep their own colours (no red outline)
        ActionChains(director.driver).move_to_element(assigned).perform()
        director.wait(lambda d: border(director, assigned)[1] == TEAL_STRONG, "no stronger outline on hover")
        director.open("/drejtor/procesverbalet")
        check_outline(director, f"[data-testid=procesverbal-rresht][data-id='{pv_id}']")
        # dark mode: the same token, its dark value
        director.driver.execute_script("localStorage.setItem('tema', 'dark')")
        director.open("/drejtor/caktimi?tab=assigned")
        check_outline(director, f"[data-testid=rast-caktuar][data-id='{kerkesa_id}']", TEAL_DARK)
        director.driver.execute_script("localStorage.setItem('tema', 'light')")
    finally:
        director.driver.quit()

    login(app, inspector, "/inspektor")
    open_requests(app)
    check_outline(app, f"[data-testid=kerkese-rresht][data-id='{kerkesa_id}']")
    app.open("/inspektor/procesverbalet?tab=perfunduar")
    check_outline(app, f"[data-testid=procesverbal-rresht][data-id='{pv_id}']")
    app.open("/inspektor/vendimet?tab=draft")
    check_outline(app, "[data-testid=vendim-rresht]")
