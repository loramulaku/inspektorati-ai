"""Screenshots of the work reports (STEP 30) — opt-in, NOT part of the suite.

Runs on the e2e test stack (test database, fictional inspectors and cases). Skipped unless
SCREENSHOTS_DIR is set; the file name does not start with "test_", so a normal run never collects it:

    set SCREENSHOTS_DIR=docs\\30-screenshots
    backend\\venv\\Scripts\\python.exe -m pytest test/e2e/screenshots_step30.py -q

The three reports (editor + the in-app print view) and the director's "Raportet e punës".
"""

import itertools
import os
import time
import uuid
from datetime import date, timedelta
from pathlib import Path

import pytest
from selenium.webdriver.common.by import By
from sqlalchemy import select

from app.db.models import (
    Kategori, Kerkese, KerkesaInspektor, LlojInspektimi, MaseShkallezimi, Perdorues, Procesverbal, ProcesverbalInspektor,
)
from app.db.session import SessionLocal
from app.services import raportet_periudha as periudha
from test_raportet_ui import joined

OUT = os.getenv("SCREENSHOTS_DIR")
pytestmark = pytest.mark.skipif(not OUT, reason="set SCREENSHOTS_DIR to take the screenshots")
TODAY = date.today()
WEEK = TODAY - timedelta(days=TODAY.weekday() + 21)
PASSWORD = "Inspektor!2026"
SERIAL = itertools.count(1)
COMPLAINT, PLANNED, REINSPECTION = "Inspektim sipas ankesës/parashtresës", "Inspektim i planifikuar", "Riinspektim"
# (day offset from WEEK, subject, address, kind, subcategory, applicant, findings, measure order, order days)
CASES = [
    (0, "Fshati Bukosh", None, COMPLAINT, "Mbeturina & Pastërti", ("Emine", "Morina"),
     "Janë hedhur mbeturina ndërtimore buzë rrugës lokale.", 2, 7),
    (1, "Tregu i gjelbër", "Rruga Skënderbeu", PLANNED, "Tregje", None,
     "Disa tezga shitëse ishin jashtë hapësirës së lejuar.", 1, None),
    (2, "Lagjja Ura e Gjakut", None, COMPLAINT, "Ujë & Kanalizim", ("Agim", "Rexhepi"),
     "Rrjedhje e ujërave të zeza nga pusetat në rrugë.", 2, 5),
    (3, "N.T.P. Pastrimi", "Rruga Dëshmorët", REINSPECTION, "Mbeturina & Pastërti", None,
     "Urdhëresa e mëparshme është zbatuar pjesërisht.", 3, 10),
    (5, "Parku i qytetit", None, PLANNED, "Gjelbërim & Parqe", None,
     "Ndriçimi dhe stolat e parkut janë në gjendje të mirë.", None, None),
]


def shot(app, name, wait=0.0):
    time.sleep(wait)
    app.driver.execute_script("window.scrollTo(0, 0)")
    path = Path(OUT) / f"{name}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    app.driver.save_screenshot(str(path))


def switch_user(app, user, path):
    app.driver.delete_all_cookies()
    if app.driver.current_url.startswith("http"):
        app.driver.execute_script("window.localStorage.clear()")
    app.login(user["email"], user["password"], expect_path=path)


def inspector(api, emri, mbiemri):
    email = f"{emri.lower()}.{uuid.uuid4().hex[:4]}@vushtrri.rks-gov.net"
    status, body = api._call("POST", "/admin/users", {"emri": emri, "mbiemri": mbiemri, "email": email,
                                                       "password": PASSWORD, "role": "inspektor"}, token=api.admin_token())
    assert status == 201, body
    return {**body, "password": PASSWORD}


def add_pv(inspector_id, day, subject, address, kind, subcategory, applicant, findings, order, order_days):
    n = next(SERIAL)
    with SessionLocal() as db:
        person = db.get(Perdorues, inspector_id)
        first, last = applicant or ("Qytetar", "Anonim")
        case = Kerkese(numri_gjurmimit=f"VU-S{n:05d}{inspector_id}", teksti_origjinal="Tekst", lloji="ankese",
                       aplikuesi_emri=first, aplikuesi_mbiemri=last, aplikuesi_numri_personal="1234567890",
                       aplikuesi_telefoni="044 000 000", deklarata_emri=f"{first} {last}", anonim=applicant is None,
                       status="procesverbal", inspektori_id=inspector_id,
                       kategori_id=db.scalar(select(Kategori.id).where(Kategori.emri == subcategory)))
        db.add(case)
        db.flush()
        db.add(KerkesaInspektor(kerkesa_id=case.id, inspektori_id=inspector_id, kryesor=True))
        masa = db.scalar(select(MaseShkallezimi.id).where(MaseShkallezimi.rendi == order)) if order else None
        pv = Procesverbal(kerkesa_id=case.id, inspektori_id=inspector_id, numri_serik=f"PV-S-{n:05d}-{inspector_id}",
                          status="perfunduar", data_fillimit=day, subjekti=subject, adresa=address, gjetjet=findings,
                          masa_id=masa, masa_data=day + timedelta(days=order_days) if order_days else None,
                          lloji_inspektimit_id=db.scalar(select(LlojInspektimi.id).where(LlojInspektimi.titulli == kind)))
        db.add(pv)
        db.flush()
        db.add(ProcesverbalInspektor(procesverbal_id=pv.id, inspektori_id=inspector_id, renditja=0,
                                     emri_plote=f"{person.emri} {person.mbiemri}", vullnetar=False))
        db.commit()


def report(api, person, lloji, day):
    token = api.token(person)
    status, body = api._call("POST", "/raportet", {"lloji": lloji, "data": day.isoformat()}, token=token)
    assert status in (200, 201), body
    return body["raport"]["id"], token


def view_print(app, name):
    app.find("[data-testid=shiko-pdf]").click()
    app.wait(lambda d: d.find_element(By.CSS_SELECTOR, "[data-testid=printo]").is_enabled(), "the PDF did not load")
    shot(app, name, wait=2.5)
    app.find("[data-testid=mbyll-pdf]").click()


def test_screenshots(app, api, seed_users):
    vjollca, driton, genta, ilir = (inspector(api, *name) for name in (
        ("Vjollca", "Mulaku"), ("Driton", "Hoxha"), ("Genta", "Krasniqi"), ("Ilir", "Shala")))
    half_start, _ = periudha.period("gjashtemujor", WEEK)
    for person in (vjollca, driton, genta, ilir):
        joined(person["id"], half_start)
    for weeks_back in range(0, 12, 3):  # earlier weeks of the half: the six-month figures per month
        for offset, *facts in CASES[:3]:
            day = WEEK - timedelta(weeks=weeks_back) + timedelta(days=offset)
            if day >= half_start:
                add_pv(vjollca["id"], day, *facts)
    for offset, *facts in CASES[3:]:
        add_pv(vjollca["id"], WEEK + timedelta(days=offset), *facts)
    for offset, *facts in CASES[1:4]:
        add_pv(driton["id"], WEEK + timedelta(days=offset), *facts)
    add_pv(genta["id"], WEEK + timedelta(days=2), *CASES[0][1:])

    # the director's statuses: sent, returned, draft, not submitted
    for person in (driton, genta):
        raport_id, token = report(api, person, "javor", WEEK)
        api._call("POST", f"/raportet/{raport_id}/dergo", token=token)
    director = api.token(seed_users["drejtor"])
    returned, _ = report(api, genta, "javor", WEEK)
    api._call("POST", f"/raportet/{returned}/kthe", {"koment": "Plotësoni hapin pasues."}, token=director)
    for weeks_back in range(1, 12):  # earlier weekly reports of Vjollca, sent
        monday = WEEK - timedelta(weeks=weeks_back)
        if monday >= half_start:
            raport_id, token = report(api, vjollca, "javor", monday)
            api._call("POST", f"/raportet/{raport_id}/dergo", token=token)

    app.login(vjollca["email"], vjollca["password"], expect_path="/inspektor")
    weekly, token = report(api, vjollca, "javor", WEEK)
    api._call("POST", f"/raportet/{weekly}/rreshtat", {"data": (WEEK + timedelta(days=4)).isoformat(),
                                                      "aktiviteti_lloji": "administrative"}, token=token)
    app.open("/inspektor/raportet")
    app.find("[data-testid=raport-rresht]")
    shot(app, "01-raportet-e-mia")

    app.open(f"/raportet/{weekly}")
    app.find("[data-testid=tabela-javore]")
    shot(app, "02-javor-editori")
    view_print(app, "03-javor-printimi")

    half, _ = report(api, vjollca, "gjashtemujor", WEEK)
    app.open(f"/raportet/{half}")
    app.find("[data-testid=pasqyra]")
    shot(app, "04-gjashtemujor-editori")
    app.driver.execute_script("document.querySelector('[data-testid=pasqyra]').scrollIntoView({block: 'start'})")
    path = Path(OUT) / "05-gjashtemujor-pasqyra.png"
    app.driver.save_screenshot(str(path))
    view_print(app, "06-gjashtemujor-printimi")

    annual, _ = report(api, vjollca, "vjetor", WEEK)
    app.open(f"/raportet/{annual}")
    app.find("[data-testid=pasqyra]")
    shot(app, "07-vjetor-editori")
    view_print(app, "08-vjetor-printimi")

    switch_user(app, seed_users["drejtor"], "/drejtor")
    app.open(f"/raportet?lloji=javor&data={WEEK.isoformat()}")
    app.find("[data-testid=inspektori-raport]")
    shot(app, "09-drejtori-raportet-e-punes", wait=0.5)
    app.open(f"/raportet/{weekly}")
    app.find("[data-testid=raporti]")
    shot(app, "10-drejtori-raporti-javor")
    status, body = api._call("POST", "/raportet/drejtoria", {"lloji": "gjashtemujor", "data": WEEK.isoformat()},
                             token=director)
    assert status in (200, 201), body
    app.open(f"/raportet/{body['raport']['id']}")
    app.find("[data-testid=pasqyra-inspektoret]")
    app.driver.execute_script(
        "document.querySelector('[data-testid=pasqyra-inspektoret]').scrollIntoView({block: 'start'})")
    app.driver.save_screenshot(str(Path(OUT) / "11-drejtori-konsoliduar.png"))
