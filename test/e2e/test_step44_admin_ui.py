"""STEP 44: "Masat" is full CRUD for the admin, in the browser.

Add a measure ("Shto masë"), edit it (the pencil, with its tooltip "Ndrysho"), deactivate it (no longer offered in
a new procesverbal), delete it (the trash, after confirming); the 4 escalation steps are edited only.
"""

import uuid

from selenium.webdriver.common.by import By
from sqlalchemy import delete, select

from app.db.models import AuditLog, MaseShkallezimi
from app.db.session import SessionLocal


def row(app, name):
    for li in app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=masat] li"):
        if name in li.text:
            return li
    return None


def test_the_admin_adds_edits_deactivates_and_deletes_a_measure(app, seed_users):
    name = f"Mbyllje e përkohshme {uuid.uuid4().hex[:4]}"
    try:
        admin = seed_users["admin"]
        app.login(admin["email"], admin["password"], expect_path="/admin")
        app.open("/admin/masat")
        app.find("[data-testid=masat] li")
        steps = app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=masat] li")[:4]
        for li in steps:  # the escalation steps: the pencil only
            assert li.find_elements(By.CSS_SELECTOR, "[data-testid=ndrysho]")
            assert not li.find_elements(By.CSS_SELECTOR, "[data-testid=fshi], [data-testid=aktivizo]")
        pencil = steps[0].find_element(By.CSS_SELECTOR, "[data-testid=ndrysho]")
        assert pencil.get_attribute("aria-label") == "Ndrysho" and not pencil.text.strip()  # an icon, named

        # add
        app.find("[data-testid=shto-mase]").click()
        app.find("#m-emri").send_keys(name)
        app.find("#m-pershkrimi").send_keys("Deri në 30 ditë")
        app.find("[data-testid=ruaj-masen]").click()
        app.wait(lambda d: row(app, name) is not None, "the measure was not added")
        # edit
        row(app, name).find_element(By.CSS_SELECTOR, "[data-testid=ndrysho]").click()
        field = app.find("#m-emri")
        field.clear()
        field.send_keys(name + " e objektit")
        app.find("[data-testid=ruaj-masen]").click()
        app.wait(lambda d: row(app, name + " e objektit") is not None, "the edit was not saved")
        name += " e objektit"
        # deactivate
        row(app, name).find_element(By.CSS_SELECTOR, "[data-testid=aktivizo]").click()
        app.wait(lambda d: row(app, name).get_attribute("data-aktiv") == "false", "not deactivated")
        # delete (unused)
        row(app, name).find_element(By.CSS_SELECTOR, "[data-testid=fshi]").click()
        app.confirm()
        app.wait(lambda d: row(app, name) is None, "not deleted")
        with SessionLocal() as db:
            actions = db.scalars(select(AuditLog.veprimi).where(AuditLog.entiteti == "masa")).all()
        assert {"masa_krijuar", "masa_ndryshuar", "masa_fshire"} <= set(actions)
        app.logout()
    finally:
        with SessionLocal() as db:
            db.execute(delete(MaseShkallezimi).where(MaseShkallezimi.rendi > 4))
            db.commit()
