"""QA checklist of STEP 22, end to end (browser ↔ API ↔ database):

1. a citizen's new kërkesë gets the default type (45 days, LPPA Art. 98.2) and today as its start;
2. it is in the director's register, open, with its type and deadline;
3. the director records the decision → the case is closed (status mbyllur) and audited;
4. the report page of the same period shows exactly the register's numbers.
"""

import json
import urllib.request
import uuid
from datetime import date
from urllib.parse import urlencode

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select
from sqlalchemy import select

from app.db.models import AuditLog, Kerkese, LlojParashtrese
from app.db.session import SessionLocal

FORM = {"lloji": "kerkese", "emri": "Vjosa", "mbiemri": "Hoxha", "numri_personal": "1234567890",
        "telefoni": "+383 44 765 432", "lokacioni": "Qendra", "deklarata_pranuar": "true"}


def set_value(app, css, value):
    app.driver.execute_script(
        "const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;"
        "setter.call(arguments[0], arguments[1]);"
        "arguments[0].dispatchEvent(new Event('input', { bubbles: true }));",
        app.find(css), value,
    )


def test_qa_step22_from_submission_to_the_report(app, servers, seed_users):
    # 1. the citizen submits a kërkesë (the public API the portal form uses)
    text = f"Kërkoj informacion për lejen e ndërtimit në parcelën {uuid.uuid4().hex[:6]}."
    request = urllib.request.Request(servers["api"] + "/kerkesa", data=urlencode({**FORM, "pershkrimi": text}).encode(),
                                     method="POST")
    with urllib.request.urlopen(request, timeout=10) as response:
        numri = json.loads(response.read())["numri_gjurmimit"]
    with SessionLocal() as db:
        case = db.scalar(select(Kerkese).where(Kerkese.numri_gjurmimit == numri))
        kind = db.get(LlojParashtrese, case.lloji_parashtreses_id)
        assert (kind.parazgjedhur_per, case.afati_dite, case.data_fillimit) == ("kerkese", 45, date.today())
        kerkesa_id = case.id

    # 2. it is in the register, open, with its type and 45 days
    director = seed_users["drejtor"]
    app.login(director["email"], director["password"], expect_path="/drejtor")
    app.open("/evidenca/regjistri")
    today = date.today().isoformat()
    set_value(app, "#f-nga", today)
    set_value(app, "#f-deri", today)
    row_css = f"[data-testid=evidenca-table] tr[data-id='kerkese-{kerkesa_id}']"
    app.wait(lambda d: d.find_elements(By.CSS_SELECTOR, row_css), "the new case in the register")
    row = app.find(row_css).text
    assert "Afat i përgjithshëm (45 ditë)" in row and "Në proces" in row and "Vjosa Hoxha" in row

    # 3. the director records the decision
    app.find(f"{row_css} [data-testid=ndrysho]").click()
    app.type("#e-protokolli", f"13/{uuid.uuid4().int % 100000}/26")
    Select(app.find("#e-rezultati")).select_by_value("hedhur_poshte")
    set_value(app, "#e-perfundimi", today)
    app.find("[data-testid=evidenca-dialog] button[type=submit]").click()
    app.wait_text("Lënda u ruajt.")
    app.wait(lambda d: "Hedhur poshtë" in d.find_element(By.CSS_SELECTOR, row_css).text)
    assert app.find(f"{row_css} [data-testid=brenda]").text == "Po"
    with SessionLocal() as db:
        assert db.get(Kerkese, kerkesa_id).status == "mbyllur"
        audit = db.scalar(select(AuditLog).where(AuditLog.kerkesa_id == kerkesa_id,
                                                 AuditLog.veprimi == "evidenca_ndryshuar"))
        assert audit.vlera_re["rezultati"] == "hedhur_poshte"
    app.find("[data-testid=kthehu]").click()  # STEP 44: the summary is on /evidenca, the filters kept
    app.wait(lambda d: d.current_url.split("?")[0].endswith("/evidenca"))
    register = {key: app.find(f"[data-testid=sum-{key}] dd").text for key in ("total", "decided", "within")}

    # 4. the report of the same period = the register's numbers
    app.open("/raporti")
    set_value(app, "#r-nga", today)
    set_value(app, "#r-deri", today)
    shown = date.today().strftime("%d.%m.%Y")
    app.wait(lambda d: f"{shown} – {shown}" in d.find_element(By.CSS_SELECTOR, "[data-testid=raporti]").text)
    report = {key: app.find(f"[data-testid=raporti-treguesit] tr[data-row={key}]").text.split()[-1]
              for key in ("directed", "reviewed", "reviewedWithin")}
    assert report == {"directed": register["total"], "reviewed": register["decided"],
                      "reviewedWithin": register["within"]}
