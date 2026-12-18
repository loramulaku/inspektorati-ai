"""The periods of the inspectors' work reports (STEP 30): pure date logic, no database.

- javor (weekly) = Monday–Friday; work done on Saturday or Sunday belongs to that week too.
- gjashtemujor (six-month) = 01.01–30.06 or 01.07–31.12; vjetor (annual) = 01.01–31.12.
- "Është koha" (it is time): from the last working day of the week (Friday, or the working day
  before it when Friday is a holiday), and from the last 5 working days of June / December for
  the six-month and annual reports. Holidays: app/core/festat.py.
- The due day (the reminder) = the last working day of the period.
"""

from datetime import date, timedelta

from app.core.festat import is_working_day

LLOJET = ("javor", "gjashtemujor", "vjetor")
LAST_WORKING_DAYS = 5  # the six-month / annual window
MONTHS = ("Janar", "Shkurt", "Mars", "Prill", "Maj", "Qershor", "Korrik", "Gusht", "Shtator", "Tetor", "Nëntor",
          "Dhjetor")


def period(lloji, day):
    """(first day, last day) of the period of type `lloji` that contains `day`. A week ends on
    Friday: a Saturday or Sunday belongs to the week that started on the Monday before it."""
    if lloji == "javor":
        monday = day - timedelta(days=day.weekday())
        return monday, monday + timedelta(days=4)
    if lloji == "gjashtemujor":
        if day.month <= 6:
            return date(day.year, 1, 1), date(day.year, 6, 30)
        return date(day.year, 7, 1), date(day.year, 12, 31)
    if lloji == "vjetor":
        return date(day.year, 1, 1), date(day.year, 12, 31)
    raise ValueError(lloji)


def week_end(monday):
    """The Sunday of a week: the last day whose work goes into its weekly report."""
    return monday + timedelta(days=6)


def previous(lloji, start):
    """The period before the one that starts on `start`."""
    return period(lloji, start - timedelta(days=1 if lloji != "javor" else 3))


def working_days(start, end):
    days, day = [], start
    while day <= end:
        if is_working_day(day):
            days.append(day)
        day += timedelta(days=1)
    return days


def last_working_day(start, end):
    """The due day: the period's last working day (its last day if it has none)."""
    days = working_days(start, end)
    return days[-1] if days else end


def window_start(lloji, start, end):
    """The first day the button says "Është koha"."""
    if lloji == "javor":
        return last_working_day(start, end)
    days = working_days(date(end.year, end.month, 1), end)
    return days[-LAST_WORKING_DAYS] if len(days) >= LAST_WORKING_DAYS else (days[0] if days else end)


def due_period(lloji, today):
    """The latest period whose "Është koha" window has started by `today`."""
    start, end = period(lloji, today)
    if today >= window_start(lloji, start, end):
        return start, end
    return previous(lloji, start)


def has_ended(end, today):
    return end < today


def fmt(day):
    return day.strftime("%d.%m.%Y")


def label(start, end):
    """The period line of the printed report: "Nga 23.11.2026 deri më 27.11.2026"."""
    return f"Nga {fmt(start)} deri më {fmt(end)}"


def months(start, end):
    """[(year, month)] of the period, in order."""
    result, year, month = [], start.year, start.month
    while (year, month) <= (end.year, end.month):
        result.append((year, month))
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return result


def mondays(start, end):
    """The Mondays of every week that has a day in start..end."""
    monday = start - timedelta(days=start.weekday())
    result = []
    while monday <= end:
        result.append(monday)
        monday += timedelta(days=7)
    return result
