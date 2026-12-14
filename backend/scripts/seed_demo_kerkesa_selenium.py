"""Submit 6 demo complaints through the PUBLIC citizen portal, in a real browser (Selenium + Edge),
exactly as a citizen would: the form at /kerkese, its fields, the declaration and "Konfirmo dhe dërgo".

Each submission goes to the running backend, which stores it in the database from backend/.env and
lets the AI categorize it in the background (one Gemini call each, ~6 of the daily free quota).
The script waits for each analysis before submitting the next (so the calls are spaced out), and
stops there: the complaints stay in the director's queue (status "per_caktim") — nothing is
assigned, confirmed or written into a procesverbal.

The citizens, personal numbers and phone numbers are fictional; the e-mail addresses use the
reserved example.com domain (they can never reach a real inbox).

Needs the backend (port 8000) and the frontend (port 5173) running. Run from inside backend/:
    venv\\Scripts\\python.exe scripts\\seed_demo_kerkesa_selenium.py [--frontend http://localhost:5173] [--headless]

Every run submits 6 NEW complaints.
"""

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from sqlalchemy import select

from app.core import config
from app.db.models import Kerkese, KerkeseAI, LlojParashtrese
from app.db.session import SessionLocal

DECLARATION = "Pajtohem me deklaratën e mësipërme dhe konfirmoj saktësinë e të dhënave."
ANALYSIS_TIMEOUT = 180  # seconds to wait for the background AI step of one complaint

COMPLAINTS = [
    {
        "lloji": "Kërkesë", "emri": "Fatmire", "mbiemri": "Hoxha", "numri_personal": "1185632947",
        "email": "fatmire.hoxha@example.com", "telefoni": "+383 44 218 365",
        "adresa": "Rruga Hasan Prishtina 27, Vushtrri",
        "lokacioni": "Rruga Hasan Prishtina, para hyrjes së banesës nr. 27",
        "pershkrimi": (
            "Që prej pesë ditësh tubacioni i ujësjellësit në trotuarin para banesës sonë ka plasaritje dhe "
            "uji rrjedh pa ndërprerë nëpër rrugë. Presioni i ujit në banesa ka rënë shumë dhe në katet e "
            "sipërme gati nuk kemi ujë fare gjatë ditës. Kemi lajmëruar me telefon kompaninë e ujësjellësit, "
            "por askush nuk ka ardhur ta riparojë. Kërkojmë që inspektorati ta shqyrtojë rastin dhe të "
            "kërkojë riparimin sa më parë."
        ),
    },
    {
        "lloji": "Kërkesë", "emri": "Besnik", "mbiemri": "Rexhepi", "numri_personal": "1203418856",
        "email": "", "telefoni": "+383 49 377 104",
        "adresa": "Lagjja Dardania, hyrja 3, Vushtrri",
        "lokacioni": "Lagjja Dardania, pas shkollës fillore, pranë kontejnerëve të mbeturinave",
        "pershkrimi": (
            "Kontejnerët e mbeturinave pas shkollës fillore nuk janë zbrazur prej më shumë se dy javësh. "
            "Mbeturinat janë grumbulluar rreth tyre, qentë endacakë i shpërndajnë nëpër rrugë dhe era e keqe "
            "ndihet deri në oborrin e shkollës ku luajnë fëmijët. Disa banorë kanë filluar t'i hedhin "
            "mbeturinat edhe në parcelën e lirë aty pranë. Lutemi të ndërmerren masa për pastrimin e "
            "vendit dhe zbrazjen e rregullt të kontejnerëve."
        ),
    },
    {
        "lloji": "Kërkesë", "emri": "Arbnora", "mbiemri": "Mustafa", "numri_personal": "1172905631",
        "email": "arbnora.mustafa@example.com", "telefoni": "+383 45 612 980",
        "adresa": "Rruga Adem Jashari 112, Vushtrri",
        "lokacioni": "Rruga Adem Jashari, pjesa nga ura e lumit deri te stacioni i autobusëve",
        "pershkrimi": (
            "Në rrugën Adem Jashari, në pjesën nga ura e lumit deri te stacioni i autobusëve, gjashtë shtylla "
            "të ndriçimit publik nuk punojnë prej rreth një muaji. Rruga mbetet krejtësisht në errësirë pas "
            "orës 17:00 dhe këmbësorët, sidomos nxënësit që kthehen nga kurset e mbrëmjes, ecin të "
            "pasigurt. Te njëra shtyllë kutia e instalimit është e hapur dhe telat duken jashtë, gjë që është "
            "e rrezikshme për kalimtarët."
        ),
    },
    {
        "lloji": "Kërkesë", "emri": "Valon", "mbiemri": "Gashi", "numri_personal": "1240187362",
        "email": "", "telefoni": "+383 44 905 271",
        "adresa": "Rruga Skënderbeu 45, Vushtrri",
        "lokacioni": "Rruga Skënderbeu, para objektit nr. 45 deri te kryqëzimi me rrugën Mbretëresha Teuta",
        "pershkrimi": (
            "Para tri javësh një kompani ka bërë gërmime në trotuarin e rrugës Skënderbeu për vendosjen e "
            "kabllove dhe nuk e ka kthyer trotuarin në gjendjen e mëparshme. Ka mbetur një kanal i hapur rreth "
            "15 metra i gjatë, i mbuluar vetëm me pllaka të lëshuara dhe zhavorr, pa asnjë shenjë paralajmëruese. "
            "Këmbësorët detyrohen të ecin në rrugë, ndërsa një e moshuar ka rënë javën e kaluar. Kërkojmë "
            "verifikimin nëse gërmimi ka pasur leje dhe rregullimin e trotuarit."
        ),
    },
    {
        "lloji": "Ankesë", "emri": "Shpresa", "mbiemri": "Bajrami", "numri_personal": "1159073428",
        "email": "shpresa.bajrami@example.com", "telefoni": "+383 49 560 813",
        "adresa": "Lagjja e Re, rruga Ibrahim Rugova 8, Vushtrri",
        "lokacioni": "Lagjja e Re, rruga Ibrahim Rugova, pusetat para shtëpive nr. 6 deri në nr. 12",
        "pershkrimi": (
            "Pusetat e kanalizimit në rrugën tonë mbushen dhe derdhen sa herë që bie shi. Ujërat e zeza "
            "rrjedhin nëpër rrugë dhe hyjnë në oborret e shtëpive, ndërsa era e rëndë qëndron me ditë. Problemin "
            "e kemi paraqitur edhe vitin e kaluar dhe na është thënë se do të pastrohet rrjeti, por gjendja "
            "nuk ka ndryshuar. Ankohemi sepse rrezikohet shëndeti i fëmijëve dhe i banorëve dhe kërkojmë "
            "pastrimin e kanalizimit dhe zgjidhje të përhershme."
        ),
    },
    {
        "lloji": "Kërkesë", "emri": "Driton", "mbiemri": "Krasniqi", "numri_personal": "1218846509",
        "email": "driton.krasniqi@example.com", "telefoni": "+383 45 284 637",
        "adresa": "Rruga Mbretëresha Teuta 19, Vushtrri",
        "lokacioni": "Parku i qytetit pranë Kalasë së Vushtrrisë, pjesa me lodrat për fëmijë",
        "pershkrimi": (
            "Në parkun e qytetit pranë Kalasë, disa ulëse janë të thyera dhe kanë gozhdë të dala, ndërsa "
            "lëkundësja në pjesën e lodrave për fëmijë ka një zinxhir të këputur. Bari nuk është kositur prej "
            "kohësh dhe shkurret kanë zënë shtegun e këmbësorëve. Në mbrëmje aty mblidhen mbeturina nga "
            "vizitorët sepse shportat janë të pakta. Kërkojmë që inspektorati të verifikojë mirëmbajtjen e "
            "parkut dhe sigurinë e lodrave për fëmijë."
        ),
    },
]


def new_driver(headless):
    options = webdriver.EdgeOptions()
    if headless:
        options.add_argument("--headless=new")
    options.add_argument("--window-size=1440,1024")
    return webdriver.Edge(options=options)


def by_text(driver, text, tag):
    return driver.find_element(By.XPATH, f"//{tag}[normalize-space()='{text}']")


def submit(driver, wait, frontend, c):
    """Fill the public form like a citizen and send it; returns the tracking number on the screen."""
    driver.get(f"{frontend}/kerkese")
    wait.until(EC.visibility_of_element_located((By.XPATH, "//*[normalize-space()='Paraqit kërkesë ose ankesë']")))
    by_text(driver, c["lloji"], "span").click()  # the radio card
    for field in ("emri", "mbiemri", "numri_personal", "email", "telefoni", "adresa", "lokacioni", "pershkrimi"):
        if c[field]:
            box = driver.find_element(By.ID, field)
            box.clear()
            box.send_keys(c[field])
    by_text(driver, DECLARATION, "span").click()
    by_text(driver, "Konfirmo dhe dërgo", "button").click()
    wait.until(lambda d: "/kerkese/konfirmim/" in d.current_url)
    return wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "[data-testid=numri-gjurmimit]"))).text


def wait_for_analysis(numri):
    """Wait until the background AI step is done and the complaint is in the director's queue."""
    deadline = time.monotonic() + ANALYSIS_TIMEOUT
    while time.monotonic() < deadline:
        with SessionLocal() as db:
            kerkese = db.scalar(select(Kerkese).where(Kerkese.numri_gjurmimit == numri))
            if kerkese is not None and kerkese.status != "e_re":
                ai = db.scalar(select(KerkeseAI).where(KerkeseAI.kerkesa_id == kerkese.id))
                kind = db.get(LlojParashtrese, ai.lloji_propozuar_id) if ai and ai.lloji_propozuar_id else None
                return kerkese, ai, kind
        time.sleep(2)
    raise TimeoutError(f"{numri}: the AI step did not finish within {ANALYSIS_TIMEOUT} s")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--frontend", default="http://localhost:5173")
    parser.add_argument("--headless", action="store_true")
    args = parser.parse_args()
    print(f"Databaza: {config.DB_NAME} · portali: {args.frontend}/kerkese")

    driver = new_driver(args.headless)
    wait = WebDriverWait(driver, 30)
    created = []
    try:
        for i, c in enumerate(COMPLAINTS, 1):
            numri = submit(driver, wait, args.frontend, c)
            print(f"[{i}/{len(COMPLAINTS)}] {numri} u dërgua ({c['emri']} {c['mbiemri']}); AI po analizon…", flush=True)
            kerkese, ai, kind = wait_for_analysis(numri)
            ok = ai is not None and ai.kategoria_propozuar
            print(f"      statusi={kerkese.status} · AI: "
                  + (f"{ai.kategoria_propozuar} ({ai.besueshmeria or 0:.0%}), lloji: {kind.emri if kind else '—'}"
                     if ok else "pa rezultat (kategorizohet manualisht)"), flush=True)
            created.append((numri, c, kerkese, ai, kind))
    finally:
        driver.quit()

    print("\nKërkesat e krijuara:")
    for numri, c, kerkese, ai, kind in created:
        print(f"  {numri}  {c['lloji']:8} {c['emri']} {c['mbiemri']:9} {kerkese.status:10} "
              f"{(ai.kategoria_propozuar if ai else None) or '—'}")


if __name__ == "__main__":
    main()
