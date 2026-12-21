"""Screenshots of STEP 33 — opt-in, NOT part of the suite: the source of a case's location on the case
page (the offline text match, then the AI's place after "Analizo me AI"), correcting it by dragging
the pin, the map drawer's source, and the director's "Vendet e mësuara".

Runs on the e2e test stack (test database, the fake Gemini, fictional cases). Skipped unless
SCREENSHOTS_DIR is set:

    set SCREENSHOTS_DIR=docs\\33-screenshots
    backend\\venv\\Scripts\\python.exe -m pytest test/e2e/screenshots_step33.py -q
"""

import os
import time
import uuid
from pathlib import Path

import pytest
from selenium.webdriver.common.action_chains import ActionChains
from sqlalchemy import delete

from app.db.models import VendMesuar
from app.db.session import SessionLocal
from test_harta_ui import TOWN, map_settled, near, submit

OUT = os.getenv("SCREENSHOTS_DIR")
pytestmark = pytest.mark.skipif(not OUT, reason="set SCREENSHOTS_DIR to take the screenshots")


def shot(app, name, wait=0.8):
    time.sleep(wait)
    path = Path(OUT) / f"{name}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    app.driver.save_screenshot(str(path))


def show(app, css):
    app.driver.execute_script("arguments[0].scrollIntoView({block: 'center'})", app.find(css))


def test_screenshots(app, api, seed_users):
    tag = uuid.uuid4().hex[:4]
    mosque_id, _ = submit(api, text=f"Mbeturina të hedhura te xhamia e Pantinës prej një jave. {tag}", lokacioni="Pantinë")
    bridge_phrase = f"pranë urës së re te lumi {tag}"
    bridge_id, _ = submit(api, text="Gropë e thellë në rrugë, rrezik për fëmijët.", lokacioni=bridge_phrase,
                          point=near(*TOWN, spread=0.0008))
    school_phrase = f"pas shkollës së vjetër {tag}"
    school_id, _ = submit(api, text="Kontejnerët nuk janë zbrazur dy javë.", lokacioni=school_phrase,
                          point=near(*TOWN, spread=0.002))
    director = seed_users["drejtor"]
    app.driver.set_window_size(1440, 1024)
    app.login(director["email"], director["password"], expect_path="/drejtor")
    try:
        # 1-2: the text match, then the AI's place
        app.open(f"/kerkesat/{mosque_id}/kategorizim")
        show(app, "[data-testid=mini-map]")
        map_settled(app)
        shot(app, "01-gjetur-nga-teksti")
        app.click_text("Analizo me AI", "button")
        app.wait(lambda d: "gjetur nga AI" in app.find("[data-testid=mini-map-source]").text, "no AI place")
        show(app, "[data-testid=mini-map]")
        map_settled(app)
        shot(app, "02-gjetur-nga-ai")

        # 3-4: the director drags the pin, then the new source
        for kerkesa_id in (bridge_id, school_id):
            app.open(f"/kerkesat/{kerkesa_id}/kategorizim")
            show(app, "[data-testid=mini-map]")
            app.find("[data-testid=mini-map-correct]").click()
            map_settled(app)
            pin = app.find("[data-testid=mini-map] [data-testid=map-pin]")
            ActionChains(app.driver).click_and_hold(pin).move_by_offset(70, 35).release().perform()
            if kerkesa_id == bridge_id:
                show(app, "[data-testid=mini-map]")
                shot(app, "03-korrigjo-vendin")
            app.find("[data-testid=mini-map-save]").click()
            app.wait(lambda d: "e vendosur nga drejtori" in app.find("[data-testid=mini-map-source]").text, "not saved")
        show(app, "[data-testid=mini-map]")
        map_settled(app)
        shot(app, "04-e-vendosur-nga-drejtori")

        # 5: the map drawer with the source
        app.open(f"/harta?rasti={mosque_id}")
        app.find("[data-testid=map-page][data-loaded=true]")
        app.find("[data-testid=drawer-source]")
        map_settled(app)
        shot(app, "05-harta-burimi")

        # 6-7: the learned places, and editing one
        app.find("[data-testid=open-learned]").click()
        app.find("[data-testid=learned-list]")
        shot(app, "06-vendet-e-mesuara")
        app.find("[data-testid=learned-edit]").click()
        app.find("[data-testid=learned-phrase-input]")
        shot(app, "07-ndrysho-vendin-e-mesuar")
    finally:
        with SessionLocal() as db:
            db.execute(delete(VendMesuar).where(VendMesuar.fraza.in_([bridge_phrase, school_phrase])))
            db.commit()
