"""Selenium (STEP 37, phase 3): accessibility (axe-core) and the keyboard on every page of every role.

axe-core (frontend/node_modules, a dev dependency, never in the app's bundle) is injected into each page of
the inventory, light and dark; a "serious" or "critical" violation fails the test, with the rule, the
element and the page. The keyboard: Tab from the top of each page reaches a focusable element that
shows a visible focus ring, and the first Tab on an app page lands on the "skip" / menu / back control
instead of disappearing.
"""

import json

import pytest

from conftest import FRONTEND_DIR, App, _new_driver
from test_step37_console import MONDAY, pages, periodic_reports, settle
from test_step37_layout_ui import post_message
from test_vendim_gjobe_ui import confirmed_procesverbal

AXE = (FRONTEND_DIR / "node_modules" / "axe-core" / "axe.min.js")
RUN = """
const done = arguments[arguments.length - 1];
axe.run(document, {resultTypes: ['violations'], rules: {'color-contrast': {enabled: true}}})
  .then(r => done(r.violations.filter(v => v.impact === 'serious' || v.impact === 'critical').map(v => ({
      rule: v.id, impact: v.impact, help: v.help,
      nodes: v.nodes.slice(0, 3).map(n => n.target.join(' ') + ' — ' + (n.failureSummary || '').split('\\n').slice(1, 2).join(''))}))))
  .catch(e => done([{rule: 'axe-error', impact: 'critical', help: String(e), nodes: []}]));
"""
FOCUS = """
const e = document.activeElement;
if (!e || e === document.body) return null;
const s = getComputedStyle(e);
return {tag: e.tagName, label: e.getAttribute('aria-label') || e.textContent.trim().slice(0, 30),
        ring: s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) > 0 || s.boxShadow !== 'none'};
"""


@pytest.fixture
def driver37(servers):
    browser = _new_driver()
    yield browser
    browser.quit()


def test_no_page_has_a_serious_accessibility_problem_and_the_keyboard_works(driver37, servers, api, seed_users):
    if not AXE.exists():
        pytest.fail("axe-core is not installed (cd frontend && npm install)")
    script = AXE.read_text(encoding="utf-8")
    inspector, kerkesa_id, pv_id = confirmed_procesverbal(api, seed_users)
    token = api.token(inspector)
    status, vendim = api._call("POST", f"/procesverbal/{pv_id}/vendim-gjobe", {"skenari": "A"}, token=token)
    assert status in (200, 201), vendim
    status, report = api._call("POST", "/raportet", {"lloji": "javor", "data": MONDAY.isoformat()}, token=token)
    assert status in (200, 201), report
    status, body = api._call("GET", f"/kerkesa/{kerkesa_id}", token=token)
    ids = {"kerkesa": kerkesa_id, "pv": pv_id, "vendim": vendim["id"], "raport": report["raport"]["id"],
           "numri": body["numri_gjurmimit"], **periodic_reports(api, token, seed_users)}
    # unread chat messages: the sidebar's red badge shows on every page (dark mode: white on the light red
    # was 2.9:1) and the message list scrolls (it must take the keyboard) — found by the full run
    colleague = api.token(api.create_user("inspektor", emri="Drita"))
    for n in range(30):
        post_message(colleague, f"Njoftim për ekipin nr. {n}")
    app = App(driver37, servers["web"])
    accounts = {"inspektor": inspector, "drejtor": seed_users["drejtor"], "admin": seed_users["admin"]}
    found, keyboard = {}, {}
    for role, paths in pages(ids).items():
        app.open("/kycu")
        driver37.execute_script("window.localStorage.clear()")
        driver37.delete_all_cookies()
        if role in accounts:
            app.login(accounts[role]["email"], accounts[role]["password"])
            app.wait(lambda d: d.current_url.split("/", 3)[-1] != "kycu", f"{role}: the login did not finish")
        for theme in ("light", "dark"):
            driver37.execute_script("window.localStorage.setItem('tema', arguments[0])", theme)
            for path in paths:
                app.open(path)
                settle(app)
                driver37.execute_script(script)
                violations = driver37.execute_async_script(RUN)
                if violations:
                    found[f"{role} {theme} {path}"] = violations
                if theme == "light":
                    driver37.execute_script("document.activeElement && document.activeElement.blur(); window.scrollTo(0, 0)")
                    driver37.find_element("tag name", "body").send_keys("\ue004")  # Tab
                    focus = driver37.execute_script(FOCUS)
                    if not focus or not focus["ring"]:
                        keyboard[f"{role} {path}"] = focus
        driver37.execute_script("window.localStorage.setItem('tema', 'light')")
    assert found == {}, json.dumps(found, ensure_ascii=False, indent=1)
    assert keyboard == {}, json.dumps(keyboard, ensure_ascii=False, indent=1)
