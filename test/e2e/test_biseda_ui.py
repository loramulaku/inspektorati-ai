"""Selenium (STEP 31): "Biseda e ekipit" in two browsers (real-time message, @mention, #VU chip
that opens the case, unread badge, edit / delete, pin, file, search, the phone layout), the admin's
"Përdorimi i Gemini sot" card and "Në pritje të analizës AI" (fake Gemini, see fake_ai_app.py)."""

import json
import urllib.request
import uuid
from datetime import date, timedelta
from urllib.parse import urlencode

from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from app.db.models import Kerkese, Pushim
from app.db.session import SessionLocal
from conftest import App, _new_driver

PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89" \
      b"\x00\x00\x00\rIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"


def tag():
    return uuid.uuid4().hex[:6]


def post_message(api, user, text):
    request = urllib.request.Request(api.base + "/biseda/mesazhet", data=urlencode({"teksti": text}).encode(),
                                     method="POST")
    request.add_header("Authorization", f"Bearer {api.token(user)}")
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read())


def read_all(api, user):
    assert api._call("POST", "/biseda/lexuar", {"id": 2_000_000_000}, token=api.token(user))[0] == 200


def open_chat(app, user, home):
    app.login(user["email"], user["password"], expect_path=home)
    app.find("[data-testid=sidebar] a[data-nav='/biseda']").click()
    app.wait_path("/biseda")
    app.wait(lambda d: d.find_element(By.CSS_SELECTOR, "[data-testid=connection]").get_attribute("data-live") == "true",
             "the chat socket never connected")


def message_with(app, text):
    xpath = f"//*[@data-testid='chat-message'][.//*[contains(normalize-space(), {json.dumps(text, ensure_ascii=False)})]]"
    return app.wait(lambda d: d.find_element(By.XPATH, xpath))


def hover_click(app, element, testid):
    ActionChains(app.driver).move_to_element(element).perform()
    element.find_element(By.CSS_SELECTOR, f"[data-testid={testid}]").click()


def test_a_message_with_a_mention_and_a_case_reaches_the_director_at_once(app, api, seed_users):
    kerkesa_id = api.create_kerkesa(f"Kanali i hapur në rrugën e shkollës ({tag()}).")
    with SessionLocal() as db:
        numri = db.get(Kerkese, kerkesa_id).numri_gjurmimit
    director = App(_new_driver(), app.base)
    try:
        open_chat(director, seed_users["drejtor"], "/drejtor")
        open_chat(app, seed_users["inspektor"], "/inspektor")

        # the inspector types "@Dr", picks Drita from the list, then the case number
        word = tag()
        composer = app.find("[data-testid=composer]")
        composer.send_keys("Përshëndetje @Dr")
        choice = app.find("[data-testid=mention-list]").find_element(
            By.XPATH, ".//button[.//*[normalize-space()='Drita Gashi']]")
        ActionChains(app.driver).move_to_element(choice).click().perform()
        composer.send_keys(f"shih #{numri} ({word})")
        assert composer.get_attribute("value") == f"Përshëndetje @Drita Gashi shih #{numri} ({word})"
        app.find("[data-testid=send]").click()

        # the director's browser shows it without a reload: the mention and the case chip
        shown = message_with(director, word)
        assert shown.find_element(By.CSS_SELECTOR, "[data-testid=mention]").text == "@Drita Gashi"
        chip = shown.find_element(By.CSS_SELECTOR, "[data-testid=case-chip]")
        assert chip.text == f"#{numri}"
        # the mention is a notification for Drita
        status, notes = api._call("GET", "/njoftimet", token=api.token(seed_users["drejtor"]))
        assert notes[0]["kodi"] == "biseda_permendje"
        chip.click()
        director.wait_path(f"/kerkesat/{kerkesa_id}/kategorizim")  # the case page, with its own permission
        director.wait_text(numri)
    finally:
        director.driver.quit()


def test_the_unread_badge_and_the_new_messages_separator(app, api, seed_users):
    director, inspector = seed_users["drejtor"], seed_users["inspektor"]
    read_all(api, director)
    word = tag()
    post_message(api, inspector, f"Raporti javor u dorëzua ({word})")
    app.login(director["email"], director["password"], expect_path="/drejtor")
    badge = app.find("[data-testid=sidebar] a[data-nav='/biseda'] [data-testid=chat-unread]")
    assert badge.text == "1"
    app.find("[data-testid=sidebar] a[data-nav='/biseda']").click()
    app.find("[data-testid=new-separator]")
    message_with(app, word)
    app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, "[data-testid=chat-unread]"), "the badge never cleared")
    assert app.find("[data-testid=chat]").find_elements(By.CSS_SELECTOR, "[data-testid=day-separator]")


def test_edit_and_delete_own_message_pin_by_the_director_file_and_search(app, api, seed_users, tmp_path):
    inspector, director = seed_users["inspektor"], seed_users["drejtor"]
    open_chat(app, inspector, "/inspektor")
    word = tag()
    app.type("[data-testid=composer]", f"Takim në orën 9 ({word})")
    app.find("[data-testid=send]").click()
    mine = message_with(app, word)
    assert not mine.find_elements(By.CSS_SELECTOR, "[data-testid=pin-message]")  # pinning is the director's

    hover_click(app, mine, "edit-message")
    box = app.find("[data-testid=edit-text]")
    box.clear()
    box.send_keys(f"Takim në orën 10 ({word})")
    app.find("[data-testid=save-edit]").click()
    app.wait(lambda d: message_with(app, f"orën 10 ({word})").find_elements(By.CSS_SELECTOR, "[data-testid=edited]"),
             "the edited message is not marked (ndryshuar)")

    gone = tag()
    app.type("[data-testid=composer]", f"Gabim ({gone})")
    app.find("[data-testid=send]").click()
    hover_click(app, message_with(app, gone), "delete-message")
    app.confirm()
    app.wait_text_gone(f"Gabim ({gone})")
    app.wait_text("Mesazhi u fshi")

    # a photo
    photo = tmp_path / "rruga.png"
    photo.write_bytes(PNG)
    app.find("[data-testid=file-input]").send_keys(str(photo))
    app.find("[data-testid=chosen-file]")
    app.find("[data-testid=send]").click()
    app.find("[data-testid=chat-photo] img")

    # search finds the edited message and shows it
    app.find("[data-testid=open-search]").click()
    app.type("[data-testid=search-input]", f"orën 10 ({word}")
    app.find("[data-testid=search-result]").click()

    # the director pins it: an announcement on top, for everybody
    app.driver.delete_all_cookies()
    app.driver.execute_script("window.localStorage.clear()")
    open_chat(app, director, "/drejtor")
    hover_click(app, message_with(app, f"orën 10 ({word})"), "pin-message")
    pinned = app.find("[data-testid=pinned] [data-testid=pinned-item]")
    assert word in pinned.text


def test_the_chat_on_a_phone_and_the_leave_badge(app, api, seed_users):
    away = api.create_user("inspektor", emri=f"Pushimi{tag()}")
    with SessionLocal() as db:
        db.add(Pushim(inspektori_id=away["id"], lloji="vjetor", data_fillimit=date.today(),
                      data_parashikuar_kthimit=date.today() + timedelta(days=5)))
        db.commit()
    open_chat(app, seed_users["inspektor"], "/inspektor")  # the sidebar link, then the phone size
    app.driver.set_window_size(390, 844)
    assert app.find("[data-testid=composer]").is_displayed()
    app.find("[data-testid=open-members]").click()
    # the drawer (the desktop panel is hidden on a phone)
    members = app.wait(lambda d: next((e for e in d.find_elements(By.CSS_SELECTOR, "[data-testid=chat-members]")
                                       if e.is_displayed()), None), "members drawer")
    app.wait(lambda d: "Drita Gashi" in members.text, "members drawer")
    online = members.find_element(By.XPATH, ".//*[@data-testid='member'][.//*[normalize-space()='Agim Berisha']]")
    online.find_element(By.CSS_SELECTOR, "[data-testid=online]")  # this very browser is connected
    on_leave = members.find_element(By.XPATH, f".//*[@data-testid='member'][@data-id='{away['id']}']")
    assert on_leave.find_element(By.CSS_SELECTOR, "[data-testid=leave-badge]").text == "në pushim"
    assert not online.find_elements(By.CSS_SELECTOR, "[data-testid=leave-badge]")


def test_admin_sees_the_gemini_usage_card_and_no_chat(app, seed_users):
    admin = seed_users["admin"]
    app.login(admin["email"], admin["password"], expect_path="/admin")
    card = app.find("[data-testid=ai-usage]")
    assert "Përdorimi i Gemini sot" in card.text
    assert " nga 20 kërkesa" in card.find_element(By.CSS_SELECTOR, "[data-testid=ai-usage-used]").text
    assert card.find_element(By.CSS_SELECTOR, "[data-testid=ai-usage-reset]").text.startswith("Kuota rifillon më ")
    for testid in ("ai-usage-kategorizim", "ai-usage-raport", "ai-usage-tjeter", "ai-usage-cache", "ai-usage-pending"):
        card.find_element(By.CSS_SELECTOR, f"[data-testid={testid}]")
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=sidebar] a[data-nav='/biseda']")
    app.open("/biseda")
    app.wait(lambda d: "/biseda" not in d.current_url, "the admin was let into the chat")


def test_a_complaint_waiting_for_the_budget_is_marked_on_the_case_and_in_the_queue(app, api, seed_users):
    kerkesa_id = api.create_kerkesa(f"PRET-AI: drita e rrugës nuk punon ({tag()}).")
    inspector = seed_users["inspektor"]
    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
    app.open(f"/kerkesat/{kerkesa_id}/kategorizim")
    app.click_text("Analizo me AI", "button")
    app.wait_text("Në pritje të analizës AI")
    app.wait_text("analizohet automatikisht pas rifillimit të kuotës")

    app.driver.delete_all_cookies()
    app.driver.execute_script("window.localStorage.clear()")
    director = seed_users["drejtor"]
    app.login(director["email"], director["password"], expect_path="/drejtor")
    app.open("/drejtor/caktimi")
    item = app.find(f"[data-testid=kerkesa-caktim][data-id='{kerkesa_id}']")
    assert "Në pritje të analizës AI" in item.text and "AI dështoi" not in item.text


# --- STEP 34: the chat fills the visible height; only the message list scrolls ------------------

LAYOUT = """
const list = document.querySelector('[data-testid=chat-list]')
const composer = document.querySelector('[data-testid=composer]')
const box = (el) => el.getBoundingClientRect()
const messages = [...list.querySelectorAll('[data-testid=chat-message]')]
const separator = list.querySelector('[data-testid=new-separator]')
const inList = (el) => !!el && box(el).top >= box(list).top - 1 && box(el).bottom <= box(list).bottom + 1
return {
  page: document.scrollingElement.scrollHeight, viewport: window.innerHeight,
  composerBottom: Math.round(box(composer).bottom), listScrolls: list.scrollHeight > list.clientHeight + 10,
  lastVisible: inList(messages[messages.length - 1]), separatorVisible: inList(separator),
  separatorTop: separator ? Math.round(box(separator).top - box(list).top) : null,
}
"""


def post_many(api, user, count, word):
    token = api.token(user)
    for index in range(count):
        request = urllib.request.Request(api.base + "/biseda/mesazhet", method="POST",
                                         data=urlencode({"teksti": f"Mesazhi {index + 1} i provës ({word})"}).encode())
        request.add_header("Authorization", f"Bearer {token}")
        urllib.request.urlopen(request, timeout=10).close()


def viewport(app, width, height):
    app.driver.execute_cdp_cmd("Emulation.setDeviceMetricsOverride",
                               {"width": width, "height": height, "deviceScaleFactor": 1, "mobile": width < 600})


def layout(app):
    message_with(app, "Mesazhi")
    return app.driver.execute_script(LAYOUT)


def test_the_chat_fits_the_screen_and_opens_on_the_newest_message(app, api, seed_users):
    director, inspector = seed_users["drejtor"], seed_users["inspektor"]
    word = tag()
    post_many(api, inspector, 30, word)
    read_all(api, director)  # nothing unread: the newest messages are shown
    viewport(app, 1366, 768)
    open_chat(app, director, "/drejtor")
    message_with(app, f"Mesazhi 30 i provës ({word})")
    shown = layout(app)
    assert shown["page"] == shown["viewport"]  # the page itself does not scroll
    assert shown["composerBottom"] <= shown["viewport"]  # the input is on screen
    assert shown["listScrolls"] and shown["lastVisible"]  # only the list scrolls; it opens at the bottom


def test_many_unread_messages_open_at_the_new_messages_separator(app, api, seed_users):
    director, inspector = seed_users["drejtor"], seed_users["inspektor"]
    read_all(api, director)
    word = tag()
    post_many(api, inspector, 30, word)  # more than fit on the screen
    viewport(app, 1366, 768)
    open_chat(app, director, "/drejtor")
    shown = layout(app)
    assert shown["page"] == shown["viewport"]
    assert shown["separatorVisible"] and shown["separatorTop"] < 40  # "Mesazhet e reja" at the top
    assert not shown["lastVisible"]  # the first unread message is read first


def test_the_chat_on_a_phone_keeps_the_input_above_the_keyboard(app, api, seed_users):
    director, inspector = seed_users["drejtor"], seed_users["inspektor"]
    word = tag()
    post_many(api, inspector, 20, word)
    read_all(api, director)
    open_chat(app, director, "/drejtor")  # the sidebar link, then the phone size (the chat opens again)
    viewport(app, 390, 844)
    app.driver.refresh()
    app.wait(lambda d: d.find_element(By.CSS_SELECTOR, "[data-testid=connection]").get_attribute("data-live") == "true",
             "the chat socket never connected")
    shown = layout(app)
    assert shown["page"] == shown["viewport"] and shown["composerBottom"] <= 844 and shown["lastVisible"]

    app.find("[data-testid=composer]").click()
    viewport(app, 390, 480)  # the on-screen keyboard takes the lower part of the screen
    app.wait(lambda d: d.execute_script(LAYOUT)["composerBottom"] <= 480, "the input stayed under the keyboard")
    shown = app.driver.execute_script(LAYOUT)
    assert shown["page"] <= 480
