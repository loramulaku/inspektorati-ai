"""Steps on the leave calendar (STEP 29), shared by the Selenium tests that set or close a leave."""

from selenium.webdriver.common.by import By

from app.db.models import Pushim
from app.db.session import SessionLocal

CALENDAR = "/drejtor/pushimet/kalendari"


def set_date(app, css, iso):
    """Fill an <input type="date"> the way React notices (its format depends on the browser locale)."""
    app.driver.execute_script(
        "const el = arguments[0];"
        "Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(el, arguments[1]);"
        "el.dispatchEvent(new Event('input', { bubbles: true }));",
        app.find(css), iso,
    )


def add_leave(inspector_id, start, back, actual=None, ne_kohe=None, verejtje=None, lloji="vjetor", by=None):
    """A leave straight in the database (past dates, returns); returns its id."""
    with SessionLocal() as db:
        row = Pushim(inspektori_id=inspector_id, lloji=lloji, data_fillimit=start, data_parashikuar_kthimit=back,
                     data_reale_kthimit=actual, ne_kohe=ne_kohe, verejtje=verejtje, krijuar_nga=by)
        db.add(row)
        db.commit()
        return row.id


def month_of(day):
    return day.strftime("%Y-%m")


def open_calendar(app, month=None, inspector_id=None, path=CALENDAR):
    query = "&".join(f"{k}={v}" for k, v in (("muaji", month), ("inspektori", inspector_id)) if v)
    app.open(path + (f"?{query}" if query else ""))
    app.find("[data-testid=legjenda]")
    app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, "[aria-busy=true]"), "the calendar never loaded")


def bars(app, leave_id):
    return app.driver.find_elements(By.CSS_SELECTOR, f"[data-testid=pushim-bar][data-id='{leave_id}']")


def wait_bars(app, leave_id):
    return app.wait(lambda d: bars(app, leave_id), f"no bar for leave {leave_id}")


def open_leave(app, leave_id):
    """Click the leave's bar; returns the details drawer."""
    wait_bars(app, leave_id)[0].click()
    return app.find(f"[data-testid=pushimi-detajet][data-id='{leave_id}']")


def field(drawer, name):
    return drawer.find_element(By.CSS_SELECTOR, f"[data-field='{name}']").text


def badge_text(app):
    """The status badge of the open drawer."""
    return app.find("[data-testid=pushimi-detajet] [data-testid=statusi]").text


def record_return(app, iso=None, note=None):
    """In the open drawer: "Regjistro kthimin" with this date (default: today) and note."""
    if iso:
        set_date(app, "[data-testid=pushimi-detajet] #kthimi-data", iso)
    if note:
        app.type("[data-testid=pushimi-detajet] #kthimi-shenim", note)
    app.find("[data-testid=pushimi-detajet] [data-testid=kthimi] button[type=submit]").click()


def close_drawer(app):
    app.find("[data-testid=pushimi-detajet] [data-testid=mbyll]").click()
    app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, "[data-testid=pushimi-detajet]"), "the drawer stayed open")
