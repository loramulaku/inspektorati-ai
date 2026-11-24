"""Legal deadlines of a case (LPPA, Law 05/L-031), computed on read; and the daily alerts.

- afati_fillestar = data_fillimit + afati_dite calendar days; if that day is a weekend
  or an official holiday the deadline ends on the next working day.
- afati_efektiv = the extension date (Art. 99, also moved to a working day) or the above.
- kohezgjatja_dite = data_perfundimit − data_fillimit (calendar days).
- brenda_afatit = data_perfundimit <= afati_efektiv (decided cases only).
- dite_mbetur = afati_efektiv − today (open cases; negative = overdue).
A case is OPEN while rezultati = 'ne_proces'; every other result is a decision with
data_perfundimit.
"""

import asyncio
import logging
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import config
from app.core.errors import ApiError
from app.core.festat import next_working_day
from app.db.models import Kerkese, LlojParashtrese, Njoftim, Perdorues

log = logging.getLogger(__name__)

GENERAL_DEADLINE_DAYS = 45  # LPPA Art. 98.2
BUCKETS = (7, 10, 15, 30, 45, 60)
OTHER_BUCKET = "te_tjera"
OPEN = "ne_proces"
NEAR, OVERDUE, ON_TIME = "afer", "kaluar", "ne_afat"

EXTENSION_TWICE = "Afati mund të shtyhet vetëm një herë (LPPA, Neni 99)"
EXTENSION_LATE = "Shtyrja duhet të njoftohet brenda afatit fillestar (LPPA, Neni 99)"
EXTENSION_RANGE = "Afati i ri duhet të jetë pas afatit fillestar dhe jo më i gjatë se edhe një herë afati fillestar"
EXTENSION_REASON = "Shënoni arsyen e shtyrjes së afatit"
EXTENSION_CLOSED = "Afati i një lënde të vendosur nuk shtyhet"


def start_date(case):
    if case.data_fillimit:
        return case.data_fillimit
    return case.created_at.date() if case.created_at else date.today()


def deadline_days(db: Session, case):
    if case.afati_dite:
        return case.afati_dite
    if case.lloji_parashtreses_id:
        lloji = db.get(LlojParashtrese, case.lloji_parashtreses_id)
        if lloji:
            return lloji.afati_dite
    return GENERAL_DEADLINE_DAYS


def initial_deadline(start, days):
    return next_working_day(start + timedelta(days=days))


def compute(start, days, extension=None, end=None, result=OPEN, today=None, near_days=None):
    """The computed deadline fields of one case."""
    today = today or date.today()
    near_days = config.AFAT_PARALAJMERIM_DITE if near_days is None else near_days
    initial = initial_deadline(start, days)
    effective = next_working_day(extension) if extension else initial
    decided = result != OPEN and end is not None
    remaining = None if decided else (effective - today).days
    state = None
    if not decided:
        state = OVERDUE if remaining < 0 else NEAR if remaining <= near_days else ON_TIME
    return {
        "afati_fillestar": initial,
        "afati_efektiv": effective,
        "kohezgjatja_dite": (end - start).days if decided else None,
        "brenda_afatit": (end <= effective) if decided else None,
        "dite_mbetur": remaining,
        "gjendja_afatit": state,
    }


def check_extension(start, days, new_date, reason, already, decided, today=None):
    """LPPA Art. 99: once; notified within the initial deadline; at most the initial deadline again."""
    today = today or date.today()
    if decided:
        raise ApiError(status.HTTP_409_CONFLICT, "extension_closed", EXTENSION_CLOSED)
    if already:
        raise ApiError(status.HTTP_409_CONFLICT, "extension_twice", EXTENSION_TWICE)
    if not (reason or "").strip():
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "extension_reason", EXTENSION_REASON)
    initial = initial_deadline(start, days)
    if today > initial:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "extension_late", EXTENSION_LATE)
    longest = next_working_day(start + timedelta(days=2 * days))
    if not initial < new_date <= longest:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "extension_range", EXTENSION_RANGE,
                       extra={"afati_fillestar": initial.isoformat(), "afati_maksimal": longest.isoformat()})


def average(total, count):
    """One decimal, rounded half up like Excel (12.25 → 12.3); None without cases."""
    if not count:
        return None
    return float((Decimal(total) / Decimal(count)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def bucket(days):
    return days if days in BUCKETS else OTHER_BUCKET


def summarize(rows):
    """The summary of register rows (dicts with rezultati, lloji, afati_dite, kohezgjatja_dite,
    brenda_afatit). Deadline categories count the DECIDED cases ('të shqyrtuara')."""
    decided = [r for r in rows if r["rezultati"] != OPEN]
    by_result = {k: 0 for k in ("miratuar", "refuzuar", "hedhur_poshte", "pezulluar", OPEN)}
    for r in rows:
        by_result[r["rezultati"]] += 1
    categories = {b: {"afati": b, "lende": 0, "dite": 0, "jashte_afatit": 0} for b in BUCKETS}
    for r in decided:
        key = bucket(r["afati_dite"])
        row = categories.setdefault(key, {"afati": key, "lende": 0, "dite": 0, "jashte_afatit": 0})
        row["lende"] += 1
        row["dite"] += r["kohezgjatja_dite"]
        row["jashte_afatit"] += 0 if r["brenda_afatit"] else 1
    total_days = sum(r["kohezgjatja_dite"] for r in decided)
    within = sum(1 for r in decided if r["brenda_afatit"])
    return {
        "sipas_rezultatit": by_result,
        "mesatarja_vendosjes": average(total_days, len(decided)),
        "sipas_afatit": list(categories.values()),
        "totali": {"lende": len(rows), "te_shqyrtuara": len(decided), "dite": total_days,
                   "jashte_afatit": len(decided) - within},
        "brenda_afatit": within,
        "sipas_llojit": {"kerkese": sum(1 for r in rows if r["lloji"] == "kerkese"),
                         "ankese": sum(1 for r in rows if r["lloji"] == "ankese")},
    }


# --- alerts ------------------------------------------------------------------------------------------------

def open_cases(db: Session):
    return db.scalars(select(Kerkese).where(Kerkese.rezultati == OPEN, Kerkese.status.notin_(("anuluar", "mbyllur")))
                      .order_by(Kerkese.id)).all()


def alerts(db: Session, today=None):
    """The open cases near their deadline or overdue: [(case, computed)], most urgent first."""
    today = today or date.today()
    found = []
    for case in open_cases(db):
        info = compute(start_date(case), deadline_days(db, case), case.afat_shtyrje_data, today=today)
        if info["gjendja_afatit"] in (NEAR, OVERDUE):
            found.append((case, info))
    return sorted(found, key=lambda pair: pair[1]["dite_mbetur"])


def _sent_today(db, user_id, kerkesa_id, kodi, today):
    query = select(func.count()).select_from(Njoftim).where(
        Njoftim.perdoruesi_id == user_id, Njoftim.kodi == kodi, func.date(Njoftim.created_at) == today)
    query = query.where(Njoftim.kerkesa_id == kerkesa_id) if kerkesa_id else query.where(Njoftim.kerkesa_id.is_(None))
    return db.scalar(query) > 0


def send_daily_alerts(db: Session, today=None):
    """One notification per near / overdue case to its assigned inspector, and one summary per
    director; never twice on the same day. Returns (inspector notifications, director summaries)."""
    today = today or date.today()
    created = datetime.combine(today, datetime.now().time().replace(microsecond=0))  # "sent today" is by this date
    found = alerts(db, today)
    sent = 0
    for case, info in found:
        if not case.inspektori_id:
            continue
        overdue = info["gjendja_afatit"] == OVERDUE
        kodi = "afat_kaluar" if overdue else "afat_afer"
        if _sent_today(db, case.inspektori_id, case.id, kodi, today):
            continue
        days = abs(info["dite_mbetur"])
        teksti = (f"Afati i lëndës {case.numri_gjurmimit} ka kaluar {days} ditë më parë" if overdue
                  else f"Lënda {case.numri_gjurmimit} ka edhe {days} ditë deri në afat")
        db.add(Njoftim(perdoruesi_id=case.inspektori_id, kerkesa_id=case.id, lloji="afat", kodi=kodi,
                       teksti=teksti, parametrat={"dite": days}, created_at=created))
        sent += 1
    near = sum(1 for _, info in found if info["gjendja_afatit"] == NEAR)
    overdue = len(found) - near
    summaries = 0
    if found:
        directors = db.scalars(select(Perdorues).where(Perdorues.role == "drejtor", Perdorues.aktiv.is_(True))).all()
        for director in directors:
            if _sent_today(db, director.id, None, "afat_permbledhje", today):
                continue
            db.add(Njoftim(perdoruesi_id=director.id, kerkesa_id=None, lloji="afat", kodi="afat_permbledhje",
                           teksti=f"Afatet sot: {near} lëndë afër afatit, {overdue} jashtë afatit",
                           parametrat={"afer": near, "kaluar": overdue}, created_at=created))
            summaries += 1
    db.commit()
    return sent, summaries


def _run_once():
    from app.db.session import SessionLocal

    with SessionLocal() as db:
        sent, summaries = send_daily_alerts(db)
        log.info("deadline alerts: %s to inspectors, %s summaries to directors", sent, summaries)


def seconds_until(hour, now=None):
    now = now or datetime.now()
    target = datetime.combine(now.date(), time(hour))
    if target <= now:
        target += timedelta(days=1)
    return (target - now).total_seconds()


async def daily_alerts_loop():
    """Started with the app: runs now if today's hour has passed (a run is never repeated the
    same day), then every day at AFAT_NJOFTIM_ORA."""
    if datetime.now().hour >= config.AFAT_NJOFTIM_ORA:
        await _safe_run()
    while True:
        await asyncio.sleep(seconds_until(config.AFAT_NJOFTIM_ORA))
        await _safe_run()


async def _safe_run():
    try:
        await asyncio.to_thread(_run_once)
    except Exception:  # noqa: BLE001 — a failed run must not stop the loop
        log.exception("deadline alerts failed")
