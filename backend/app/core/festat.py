"""Working days for legal deadlines (LPPA, Law 05/L-031: a deadline whose last day falls on
a Saturday, Sunday or an official holiday ends on the next working day).

Official holidays of Kosovo (Law on Official Holidays):
- fixed: 1–2 January, 7 January (Orthodox Christmas), 17 February (Independence Day),
  9 April (Constitution Day), 1 May, 9 May (Europe Day), 25 December (Catholic Christmas);
- Catholic and Orthodox Easter (calculated here);
- Eid al-Fitr and Eid al-Adha (lunar: the dates of BAJRAMET, below);
- a holiday that falls on a Sunday makes the next working day free.
"""

from datetime import date, timedelta
from functools import lru_cache

FIXED = [(1, 1), (1, 2), (1, 7), (2, 17), (4, 9), (5, 1), (5, 9), (12, 25)]

# The first day of Eid al-Fitr (Bajrami i Madh) and Eid al-Adha (Kurban Bajrami) as set
# each year by the government decision. Add the next year's dates when they are announced.
BAJRAMET = {
    2024: (date(2024, 4, 10), date(2024, 6, 16)),
    2025: (date(2025, 3, 30), date(2025, 6, 6)),
    2026: (date(2026, 3, 20), date(2026, 5, 27)),
    2027: (date(2027, 3, 10), date(2027, 5, 17)),
}


def catholic_easter(year):
    """Easter Sunday (Gregorian calendar; anonymous Gregorian algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7  # noqa: E741
    m = (a + 11 * h + 22 * l) // 451
    month, day = divmod(h + l - 7 * m + 114, 31)
    return date(year, month, day + 1)


def orthodox_easter(year):
    """Orthodox Easter Sunday (Julian computus, shown in the Gregorian calendar; 1900–2099)."""
    a, b, c = year % 4, year % 7, year % 19
    d = (19 * c + 15) % 30
    e = (2 * a + 4 * b - d + 34) % 7
    month, day = divmod(d + e + 114, 31)
    return date(year, month, day + 1) + timedelta(days=13)


@lru_cache(maxsize=64)
def holidays(year):
    """Every non-working holiday of the year (including the Monday after one on a Sunday)."""
    days = {date(year, m, d) for m, d in FIXED}
    days |= {catholic_easter(year), orthodox_easter(year)}
    days |= set(BAJRAMET.get(year, ()))
    for day in sorted(days):
        if day.weekday() == 6:  # Sunday → the next working day is free
            substitute = day + timedelta(days=1)
            while substitute.weekday() >= 5 or substitute in days:
                substitute += timedelta(days=1)
            days.add(substitute)
    return frozenset(days)


def is_working_day(day):
    return day.weekday() < 5 and day not in holidays(day.year)


def next_working_day(day):
    """`day` itself if it is a working day, otherwise the first working day after it."""
    while not is_working_day(day):
        day += timedelta(days=1)
    return day
