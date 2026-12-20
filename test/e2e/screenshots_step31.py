"""Screenshots of STEP 31 — opt-in, NOT part of the suite: "Biseda e ekipit" (desktop, the @ list,
phone, the members drawer) and the admin's "Përdorimi i Gemini sot".

Runs on the e2e test stack (test database, fictional people). Skipped unless SCREENSHOTS_DIR is set:

    set SCREENSHOTS_DIR=docs\\31-screenshots
    backend\\venv\\Scripts\\python.exe -m pytest test/e2e/screenshots_step31.py -q

The test backend runs with AI_ENABLED=true here (so the card reads as in use) and the real 5/min
limit; fake_ai_app.py fakes the categorization and refuses any other request: nothing reaches Google.
The day's usage shown on the card is written into ai_kuota_ditore by this script.
"""

import os
import time
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode

import pytest
from selenium.webdriver.common.by import By

OUT = os.getenv("SCREENSHOTS_DIR")
pytestmark = pytest.mark.skipif(not OUT, reason="set SCREENSHOTS_DIR to take the screenshots")
if OUT:  # before the session's servers start: they copy this environment
    os.environ["AI_ENABLED"] = "true"
    os.environ["GEMINI_LIMITI_MINUTE"] = "5"

from app.ai import gateway  # noqa: E402
from app.db.models import AIKuotaDitore, BisedaMesazh, Kerkese, Perdorues, Pushim  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from test_biseda_ui import open_chat  # noqa: E402

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def street_photo():
    """A drawn stand-in for a field photo (a street with a manhole), as real PNG bytes."""
    from io import BytesIO

    from PIL import Image, ImageDraw

    image = Image.new("RGB", (640, 400), (176, 196, 214))
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 210, 640, 400), fill=(92, 96, 102))  # the road
    draw.rectangle((0, 190, 640, 214), fill=(170, 166, 158))  # the pavement
    for x in range(20, 640, 120):
        draw.rectangle((x, 300, x + 60, 308), fill=(236, 236, 230))  # the lane marks
    draw.ellipse((250, 250, 390, 300), fill=(58, 60, 62), outline=(30, 30, 30), width=4)  # the manhole
    draw.ellipse((300, 285, 470, 330), fill=(84, 104, 92))  # the leak
    draw.rectangle((40, 60, 220, 190), fill=(214, 200, 180))  # a house
    draw.rectangle((420, 90, 600, 190), fill=(200, 186, 170))
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def shot(app, name, wait=0.6):
    time.sleep(wait)
    path = Path(OUT) / f"{name}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    app.driver.save_screenshot(str(path))


def person(api, role, emri, mbiemri):
    user = api.create_user(role, emri=emri)
    with SessionLocal() as db:
        db.get(Perdorues, user["id"]).mbiemri = mbiemri
        db.commit()
    return user


def say(api, user, text="", mentions=None, file=None):
    """POST /biseda/mesazhet as `user` (multipart when there is a file)."""
    token = api.token(user)
    if file:
        boundary = "----biseda31"
        name, content, kind = file
        parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="teksti"\r\n\r\n{text}\r\n'.encode(),
                 f'--{boundary}\r\nContent-Disposition: form-data; name="skedari"; filename="{name}"\r\n'
                 f'Content-Type: {kind}\r\n\r\n'.encode() + content + b"\r\n", f"--{boundary}--\r\n".encode()]
        request = urllib.request.Request(api.base + "/biseda/mesazhet", data=b"".join(parts), method="POST")
        request.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
    else:
        body = {"teksti": text}
        if mentions:
            body["permendjet"] = ",".join(str(i) for i in mentions)
        request = urllib.request.Request(api.base + "/biseda/mesazhet", data=urlencode(body).encode(), method="POST")
    request.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(request, timeout=10) as response:
        import json

        return json.loads(response.read())


def backdate(message_id, when):
    with SessionLocal() as db:
        db.get(BisedaMesazh, message_id).created_at = when
        db.commit()


def test_screenshots(app, api, seed_users):
    agim, drita = seed_users["inspektor"], seed_users["drejtor"]
    besa = person(api, "inspektor", "Besa", "Hoxha")
    valon = person(api, "inspektor", "Valon", "Morina")
    with SessionLocal() as db:
        db.add(Pushim(inspektori_id=valon["id"], lloji="vjetor", data_fillimit=date.today() - timedelta(days=2),
                      data_parashikuar_kthimit=date.today() + timedelta(days=5)))
        db.commit()
    kerkesa_id = api.create_kerkesa("Pusetat e kanalizimit rrjedhin në rrugën Dëshmorët e Kombit.")
    with SessionLocal() as db:
        numri = db.get(Kerkese, kerkesa_id).numri_gjurmimit
        agim_id = db.query(Perdorues.id).filter(Perdorues.email == agim["email"]).scalar()
    api._call("POST", "/biseda/lexuar", {"id": 2_000_000_000}, token=api.token(agim))

    yesterday = datetime.now().replace(hour=15, minute=0, second=0, microsecond=0) - timedelta(days=1)
    pinned = say(api, drita, "Të hënën në ora 9:00 mbledhje e përgjithshme e drejtorisë. Ju lutem sillni raportet javore.")
    backdate(pinned["id"], yesterday)
    api._call("POST", f"/biseda/mesazhet/{pinned['id']}/ngulur", token=api.token(drita))
    early = say(api, besa, "E kuptova, do ta sjell raportin e plotë.")
    backdate(early["id"], yesterday + timedelta(minutes=12))
    gone = say(api, agim, "Mesazh i dërguar gabimisht")
    api._call("DELETE", f"/biseda/mesazhet/{gone['id']}", token=api.token(agim))
    backdate(gone["id"], yesterday + timedelta(minutes=20))
    api._call("POST", "/biseda/lexuar", {"id": gone["id"]}, token=api.token(agim))

    say(api, besa, f"@Agim Berisha a mund ta shohësh #{numri}? Qytetari thotë se rrjedhja është përkeqësuar.",
        mentions=[agim_id])
    say(api, besa, "", file=("puseta-rruga-deshmoret.png", street_photo(), "image/png"))
    edited = say(api, drita, "Agim, shkoni sot pas orës 13:00 dhe njoftoni operatorin e ujësjellësit.")
    api._call("PATCH", f"/biseda/mesazhet/{edited['id']}", {"teksti": "Agim, shkoni sot pas orës 12:00 dhe njoftoni operatorin e ujësjellësit."},
              token=api.token(drita))
    say(api, drita, "", file=("udhezimi-administrativ.pdf", PDF, "application/pdf"))

    # 01: the inspector's chat, desktop (pinned announcement, day separators, "Mesazhet e reja", members)
    open_chat(app, agim, "/inspektor")
    app.find("[data-testid=chat-photo] img")
    shot(app, "01-biseda-desktop", wait=1.0)

    # 02: the @ autocomplete while writing
    composer = app.find("[data-testid=composer]")
    composer.send_keys("Faleminderit, po shkoj tani. @")
    app.find("[data-testid=mention-list]")
    shot(app, "02-biseda-permendja")
    composer.clear()

    # 03 / 04: on a phone, and its members drawer (online, "në pushim")
    app.driver.set_window_size(390, 844)
    app.driver.refresh()
    app.wait(lambda d: d.find_element(By.CSS_SELECTOR, "[data-testid=connection]").get_attribute("data-live") == "true")
    app.find("[data-testid=chat-photo] img")
    shot(app, "03-biseda-telefoni", wait=1.0)
    app.find("[data-testid=open-members]").click()
    app.find("[data-testid=chat-members]")
    shot(app, "04-biseda-telefoni-anetaret")
    app.driver.set_window_size(1440, 1024)

    # 05: the admin's card — the day's usage (written here) and one complaint waiting for the budget
    with SessionLocal() as db:
        row = db.get(AIKuotaDitore, gateway.quota_day()) or AIKuotaDitore(dita=gateway.quota_day())
        row.thirrje, row.cache_goditje = 11, 4
        row.sipas_vecorise = {"kategorizim": 8, "raport": 2, "tjeter": 1}
        db.merge(row)
        db.commit()
    waiting = api.create_kerkesa("PRET-AI: ndriçimi publik nuk punon në rrugën e stacionit.")
    for _ in range(40):  # the fake analysis takes 1.5 s, then the complaint waits for the budget
        with SessionLocal() as db:
            if db.get(Kerkese, waiting).status == "per_caktim":
                break
        time.sleep(0.25)
    app.driver.delete_all_cookies()
    app.driver.execute_script("window.localStorage.clear()")
    admin = seed_users["admin"]
    app.login(admin["email"], admin["password"], expect_path="/admin")
    card = app.find("[data-testid=ai-usage]")
    app.driver.execute_script("arguments[0].scrollIntoView({block: 'center'})", card)
    shot(app, "05-ai-perdorimi")
