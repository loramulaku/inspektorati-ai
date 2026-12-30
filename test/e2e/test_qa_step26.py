"""QA checklist of STEP 26, end to end (browser ↔ API ↔ database ↔ legal knowledge base):

1. the AI (faked) suggests the submission type: the request page shows the suggested type, its
   deadline and the legal basis found in the knowledge base (real local model), with the amber
   "Besueshmëri e ulët — verifikoni" for a low confidence; the case still shows its provisional
   default ("pa konfirmuar");
2. the inspector picks another type, edits the days and confirms: "Konfirmuar nga …", and the
   database holds the confirmed type / days with who confirmed;
3. the register (Evidenca) uses the confirmed deadline and no longer marks the case unconfirmed
   (an unconfirmed case still is);
4. the admin writes a type's description (the text the AI reads).
"""

import uuid

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select
from sqlalchemy import select

from app.db.models import Kerkese, LlojParashtrese
from app.db.session import SessionLocal

CARD = "[data-testid=lloji-afati]"
GENERAL = "Afat i përgjithshëm (45 ditë)"
INFO = "Kërkesë për qasje në dokumente publike / informatë"


def type_id(name):
    with SessionLocal() as db:
        return db.scalar(select(LlojParashtrese.id).where(LlojParashtrese.emri == name))


def case(kerkesa_id):
    with SessionLocal() as db:
        return db.get(Kerkese, kerkesa_id)


def test_qa_step26_the_suggested_type_confirmed_by_the_inspector(app, api, seed_users):
    inspector = api.create_user("inspektor", emri="Vjosa")
    unique = uuid.uuid4().hex[:6]
    # "kopje" → the fake AI suggests the information type; "LLOJ-PASIGURT" → with a low confidence
    kerkesa_id = api.create_kerkesa(f"Kërkoj kopjen e lejes së kioskut te sheshi, rasti {unique} LLOJ-PASIGURT.")
    other_id = api.create_kerkesa(f"Ndriçimi në rrugën e shkollës nuk punon (rasti {unique}).")
    status, body = api._call("POST", f"/kerkesa/{kerkesa_id}/analyze", {}, token=api.token(inspector))
    assert status == 200, body

    # --- 1. the suggestion on the request page ------------------------------------------------------------
    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
    app.open(f"/kerkesat/{kerkesa_id}/kategorizim")
    app.wait(lambda d: d.find_elements(By.CSS_SELECTOR, f"{CARD} [data-testid=lloji-sugjerimi]"), "the suggestion")
    current = app.find(f"{CARD} [data-testid=lloji-aktual]").text
    assert "Ankesë (30 ditë)" in current and "pa konfirmuar" in current  # the citizen chose "ankesë"
    suggestion = app.find(f"{CARD} [data-testid=lloji-sugjerimi]").text
    assert INFO in suggestion and "7 ditë" in suggestion
    assert app.find(f"{CARD} [data-testid=lloji-verifiko]").text == "Besueshmëri e ulët: verifikoni"
    basis = app.find(f"{CARD} [data-testid=baza-ligjore]").text
    assert "Ligji 06/L-081" in basis and "sipas kuptimit" in basis and "përmbledhje" in basis
    # prefilled with the suggestion while unconfirmed
    assert Select(app.find("#lloji-zgjedhur")).first_selected_option.text == INFO
    assert app.find("#lloji-afati").get_attribute("value") == "7"

    # --- 2. another type, edited days, confirmed ------------------------------------------------------------
    Select(app.find("#lloji-zgjedhur")).select_by_visible_text(GENERAL)
    assert app.find("#lloji-afati").get_attribute("value") == "45"  # the type's days
    app.find("#lloji-afati").clear()
    app.type("#lloji-afati", "40")
    app.find("[data-testid=konfirmo-llojin]").click()
    app.wait_text("Lloji dhe afati u konfirmuan.")
    assert "Konfirmuar nga Vjosa Selenium" in app.find(f"{CARD} [data-testid=konfirmuar-nga]").text
    assert app.driver.find_elements(By.CSS_SELECTOR, f"{CARD} [data-testid=pa-konfirmuar]") == []
    assert not app.find("[data-testid=konfirmo-llojin]").is_enabled()  # nothing left to confirm
    saved = case(kerkesa_id)
    assert (saved.lloji_parashtreses_id, saved.afati_dite, saved.lloji_konfirmuar_nga) == (
        type_id(GENERAL), 40, inspector["id"])
    app.logout()

    # --- 3. the register uses the confirmed deadline ---------------------------------------------------------
    app.login(seed_users["drejtor"]["email"], seed_users["drejtor"]["password"], expect_path="/drejtor")
    app.open("/evidenca/regjistri")
    row_css = f"[data-testid=evidenca-table] tr[data-id='kerkese-{kerkesa_id}']"
    app.wait(lambda d: d.find_elements(By.CSS_SELECTOR, row_css), "the case row")
    row = app.find(row_css)
    assert row.find_elements(By.CSS_SELECTOR, "td")[3].text.split("\n")[0] == "40"
    assert row.find_element(By.CSS_SELECTOR, "[data-testid=lloji]").text == GENERAL
    other = app.find(f"[data-testid=evidenca-table] tr[data-id='kerkese-{other_id}']")
    assert other.find_element(By.CSS_SELECTOR, "[data-testid=pa-konfirmuar]").text == "pa konfirmuar"
    app.logout()

    # --- 4. the admin writes a type's description ------------------------------------------------------------
    app.login(seed_users["admin"]["email"], seed_users["admin"]["password"], expect_path="/admin")
    app.open("/llojet-parashtreses")
    item = f"[data-testid=llojet] li[data-id='{type_id('Afat 60 ditë')}']"
    app.wait(lambda d: d.find_elements(By.CSS_SELECTOR, item), "the types")
    app.find(item).find_element(By.XPATH, ".//button[@aria-label='Ndrysho']").click()
    text = f"Lëndë me afat 60 ditë sipas ligjit të veçantë ({unique})."
    app.find("#l-pershkrimi").clear()
    app.type("#l-pershkrimi", text)
    app.find("[data-testid=lloji-form] button[type=submit]").click()
    app.wait_text("Ndryshimet u ruajtën.")
    with SessionLocal() as db:
        assert db.get(LlojParashtrese, type_id("Afat 60 ditë")).pershkrimi == text
