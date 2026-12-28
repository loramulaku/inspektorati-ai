"""Selenium (STEP 37, phase 3): what stays in view, the tables' blue lines, the chat that fits the window,
and dark mode.

- The main header stays at the top of every page while the page scrolls; the sidebar is fixed and scrolls
  on its own; the procesverbal's and the report's action bars and the tab bars stay under the header; a
  table's header stays at the top of its frame (docs/37 lists every decision).
- Every data table: blue lines from one token (rows), darker for the outer border and under the header, a
  light blue header, rounded corners — in light and in dark mode.
- /biseda fits the window (1366×768 and a phone): no page scroll, only the message list scrolls, the
  composer stays at the bottom; messages grouped by sender, own on the right.
"""

import uuid
from urllib.parse import urlencode
import urllib.request
import json

from selenium.webdriver.common.by import By

from conftest import API_URL
from test_vendim_gjobe_ui import confirmed_procesverbal

BLUE = {"light": {"line": "rgb(199, 219, 247)", "edge": "rgb(142, 182, 240)", "head": "rgb(238, 244, 254)"},
        "dark": {"line": "rgb(31, 53, 87)", "edge": "rgb(44, 74, 120)", "head": "rgb(19, 35, 63)"}}


# the contrast ratio of an element's text on its own background (WCAG relative luminance)
CONTRAST = """
const s = getComputedStyle(document.querySelector(arguments[0]));
const lum = (c) => { const [r, g, b] = c.match(/[\\d.]+/g).slice(0, 3).map(Number).map(v => v / 255)
  .map(v => v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4); return 0.2126 * r + 0.7152 * g + 0.0722 * b };
const [a, b] = [lum(s.color), lum(s.backgroundColor)].sort((x, y) => y - x);
return (a + 0.05) / (b + 0.05);
"""


def rect(app, css):
    return app.driver.execute_script("const r = document.querySelector(arguments[0]).getBoundingClientRect();"
                                     "return {top: r.top, bottom: r.bottom, left: r.left, right: r.right, height: r.height};", css)


def post_message(token, text):
    request = urllib.request.Request(f"{API_URL}/biseda/mesazhet", data=urlencode({"teksti": text}).encode(), method="POST")
    request.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read())


def test_the_header_the_sidebar_and_the_action_bars_stay_in_view(app, api, seed_users):
    inspector, kerkesa_id, pv_id = confirmed_procesverbal(api, seed_users, confirm=False)
    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
    app.driver.set_window_size(1366, 768)
    app.open(f"/procesverbal/{pv_id}")
    app.find("[data-testid=pv-toolbar]")
    app.find("#pv-masa_id")  # the form has loaded
    app.driver.execute_script("window.scrollTo({top: document.documentElement.scrollHeight, behavior: 'instant'})")
    app.wait(lambda d: d.execute_script("return window.scrollY") > 200,
             f"the procesverbal page does not scroll: {app.driver.execute_script('return [document.documentElement.scrollHeight, window.innerHeight]')}")
    assert abs(rect(app, "[data-testid=topbar]")["top"]) <= 1  # the header stayed (sub-pixel rounding)
    bar = rect(app, "[data-testid=pv-toolbar]")
    assert 56 <= bar["top"] <= 72  # the action bar sits under the header, not under it hidden
    sidebar = rect(app, "[data-testid=sidebar]")
    assert abs(sidebar["top"]) <= 1 and sidebar["height"] >= app.driver.execute_script("return window.innerHeight") - 1
    overflow = app.driver.execute_script("return getComputedStyle(document.querySelector('[data-testid=sidebar]')).overflowY")
    assert overflow == "auto"  # it scrolls on its own
    # what the browser scrolls to (Tab, a jump, Selenium's own click) stops below the header and the bar, never
    # under them (found by the full run: a button scrolled to the top was hidden under the sticky header)
    app.driver.execute_script("document.querySelector('#pv-masa_id').scrollIntoView({block: 'start', behavior: 'instant'})")
    field, bar = rect(app, "#pv-masa_id"), rect(app, "[data-testid=pv-toolbar]")
    assert field["top"] >= bar["bottom"] - 1, (field, bar)
    # and a click on what sits under the header (conftest: WebDriver itself would fail "click intercepted")
    app.driver.execute_script("window.scrollBy({top: arguments[0], behavior: 'instant'})", field["top"] - 20)
    assert rect(app, "#pv-masa_id")["top"] < 56
    app.find("#pv-masa_id").click()
    assert app.driver.execute_script("return document.activeElement.id") == "pv-masa_id"
    # and on what is above the window (WebDriver would align it with the top edge, under the header)
    field_id = app.driver.execute_script("""
        document.activeElement.blur();
        window.scrollTo({top: document.documentElement.scrollHeight, behavior: 'instant'});
        const above = [...document.querySelectorAll('main input[id], main select[id], main textarea[id]')]
          .find(e => e.getBoundingClientRect().bottom < 0 && e.offsetParent && !e.disabled && !e.readOnly &&
                     (e.tagName !== 'INPUT' || ['text', 'search', 'email', 'tel', 'number'].includes(e.type)));
        return above && above.id""")
    assert field_id, "no field above the window"
    app.find(f"#{field_id}").click()
    assert app.driver.execute_script("return document.activeElement.id") == field_id


def test_every_table_has_the_blue_lines_in_light_and_dark(app, api, seed_users):
    app.login(seed_users["admin"]["email"], seed_users["admin"]["password"], expect_path="/admin")
    for theme in ("light", "dark"):
        app.driver.execute_script("window.localStorage.setItem('tema', arguments[0])", theme)
        for path in ("/admin/perdoruesit", "/admin/audit"):
            app.open(path)
            app.find(".data-table tbody tr:nth-child(2)")  # the rows, not the one-row "loading" placeholder
            style = app.driver.execute_script("""
                const table = document.querySelector('.data-table');
                const th = table.querySelector('thead th'), td = table.querySelector('tbody tr td');
                const frame = table.closest('.table-card') || table;
                const s = (e) => getComputedStyle(e);
                return {line: s(td).borderBottomColor, edge: s(th).borderBottomColor, head: s(th).backgroundColor,
                        outer: s(frame).borderTopColor, radius: parseFloat(s(frame).borderTopLeftRadius),
                        theme: document.documentElement.dataset.theme || 'light'}""")
            assert style["theme"] == theme
            assert (style["line"], style["edge"], style["head"]) == (BLUE[theme]["line"], BLUE[theme]["edge"], BLUE[theme]["head"]), (path, style)
            assert style["outer"] == BLUE[theme]["edge"] and style["radius"] >= 8, (path, style)
            # a tooltip (hidden until hover, so axe skips it) is readable: white on the light ink of dark mode was 1.2:1
            assert app.driver.execute_script(CONTRAST, "[role=tooltip]") >= 4.5, (path, theme)
            # the header stays at the top of its frame while the rows scroll
            app.driver.execute_script("const f = document.querySelector('.data-table').parentElement; f.scrollTop = 200")
            assert app.driver.execute_script("""
                const f = document.querySelector('.data-table').parentElement;
                return f.scrollHeight <= f.clientHeight || Math.abs(document.querySelector('.data-table thead').getBoundingClientRect().top - f.getBoundingClientRect().top) <= 2""")
    app.driver.execute_script("window.localStorage.setItem('tema', 'light')")


def test_the_chat_fits_the_window_and_groups_the_messages(app, api, seed_users):
    director = seed_users["drejtor"]
    other = api.create_user("inspektor", emri="Vesa")
    token, mine = api.token(other), api.token(director)
    tag = uuid.uuid4().hex[:6]
    for n in range(30):
        post_message(token, f"Mesazh {tag} nr. {n}")
    post_message(mine, f"Përgjigje {tag} 1")
    post_message(mine, f"Përgjigje {tag} 2")
    app.login(director["email"], director["password"], expect_path="/drejtor")
    try:
        for width, height in ((1366, 768), (390, 844)):
            app.viewport(width, height)
            app.open("/biseda")
            app.find("[data-testid=chat-message]")
            sizes = app.driver.execute_script("""
                const list = document.querySelector('[data-testid=chat-list]');
                const composer = document.querySelector('[data-testid=composer]').getBoundingClientRect();
                return {page: document.documentElement.scrollHeight - window.innerHeight, view: window.innerHeight,
                        composer: composer.bottom, listScrolls: list.scrollHeight > list.clientHeight,
                        listOverflow: getComputedStyle(list).overflowY}""")
            assert sizes["page"] <= 1 and sizes["composer"] <= sizes["view"], (width, sizes)
            assert sizes["listScrolls"] and sizes["listOverflow"] == "auto", (width, sizes)
            # the keyboard reaches the list to scroll it (axe scrollable-region-focusable), and the members' list
            regions = app.driver.execute_script("""
                return [...document.querySelectorAll('[data-testid=chat-list], [data-testid=chat-members] ul')]
                  .map(e => [e.tabIndex, !!e.getAttribute('aria-label')])""")
            assert regions and all(r == [0, True] for r in regions), regions
        app.viewport()
        app.open("/biseda")
        app.find("[data-testid=chat-message]")
        groups = app.driver.execute_script("""
            return [...document.querySelectorAll('[data-testid=chat-message]')].slice(-4).map(m => [
              m.querySelector('[data-testid=chat-bubble]').textContent.includes('Përgjigje') ? 'mine' : 'other',
              m.dataset.mine === 'true', m.dataset.first === 'true']);""")
        # the last two of the other one: one run (no name again); then mine: a new run, on the right
        assert groups == [["other", False, False], ["other", False, False], ["mine", True, True], ["mine", True, False]], groups
        list_box = rect(app, "[data-testid=chat-list]")
        bubbles = app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=chat-message][data-mine=true] [data-testid=chat-bubble]")
        assert list_box["right"] - (bubbles[-1].rect["x"] + bubbles[-1].rect["width"]) < 40  # own messages on the right
    finally:
        app.viewport()


def test_the_inspectors_dashboard_never_scrolls_sideways(app, api, seed_users):
    """Found by the STEP 37 screenshots: on a tablet (820 px) the dashboard's one column took the width of its
    widest row ("Kërkesat e mia": the case, two badges and "Krijo procesverbal" on one line), 42 px off the screen."""
    inspector = api.create_user("inspektor", emri="Teuta")
    for text in ("Gropë e madhe në rrugën kryesore pranë shkollës", "Ndriçimi publik nuk punon në lagje"):
        api.assign(api.create_kerkesa(text), seed_users, inspector_id=inspector["id"])
    app.login(inspector["email"], inspector["password"], expect_path="/inspektor")
    try:
        for width, height in ((820, 1180), (390, 844), (1366, 768)):
            app.viewport(width, height)
            app.open("/inspektor")
            app.find("[data-testid=rastet-e-mia] [data-testid=krijo-procesverbal]")
            sizes = app.driver.execute_script("""
                const card = document.querySelector('[data-testid=rastet-e-mia]').getBoundingClientRect();
                const buttons = [...document.querySelectorAll('[data-testid=rastet-e-mia] [data-testid=krijo-procesverbal]')]
                  .map(b => b.getBoundingClientRect().right);
                return {sideways: document.documentElement.scrollWidth - document.documentElement.clientWidth,
                        card: card.right, view: document.documentElement.clientWidth, buttons}""")
            assert sizes["sideways"] <= 0 and sizes["card"] <= sizes["view"], (width, sizes)
            assert all(right <= sizes["card"] for right in sizes["buttons"]), (width, sizes)  # inside the card
    finally:
        app.viewport()
