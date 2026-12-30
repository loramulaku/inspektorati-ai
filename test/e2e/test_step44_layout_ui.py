"""STEP 44, the layout fixes, on the tests' own stack (never the real database):

e. no table scrolls sideways: every table page at 1366×768 and 1920×1080 (the page and each table's frame);
f. a table never runs past the bottom of the window (/admin/audit and the other table pages): the page does not
   grow, the table's frame has its own scroll under a sticky header;
g. /evidenca opens with the summary table at the top; the full register ("Regjistri i plotë i lëndëve") is its own
   page, with "←" back to /evidenca (the filters kept), a search, the filters and "Printo";
h. the repeated row actions are icons with a tooltip and an aria-label ("Ndrysho" = the pencil, "Fshi" = the trash).
"""

import uuid

from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

from app.db.models import AuditLog
from app.db.session import SessionLocal

SIZES = ((1366, 768), (1920, 1080))

# every table, and the frame around it that would scroll sideways
OVERFLOW = """
const out = [];
const page = document.scrollingElement;
if (page.scrollWidth > page.clientWidth + 1) out.push('page ' + page.scrollWidth + '>' + page.clientWidth);
for (const table of document.querySelectorAll('main table')) {
  if (!table.offsetParent) continue;
  for (let box = table.parentElement; box && box.tagName !== 'MAIN'; box = box.parentElement) {
    if (box.scrollWidth > box.clientWidth + 1 && getComputedStyle(box).overflowX !== 'visible') {
      out.push((table.dataset.testid || 'table') + ' ' + box.scrollWidth + '>' + box.clientWidth);
      break;
    }
  }
}
return out;
"""


def tag():
    return uuid.uuid4().hex[:6]


def login(app, user, panel):
    app.login(user["email"], user["password"], expect_path=panel)


def settle(app, css):
    app.find(css)
    app.driver.execute_script("return new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")


def clear(app, css):
    """Empty a React input the way a user does (Selenium's clear() fires no change event)."""
    field = app.find(css)
    field.send_keys(Keys.CONTROL, "a")
    field.send_keys(Keys.DELETE)


def page_height(app):
    return app.driver.execute_script("return [document.scrollingElement.scrollHeight, window.innerHeight]")


def test_no_table_scrolls_sideways_and_none_runs_past_the_window(app, api, seed_users):
    # rows for every table: a long complaint, a few logins and changes for the audit
    for _ in range(3):
        api.create_kerkesa(f"Zhurmë e madhe nga lokali pranë shkollës, çdo natë pas orës 23:00 ({tag()}) " * 3)
    pages = {
        "admin": ("/admin", ["/admin/perdoruesit", "/admin/audit", "/raporti", "/raportet", "/evidenca"]),
        "drejtor": ("/drejtor", ["/evidenca/regjistri", "/evidenca", "/harta/vendet-e-mesuara", "/raporti", "/drejtor/caktimi"]),
    }
    problems = []
    for role, (panel, paths) in pages.items():
        login(app, seed_users[role], panel)
        for width, height in SIZES:
            app.driver.set_window_size(width, height)
            for path in paths:
                app.open(path)
                try:
                    settle(app, "main")
                except Exception:
                    problems.append(f"{role} {width}x{height} {path}: did not open ({app.path()})")
                    continue
                app.driver.execute_script("return new Promise(r => setTimeout(r, 600))")
                for item in app.driver.execute_script(OVERFLOW):
                    problems.append(f"{role} {width}x{height} {path}: {item}")
        app.logout()
    assert problems == []

    # f. the audit fits the window: the page does not grow, the frame scrolls under its sticky header
    with SessionLocal() as db:  # a page of entries (25), so the frame has something to scroll
        db.add_all([AuditLog(veprimi="masa_ndryshuar", entiteti="masa", entitet_id=1,
                             vlera_re={"emri": f"Masë {tag()}", "pershkrimi": "Një përshkrim i gjatë " * 4}) for _ in range(26)])
        db.commit()
    login(app, seed_users["admin"], "/admin")
    for width, height in SIZES:
        app.driver.set_window_size(width, height)
        app.open("/admin/audit")
        settle(app, "[data-testid=audit] tbody tr")
        scroll, inner = page_height(app)
        assert scroll <= inner + 1, f"{width}x{height}: the audit page grows to {scroll}px"
        frame = app.find("[data-testid=audit-card] [role=region]")
        bottom = app.driver.execute_script("return arguments[0].getBoundingClientRect().bottom", frame)
        assert bottom <= inner, f"{width}x{height}: the table ends below the window"
        head = app.find("[data-testid=audit] thead")
        assert app.driver.execute_script("return getComputedStyle(arguments[0]).position", head) == "sticky"
        if app.driver.execute_script("return arguments[0].scrollHeight > arguments[0].clientHeight", frame):
            app.driver.execute_script("arguments[0].scrollTop = 400", frame)
            top = app.driver.execute_script("return arguments[0].getBoundingClientRect().top", head)
            frame_top = app.driver.execute_script("return arguments[0].getBoundingClientRect().top", frame)
            assert abs(top - frame_top) <= 2, "the header did not stay at the top of the frame"
    # the users' page too
    app.open("/admin/perdoruesit")
    settle(app, "[data-testid=perdoruesit] tbody tr[data-email]")
    scroll, inner = page_height(app)
    assert scroll <= inner + 1


def test_the_summary_comes_first_and_the_full_register_is_its_own_page(app, api, seed_users):
    unique = tag()
    kerkesa_id = api.create_kerkesa(f"Ndërtim pa leje në rrugën e shkollës ({unique})")
    login(app, seed_users["drejtor"], "/drejtor")
    app.driver.set_window_size(1366, 768)
    app.open("/evidenca")
    summary = app.find("#tabela-permbledhese")
    filters = app.find("[data-testid=evidenca-filters]")
    assert summary.rect["y"] < filters.rect["y"]
    assert summary.rect["y"] < 400  # at the top, in view
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=evidenca-table]")

    button = app.find("[data-testid=regjistri-i-plote]")
    assert button.text == "Regjistri i plotë i lëndëve" and button.find_element(By.TAG_NAME, "svg")
    app.driver.execute_script("arguments[0].value = '2020-01-01'", app.find("#f-nga"))
    app.find("[data-testid=export-pdf]")  # the export stays on the summary page
    button.click()
    app.wait_path("/evidenca/regjistri")
    row_css = f"[data-testid=evidenca-table] tr[data-id='kerkese-{kerkesa_id}']"
    app.wait(lambda d: d.find_elements(By.CSS_SELECTOR, row_css), "the case in the full register")
    assert app.find("main h1").text == "Regjistri i plotë i lëndëve"

    # the search keeps only the matching rows
    app.type("[data-testid=regjistri-kerko]", unique)
    app.wait(lambda d: len(d.find_elements(By.CSS_SELECTOR, "[data-testid=evidenca-table] tbody tr[data-id]")) == 1)
    clear(app, "[data-testid=regjistri-kerko]")
    app.type("[data-testid=regjistri-kerko]", "asgjë-e-tillë-" + unique)
    app.wait_text("Nuk ka lëndë për këto filtra.")

    # a filter goes into the address; "←" goes back to /evidenca with it
    clear(app, "[data-testid=regjistri-kerko]")
    app.driver.execute_script("""
        const input = document.querySelector('#f-nga');
        Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(input, '2020-01-01');
        input.dispatchEvent(new Event('input', { bubbles: true }));""")
    app.wait(lambda d: "nga=2020-01-01" in d.current_url)
    # on 1366 px the officer is in the row's details (the chevron)
    # (with the filter's answer in: the row is drawn again with the new data)
    app.wait(lambda d: "nga=2020-01-01" in d.current_url and d.find_elements(By.CSS_SELECTOR, row_css))
    row = app.find(row_css)
    chevron = row.find_element(By.CSS_SELECTOR, "[data-testid=detajet]")
    assert chevron.get_attribute("aria-label") == "Shfaq detajet"
    # in a long register the row may be under the frame's sticky header: scroll it to the middle first
    app.driver.execute_script("arguments[0].scrollIntoView({block: 'center'})", chevron)
    chevron.click()
    app.wait(lambda d: d.find_element(By.CSS_SELECTOR, f"{row_css} [data-testid=detajet]").get_attribute("aria-expanded") == "true",
             "the details did not open")
    app.find("[data-testid=rreshti-detajet]")
    # the pencil: its tooltip and its name
    pencil = row.find_element(By.CSS_SELECTOR, "[data-testid=ndrysho]")
    assert pencil.get_attribute("aria-label") == "Ndrysho" and pencil.text == ""
    ActionChains(app.driver).move_to_element(pencil).perform()
    tip = pencil.find_element(By.XPATH, "following-sibling::*[@role='tooltip']")
    app.wait(lambda d: tip.is_displayed(), "the tooltip")
    assert tip.text == "Ndrysho"

    # "Printo": the browser's print, the register alone with its own header
    app.driver.execute_script("window.__printed = 0; window.print = () => { window.__printed += 1 }")
    app.find("[data-testid=printo-regjistrin]").click()
    assert app.driver.execute_script("return window.__printed") == 1
    app.driver.execute_cdp_cmd("Emulation.setEmulatedMedia", {"media": "print"})
    try:
        assert not app.find("aside").is_displayed() and not app.find("[data-testid=evidenca-filters]").is_displayed()
        assert app.find("[data-testid=regjistri-koka]").is_displayed()
        # every column on the paper, the actions and the details row off it
        heads = [th for th in app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=evidenca-table] thead th") if th.is_displayed()]
        assert len(heads) == 8
        assert not app.find("[data-testid=rreshti-detajet]").is_displayed()
    finally:
        app.driver.execute_cdp_cmd("Emulation.setEmulatedMedia", {"media": ""})

    app.find("[data-testid=kthehu]").click()
    app.wait(lambda d: d.current_url.split("?")[0].endswith("/evidenca"), "back on /evidenca")
    assert "nga=2020-01-01" in app.driver.current_url
    assert app.find("#f-nga").get_attribute("value") == "2020-01-01"
    app.find("#tabela-permbledhese")


def test_the_repeated_row_actions_are_icons_with_a_tooltip(app, seed_users):
    login(app, seed_users["admin"], "/admin")
    for path, row in (("/admin/perdoruesit", "[data-testid=perdoruesit] tbody tr[data-email]"),
                      ("/admin/llojet-mostrave", "li[data-id]")):
        app.open(path)
        settle(app, row)
        pencils = app.driver.find_elements(By.CSS_SELECTOR, f"{row} button[aria-label='Ndrysho']")
        assert pencils, path
        for button in pencils[:2]:
            assert button.text == "" and button.find_element(By.TAG_NAME, "svg")
            tip = button.find_element(By.XPATH, "following-sibling::*[@role='tooltip']")
            assert tip.get_attribute("textContent") == "Ndrysho"
        trash = app.driver.find_elements(By.CSS_SELECTOR, f"{row} button[aria-label='Fshi']")
        assert all(b.text == "" and b.find_element(By.TAG_NAME, "svg") for b in trash), path
    # the keyboard shows the tooltip too
    app.open("/admin/perdoruesit")
    pencil = app.find("[data-testid=perdoruesit] tbody tr[data-email] button[aria-label='Ndrysho']")
    app.driver.execute_script("arguments[0].focus()", pencil)
    tip = pencil.find_element(By.XPATH, "following-sibling::*[@role='tooltip']")
    app.wait(lambda d: tip.is_displayed(), "the tooltip on focus")
    pencil.click()
    app.find("#u-emri")
