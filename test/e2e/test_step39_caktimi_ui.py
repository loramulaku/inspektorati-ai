"""Selenium tests (STEP 39): "Caktimi i kërkesave" — a case moves between the five tabs at once, the counts
follow without a reload (also in a second director's browser), and the search works on every tab.

Before STEP 39 "Të caktuarat" listed only status "caktuar" (a case vanished once its procesverbal was
confirmed) and a case with a cancellation request was in two tabs at once.
"""

import time
import uuid
from datetime import date, timedelta
from urllib.parse import parse_qs, urlparse

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from sqlalchemy import select

from app.db.models import Kerkese, Njoftim, Perdorues
from app.db.session import SessionLocal
from conftest import App, _new_driver


def tag():
    return uuid.uuid4().hex[:6]


def user_id(email):
    with SessionLocal() as db:
        return db.scalar(select(Perdorues.id).where(Perdorues.email == email))


def case(kerkesa_id):
    with SessionLocal() as db:
        return db.get(Kerkese, kerkesa_id)


def count(app, tab):
    return int(app.find(f"[data-testid=numri-{tab}]").text)


def open_page(app, seed_users, query=""):
    director = seed_users["drejtor"]
    app.login(director["email"], director["password"], expect_path="/drejtor")
    app.open(f"/drejtor/caktimi{query}")
    app.wait(lambda d: d.find_element(By.CSS_SELECTOR, "[data-testid=numri-waiting]").text.isdigit(), "counts never came")


def tab(app, name):
    app.find(f"[role=tab][data-tab='{name}']").click()
    app.wait(lambda d: d.find_element(By.CSS_SELECTOR, f"[role=tab][data-tab='{name}']").get_attribute("aria-selected") == "true")


def card_in(app, kind, kerkesa_id, present=True):
    css = f"[data-testid={kind}][data-id='{kerkesa_id}']"
    if present:
        return app.find(css)
    app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, css), f"{css} is still listed")
    return None


def dialog_submit(app, text=""):
    dialog = app.find("[data-testid=dialog]")
    if text:
        dialog.find_element(By.CSS_SELECTOR, "#arsyeja").send_keys(text)
    dialog.find_element(By.CSS_SELECTOR, "button[type=submit]").click()


def query_of(app):
    return parse_qs(urlparse(app.driver.current_url).query)


def test_an_assigned_case_moves_to_te_caktuarat_at_once_and_in_a_second_browser(app, api, seed_users):
    kerkesa_id = api.create_kerkesa(f"Mbeturina pranë shkollës (rasti {tag()}).")
    inspector = seed_users["inspektor"]
    open_page(app, seed_users)
    other = App(_new_driver(), app.base)
    try:
        open_page(other, seed_users, "?tab=assigned")
        waiting, assigned = count(app, "waiting"), count(app, "assigned")
        assert count(other, "assigned") == assigned

        box = card_in(app, "kerkesa-caktim", kerkesa_id)
        box.find_element(By.XPATH, ".//button[normalize-space()='Zgjidh tjetër']").click()
        picker = box.find_element(By.CSS_SELECTOR, "[data-testid=zgjidh-tjeter]")
        picker.find_element(By.CSS_SELECTOR, f"input[value='{user_id(inspector['email'])}']").click()
        picker.find_element(By.XPATH, ".//button[normalize-space()='Cakto']").click()

        # it leaves the waiting list and the counts change, without a reload
        card_in(app, "kerkesa-caktim", kerkesa_id, present=False)
        app.wait(lambda d: count(app, "waiting") == waiting - 1 and count(app, "assigned") == assigned + 1,
                 "the counts did not follow")
        tab(app, "assigned")
        row = card_in(app, "rast-caktuar", kerkesa_id)
        assert inspector["emri"] in row.find_element(By.CSS_SELECTOR, "[data-testid=inspektori]").text
        assert "Caktuar më" in row.find_element(By.CSS_SELECTOR, "[data-testid=caktuar-me]").text
        assert "Afati:" in row.find_element(By.CSS_SELECTOR, "[data-testid=afati]").text

        # the other director's browser shows it within seconds, with no reload
        other.wait(lambda d: d.find_elements(By.CSS_SELECTOR, f"[data-testid=rast-caktuar][data-id='{kerkesa_id}']"),
                   "the second browser never showed the case")
        other.wait(lambda d: count(other, "assigned") == assigned + 1, "the second browser's count did not follow")

        # "Kthe në pritje": back to the waiting tab, in both browsers
        row.find_element(By.CSS_SELECTOR, "[data-testid=kthe-ne-pritje]").click()
        dialog_submit(app, "Caktim i gabuar")
        app.wait_text(f"Kërkesa {case(kerkesa_id).numri_gjurmimit} u kthye në pritje.")
        card_in(app, "rast-caktuar", kerkesa_id, present=False)
        other.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, f"[data-testid=rast-caktuar][data-id='{kerkesa_id}']"),
                   "the second browser kept the case")
        tab(app, "waiting")
        card_in(app, "kerkesa-caktim", kerkesa_id)
        assert case(kerkesa_id).status == "per_caktim" and case(kerkesa_id).inspektori_id is None
    finally:
        other.driver.quit()


def requested_case(api, seed_users, reason):
    kerkesa_id = api.create_kerkesa(f"Ndriçimi nuk punon (rasti {tag()}).")
    api.assign(kerkesa_id, seed_users, inspector_id=user_id(seed_users["inspektor"]["email"]))
    status, body = api._call("POST", f"/kerkesa/{kerkesa_id}/kerko-anulim", {"arsyeja": reason},
                             token=api.token(seed_users["inspektor"]))
    assert status == 200, body
    return kerkesa_id


def test_approving_and_refusing_cancellation_requests(app, api, seed_users):
    approved = requested_case(api, seed_users, f"Dublikatë {tag()}")
    refused = requested_case(api, seed_users, f"E zgjidhur {tag()}")
    open_page(app, seed_users, "?tab=requests")
    requests, assigned, cancelled = count(app, "requests"), count(app, "assigned"), count(app, "cancelled")

    # listed with the case, the inspector, the reason and the date; only in this tab
    row = card_in(app, "rast-caktuar", approved)
    badge = row.find_element(By.CSS_SELECTOR, "[data-testid=anulim-kerkuar]")
    assert "Dublikatë" in badge.text and seed_users["inspektor"]["emri"] in badge.text and "Kërkuar nga" in badge.text
    assert case(approved).numri_gjurmimit in row.text

    # approve → cancelled, shown as such
    row.find_element(By.XPATH, ".//button[normalize-space()='Konfirmo anulimin']").click()
    app.confirm()
    card_in(app, "rast-caktuar", approved, present=False)
    app.wait(lambda d: count(app, "requests") == requests - 1 and count(app, "cancelled") == cancelled + 1)
    assert case(approved).status == "anuluar"

    # refuse → back in "Të caktuarat" with the inspector, who is notified
    row = card_in(app, "rast-caktuar", refused)
    row.find_element(By.XPATH, ".//button[normalize-space()='Refuzo']").click()
    dialog_submit(app, "Vazhdoni inspektimin")
    card_in(app, "rast-caktuar", refused, present=False)
    app.wait(lambda d: count(app, "requests") == requests - 2 and count(app, "assigned") == assigned + 1)

    tab(app, "cancelled")
    gone = card_in(app, "rast-mbyllur", approved)
    assert "Anuluar" in gone.text and "Dublikatë" in gone.find_element(By.CSS_SELECTOR, "[data-testid=anulimi]").text
    tab(app, "assigned")
    kept = card_in(app, "rast-caktuar", refused)
    assert seed_users["inspektor"]["emri"] in kept.find_element(By.CSS_SELECTOR, "[data-testid=inspektori]").text
    assert case(refused).status == "caktuar" and case(refused).anulim_kerkuar_nga is None
    with SessionLocal() as db:
        note = db.scalars(select(Njoftim).where(Njoftim.kerkesa_id == refused).order_by(Njoftim.id.desc())).first()
    assert (note.kodi, note.shenim) == ("anulim_refuzuar", "Vazhdoni inspektimin")


def test_the_search_on_every_tab_keeps_its_text_in_the_url(app, api, seed_users):
    word = tag()
    street = f"Rruga Çarshisë {word}"
    waiting = api.create_kerkesa(f"Ujërat e zeza rrjedhin (rasti {word}).", lokacioni=street)
    assigned = api.create_kerkesa(f"Ujërat e zeza rrjedhin përsëri (rasti {word}).", lokacioni=street)
    api.assign(assigned, seed_users, inspector_id=user_id(seed_users["inspektor"]["email"]))
    open_page(app, seed_users)

    box = app.find("[data-testid=kerko]")
    box.send_keys(f"carshise {word}")  # ç typed as c
    app.wait(lambda d: query_of(app).get("q") == [f"carshise {word}"], "the search never reached the URL")
    app.wait(lambda d: [c.get_attribute("data-id") for c in d.find_elements(By.CSS_SELECTOR, "[data-testid=kerkesa-caktim]")]
             == [str(waiting)], "the waiting tab did not filter")
    app.wait(lambda d: count(app, "waiting") == 1 and count(app, "assigned") == 1 and count(app, "requests") == 0)

    # another tab keeps the search; the list is filtered there too
    tab(app, "assigned")
    assert query_of(app) == {"tab": ["assigned"], "q": [f"carshise {word}"]}
    app.wait(lambda d: [c.get_attribute("data-id") for c in d.find_elements(By.CSS_SELECTOR, "[data-testid=rast-caktuar]")]
             == [str(assigned)], "the assigned tab did not filter")
    # by the inspector's name, in capitals
    box = app.find("[data-testid=kerko]")
    box.send_keys(Keys.CONTROL, "a")
    box.send_keys(f"{word} {seed_users['inspektor']['mbiemri'].upper()}")
    app.wait(lambda d: count(app, "assigned") == 1 and count(app, "waiting") == 0)

    # the requests tab: nothing → the "no results" state, with a clear button
    tab(app, "requests")
    empty = app.find("[data-testid=pa-rezultate]")
    assert "Asnjë rast nuk përputhet" in empty.text

    # a reload keeps it (the URL)
    app.driver.refresh()
    app.wait(lambda d: d.find_element(By.CSS_SELECTOR, "[data-testid=kerko]").get_attribute("value").startswith(word))
    # × clears it: the full lists again, q leaves the URL
    app.find("[data-testid=kerko-pastro]").click()
    app.wait(lambda d: "q" not in query_of(app), "q stayed in the URL")
    app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, "[data-testid=pa-rezultate]"))
    assert query_of(app) == {"tab": ["requests"]}
    tab(app, "waiting")
    app.wait(lambda d: count(app, "waiting") >= 1 and d.find_elements(By.CSS_SELECTOR, f"[data-testid=kerkesa-caktim][data-id='{waiting}']"))


def test_a_case_whose_inspector_is_on_leave_waits_for_another(app, api, seed_users):
    inspector = api.create_user("inspektor", emri="Pushuesi")
    kerkesa_id = api.create_kerkesa(f"Gropë në rrugë (rasti {tag()}).")
    api.assign(kerkesa_id, seed_users, inspector_id=inspector["id"])
    status, body = api._call("POST", f"/inspektore/{inspector['id']}/pushim", {
        "lloji": "vjetor", "data_fillimit": date.today().isoformat(),
        "data_parashikuar_kthimit": (date.today() + timedelta(days=5)).isoformat()}, token=api.token(seed_users["drejtor"]))
    assert status == 201, body
    try:
        open_page(app, seed_users)
        box = card_in(app, "kerkesa-caktim", kerkesa_id)
        assert "Pushuesi Selenium është në pushim sot" in box.find_element(By.CSS_SELECTOR, "[data-testid=ne-pushim]").text
        box.find_element(By.XPATH, ".//button[normalize-space()='Konfirmo']").click()
        card_in(app, "kerkesa-caktim", kerkesa_id, present=False)
        row = case(kerkesa_id)
        assert row.status == "caktuar" and row.inspektori_id not in (None, inspector["id"])
    finally:  # back at work: the other tests' rotation stays as it was
        api._call("PATCH", f"/pushim/{body['id']}/kthim", {"data_reale_kthimit": date.today().isoformat()},
                  token=api.token(seed_users["drejtor"]))


def test_a_tab_clicked_while_the_search_waits_for_the_typing_to_pause_is_kept(app, api, seed_users):
    """STEP 42 (found on the real setup): the search box searched 300 ms after the last key with the page's handler
    of THAT moment, which still knew the old tab; a tab clicked within the pause jumped back to the old one."""
    word = tag()
    waiting_id = api.create_kerkesa(f"Ndriçimi i rrugës nuk punon (rasti {word}).", lokacioni=f"Rruga Ylli {word}")
    open_page(app, seed_users, "?tab=assigned")
    for target in ("waiting", "requests", "cancelled", "closed", "assigned"):
        box = app.find("[data-testid=kerko]")
        box.send_keys(Keys.CONTROL, "a")
        box.send_keys(f"ylli {word} {target}")
        app.find(f"[role=tab][data-tab='{target}']").click()  # at once: within the pause
        time.sleep(0.8)  # the pause is over: the search went out
        assert app.find(f"[role=tab][data-tab='{target}']").get_attribute("aria-selected") == "true", target
        assert query_of(app) == {"tab": [target], "q": [f"ylli {word} {target}"]}, query_of(app)
    # and the search itself still works on the tab it ended on
    box = app.find("[data-testid=kerko]")
    box.send_keys(Keys.CONTROL, "a")
    box.send_keys(f"ylli {word}")
    tab(app, "waiting")
    app.wait(lambda d: [c.get_attribute("data-id") for c in d.find_elements(By.CSS_SELECTOR, "[data-testid=kerkesa-caktim]")]
             == [str(waiting_id)], "the waiting tab did not filter")
