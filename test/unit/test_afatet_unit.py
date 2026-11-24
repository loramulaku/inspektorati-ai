"""Unit tests (STEP 22): legal deadlines — working days, roll-over, the one-time extension
(LPPA Art. 99), duration / within the deadline, remaining days and the summary."""

from datetime import date

import pytest

from app.core.errors import ApiError
from app.core.festat import catholic_easter, holidays, is_working_day, next_working_day, orthodox_easter
from app.services import afatet


# --- working days ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("year, catholic, orthodox", [
    (2025, date(2025, 4, 20), date(2025, 4, 20)),
    (2026, date(2026, 4, 5), date(2026, 4, 12)),
    (2027, date(2027, 3, 28), date(2027, 5, 2)),
])
def test_easter_dates(year, catholic, orthodox):
    assert catholic_easter(year) == catholic
    assert orthodox_easter(year) == orthodox


def test_fixed_holidays_and_the_monday_after_a_sunday_holiday():
    days = holidays(2026)
    assert {date(2026, 1, 1), date(2026, 1, 2), date(2026, 1, 7), date(2026, 2, 17), date(2026, 4, 9),
            date(2026, 5, 1), date(2026, 5, 9), date(2026, 12, 25)} <= days
    assert date(2026, 4, 6) in days and date(2026, 4, 13) in days  # Mondays after both Easters (Sundays)
    assert date(2026, 3, 20) in days and date(2026, 5, 27) in days  # the two Bajrams of 2026
    assert date(2027, 5, 9).weekday() == 6 and date(2027, 5, 10) in holidays(2027)  # Europe Day on a Sunday


def test_next_working_day():
    assert next_working_day(date(2026, 11, 9)) == date(2026, 11, 9)  # a Monday
    assert next_working_day(date(2026, 11, 14)) == date(2026, 11, 16)  # Saturday → Monday
    assert not is_working_day(date(2026, 12, 25)) and next_working_day(date(2026, 12, 25)) == date(2026, 12, 28)


# --- the deadline of a case --------------------------------------------------------------------------------

@pytest.mark.parametrize("start, days, expected", [
    (date(2026, 11, 2), 7, date(2026, 11, 9)),     # lands on a Monday: unchanged
    (date(2026, 11, 7), 7, date(2026, 11, 16)),    # lands on a Saturday → Monday
    (date(2026, 12, 18), 7, date(2026, 12, 28)),   # lands on Christmas (Friday) → Monday
    (date(2026, 3, 30), 7, date(2026, 4, 7)),      # lands on Easter Monday → Tuesday
    (date(2025, 12, 25), 7, date(2026, 1, 5)),     # 1 Jan, 2 Jan, then the weekend → 5 Jan
    (date(2026, 10, 1), 45, date(2026, 11, 16)),   # the general 45 days (15 Nov is a Sunday)
])
def test_initial_deadline_rolls_to_the_next_working_day(start, days, expected):
    assert afatet.initial_deadline(start, days) == expected


def test_decided_within_and_over_the_deadline():
    start = date(2026, 11, 2)  # 7 days → 9 Nov
    on_time = afatet.compute(start, 7, end=date(2026, 11, 9), result="miratuar")
    assert on_time["kohezgjatja_dite"] == 7 and on_time["brenda_afatit"] is True
    assert on_time["dite_mbetur"] is None and on_time["gjendja_afatit"] is None
    late = afatet.compute(start, 7, end=date(2026, 11, 10), result="refuzuar")
    assert late["kohezgjatja_dite"] == 8 and late["brenda_afatit"] is False


def test_rolled_deadline_counts_as_within():
    # 7 days from Saturday 7 Nov is Saturday 14 Nov; decided on Monday 16 Nov = still within
    info = afatet.compute(date(2026, 11, 7), 7, end=date(2026, 11, 16), result="miratuar")
    assert info["afati_efektiv"] == date(2026, 11, 16) and info["brenda_afatit"] is True


def test_the_extension_becomes_the_effective_deadline():
    info = afatet.compute(date(2026, 11, 2), 7, extension=date(2026, 11, 13), end=date(2026, 11, 12),
                          result="miratuar")
    assert info["afati_fillestar"] == date(2026, 11, 9) and info["afati_efektiv"] == date(2026, 11, 13)
    assert info["brenda_afatit"] is True
    assert afatet.compute(date(2026, 11, 2), 7, extension=date(2026, 11, 14))["afati_efektiv"] == date(2026, 11, 16)


@pytest.mark.parametrize("today, remaining, state", [
    (date(2026, 11, 2), 7, "ne_afat"),
    (date(2026, 11, 7), 2, "afer"),      # 2 days left = the threshold
    (date(2026, 11, 9), 0, "afer"),      # the last day
    (date(2026, 11, 10), -1, "kaluar"),  # overdue
])
def test_remaining_days_of_an_open_case(today, remaining, state):
    info = afatet.compute(date(2026, 11, 2), 7, today=today, near_days=2)
    assert info["dite_mbetur"] == remaining and info["gjendja_afatit"] == state
    assert info["brenda_afatit"] is None and info["kohezgjatja_dite"] is None


# --- the one-time extension (LPPA Art. 99) -------------------------------------------------------------------

START = date(2026, 11, 2)  # 7 days → initial 9 Nov; at most 7 more → 16 Nov


def extension(new_date, today=date(2026, 11, 5), reason="Nevojitet ekspertizë", already=False, decided=False):
    afatet.check_extension(START, 7, new_date, reason, already=already, decided=decided, today=today)


def test_a_valid_extension():
    extension(date(2026, 11, 16))
    extension(date(2026, 11, 10), today=date(2026, 11, 9))  # announced on the last day of the deadline


@pytest.mark.parametrize("kwargs, code", [
    ({"new_date": date(2026, 11, 13), "already": True}, "extension_twice"),
    ({"new_date": date(2026, 11, 13), "today": date(2026, 11, 10)}, "extension_late"),
    ({"new_date": date(2026, 11, 17)}, "extension_range"),   # longer than the initial deadline again
    ({"new_date": date(2026, 11, 9)}, "extension_range"),    # not after the initial deadline
    ({"new_date": date(2026, 11, 13), "reason": "  "}, "extension_reason"),
    ({"new_date": date(2026, 11, 13), "decided": True}, "extension_closed"),
])
def test_invalid_extensions(kwargs, code):
    with pytest.raises(ApiError) as error:
        extension(**kwargs)
    assert error.value.code == code


# --- summary and deadline categories ------------------------------------------------------------------------

def row(rezultati, afati, days=None, within=None, lloji="kerkese"):
    return {"rezultati": rezultati, "afati_dite": afati, "kohezgjatja_dite": days, "brenda_afatit": within,
            "lloji": lloji}


def test_summary():
    rows = [row("miratuar", 7, 5, True), row("refuzuar", 7, 9, False), row("hedhur_poshte", 45, 30, True),
            row("pezulluar", 20, 4, True, "ankese"), row("ne_proces", 15), row("ne_proces", 30, lloji="ankese")]
    summary = afatet.summarize(rows)
    assert summary["sipas_rezultatit"] == {"miratuar": 1, "refuzuar": 1, "hedhur_poshte": 1, "pezulluar": 1,
                                           "ne_proces": 2}
    assert summary["mesatarja_vendosjes"] == 12.0  # (5 + 9 + 30 + 4) / 4
    categories = {c["afati"]: c for c in summary["sipas_afatit"]}
    assert [c["afati"] for c in summary["sipas_afatit"]] == [7, 10, 15, 30, 45, 60, "te_tjera"]
    assert categories[7] == {"afati": 7, "lende": 2, "dite": 14, "jashte_afatit": 1}
    assert categories[15]["lende"] == 0  # open cases are not 'të shqyrtuara'
    assert categories[45] == {"afati": 45, "lende": 1, "dite": 30, "jashte_afatit": 0}
    assert categories["te_tjera"] == {"afati": "te_tjera", "lende": 1, "dite": 4, "jashte_afatit": 0}
    assert summary["totali"] == {"lende": 6, "te_shqyrtuara": 4, "dite": 48, "jashte_afatit": 1}
    assert summary["brenda_afatit"] == 3
    assert summary["sipas_llojit"] == {"kerkese": 4, "ankese": 2}


def test_empty_summary():
    summary = afatet.summarize([])
    assert summary["mesatarja_vendosjes"] is None and summary["totali"]["lende"] == 0
    assert [c["afati"] for c in summary["sipas_afatit"]] == [7, 10, 15, 30, 45, 60]


def test_average_rounds_half_up_like_excel():
    assert afatet.average(49, 4) == 12.3 and afatet.average(10, 4) == 2.5 and afatet.average(0, 0) is None


def test_seconds_until_the_daily_hour():
    from datetime import datetime

    assert afatet.seconds_until(8, datetime(2026, 11, 22, 7, 0)) == 3600
    assert afatet.seconds_until(8, datetime(2026, 11, 22, 9, 0)) == 23 * 3600
