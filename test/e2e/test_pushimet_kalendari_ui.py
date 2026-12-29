"""Selenium (STEP 29): the leave calendar of the director and "Pushimet e mia" of an inspector.

Date rule: data_parashikuar_kthimit is the planned RETURN day (the first day back): a bar covers the
start .. the day before, the return day is marked ↩, late days run from the planned return to the day
before the actual one. The dates are relative to today, so the tests keep working on any day.
"""

from datetime import date, timedelta

from selenium.common.exceptions import NoSuchElementException, StaleElementReferenceException
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

from leave_calendar import (
    CALENDAR, add_leave, bars, close_drawer, field, month_of, open_calendar, open_leave, record_return, set_date,
    wait_bars,
)

TODAY = date.today()


def login(app, user, path):
    app.login(user["email"], user["password"], expect_path=path)


def user_id(seed_user, api):
    status, me = api._call("GET", "/auth/me", token=api.token(seed_user))
    assert status == 200, me
    return me["id"]


def dmy(day):
    return day.strftime("%d.%m.%Y")


def monday(day):
    return day - timedelta(days=day.weekday())


def first_of_next_month(day, ahead=1):
    year, month = day.year, day.month + ahead
    year, month = year + (month - 1) // 12, (month - 1) % 12 + 1
    return date(year, month, 1)


def week_row(app, day):
    """The calendar's week row (Monday first) that contains `day`."""
    return app.find(f"[data-testid=java][data-from='{monday(day).isoformat()}']")


def pieces(app, leave_id):
    """(week Monday, first column, last column) of each piece of the leave's bar, in order."""
    result = []
    for bar in bars(app, leave_id):
        row = bar.find_element(By.XPATH, "./ancestor::*[@data-testid='java']")
        result.append((row.get_attribute("data-from"), int(bar.get_attribute("data-start")), int(bar.get_attribute("data-end"))))
    return sorted(result)


def part_days(app, leave_id, kind):
    """How many days the leave's late / overdue part covers in the shown month."""
    total = 0
    for bar in bars(app, leave_id):
        for part in bar.find_elements(By.CSS_SELECTOR, f"[data-kind='{kind}']"):
            total += int(part.get_attribute("data-end")) - int(part.get_attribute("data-start")) + 1
    return total


def badge(drawer):
    return drawer.find_element(By.CSS_SELECTOR, "[data-testid=statusi]")


# --- the "Pushimet" page -------------------------------------------------------------------------------

def test_the_table_is_gone_and_the_button_opens_the_calendar(app, seed_users):
    login(app, seed_users["drejtor"], "/drejtor")
    app.find("[data-testid=sidebar] a[data-nav='/drejtor/pushimet']").click()
    app.wait_path("/drejtor/pushimet")
    app.wait_text("Cakto pushim")
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=pushimet]")
    assert "Pushimet e regjistruara" not in app.text() and "Regjistro kthimin" not in app.text()
    button = app.find("[data-testid=kalendari-link]")
    assert button.text == "Kalendari i pushimeve →" and button.find_elements(By.TAG_NAME, "svg")
    assert "bg-primary" in button.get_attribute("class")  # the primary style
    button.click()
    app.wait_path(CALENDAR)

    def crumbs_now(d):  # the header re-renders with the new page: read it again until it shows the calendar
        try:
            text = d.find_element(By.CSS_SELECTOR, "[data-testid=breadcrumb]").text.replace("\n", " ")
        except (NoSuchElementException, StaleElementReferenceException):
            return False
        return text if text.endswith("Kalendari i pushimeve") else False

    crumbs = app.wait(crumbs_now, "the breadcrumb never showed the calendar")
    assert "Paneli" in crumbs and "Pushimet" in crumbs and crumbs.endswith("Kalendari i pushimeve")
    months = ["Janar", "Shkurt", "Mars", "Prill", "Maj", "Qershor", "Korrik", "Gusht", "Shtator", "Tetor", "Nëntor", "Dhjetor"]
    assert app.find("[data-testid=muaji]").text == f"{months[TODAY.month - 1]} {TODAY.year}"
    heads = app.find("[data-testid=kalendari]").text.split("\n")[:7]
    assert heads == ["HËN", "MAR", "MËR", "ENJ", "PRE", "SHT", "DIE"]  # Monday first
    assert app.find(f"[data-testid=dita][data-date='{TODAY.isoformat()}']").get_attribute("data-today") == "true"
    legend = app.find("[data-testid=legjenda]").text
    for text in ("Në pushim", "Pritet kthimi", "U kthye në kohë", "U kthye me vonesë", "E planifikuar",
                 "Ditët e vonesës", "Dita e kthimit"):
        assert text in legend
    # ‹ › and Sot
    app.find("[data-testid=muaji-pas]").click()
    app.wait(lambda d: "muaji=" in d.current_url)
    app.find("[data-testid=sot]").click()
    app.wait(lambda d: "muaji=" not in d.current_url)
    # back to "Pushimet"
    app.find("[data-testid=kthehu]").click()
    app.wait_path("/drejtor/pushimet")


def test_clicking_a_day_does_nothing_only_a_bar_opens_its_details(app, api, seed_users):
    """STEP 36: a day of the calendar is not a link any more (it used to open the form with ?fillimi=)."""
    resting = api.create_user("inspektor", emri="Klik")
    leave_id = add_leave(resting["id"], TODAY + timedelta(days=1), TODAY + timedelta(days=4))
    login(app, seed_users["drejtor"], "/drejtor")
    open_calendar(app, month_of(TODAY), resting["id"])  # its bar, also when other tests crowd these days
    url = app.driver.current_url
    for day in (TODAY, TODAY + timedelta(days=2)):  # an empty day and a day under the bar
        cell = app.find(f"[data-testid=dita][data-date='{day.isoformat()}']")
        assert cell.tag_name == "div" and cell.get_attribute("role") is None and cell.get_attribute("tabindex") is None
        app.driver.execute_script("arguments[0].click()", cell)  # on the cell itself, never on the bar
    assert app.driver.current_url == url and "fillimi=" not in url
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=pushimi-detajet]")
    assert not app.driver.find_elements(By.CSS_SELECTOR, "button[data-testid=dita], a[data-testid=dita]")
    drawer = open_leave(app, leave_id)
    assert field(drawer, "inspektori") == "Klik Selenium"


def test_the_form_refuses_a_start_in_the_past_and_a_return_not_after_the_start(app, api, seed_users):
    """STEP 36: the pickers offer no past day, the form says why, and the server refuses it too."""
    resting = api.create_user("inspektor", emri="Dita")
    day = first_of_next_month(TODAY, 2) + timedelta(days=9)
    login(app, seed_users["drejtor"], "/drejtor")
    app.open("/drejtor/pushimet")
    start = app.find("#p-fillimi")
    assert start.get_attribute("min") == TODAY.isoformat()
    assert app.find("#p-kthimi").get_attribute("min") == (TODAY + timedelta(days=1)).isoformat()
    app.find(f"#p-inspektori option[value='{resting['id']}']").click()
    set_date(app, "#p-fillimi", (TODAY - timedelta(days=1)).isoformat())
    set_date(app, "#p-kthimi", (TODAY + timedelta(days=3)).isoformat())
    app.click_text("Ruaj pushimin", "button")
    app.wait_text("Data e fillimit nuk mund të jetë në të kaluarën.")
    set_date(app, "#p-fillimi", day.isoformat())
    app.wait(lambda d: d.find_element(By.CSS_SELECTOR, "#p-kthimi").get_attribute("min") == (day + timedelta(days=1)).isoformat())
    set_date(app, "#p-kthimi", day.isoformat())
    app.click_text("Ruaj pushimin", "button")
    app.wait_text("Data e parashikuar e kthimit duhet të jetë pas datës së fillimit.")
    director = api.token(seed_users["drejtor"])
    status, body = api._call("POST", f"/inspektore/{resting['id']}/pushim", {
        "lloji": "vjetor", "data_fillimit": (TODAY - timedelta(days=1)).isoformat(),
        "data_parashikuar_kthimit": (TODAY + timedelta(days=3)).isoformat()}, token=director)
    assert status == 422 and body["code"] == "leave_start_past"

    set_date(app, "#p-kthimi", (day + timedelta(days=4)).isoformat())
    set_date(app, "#p-kthimi", (day + timedelta(days=4)).isoformat())
    app.click_text("Ruaj pushimin", "button")
    app.wait_text("Pushimi për Dita Selenium u ruajt.")
    link = app.find("[data-testid=toast-link]")
    assert link.text == "Kalendari i pushimeve"
    link.click()
    app.wait(lambda d: d.current_url.endswith(f"{CALENDAR}?muaji={month_of(day)}"))
    app.find("[data-testid=legjenda]")
    bar = app.wait(lambda d: [b for b in d.find_elements(By.CSS_SELECTOR, "[data-testid=pushim-bar]")
                              if "Dita Selenium" in b.get_attribute("aria-label")])[0]
    assert bar.get_attribute("data-status") == "planned"


# --- the bars ------------------------------------------------------------------------------------------

def test_a_bar_runs_from_the_start_to_the_day_before_the_return_also_across_two_months(app, api, seed_users):
    inspector = api.create_user("inspektor", emri="Bedredin")
    first = first_of_next_month(TODAY, 2)
    start, back = first - timedelta(days=3), first + timedelta(days=2)  # 3 days in one month, 2 in the next
    leave_id = add_leave(inspector["id"], start, back)
    login(app, seed_users["drejtor"], "/drejtor")

    def expected(days):
        result = {}
        for day in days:
            key = monday(day).isoformat()
            lo, hi = result.get(key, (7, -1))
            result[key] = (min(lo, day.weekday()), max(hi, day.weekday()))
        return sorted((k, lo, hi) for k, (lo, hi) in result.items())

    away = [start + timedelta(days=i) for i in range((back - start).days)]
    for month in (month_of(start), month_of(back)):
        open_calendar(app, month, inspector["id"])
        wait_bars(app, leave_id)
        shown = [p for p in expected(away) if app.driver.find_elements(By.CSS_SELECTOR, f"[data-testid=java][data-from='{p[0]}']")]
        assert pieces(app, leave_id) == shown, month
        label = bars(app, leave_id)[0].get_attribute("aria-label")
        # STEP 42: the bar says who, which leave and until when, as when filtered one by one
        assert label.startswith(f"Bedredin Selenium · Pushim vjetor · kthim {back.strftime('%d.%m')}")
        # the return day is marked, on its own column
        mark = app.driver.find_elements(By.CSS_SELECTOR, f"[data-testid=kthimi-dita][data-id='{leave_id}']")
        if app.driver.find_elements(By.CSS_SELECTOR, f"[data-testid=dita][data-date='{back.isoformat()}']"):
            assert [int(m.get_attribute("data-col")) for m in mark] == [back.weekday()]
            assert mark[0].find_element(By.XPATH, "./ancestor::*[@data-testid='java']").get_attribute("data-from") == monday(back).isoformat()


def test_every_status_has_its_colour_icon_and_text(app, api, seed_users):
    by = user_id(seed_users["drejtor"], api)
    cases = {}  # status -> (inspector, leave id, the month to show)

    def case(status, name, start, back, **kw):
        inspector = api.create_user("inspektor", emri=name)
        cases[status] = (inspector, add_leave(inspector["id"], start, back, by=by, **kw), month_of(back - timedelta(days=1)))

    case("onLeave", "Ana", TODAY - timedelta(days=2), TODAY + timedelta(days=3))
    case("overdue", "Vonesa", TODAY - timedelta(days=8), TODAY - timedelta(days=2))  # 2 days, no return recorded
    case("returned", "Kohe", TODAY - timedelta(days=10), TODAY - timedelta(days=5), actual=TODAY - timedelta(days=5), ne_kohe=True)
    case("late", "Mevonese", TODAY - timedelta(days=12), TODAY - timedelta(days=6), actual=TODAY - timedelta(days=3),
         ne_kohe=False, verejtje="Kthim me vonesë: 3 ditë")
    case("planned", "Ardhshme", TODAY + timedelta(days=5), TODAY + timedelta(days=9))
    texts = {"onLeave": "Në pushim", "overdue": "Pritet kthimi — 2 ditë vonesë", "returned": "U kthye në kohë",
             "late": "U kthye me vonesë", "planned": "E planifikuar"}
    colours = {"onLeave": "bg-warning-bg", "overdue": "bg-warning-bg", "returned": "bg-success-bg",
               "late": "bg-danger-bg", "planned": "border-dashed"}

    login(app, seed_users["drejtor"], "/drejtor")
    for status, (inspector, leave_id, month) in cases.items():
        open_calendar(app, month, inspector["id"])
        shown = wait_bars(app, leave_id)
        assert {b.get_attribute("data-status") for b in shown} == {status}
        first = shown[0]
        assert first.find_elements(By.TAG_NAME, "svg"), status  # an icon, never a colour alone
        assert texts[status] in first.get_attribute("aria-label"), status
        assert colours[status] in first.get_attribute("class"), status
        assert app.driver.find_elements(By.CSS_SELECTOR, f"[data-testid=legjenda] [data-status='{status}']")
    # the extra parts: 2 overdue days (striped), 3 late days (red), drawn after the planned return
    inspector, leave_id, month = cases["overdue"]
    open_calendar(app, month, inspector["id"])
    wait_bars(app, leave_id)
    assert part_days(app, leave_id, "overdue") == 2 and part_days(app, leave_id, "late") == 0
    inspector, leave_id, month = cases["late"]
    open_calendar(app, month, inspector["id"])
    wait_bars(app, leave_id)
    assert part_days(app, leave_id, "late") == 3
    late_part = app.find(f"[data-testid=pushim-bar][data-id='{leave_id}'] [data-kind=late]")
    assert "bg-danger" in late_part.get_attribute("class")


# --- the details drawer -------------------------------------------------------------------------------

def test_the_details_panel_shows_everything_the_table_did(app, api, seed_users):
    inspector = api.create_user("inspektor", emri="Detaje")
    director = api.token(seed_users["drejtor"])
    start, back = TODAY - timedelta(days=9), TODAY - timedelta(days=3)
    # a leave in the past goes straight in the database (the form takes no past dates, STEP 36)
    leave_id = add_leave(inspector["id"], start, back, lloji="mjekesor", by=user_id(seed_users["drejtor"], api))
    assert api._call("PATCH", f"/pushim/{leave_id}/kthim", {"data_reale_kthimit": TODAY.isoformat()}, token=director)[0] == 200

    login(app, seed_users["drejtor"], "/drejtor")
    open_calendar(app, month_of(back), inspector["id"])
    drawer = open_leave(app, leave_id)
    assert field(drawer, "inspektori") == "Detaje Selenium"
    assert field(drawer, "lloji").endswith("Pushim mjekësor")
    assert field(drawer, "periudha").endswith(f"{dmy(start)} – {dmy(back - timedelta(days=1))}")  # the days away
    assert field(drawer, "kthimi-planifikuar").endswith(dmy(back))
    assert field(drawer, "kthimi-real").endswith(dmy(TODAY))
    assert field(drawer, "verejtja").endswith("Kthim me vonesë: 3 ditë")
    assert field(drawer, "regjistruar-nga").endswith("Drita Gashi")
    assert badge(drawer).text == "U kthye me vonesë"
    assert not drawer.find_elements(By.CSS_SELECTOR, "[data-testid=kthimi]")  # already back: nothing to record
    # Esc closes it
    drawer.send_keys("\ue00c")
    app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, "[data-testid=pushimi-detajet]"), "Esc did not close it")


def test_recording_the_return_from_the_panel_updates_the_colour(app, api, seed_users):
    overdue = api.create_user("inspektor", emri="Kthehet")
    overdue_leave = add_leave(overdue["id"], TODAY - timedelta(days=6), TODAY - timedelta(days=2))
    away = api.create_user("inspektor", emri="Herët")
    away_leave = add_leave(away["id"], TODAY - timedelta(days=3), TODAY + timedelta(days=2))
    login(app, seed_users["drejtor"], "/drejtor")

    # overdue → back today, 2 days late: the bar turns red at once
    open_calendar(app, month_of(TODAY - timedelta(days=3)), overdue["id"])
    assert {b.get_attribute("data-status") for b in wait_bars(app, overdue_leave)} == {"overdue"}
    drawer = open_leave(app, overdue_leave)
    assert badge(drawer).text == "Pritet kthimi — 2 ditë vonesë"
    assert field(drawer, "kthimi-real").endswith("Ende e paregjistruar")
    # the same rules as before: not before the start, not in the future
    record_return(app, (TODAY - timedelta(days=7)).isoformat())
    app.wait_text("Data e kthimit nuk mund të jetë para fillimit të pushimit")
    record_return(app, (TODAY + timedelta(days=1)).isoformat())
    app.wait_text("Kthimi mund të regjistrohet vetëm pasi të ketë ndodhur (sot ose më herët)")
    record_return(app, TODAY.isoformat())
    app.wait_text("Kthimi u regjistrua.")
    app.wait(lambda d: {b.get_attribute("data-status") for b in bars(app, overdue_leave)} == {"late"}, "the bar did not turn red")
    drawer = app.find(f"[data-testid=pushimi-detajet][data-id='{overdue_leave}']")
    app.wait(lambda d: badge(drawer).text == "U kthye me vonesë")
    assert field(drawer, "verejtja").endswith("Kthim me vonesë: 2 ditë")
    assert not drawer.find_elements(By.CSS_SELECTOR, "[data-testid=kthimi]")
    assert part_days(app, overdue_leave, "late") == 2 and part_days(app, overdue_leave, "overdue") == 0
    close_drawer(app)

    # on leave → back today, before the planned day: green, and back in the rotation
    open_calendar(app, month_of(TODAY), away["id"])
    open_leave(app, away_leave)
    record_return(app, note="U kthye më herët")
    app.wait(lambda d: {b.get_attribute("data-status") for b in bars(app, away_leave)} == {"returned"}, "the bar did not turn green")
    drawer = app.find(f"[data-testid=pushimi-detajet][data-id='{away_leave}']")
    assert badge(drawer).text == "U kthye në kohë" and field(drawer, "verejtja").endswith("U kthye më herët")
    queue = api._call("GET", "/kerkesa/per-caktim", token=api.token(seed_users["drejtor"]))[1]
    assert away["id"] in [i["id"] for i in queue["te_lire"]]


def test_a_planned_leave_is_cancelled_from_its_panel(app, api, seed_users):
    """STEP 36: "Anulo pushimin" (planned leaves only), confirmed with an optional reason: the bar is gone,
    the inspector is back in the rotation and gets a notification; a leave that started has no button."""
    planned = api.create_user("inspektor", emri="Anulim")
    start, back = TODAY + timedelta(days=2), TODAY + timedelta(days=6)
    director = api.token(seed_users["drejtor"])
    status, body = api._call("POST", f"/inspektore/{planned['id']}/pushim", {
        "lloji": "vjetor", "data_fillimit": start.isoformat(), "data_parashikuar_kthimit": back.isoformat()}, token=director)
    assert status == 201, body
    leave_id = body["id"]
    started = api.create_user("inspektor", emri="Filluar")
    started_leave = add_leave(started["id"], TODAY, TODAY + timedelta(days=3))
    login(app, seed_users["drejtor"], "/drejtor")

    open_calendar(app, month_of(TODAY), started["id"])
    drawer = open_leave(app, started_leave)
    assert not drawer.find_elements(By.CSS_SELECTOR, "[data-testid=anulo-pushimin]")
    assert drawer.find_elements(By.CSS_SELECTOR, "[data-testid=kthimi]")
    close_drawer(app)

    open_calendar(app, month_of(start), planned["id"])
    drawer = open_leave(app, leave_id)
    assert not drawer.find_elements(By.CSS_SELECTOR, "[data-testid=kthimi]")  # nothing to return from yet
    drawer.find_element(By.CSS_SELECTOR, "[data-testid=anulo-pushimin]").click()
    dialog = app.find("[data-testid=dialog]")
    assert dialog.get_attribute("aria-label") == "Anulo pushimin e planifikuar?"
    # Esc closes the dialog only, the panel stays
    dialog.find_element(By.CSS_SELECTOR, "#arsyeja").send_keys("\ue00c")
    app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, "[data-testid=dialog]"), "Esc did not close the dialog")
    assert app.driver.find_elements(By.CSS_SELECTOR, f"[data-testid=pushimi-detajet][data-id='{leave_id}']")
    app.find("[data-testid=anulo-pushimin]").click()
    app.type("[data-testid=dialog] #arsyeja", "U shty për më vonë")
    app.find("[data-testid=dialog] button[type=submit]").click()
    app.wait_text("Pushimi u anulua.")
    app.wait(lambda d: not bars(app, leave_id), "the cancelled leave is still on the calendar")
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=pushimi-detajet]")

    queue = api._call("GET", "/kerkesa/per-caktim", token=director)[1]
    assert planned["id"] in [i["id"] for i in queue["te_lire"]]

    app.logout()
    login(app, planned, "/inspektor")
    notes = app.find("[data-testid=njoftimet]")
    app.wait(lambda d: f"Pushimi juaj {dmy(start)} – {dmy(back)} u anulua nga drejtori." in notes.text)
    open_calendar(app, month_of(start), path="/inspektor/pushimet")
    assert not bars(app, leave_id)


def test_more_than_three_on_a_day_shows_plus_n(app, api, seed_users):
    start = monday(first_of_next_month(TODAY, 5) + timedelta(days=7))  # a Monday nobody else uses
    names = ["Arta", "Besa", "Driton", "Fatos", "Genta"]
    leaves = {}
    for name in names:
        inspector = api.create_user("inspektor", emri=name)
        leaves[name] = add_leave(inspector["id"], start, start + timedelta(days=4))  # Mon – Thu, back Friday
    login(app, seed_users["drejtor"], "/drejtor")
    open_calendar(app, month_of(start))
    row = week_row(app, start)
    app.wait(lambda d: row.find_elements(By.CSS_SELECTOR, "[data-testid=pushim-bar]"))
    shown = row.find_elements(By.CSS_SELECTOR, "[data-testid=pushim-bar]")
    # STEP 42: a week draws every bar that fits its (bigger) cells; at 1366×768 five do not fit, so the
    # cells show the ones that fit and "+N të tjerë"
    app.viewport(1366, 768)
    app.wait(lambda d: row.find_elements(By.CSS_SELECTOR, "[data-testid=me-shume]"), "five leaves fit a 1366×768 week")
    lanes = int(row.get_attribute("data-lanes"))
    shown = row.find_elements(By.CSS_SELECTOR, "[data-testid=pushim-bar]")
    assert 2 <= lanes < 5 and len(shown) == lanes  # stacked
    more = row.find_elements(By.CSS_SELECTOR, "[data-testid=me-shume]")
    assert [m.get_attribute("data-date") for m in more] == [(start + timedelta(days=i)).isoformat() for i in range(4)]
    assert {m.text for m in more} == {f"+{5 - lanes} të tjerë"}
    more[1].click()
    day_list = app.find(f"[data-testid=dita-lista][data-date='{(start + timedelta(days=1)).isoformat()}']")
    assert day_list.text.startswith(f"Në pushim më {dmy(start + timedelta(days=1))}")
    rows = day_list.find_elements(By.CSS_SELECTOR, "button[data-id]")
    assert sorted(int(r.get_attribute("data-id")) for r in rows) == sorted(leaves.values())
    rows[-1].click()
    drawer = app.find("[data-testid=pushimi-detajet]")
    assert field(drawer, "inspektori").endswith("Selenium")
    assert not app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=dita-lista]")


# --- the inspector: only their own ---------------------------------------------------------------------

def test_an_inspector_sees_only_their_own_leaves_the_director_sees_all(app, api, seed_users):
    me = api.create_user("inspektor", emri="Imja")
    other = api.create_user("inspektor", emri="Tjetri")
    mine = add_leave(me["id"], TODAY - timedelta(days=1), TODAY + timedelta(days=4), by=user_id(seed_users["drejtor"], api))
    theirs = add_leave(other["id"], TODAY - timedelta(days=1), TODAY + timedelta(days=4))

    # the API: an inspector gets only their own, never the director's list
    token = api.token(me)
    status, rows = api._call("GET", "/pushimet/te-mia", token=token)
    assert status == 200 and {r["id"] for r in rows} == {mine}
    assert api._call("GET", "/pushimet", token=token)[0] == 403

    login(app, me, "/inspektor")
    app.find("[data-testid=sidebar] a[data-nav='/inspektor/pushimet']").click()
    app.wait_path("/inspektor/pushimet")
    app.wait_text("Pushimet e mia")
    app.find("[data-testid=legjenda]")
    wait_bars(app, mine)
    ids = {int(b.get_attribute("data-id")) for b in app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=pushim-bar]")}
    assert ids == {mine} and not bars(app, theirs)
    assert not app.driver.find_elements(By.CSS_SELECTOR, "#filtri-inspektori")  # no filter
    assert not app.driver.find_elements(By.CSS_SELECTOR, "button[data-testid=dita]")  # days are not clickable
    drawer = open_leave(app, mine)
    assert field(drawer, "inspektori") == "Imja Selenium" and badge(drawer).text == "Në pushim"
    assert field(drawer, "regjistruar-nga").endswith("Drita Gashi")
    assert not drawer.find_elements(By.CSS_SELECTOR, "[data-testid=kthimi]")  # read-only
    close_drawer(app)
    # the director's calendar stays the director's
    app.open(CALENDAR)
    app.wait_path("/inspektor")
    app.logout()

    # the director sees everyone's (other tests' leaves share these days, so through the filter)
    status, rows = api._call("GET", "/pushimet", token=api.token(seed_users["drejtor"]))
    assert status == 200 and {mine, theirs} <= {r["id"] for r in rows}
    login(app, seed_users["drejtor"], "/drejtor")
    open_calendar(app, inspector_id=me["id"])
    wait_bars(app, mine)
    assert not bars(app, theirs)
    app.find(f"#filtri-inspektori option[value='{other['id']}']").click()
    app.wait(lambda d: not bars(app, mine))
    assert wait_bars(app, theirs) and f"inspektori={other['id']}" in app.driver.current_url
    app.find("#filtri-inspektori option[value='']").click()  # "Të gjithë inspektorët"
    app.wait(lambda d: "inspektori=" not in d.current_url)

    def on_today(driver):
        """The leaves the calendar shows on today: its bars, or, when today is crowded, the day's list.
        The URL changes before the calendar re-renders (the router's transition), so this is retried."""
        try:
            more = driver.find_elements(By.CSS_SELECTOR, f"[data-testid=me-shume][data-date='{TODAY.isoformat()}']")
            if not more:
                return {int(b.get_attribute("data-id")) for b in driver.find_elements(By.CSS_SELECTOR, "[data-testid=pushim-bar]")}
            more[0].click()
            ids = {int(r.get_attribute("data-id")) for r in app.find("[data-testid=dita-lista]").find_elements(
                By.CSS_SELECTOR, "button[data-id]")}
            driver.find_element(By.TAG_NAME, "body").send_keys(Keys.ESCAPE)  # closes the list, for a retry
            app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, "[data-testid=dita-lista]"))
            return ids
        except StaleElementReferenceException:
            return set()

    app.wait(lambda d: {mine, theirs} <= on_today(d), "today shows both inspectors' leaves")


# --- a phone ------------------------------------------------------------------------------------------

def test_on_a_phone_the_calendar_is_an_agenda_grouped_by_day(app, api, seed_users):
    me = api.create_user("inspektor", emri="Celulari")
    start = TODAY - timedelta(days=1) if TODAY.day > 1 else TODAY
    leave_id = add_leave(me["id"], start, start + timedelta(days=3))
    login(app, me, "/inspektor")
    app.driver.execute_cdp_cmd("Emulation.setDeviceMetricsOverride",
                               {"width": 390, "height": 844, "deviceScaleFactor": 1, "mobile": True})
    open_calendar(app, path="/inspektor/pushimet")
    assert not app.find("[data-testid=kalendari]").is_displayed()  # no grid on a phone
    agenda = app.find("[data-testid=agjenda]")
    assert agenda.is_displayed()
    days = [d.get_attribute("data-date") for d in agenda.find_elements(By.CSS_SELECTOR, "[data-testid=agjenda-dita]")]
    expected = [(start + timedelta(days=i)).isoformat() for i in range(3)]
    assert days == [d for d in expected if d.startswith(TODAY.strftime("%Y-%m"))]
    group = agenda.find_element(By.CSS_SELECTOR, f"[data-testid=agjenda-dita][data-date='{TODAY.isoformat()}']")
    assert "Sot" in group.find_element(By.TAG_NAME, "h2").text
    item = group.find_element(By.CSS_SELECTOR, f"[data-testid=agjenda-pushim][data-id='{leave_id}']")
    assert item.get_attribute("data-status") == "onLeave" and "Në pushim" in item.text
    item.click()
    drawer = app.find(f"[data-testid=pushimi-detajet][data-id='{leave_id}']")
    assert drawer.size["width"] == 390  # a full-width sheet
    width, content = app.driver.execute_script(
        "return [document.documentElement.clientWidth, document.documentElement.scrollWidth]")
    assert content <= width  # nothing scrolls sideways
