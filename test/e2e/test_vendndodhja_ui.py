"""Selenium (STEP 33): where a complaint's location came from, and staff correcting it, in a real
browser on the test stack (the real app with a fake Gemini, test/e2e/fake_ai_app.py).

- the source label on the case page and in the map drawer ("gjetur nga AI", "nga qytetari", …);
- the director drags the pin on the case page → "e vendosur nga drejtori", and the phrase is learned;
- the learned place on the director's "Vendet e mësuara": edit (phrase and place) and delete;
- the map drawer's "Korrigjo vendin";
- the case's primary inspector can correct (→ "e vendosur nga inspektori"); another inspector sees
  no button.

Every test uses its own location phrase, so the aliases learned here move no other test's complaint.
"""

import uuid

from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from sqlalchemy import delete, select

from app.core.security import hash_password
from app.db.models import AuditLog, Perdorues, VendMesuar
from app.db.session import SessionLocal
from test_harta_ui import TOWN, click_map, jump, location, map_settled, near, open_map, submit, update_case


def unique(text):
    return f"{text} {uuid.uuid4().hex[:6]}"


def wait_source(kerkesa_id, source, app):
    app.wait(lambda d: location(kerkesa_id).burimi == source, f"the location's source is not {source}")


def alias_of(phrase):
    with SessionLocal() as db:
        return db.scalar(select(VendMesuar).where(VendMesuar.fraza == phrase))


def forget(phrase):
    with SessionLocal() as db:
        db.execute(delete(VendMesuar).where(VendMesuar.fraza.like(f"{phrase}%")))
        db.commit()


def drag_pin(app, dx=70, dy=40):
    """Drag the case page's pin by (dx, dy) pixels."""
    map_settled(app)
    pin = app.find("[data-testid=mini-map] [data-testid=map-pin]")
    before = pin.location
    ActionChains(app.driver).click_and_hold(pin).move_by_offset(dx, dy).release().perform()
    after = app.find("[data-testid=mini-map] [data-testid=map-pin]").location
    assert (after["x"] - before["x"], after["y"] - before["y"]) == (dx, dy)


def other_inspector():
    """A second inspector (no login needed: the case is only assigned to them). Inactive, so no other
    test's lists of inspectors change."""
    with SessionLocal() as db:
        email = "inspektor.tjeter@vushtrri.rks-gov.net"
        user = db.scalar(select(Perdorues).where(Perdorues.email == email))
        if user is None:
            user = Perdorues(emri="Besnik", mbiemri="Hoxha", email=email, password_hash=hash_password("x" * 12),
                             role="inspektor", aktiv=False)
            db.add(user)
            db.commit()
        return user.id


def learned_row(app, phrase):
    """The row of the learned place whose phrase contains `phrase` (once the list has loaded)."""
    return app.wait(lambda d: next((r for r in d.find_elements(By.CSS_SELECTOR, "[data-testid=learned-row]")
                                    if phrase in r.text), None), f"no learned row for {phrase}")


def user_id(email):
    with SessionLocal() as db:
        return db.scalar(select(Perdorues.id).where(Perdorues.email == email))


# --- the source label ------------------------------------------------------------------------------------------------

def test_the_ai_found_place_is_labelled_on_the_case_page_and_in_the_drawer(app, api, seed_users):
    kerkesa_id, numri = submit(api, text=unique("Mbeturina të hedhura te xhamia e Pantinës."), lokacioni="Pantinë")
    director = seed_users["drejtor"]
    app.login(director["email"], director["password"], expect_path="/drejtor")

    # the test stack runs without the background AI: first the offline text match of "Pantinë"
    app.open(f"/kerkesat/{kerkesa_id}/kategorizim")
    assert "gjetur nga teksti · Vendndodhje e përafërt" in app.find("[data-testid=mini-map-source]").text
    app.find("[data-testid=mini-map-approximate]")

    # the categorization call (the fake AI) names the mosque: resolved from the local landmarks
    app.click_text("Analizo me AI", "button")
    app.wait(lambda d: "gjetur nga AI · E saktë" in app.find("[data-testid=mini-map-source]").text,
             "the AI's place is not shown")
    wait_source(kerkesa_id, "ai", app)
    assert app.find("[data-testid=mini-map-place]").text == "Pantinë"
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=mini-map-approximate]")

    app.find("[data-testid=mini-map-open]").click()
    app.wait_path("/harta")
    assert app.find("[data-testid=drawer-number]").text == f"#{numri}"
    assert app.find("[data-testid=drawer-source]").text == "gjetur nga AI · E saktë"


# --- correcting on the case page, and the learned places ---------------------------------------------------------------

def test_the_director_drags_the_pin_and_manages_the_learned_place(app, api, seed_users):
    phrase = unique("pranë urës së re")
    kerkesa_id, _ = submit(api, lokacioni=phrase, point=near(*TOWN))
    director = seed_users["drejtor"]
    app.login(director["email"], director["password"], expect_path="/drejtor")
    app.open(f"/kerkesat/{kerkesa_id}/kategorizim")
    assert "nga qytetari · E saktë" in app.find("[data-testid=mini-map-source]").text
    before = location(kerkesa_id)

    app.find("[data-testid=mini-map-correct]").click()
    app.find("[data-testid=mini-map-editing]")
    drag_pin(app)
    app.wait(lambda d: "Vushtrri" in app.find("[data-testid=mini-map-near]").text, "the place under the pin is not shown")
    app.find("[data-testid=mini-map-save]").click()
    app.wait(lambda d: "e vendosur nga drejtori · E saktë" in app.find("[data-testid=mini-map-source]").text,
             "the new source is not shown")
    after = location(kerkesa_id)
    assert after.burimi == "drejtori" and (after.latitude, after.longitude) != (before.latitude, before.longitude)
    learned = alias_of(phrase)
    assert learned is not None and (learned.latitude, learned.longitude) == (after.latitude, after.longitude)
    assert learned.krijuar_nga_id == user_id(director["email"])

    # the director's list: the phrase, who learned it, the source case
    app.open("/harta")
    app.find("[data-testid=map-page][data-loaded=true]")
    app.find("[data-testid=open-learned]").click()
    app.wait_path("/harta/vendet-e-mesuara")
    row = learned_row(app, phrase)
    assert "Drita Gashi" in row.text and "Vushtrri" in row.text

    # edit: a new phrase and a new place (the local picker)
    row.find_element(By.CSS_SELECTOR, "[data-testid=learned-edit]").click()
    field = app.find("[data-testid=learned-phrase-input]")
    field.clear()
    field.send_keys(phrase + " (lumi)")
    app.find("[data-testid=learned-change-place]").click()
    app.find("[data-testid=picker-confirm]").click()
    app.find("[data-testid=learned-new-place]")
    app.find("[data-testid=learned-save]").click()
    app.wait(lambda d: any(f"“{phrase} (lumi)”" == e.text for e in d.find_elements(By.CSS_SELECTOR, "[data-testid=learned-phrase]")),
             "the edited phrase is not listed")
    edited = alias_of(phrase + " (lumi)")
    assert edited.ndryshuar_nga_id == user_id(director["email"])

    # delete, after a confirmation
    row = learned_row(app, phrase)
    row.find_element(By.CSS_SELECTOR, "[data-testid=learned-delete]").click()
    assert phrase in app.find("[data-testid=confirm-dialog]").text
    app.find("[data-testid=confirm-ok]").click()
    app.wait(lambda d: not any(phrase in e.text for e in d.find_elements(By.CSS_SELECTOR, "[data-testid=learned-row]")),
             "the deleted phrase is still listed")
    assert alias_of(phrase + " (lumi)") is None
    with SessionLocal() as db:
        assert db.scalar(select(AuditLog).where(AuditLog.veprimi == "vendndodhja_mesuar_fshire",
                                                AuditLog.entitet_id == edited.id))


def test_the_director_corrects_a_point_from_the_map_drawer(app, api, seed_users):
    phrase = unique("te kanali i vjetër")
    point = near(*TOWN)
    kerkesa_id, numri = submit(api, lokacioni=phrase, point=point)
    try:
        open_map(app, seed_users["drejtor"], "/drejtor")
        app.open(f"/harta?rasti={kerkesa_id}")
        app.find("[data-testid=map-page][data-loaded=true]")
        map_settled(app)
        assert app.find("[data-testid=drawer-number]").text == f"#{numri}"
        assert app.find("[data-testid=drawer-source]").text == "nga qytetari · E saktë"
        app.find("[data-testid=drawer-correct]").click()
        bar = app.find("[data-testid=placement-bar]")
        assert f"#{numri}" in bar.text
        assert app.find("[data-testid=placement-save]").is_enabled()  # the pin starts at the case's point

        moved = (point[0] + 0.002, point[1] + 0.001)
        jump(app, *moved, 16)
        click_map(app, *moved)
        app.find("[data-testid=placement-save]").click()
        app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, "[data-testid=placement-bar]"), "the correction did not finish")
        app.wait(lambda d: app.find("[data-testid=drawer-source]").text == "e vendosur nga drejtori · E saktë",
                 "the drawer does not show the new source")
        saved = location(kerkesa_id)
        assert saved.burimi == "drejtori" and abs(float(saved.longitude) - moved[0]) < 0.0003
        assert alias_of(phrase) is not None
    finally:
        forget(phrase)


# --- the primary inspector, and another inspector ----------------------------------------------------------------------

def test_the_primary_inspector_corrects_and_another_inspector_cannot(app, api, seed_users):
    inspector = seed_users["inspektor"]
    own_phrase, other_phrase = unique("pas shkollës së vjetër"), unique("pas shkollës së vjetër")
    own_id, _ = submit(api, lokacioni=own_phrase, point=near(*TOWN))
    other_id, _ = submit(api, lokacioni=other_phrase, point=near(*TOWN))
    update_case(own_id, inspektori_id=user_id(inspector["email"]), status="caktuar")
    update_case(other_id, inspektori_id=other_inspector(), status="caktuar")
    try:
        app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
        app.open(f"/kerkesat/{other_id}/kategorizim")  # another inspector's case: STEP 37, not opened at all
        app.wait_text("Ky rast nuk është i juaji: e hapin vetëm drejtori dhe inspektorët që punojnë në të.")
        assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=mini-map-source], [data-testid=mini-map-correct]")

        app.open(f"/kerkesat/{own_id}/kategorizim")
        app.find("[data-testid=mini-map-correct]").click()
        drag_pin(app, -60, 30)
        app.find("[data-testid=mini-map-save]").click()
        app.wait(lambda d: "e vendosur nga inspektori · E saktë" in app.find("[data-testid=mini-map-source]").text,
                 "the inspector's correction is not shown")
        assert location(own_id).burimi == "inspektori"
        assert alias_of(own_phrase).krijuar_nga_id == user_id(inspector["email"])
        assert location(other_id).burimi == "qytetari"
    finally:
        forget(own_phrase)
