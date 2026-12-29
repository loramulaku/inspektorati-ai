"""STEP 42 — the UI and flow fixes, one test per item, on the tests' own stack (never the real database):

1. the citizen portal's header has the submission page's dark colour on every public page, the active link marked;
2. the director's request lists are newest first in every tab (also searched), and "Hap kërkesën" is a button;
3. "Shto inspektor në ekip" can be left with "Anulo", Esc or a click outside: nothing saved, nothing changed;
4. /evidenca has a button to the latest summary table;
5. /raporti prints cleanly ("Printo"): no menu or buttons, a header with the Komuna and the period, page numbers;
6. the leave calendar never scrolls the page, draws every leave that fits and "+N të tjerë" only when one does not;
7. the inspector (and the director) see the complaint's uploaded photos: thumbnails, the full viewer, download;
8. the "Lloji dhe miratimi" box: cards, the suggestion and its reason, a status badge, one save, read-only for the director;
9. the decisions are the inspector's: "Gjenero vendim" after the procesverbal; the director only views, and the API
   refuses the director's writes; the old decision address leads the director to the read-only view.
"""

import base64
import time
import urllib.request
import uuid
from datetime import date, timedelta
from io import BytesIO

from pypdf import PdfReader
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from sqlalchemy import select

from app.db.models import KerkesaInspektor, Kerkese, VendimGjobe
from app.db.session import SessionLocal
from leave_calendar import CALENDAR, add_leave, open_calendar
from step42_data import create_kerkesa_with_files, make_files, many_on_leave
from test_step39_vendim_ui import catch_downloads
from test_step40_flow_ui import create_decision_from_list
from test_vendim_gjobe_ui import confirmed_procesverbal

NAVY = "rgb(11, 17, 32)"  # --color-civic-night, the landing / submission page's bar


def tag():
    return uuid.uuid4().hex[:6]


def login(app, user, panel):
    app.login(user["email"], user["password"], expect_path=panel)


def css(app, element, prop):
    return app.driver.execute_script("return getComputedStyle(arguments[0])[arguments[1]]", element, prop)


def contrast(app, element, background):
    """The WCAG contrast of the element's text colour on `background` (the browser turns any colour — oklch too —
    into sRGB on a canvas)."""
    return app.driver.execute_script("""
        const rgb = (colour) => { const c = document.createElement('canvas').getContext('2d');
          c.fillStyle = colour; c.fillRect(0, 0, 1, 1); return [...c.getImageData(0, 0, 1, 1).data].slice(0, 3) };
        const lum = ([r, g, b]) => [r, g, b].map((v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4 })
          .reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0);
        const [a, b] = [lum(rgb(getComputedStyle(arguments[0]).color)), lum(rgb(arguments[1]))];
        return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);""", element, background)


def page_scrolls(app):
    return app.driver.execute_script(
        "const s = document.scrollingElement; return s.scrollHeight > window.innerHeight + 1")


def team_of(kerkesa_id):
    with SessionLocal() as db:
        return sorted(db.execute(select(KerkesaInspektor.inspektori_id, KerkesaInspektor.aktiv)
                                 .where(KerkesaInspektor.kerkesa_id == kerkesa_id)).all())


# --- 1. the citizen portal's header ------------------------------------------------------------------------------

def test_the_portal_header_is_the_dark_bar_on_every_public_page(app, api):
    with SessionLocal() as db:
        numri = db.scalar(select(Kerkese.numri_gjurmimit).where(Kerkese.id == api.create_kerkesa(f"Ndriçimi mungon ({tag()}).")))
    for path, active in [("/kerkese", "/kerkese"), ("/gjurmo", "/gjurmo"), (f"/gjurmo?numri={numri}", "/gjurmo")]:
        app.open(path)
        bar = app.find("[data-testid=portal-bar]")
        assert css(app, bar, "backgroundColor") == NAVY, path
        links = app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=portal-link]")
        assert [link.get_attribute("aria-current") for link in links].count("page") == 1, path
        current = next(link for link in links if link.get_attribute("aria-current") == "page")
        assert current.get_attribute("href").split("?")[0].endswith(active), path
        # readable on the navy: the brand and every link are light, the active one blue and underlined
        brand = [e for e in app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=portal-bar] a:first-child div > span")
                 if e.is_displayed()]
        assert brand and brand[0].text == "Komuna e Vushtrrisë"
        for element in [*links, *brand]:
            assert contrast(app, element, NAVY) >= 4.5, (path, element.text)
        assert css(app, current, "borderBottomColor") != css(app, links[0 if links[0] != current else 1], "borderBottomColor")

    # a phone: one line, nothing cut off or wrapped out of the bar
    app.viewport(390, 844)
    app.open("/kerkese")
    bar = app.find("[data-testid=portal-bar]")
    assert css(app, bar, "backgroundColor") == NAVY
    assert app.driver.execute_script("return document.scrollingElement.scrollWidth <= window.innerWidth")
    for link in app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=portal-link]"):
        assert link.is_displayed() and link.rect["x"] + link.rect["width"] <= 390
    app.viewport()


# --- 2. the director's request lists ----------------------------------------------------------------------------

def test_every_list_of_the_director_is_newest_first_and_hap_kerkesen_is_a_button(app, api, seed_users):
    word = tag()
    waiting = [api.create_kerkesa(f"Kanali i bllokuar (rasti {word} nr {n}).", lokacioni=f"Rruga {word}") for n in range(3)]
    assigned = [api.create_kerkesa(f"Ndotje e lumit (rasti {word} nr {n}).", lokacioni=f"Rruga {word}") for n in range(3)]
    for kerkesa_id in reversed(assigned):  # assigned in the other order: the list still goes by the submission
        api.assign(kerkesa_id, seed_users, inspector_id=None)
    login(app, seed_users["drejtor"], "/drejtor")

    def ids(kind):
        return [int(e.get_attribute("data-id")) for e in app.driver.find_elements(By.CSS_SELECTOR, f"[data-testid={kind}]")]

    app.open("/drejtor/caktimi?tab=waiting")
    app.wait(lambda d: ids("kerkesa-caktim")[:3] == waiting[::-1], "the waiting tab is not newest first")
    app.open("/drejtor/caktimi?tab=assigned")
    app.wait(lambda d: ids("rast-caktuar")[:3] == assigned[::-1], "the assigned tab is not newest first")
    # searched: still newest first
    app.open(f"/drejtor/caktimi?tab=assigned&q={word}")
    app.wait(lambda d: ids("rast-caktuar") == assigned[::-1], "the searched list is not newest first")
    app.open(f"/drejtor/caktimi?tab=waiting&q={word}")
    app.wait(lambda d: ids("kerkesa-caktim") == waiting[::-1], "the searched waiting list is not newest first")

    # "Hap kërkesën": a primary button with an icon and a label, the same place on every card, by keyboard too
    buttons = app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=kerkesa-caktim] [data-testid=hap-kerkesen]")
    assert len(buttons) == 3
    for button in buttons:
        assert button.text == "Hap kërkesën" and button.find_element(By.TAG_NAME, "svg").is_displayed()
        assert css(app, button, "backgroundColor") not in ("rgba(0, 0, 0, 0)", "transparent")
        assert button.size["height"] >= 30
    cards = app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=kerkesa-caktim]")
    rights = {round(c.rect["x"] + c.rect["width"] - b.rect["x"] - b.rect["width"]) for c, b in zip(cards, buttons)}
    assert len(rights) == 1  # the same distance from the card's right edge
    first = buttons[0]
    with SessionLocal() as db:
        numri = db.get(Kerkese, waiting[-1]).numri_gjurmimit
    assert first.get_attribute("aria-label") == f"Hap kërkesën {numri}"  # names the request it opens
    app.driver.execute_script("arguments[0].focus()", first)
    first.send_keys(Keys.ENTER)
    app.wait_path(f"/kerkesat/{waiting[-1]}/kategorizim")


# --- 3. "Shto inspektor në ekip" — going back ---------------------------------------------------------------------

def test_shto_inspektor_closes_with_anulo_esc_or_outside_and_changes_nothing(app, api, seed_users):
    kerkesa_id = api.create_kerkesa(f"Mbeturina pranë stacionit (rasti {tag()}).")
    api.create_user("inspektor", emri="Liri")  # a free inspector to choose from
    api.assign(kerkesa_id, seed_users)
    team = team_of(kerkesa_id)
    login(app, seed_users["drejtor"], "/drejtor")
    app.open("/drejtor/caktimi?tab=assigned")
    card = app.find(f"[data-testid=rast-caktuar][data-id='{kerkesa_id}']")
    before = card.find_element(By.CSS_SELECTOR, "[data-testid=ekipi]").text

    def open_dialog():
        card.find_element(By.CSS_SELECTOR, "[data-testid=shto-ne-ekip]").click()
        dialog = app.find("[data-testid=shto-ne-ekip-dialog]")
        assert dialog.get_attribute("role") == "dialog" and "Anulo" in dialog.text
        # the focus is on the first inspector to choose, not on the ×
        app.wait(lambda d: d.switch_to.active_element.get_attribute("type") == "radio", "the focus is not on the first choice")
        # a choice made, then left: it must not be saved
        dialog.find_element(By.CSS_SELECTOR, "input[type=radio], input[type=checkbox]").click()
        return dialog

    def closed():
        app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, "[data-testid=shto-ne-ekip-dialog]"), "the dialog stayed open")
        assert card.find_element(By.CSS_SELECTOR, "[data-testid=ekipi]").text == before
        assert card.find_element(By.CSS_SELECTOR, "[data-testid=shto-ne-ekip]").is_displayed()
        assert team_of(kerkesa_id) == team

    open_dialog().find_element(By.CSS_SELECTOR, "[data-testid=anulo-zgjedhjen]").click()
    closed()
    open_dialog()
    app.driver.switch_to.active_element.send_keys(Keys.ESCAPE)
    closed()
    assert app.driver.switch_to.active_element.get_attribute("data-testid") == "shto-ne-ekip"  # the focus goes back
    open_dialog()
    backdrop = app.find("[data-testid=shto-ne-ekip-dialog-sfondi]")
    app.driver.execute_script(
        "const r = arguments[0].getBoundingClientRect();"
        "arguments[0].dispatchEvent(new MouseEvent('mousedown', {bubbles: true, clientX: r.left + 5, clientY: r.top + 5}));"
        "arguments[0].dispatchEvent(new MouseEvent('click', {bubbles: true, clientX: r.left + 5, clientY: r.top + 5}));", backdrop)
    closed()
    open_dialog().find_element(By.CSS_SELECTOR, "[data-testid=modal-mbyll]").click()
    closed()
    assert "u shtua" not in app.text()


# --- 4. /evidenca → the latest summary table ---------------------------------------------------------------------

def test_evidenca_has_a_button_to_the_latest_summary_table(app, seed_users):
    login(app, seed_users["drejtor"], "/drejtor")
    app.driver.set_window_size(1366, 768)
    app.open("/evidenca")
    button = app.find("[data-testid=te-permbledhja]")
    assert button.is_displayed() and button.find_element(By.TAG_NAME, "svg")
    assert css(app, button, "borderTopWidth") == "2px"  # outlined
    summary = app.find("#tabela-permbledhese")
    assert summary.rect["y"] > 768  # below the register, out of view
    button.click()
    app.wait(lambda d: 0 <= d.execute_script("return arguments[0].getBoundingClientRect().top", summary) < 300,
             "the summary did not come into view")
    assert app.driver.switch_to.active_element == summary
    assert app.driver.current_url.endswith("#tabela-permbledhese")
    # the address with the anchor opens straight at it
    app.open("/evidenca#tabela-permbledhese")
    summary = app.find("#tabela-permbledhese")
    app.wait(lambda d: 0 <= d.execute_script("return arguments[0].getBoundingClientRect().top", summary) < 300,
             "the anchor did not open at the summary")


def test_a_table_that_scrolls_sideways_is_reachable_by_keyboard_only_then(app, seed_users):
    """ScrollX (found by the full run's accessibility check on a six-month report): the frame of a small table is
    a named, focusable region while it scrolls (a phone), and no extra tab stop while it fits."""
    login(app, seed_users["drejtor"], "/drejtor")
    for width, scrolls in ((1366, False), (390, True)):
        app.viewport(width, 844)
        app.open("/evidenca")
        frame = app.find("[data-testid=evidenca-buckets]").find_element(By.XPATH, "..")
        app.wait(lambda d: (frame.get_attribute("tabindex") == "0") == scrolls, f"{width}px: the frame's tab stop")
        if scrolls:
            assert frame.get_attribute("role") == "region" and frame.get_attribute("aria-label") == "Sipas afatit"
            app.driver.execute_script("arguments[0].focus()", frame)
            frame.send_keys(Keys.ARROW_RIGHT)
            app.wait(lambda d: d.execute_script("return arguments[0].scrollLeft", frame) > 0, "the arrow key did not scroll it")
        else:
            assert frame.get_attribute("role") is None
    app.viewport()


# --- 5. /raporti → Printo ----------------------------------------------------------------------------------------

def test_raporti_prints_cleanly(app, seed_users):
    login(app, seed_users["drejtor"], "/drejtor")
    app.open("/raporti")
    button = app.find("[data-testid=printo-raportin]")
    assert button.text == "Printo" and css(app, button, "borderTopWidth") == "2px"
    app.driver.execute_script("window.__printed = 0; window.print = () => { window.__printed += 1 }")
    button.click()
    assert app.driver.execute_script("return window.__printed") == 1

    pdf = PdfReader(BytesIO(base64.b64decode(app.driver.execute_cdp_cmd(
        "Page.printToPDF", {"printBackground": True, "preferCSSPageSize": True})["data"])))
    text = " ".join(" ".join(page.extract_text().split()) for page in pdf.pages)
    assert "Komuna e Vushtrrisë" in text and "Inspektorati" in text
    assert "Periudha:" in text and "Drejtoria për Inspektime" in text
    assert f"Faqja 1 / {len(pdf.pages)}" in text
    assert date.today().strftime("%d.%m.%Y") in text
    for hidden in ("Printo", "Caktimi i kërkesave", "Kalendari i pushimeve"):  # no buttons, no menu
        assert hidden not in text, hidden
    width = float(pdf.pages[0].mediabox.width)
    assert 590 < width < 600  # A4 portrait


# --- 6. the leave calendar ---------------------------------------------------------------------------------------

def test_the_calendar_fills_the_page_and_shows_every_leave_that_fits(app, api, seed_users):
    today = date.today()
    away = many_on_leave(api, count=8, start=today)
    # a quiet week far ahead: three leaves only, all of them fit
    later = today + timedelta(days=210)
    later -= timedelta(days=later.weekday())
    few = [add_leave(api.create_user("inspektor", emri=f"Pak{n}")["id"], later, later + timedelta(days=3),
                     lloji=("vjetor", "mjekesor", "tjeter")[n]) for n in range(3)]
    login(app, seed_users["drejtor"], "/drejtor")

    for width, height in ((1366, 768), (1920, 1080)):
        app.viewport(width, height)
        open_calendar(app)
        assert not page_scrolls(app), (width, height)
        frame = app.find("[data-row]")
        assert int(frame.get_attribute("data-row")) >= (85 if height == 768 else 140)  # the weeks share the height
        week = app.find(f"[data-testid=java][data-from='{(today - timedelta(days=today.weekday())).isoformat()}']")
        lanes = int(week.get_attribute("data-lanes"))
        bars = week.find_elements(By.CSS_SELECTOR, "[data-testid=pushim-bar]")
        more = app.driver.find_elements(By.CSS_SELECTOR, f"[data-testid=me-shume][data-date='{today.isoformat()}']")
        assert more, f"8 leaves fit a week at {width}×{height}?"
        assert more[0].text.startswith("+") and "të tjerë" in more[0].text
        assert lanes >= (2 if height == 768 else 4) and len(bars) >= lanes - 1
        # every bar says who, which leave and until when
        label = bars[0].get_attribute("aria-label")
        assert " · " in label and "kthim" in label

    # "+N të tjerë" opens the whole list of the day: all eight
    more[0].click()
    day_list = app.find(f"[data-testid=dita-lista][data-date='{today.isoformat()}']")
    listed = {int(r.get_attribute("data-id")) for r in day_list.find_elements(By.CSS_SELECTOR, "button[data-id]")}
    assert {leave for _, leave in away} <= listed
    assert "Pushim1 Selenium" in day_list.text
    app.driver.switch_to.active_element.send_keys(Keys.ESCAPE)
    app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, "[data-testid=dita-lista]"), "Esc did not close the day's list")

    # the quiet week: all three drawn, no "+N"
    open_calendar(app, later.strftime("%Y-%m"))
    week = app.find(f"[data-testid=java][data-from='{later.isoformat()}']")
    app.wait(lambda d: {int(b.get_attribute("data-id")) for b in week.find_elements(By.CSS_SELECTOR, "[data-testid=pushim-bar]")} >= set(few))
    assert not week.find_elements(By.CSS_SELECTOR, "[data-testid=me-shume]")
    labels = [b.get_attribute("aria-label") for b in week.find_elements(By.CSS_SELECTOR, "[data-testid=pushim-bar]")
              if int(b.get_attribute("data-id")) in few]
    assert any("mjekësor" in label.lower() for label in labels)
    assert not page_scrolls(app)
    app.viewport()


# --- 7. the photos of a complaint ---------------------------------------------------------------------------------

def test_the_inspector_and_the_director_see_the_uploaded_photos(app, api, seed_users, tmp_path):
    paths = make_files(tmp_path / "foto", photos=3, pdf=True)
    kerkesa_id = create_kerkesa_with_files(api, paths)
    inspector = api.create_user("inspektor", emri="Fotograf")
    api.assign(kerkesa_id, seed_users, inspector_id=inspector["id"])

    for user, panel in ((inspector, "/inspektor"), (seed_users["drejtor"], "/drejtor")):
        login(app, user, panel)
        app.open(f"/kerkesat/{kerkesa_id}/kategorizim")
        box = app.find("[data-testid=bashkangjitjet]")
        assert app.find("[data-testid=bashkangjitjet-numri]").text.startswith("4")
        thumbs = box.find_elements(By.CSS_SELECTOR, "[data-testid=foto-miniature]")
        assert len(thumbs) == 3
        # every thumbnail really loads (the protected file, through the token)
        app.wait(lambda d: all(d.execute_script("return arguments[0].naturalWidth", img) > 0
                               for img in box.find_elements(By.CSS_SELECTOR, "[data-testid=foto-img]")), "a thumbnail did not load")
        docs = box.find_elements(By.CSS_SELECTOR, "[data-testid=dokument]")
        assert len(docs) == 1 and "Dokument 1.pdf" in docs[0].text

        thumbs[0].click()
        viewer = app.find("[data-testid=foto-shikuesi]")
        app.wait(lambda d: d.execute_script("return arguments[0].naturalWidth",
                                            d.find_element(By.CSS_SELECTOR, "[data-testid=foto-e-plote-img]")) == 1200,
                 "the full photo did not load")
        assert app.find("[data-testid=foto-numri]").text.startswith("1 / 3")
        app.find("[data-testid=foto-pas]").click()
        app.wait(lambda d: d.find_element(By.CSS_SELECTOR, "[data-testid=foto-numri]").text.startswith("2 / 3"))
        app.driver.switch_to.active_element.send_keys(Keys.ARROW_RIGHT)
        app.wait(lambda d: d.find_element(By.CSS_SELECTOR, "[data-testid=foto-numri]").text.startswith("3 / 3"))
        catch_downloads(app)
        app.find("[data-testid=shkarko-foton]").click()
        app.wait(lambda d: d.execute_script("return window.__saved && window.__blob"), "the photo was not downloaded")
        assert app.driver.execute_script("return window.__saved") == "Foto 3.png"
        assert app.driver.execute_script("return window.__blob.size") == paths[2].stat().st_size
        app.driver.switch_to.active_element.send_keys(Keys.ESCAPE)
        app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, "[data-testid=foto-shikuesi]"), "Esc did not close the viewer")
        assert viewer is not None
        app.logout()


# --- 8. "Lloji dhe miratimi" ---------------------------------------------------------------------------------------

def test_the_lloji_dhe_miratimi_box(app, api, seed_users):
    inspector, kerkesa_id, pv_id = confirmed_procesverbal(api, seed_users, confirm=False, emri="Lloji")
    login(app, inspector, "/inspektor")
    app.open(f"/procesverbal/{pv_id}")
    box = app.find("[data-testid=seksioni-lloji]")
    assert box.find_element(By.TAG_NAME, "h2").text == "Lloji dhe miratimi"
    # the suggestion (a complaint → "sipas ankesës"), preselected, with its reason
    suggested = box.find_element(By.CSS_SELECTOR, "[data-testid=lloji-sugjeruar]")
    card = suggested.find_element(By.XPATH, "ancestor::button[@role='radio']")
    assert card.get_attribute("aria-checked") == "true" and "ankes" in card.text
    assert "ankes" in box.find_element(By.CSS_SELECTOR, "[data-testid=lloji-arsyeja]").text
    status = box.find_element(By.CSS_SELECTOR, "[data-testid=lloji-statusi]")
    assert status.get_attribute("data-status") == "approved"
    # every choice has a one-line explanation
    for option in box.find_elements(By.CSS_SELECTOR, "[data-testid=lloji-opsion]"):
        assert option.find_elements(By.CSS_SELECTOR, "span.line-clamp-1"), option.text
    # the approval: "Pa miratim" asks for the reason; the badge follows
    save = box.find_element(By.CSS_SELECTOR, "[data-testid=ruaj-llojin]")
    assert not save.is_enabled()  # nothing changed yet
    without = box.find_element(By.CSS_SELECTOR, "#pv-me_miratim button[data-value='false']")
    app.driver.execute_script("arguments[0].scrollIntoView({block: 'center'})", without)
    without.click()
    app.wait(lambda d: status.get_attribute("data-status") == "reasonMissing")
    app.find("#pv-arsyeja_pa_miratim").send_keys("Rrezik i menjëhershëm")
    app.wait(lambda d: status.get_attribute("data-status") == "withoutApproval")
    # the keyboard moves through the types
    app.driver.execute_script("arguments[0].focus()", card)
    card.send_keys(Keys.ARROW_RIGHT)
    app.wait(lambda d: card.get_attribute("aria-checked") == "false", "the arrow key did not move the choice")
    chosen = app.driver.switch_to.active_element
    assert chosen.get_attribute("aria-checked") == "true"
    chosen_id = int(chosen.get_attribute("data-value"))
    app.wait(lambda d: save.is_enabled(), "the save stayed disabled")
    save.click()
    app.wait(lambda d: not save.is_enabled(), "not saved")
    status_code, pv = api._call("GET", f"/procesverbal/{pv_id}", token=api.token(inspector))
    assert pv["lloji_inspektimit_id"] == chosen_id and pv["me_miratim"] is False and pv["arsyeja_pa_miratim"] == "Rrezik i menjëhershëm"

    # confirmed → the director reads it, locked, with the badge, and no save
    status_code, body = api._call("PATCH", f"/procesverbal/{pv_id}", {"me_miratim": True}, token=api.token(inspector))
    assert status_code == 200, body
    status_code, body = api._call("POST", f"/procesverbal/{pv_id}/perfundo", token=api.token(inspector))
    assert status_code == 200, body
    app.logout()
    login(app, seed_users["drejtor"], "/drejtor")
    app.open(f"/procesverbal/{pv_id}")
    box = app.find("[data-testid=seksioni-lloji]")
    assert box.find_element(By.CSS_SELECTOR, "[data-testid=lloji-vetem-lexim]").is_displayed()
    assert not box.find_elements(By.CSS_SELECTOR, "[data-testid=ruaj-llojin]")
    assert all(not b.is_enabled() for b in box.find_elements(By.CSS_SELECTOR, "button[role=radio]"))
    assert box.find_element(By.CSS_SELECTOR, "[data-testid=lloji-statusi]").get_attribute("data-status") == "approved"


# --- 9. the decisions are the inspector's ---------------------------------------------------------------------------

def test_the_inspector_generates_the_decision_and_the_director_only_reads(app, api, seed_users):
    inspector, kerkesa_id, pv_id = confirmed_procesverbal(api, seed_users, emri="Vendimtar")
    director = api.token(seed_users["drejtor"])
    # the director: no "Gjenero vendim" on the finished procesverbal, and the API refuses
    login(app, seed_users["drejtor"], "/drejtor")
    app.open(f"/procesverbal/{pv_id}")
    app.find("[data-testid=seksioni-lloji]")
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=gjenero-vendim]")
    app.open("/drejtor/procesverbalet")
    row = app.find(f"[data-testid=procesverbal-rresht][data-id='{pv_id}']")
    assert not row.find_elements(By.CSS_SELECTOR, "[data-testid=gjenero-vendim]")
    assert row.find_element(By.CSS_SELECTOR, "[data-testid=printo-rresht]") and row.find_element(By.CSS_SELECTOR, "[data-testid=shkarko-rresht]")
    status, body = api._call("POST", f"/procesverbal/{pv_id}/vendim-gjobe", {"skenari": "A"}, token=director)
    assert status == 403, body
    app.logout()

    # the inspector: "Gjenero vendim" on the finished procesverbal, then edit, issue, correct, print on "Vendimet"
    login(app, inspector, "/inspektor")
    vendim_id = create_decision_from_list(app, pv_id, "A")
    token = api.token(inspector)
    status, body = api._call("PATCH", f"/vendim-gjobe/{vendim_id}",
                             {"pala": {"nr_personal": "1006543229", "vendbanimi": "Vushtrri", "rruga": "Dëshmorët"}}, token=token)
    assert status == 200, body
    status, body = api._call("POST", f"/vendim-gjobe/{vendim_id}/lesho", token=token)
    assert status == 200, body
    app.open("/inspektor/vendimet?tab=leshuar")
    row = app.find(f"[data-testid=vendim-rresht][data-id='{vendim_id}']")
    row.find_element(By.CSS_SELECTOR, "[data-testid=shiko]").click()
    app.wait_path(f"/vendim-gjobe/{vendim_id}")
    for testid in ("korrigjo", "printo", "anulo"):
        app.find(f"[data-testid={testid}]")
    app.logout()

    # the director: only views and prints; every write refused; the old address → the read-only view
    login(app, seed_users["drejtor"], "/drejtor")
    app.open(f"/vendim-gjobe/{vendim_id}?nga=lista")
    app.wait_path(f"/drejtor/vendimet/{vendim_id}")
    assert "nga=lista" in app.driver.current_url
    app.find("[data-testid=vendim-preview]")
    app.find("[data-testid=printo]")
    for testid in ("korrigjo", "anulo", "lesho", "ruaj-dorezimin", "ruaj-pagesen", "numri-me-dore"):
        assert not app.driver.find_elements(By.CSS_SELECTOR, f"[data-testid={testid}]"), testid
    for method, path, payload in [
        ("PATCH", f"/vendim-gjobe/{vendim_id}", {"pala": {"rruga": "x"}}),
        ("POST", f"/vendim-gjobe/{vendim_id}/korrigjo", {"arsyeja": "x", "ndryshimet": {"pala": {"rruga": "x"}}}),
        ("POST", f"/vendim-gjobe/{vendim_id}/anulo", {"arsyeja": "x"}),
        ("POST", f"/vendim-gjobe/{vendim_id}/dorezimi", {"data": date.today().isoformat()}),
        ("POST", f"/vendim-gjobe/{vendim_id}/pagesa", {"data": date.today().isoformat(), "shuma": 100}),
    ]:
        status, body = api._call(method, path, payload, token=director)
        assert status == 403, (path, body)
    pdf = urllib.request.Request(api.base + f"/vendim-gjobe/{vendim_id}/pdf", headers={"Authorization": f"Bearer {director}"})
    with urllib.request.urlopen(pdf, timeout=20) as response:  # the director downloads the issued decision
        assert response.status == 200 and response.read(5) == b"%PDF-"
    with SessionLocal() as db:
        assert db.get(VendimGjobe, vendim_id).statusi == "leshuar"
    app.open("/drejtor/vendimet")
    row = app.find(f"[data-testid=vendim-rresht][data-id='{vendim_id}']")
    row.find_element(By.CSS_SELECTOR, "[data-testid=shiko]").click()
    app.wait_path(f"/drejtor/vendimet/{vendim_id}")
    time.sleep(0.2)
