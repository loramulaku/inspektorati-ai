"""Selenium (STEP 37): the fine decision in ONE full-screen view.

The procesverbal page shows one button ("Vendimi për gjobë"); it opens the decision as a single view:
the document centred like a paper page, one action bar on top (back, status, Ruaj, Lësho, Printo,
Shkarko PDF, Mbyll), the fields in a side drawer that closes (× / Esc). Clicking a value of the document
or a missing field focuses its field. "Shkarko PDF" downloads the server's PDF, whose text is the text
of the page. It fits 1920×1080, 1366×768 and a phone; the interface follows the language, the document
stays Albanian.
"""

import base64
import re

from pypdf import PdfReader
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

from test_vendim_gjobe_ui import confirmed_procesverbal, field, fill, generate, issue, wait_saved

BAR = ["kthehu", "vendim-statusi", "autosave", "mungojne", "hap-fushat", "ruaj", "lesho", "printo", "shkarko-pdf", "mbyll"]


def squash(text):
    return re.sub(r"\s+", "", text)


def ids(app, css):
    return app.driver.find_elements(By.CSS_SELECTOR, css)


def drawer_open(app):
    return bool(ids(app, "[data-testid=vendim-sirtari]"))


def paper_centred(app):
    """The paper page's centre and the canvas' centre (px)."""
    return app.driver.execute_script("""
        const page = document.querySelector('[data-testid=vendim-faqe]').getBoundingClientRect();
        const canvas = document.querySelector('[data-testid=vendim-kanavaca]');
        const box = canvas.getBoundingClientRect();
        return [page.left + page.width / 2, box.left + canvas.clientWidth / 2, page.width, canvas.clientWidth];""")


def active_id(app):
    return app.driver.execute_script("return document.activeElement && document.activeElement.id")


def test_the_decision_opens_from_one_button_in_a_single_full_screen_view(app, api, seed_users, tmp_path):
    inspector, _, pv_id = confirmed_procesverbal(api, seed_users)
    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
    vendim_id = generate(app, pv_id, "A")

    # the procesverbal page: one button, never the document itself
    app.open(f"/procesverbal/{pv_id}")
    app.find("[data-testid=hap-vendimin]")  # the page has loaded
    buttons = ids(app, "[data-testid=hap-vendimin]")
    # STEP 44: a draft opens from "Gjenero vendim për gjobë" (the issued one says "Vendimi për gjobë · <nr>")
    assert len(buttons) == 1 and " ".join(buttons[0].text.split()) == "Gjenero vendim për gjobë"
    assert ids(app, "[data-testid=vendim-preview]") == []
    buttons[0].click()
    app.wait(lambda d: d.current_url.endswith(f"/vendim-gjobe/{vendim_id}"), "the button did not open the decision")

    # one view: no app sidebar / header, one bar with every action, the paper centred in the canvas
    app.find("[data-testid=vendim-pamja]")
    assert ids(app, "aside nav, [data-testid=sidebar]") == []
    for testid in BAR:
        assert ids(app, f"[data-testid={testid}]"), testid
    assert app.find("[data-testid=vendim-statusi]").get_attribute("data-status") == "draft"
    assert not app.find("[data-testid=printo]").is_enabled()  # printed only once issued (the tooltip says so)
    assert app.find("[data-testid=printo]").find_element(By.XPATH, "..").get_attribute("title") == "Printohet pasi të lëshohet vendimi."
    assert app.driver.execute_script("return document.documentElement.scrollHeight <= window.innerHeight + 1")  # no page scroll
    assert drawer_open(app)  # an editable draft opens with its fields at hand
    page_centre, canvas_centre, _, _ = paper_centred(app)
    assert abs(page_centre - canvas_centre) <= 2

    # the drawer closes (×, Esc) and the paper takes the whole width, still centred
    app.find("[data-testid=mbyll-fushat]").click()
    app.wait(lambda d: not drawer_open(app), "× did not close the drawer")
    page_centre, canvas_centre, width, canvas_width = paper_centred(app)
    assert abs(page_centre - canvas_centre) <= 2 and width <= canvas_width
    app.find("[data-testid=hap-fushat]").click()
    app.wait(lambda d: drawer_open(app), "the drawer did not open")
    app.driver.find_element(By.TAG_NAME, "body").send_keys(Keys.ESCAPE)
    app.wait(lambda d: not drawer_open(app), "Esc did not close the drawer")

    # a click on a value of the document opens its field, focused
    app.find("[data-testid=vendim-faqe] [data-field='pala.emri']").click()
    app.wait(lambda d: active_id(app) == "vg-pala.emri", "the click did not focus the field")
    # the missing fields are listed; each jumps to its field
    app.find("[data-testid=mbyll-fushat]").click()
    app.find("[data-testid=mungojne]").click()
    items = [e.get_attribute("data-testid") for e in ids(app, "[data-testid=mungojne-lista] button")]
    assert items == ["mungon-pala.nr_personal", "mungon-pala.vendbanimi"]
    app.find("[data-testid='mungon-pala.vendbanimi']").click()
    app.wait(lambda d: active_id(app) == "vg-pala.vendbanimi", "the missing field was not focused")

    # filled in place; Ruaj saves at once; issued → printable
    fill(app, "pala.vendbanimi", "Vushtrri")
    fill(app, "pala.nr_personal", "1006543229")
    app.find("[data-testid=ruaj]").click()
    wait_saved(app)
    issue(app)
    app.wait(lambda d: app.find("[data-testid=vendim-statusi]").get_attribute("data-status") == "leshuar", "not issued")
    assert app.find("[data-testid=printo]").is_enabled()

    # "Shkarko PDF": the server's PDF says exactly what the page says (the file the page hands to the
    # browser is caught: its name and its bytes)
    app.driver.execute_script("""
        window.__saved = null;
        const make = URL.createObjectURL;
        URL.createObjectURL = (blob) => { window.__blob = blob; return make(blob) };
        HTMLAnchorElement.prototype.click = function () { window.__saved = this.download };""")
    app.find("[data-testid=shkarko-pdf]").click()
    app.wait(lambda d: d.execute_script("return window.__saved"), "Shkarko PDF did not hand a file to the browser")
    name = app.driver.execute_script("return window.__saved")
    assert re.fullmatch(r"Vendim-gjobe-13-Nr-\d+\.pdf", name), name
    content = app.driver.execute_async_script("""
        const done = arguments[arguments.length - 1];
        const reader = new FileReader();
        reader.onload = () => done(reader.result.split(',')[1]);
        reader.readAsDataURL(window.__blob);""")
    path = tmp_path / name
    path.write_bytes(base64.b64decode(content))
    pdf = PdfReader(str(path))
    assert len(pdf.pages) == len(ids(app, "[data-testid=vendim-faqe]")) == 2
    screen = app.driver.execute_script(
        "return [...document.querySelectorAll('[data-testid=vendim-faqe]')].map(p => p.innerText)")
    for number, (shown, page) in enumerate(zip(screen, pdf.pages), start=1):
        assert squash(shown) == squash(page.extract_text()), f"page {number} differs"

    # Mbyll returns to the procesverbal
    app.find("[data-testid=mbyll]").click()
    app.wait(lambda d: d.current_url.endswith(f"/procesverbal/{pv_id}"), "Mbyll did not go back")


def test_it_fits_every_screen_and_speaks_the_interface_language(app, api, seed_users):
    inspector, _, pv_id = confirmed_procesverbal(api, seed_users)
    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
    vendim_id = generate(app, pv_id, "A")
    try:
        for width, height in ((1920, 1080), (1366, 768), (390, 844)):
            app.viewport(width, height)
            app.open(f"/vendim-gjobe/{vendim_id}")
            app.find("[data-testid=vendim-faqe]")
            sizes = app.driver.execute_script("""
                const bar = document.querySelector('[data-testid=vendim-toolbar]').getBoundingClientRect();
                const page = document.querySelector('[data-testid=vendim-faqe]').getBoundingClientRect();
                return {scrollX: document.documentElement.scrollWidth - window.innerWidth,
                        scrollY: document.documentElement.scrollHeight - window.innerHeight,
                        bar: bar.height, page: page.width, view: window.innerWidth};""")
            assert sizes["scrollX"] <= 0 and sizes["scrollY"] <= 1, (width, sizes)  # only the canvas / drawer scroll
            assert sizes["bar"] <= (100 if width < 640 else 64), (width, sizes)  # a phone: two rows at most
            assert sizes["page"] <= sizes["view"], (width, sizes)
            for testid in ("lesho", "printo", "shkarko-pdf", "mbyll"):
                element = app.find(f"[data-testid={testid}]")
                rect = element.rect
                assert 0 <= rect["x"] and rect["x"] + rect["width"] <= width, (width, testid)
            if width < 1024:  # a phone: the document first; the fields open over it and close again
                assert not drawer_open(app)
                app.find("[data-testid=hap-fushat]").click()
                drawer = app.find("[data-testid=vendim-sirtari]").rect
                assert drawer["width"] >= width - 1
                app.find("[data-testid=mbyll-fushat]").click()
                app.wait(lambda d: not drawer_open(app), "the phone drawer did not close")
            else:
                assert drawer_open(app)
        app.viewport()
        app.driver.execute_script("window.localStorage.setItem('gjuha', 'en')")
        app.open(f"/vendim-gjobe/{vendim_id}")
        assert app.find("[data-testid=shkarko-pdf]").text == "Download PDF"
        assert app.find("[data-testid=ruaj]").text == "Save"
        assert app.find("[data-testid=vendim-statusi]").text == "Draft"
        page = app.find("[data-testid=vendim-faqe]")
        assert page.get_attribute("lang") == "sq" and "V E N D I M" in page.text
        assert field(app, "pala.emri").is_displayed()
    finally:
        app.viewport()
        app.driver.execute_script("window.localStorage.setItem('gjuha', 'sq')")


def test_hovering_a_button_never_moves_the_view(app, api, seed_users):
    """A tooltip at the right edge used to stick out of the screen: the page got a scrollbar and the whole
    drawer jumped 15 px under the pointer, so the first click on × missed it (STEP 37)."""
    inspector, _, pv_id = confirmed_procesverbal(api, seed_users)
    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
    vendim_id = generate(app, pv_id, "A")
    try:
        for width, height in ((1440, 1024), (390, 844)):
            app.viewport(width, height)
            app.open(f"/vendim-gjobe/{vendim_id}")
            app.find("[data-testid=vendim-faqe]")
            if width < 1024:
                app.find("[data-testid=hap-fushat]").click()
                app.find("[data-testid=vendim-sirtari]")
            view = app.driver.execute_script("return [document.documentElement.scrollWidth, innerWidth]")
            for button in app.driver.find_elements(By.CSS_SELECTOR, "[role=tooltip]"):
                target = button.find_element(By.XPATH, "../button")
                if not target.is_displayed():
                    continue
                before = target.rect
                ActionChains(app.driver).move_to_element(target).perform()
                after = target.rect
                assert app.driver.execute_script("return [document.documentElement.scrollWidth, innerWidth]") == view, (width, target.get_attribute("aria-label"))
                assert (before["x"], before["y"]) == (after["x"], after["y"]), (width, target.get_attribute("aria-label"))
            # the first click on × closes the drawer
            app.find("[data-testid=mbyll-fushat]").click()
            app.wait(lambda d: not drawer_open(app), f"{width}: × did not close the drawer")
    finally:
        app.viewport()
