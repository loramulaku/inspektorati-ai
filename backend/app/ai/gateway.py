"""The ONLY door to Gemini (STEP 31): every request of the app and of the scripts goes through call().

It keeps Gemini inside the FREE tier:
- a counter per Google quota day in the database (ai_kuota_ditore). The day is the Pacific date: the
  free daily quota resets at midnight Pacific time. A new day is a new row, so the counter "resets";
- priorities: 1 categorization of new complaints, 2 report wording, 3 everything else. Automatic work
  may use the daily limit minus the reserve (GEMINI_REZERVA, kept for manual runs); report wording
  stops while fewer than GEMINI_RUAJ_KATEGORIZIMIN automatic calls are left, "everything else" while
  fewer than twice that. A refused call raises AIUnavailable at once: the caller uses its template /
  queues the complaint, nothing waits;
- the per-minute limit (GEMINI_LIMITI_MINUTE): a call waits for a free slot up to
  GEMINI_PRITJA_MAX_SEK, else AIUnavailable;
- a 429 for the DAILY quota marks the day exhausted (no call until the reset); a 429 for the
  PER-MINUTE limit waits the seconds Google advises (at most 30) and tries once more;
- a cache by the hash of the whole input (ai_cache): the same request is never sent twice.
Tests swap `store` for MemoryStore and fake `_model`; they never reach Google.
"""

import hashlib
import json
import logging
import re
import threading
import time
import warnings
from collections import deque
from datetime import datetime, time as clock, timedelta, timezone
from functools import lru_cache
from zoneinfo import ZoneInfo

with warnings.catch_warnings():
    # The package prints an end-of-support notice on import (see docs/14).
    warnings.simplefilter("ignore", FutureWarning)
    import google.generativeai as genai
from google.api_core import exceptions as google_errors

from app.core import config

log = logging.getLogger(__name__)

QUOTA_TIMEZONE = ZoneInfo("America/Los_Angeles")  # "RPD quotas reset at midnight Pacific time"
PRIORITY = {"kategorizim": 1, "raport": 2, "tjeter": 3}
FEATURES = tuple(PRIORITY)

# Requests actually sent to Gemini by this process (retries included); the evaluation scripts use it.
ATTEMPTS = 0

TEMPORARY_ERRORS = (
    google_errors.DeadlineExceeded,
    google_errors.ServiceUnavailable,
    google_errors.InternalServerError,
    TimeoutError,
    ConnectionError,
    json.JSONDecodeError,
)
RATE_ERRORS = (google_errors.ResourceExhausted, google_errors.TooManyRequests)  # 429
RETRY_PAUSE_SECONDS = 2
MAX_RETRY_PAUSE_SECONDS = 30  # a longer wait (e.g. the daily quota) is not worth it
sleep = time.sleep  # the pauses between attempts (tests swap it)


class AIError(Exception):
    """The AI could not produce an answer (wrong key, blocked or broken answer, timeouts)."""


class AIUnavailable(AIError):
    """No request was sent (or Google refused the quota): disabled / budget / exhausted / throttled.
    The caller falls back at once — the template text, or the complaint waits for the reset."""

    def __init__(self, reason, message=None):
        super().__init__(message or reason)
        self.reason = reason


# --- the quota day -------------------------------------------------------------------------------

def now_utc():
    return datetime.now(timezone.utc)


def quota_day(now=None):
    """The Google quota day: the date in Pacific time."""
    return (now or now_utc()).astimezone(QUOTA_TIMEZONE).date()


def next_reset(now=None):
    """When the daily quota resets: the next midnight in Pacific time (aware, UTC)."""
    day = quota_day(now) + timedelta(days=1)
    return datetime.combine(day, clock(0), tzinfo=QUOTA_TIMEZONE).astimezone(timezone.utc)


# --- the rules (pure) ----------------------------------------------------------------------------

def limits():
    return {"limiti": config.GEMINI_LIMITI_DITOR, "rezerva": config.GEMINI_REZERVA,
            "ruaj": config.GEMINI_RUAJ_KATEGORIZIMIN, "minute": config.GEMINI_LIMITI_MINUTE}


def budget_refusal(feature, manual, used, limit=None, reserve=None, keep=None):
    """None when one more call is allowed; else why not ("budget")."""
    limit = config.GEMINI_LIMITI_DITOR if limit is None else limit
    reserve = config.GEMINI_REZERVA if reserve is None else reserve
    keep = config.GEMINI_RUAJ_KATEGORIZIMIN if keep is None else keep
    if used >= limit:
        return "budget"
    if manual:  # a person started it: the reserve is for this
        return None
    automatic_left = limit - reserve - used
    needed = {1: 1, 2: keep + 1, 3: 2 * keep + 1}[PRIORITY.get(feature, 3)]
    return None if automatic_left >= needed else "budget"


def retry_pause(error):
    """Seconds to wait before the retry. On a rate limit Google says how long ("Please retry in
    10.8s"); waits longer than 30 s are not worth it (None)."""
    match = re.search(r"retry in ((?:[\d.]+[hms])+)", str(error))
    if isinstance(error, RATE_ERRORS) and match:
        units = {"h": 3600, "m": 60, "s": 1}
        seconds = sum(float(n) * units[u] for n, u in re.findall(r"([\d.]+)([hms])", match.group(1)))
        return seconds + 1 if seconds <= MAX_RETRY_PAUSE_SECONDS else None
    return RETRY_PAUSE_SECONDS


def is_daily_quota(error):
    """A 429 for the DAILY quota (not the per-minute limit): Google names a per-day quota or asks to
    wait longer than it makes sense to wait."""
    text = str(error)
    return bool(re.search(r"per\s*day|PerDay|requests_per_day", text, re.IGNORECASE)) or retry_pause(error) is None


def cache_key(feature, model, instructions, schema, request, temperature=0):
    body = json.dumps([feature, model, instructions, schema, request, temperature], ensure_ascii=False,
                      sort_keys=True, default=str)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


# --- the store: the day's counter and the cache ----------------------------------------------------

def _empty_usage(day):
    return {"dita": day, "thirrje": 0, "sipas_vecorise": dict.fromkeys(FEATURES, 0), "cache_goditje": 0,
            "shteruar_at": None, "arsyeja": None}


class MemoryStore:
    """In memory (unit tests, or without a database)."""

    def __init__(self):
        self.days, self.cache = {}, {}
        self.lock = threading.Lock()

    def _day(self, day):
        return self.days.setdefault(day, _empty_usage(day))

    def usage(self, day):
        with self.lock:
            row = self._day(day)
            return {**row, "sipas_vecorise": dict(row["sipas_vecorise"])}

    def take(self, day, feature, manual):
        with self.lock:
            row = self._day(day)
            if row["shteruar_at"]:
                return "exhausted"
            refusal = budget_refusal(feature, manual, row["thirrje"])
            if refusal is None:
                row["thirrje"] += 1
                row["sipas_vecorise"][feature] = row["sipas_vecorise"].get(feature, 0) + 1
            return refusal

    def mark_exhausted(self, day, reason):
        with self.lock:
            row = self._day(day)
            row["shteruar_at"], row["arsyeja"] = now_utc(), reason[:255]

    def cached(self, key):
        return self.cache.get(key)

    def save(self, key, feature, answer):
        self.cache[key] = answer

    def hit(self, day):
        with self.lock:
            self._day(day)["cache_goditje"] += 1


class DbStore:
    """In MySQL (ai_kuota_ditore, ai_cache), in its own short transactions, so a call is counted even
    if the caller's transaction is rolled back."""

    def _session(self):
        from app.db.session import SessionLocal

        return SessionLocal()

    def _row(self, db, day, lock=False):
        from sqlalchemy import select
        from sqlalchemy.exc import IntegrityError

        from app.db.models import AIKuotaDitore

        query = select(AIKuotaDitore).where(AIKuotaDitore.dita == day)
        row = db.scalar(query.with_for_update() if lock else query)
        if row is None:
            try:
                db.add(AIKuotaDitore(dita=day, thirrje=0, cache_goditje=0, sipas_vecorise=dict.fromkeys(FEATURES, 0)))
                db.commit()
            except IntegrityError:  # another process created it at the same moment
                db.rollback()
            row = db.scalar(query.with_for_update() if lock else query)
        return row

    def usage(self, day):
        with self._session() as db:
            row = self._row(db, day)
            return {"dita": day, "thirrje": row.thirrje,
                    "sipas_vecorise": {**dict.fromkeys(FEATURES, 0), **(row.sipas_vecorise or {})},
                    "cache_goditje": row.cache_goditje, "shteruar_at": row.shteruar_at, "arsyeja": row.arsyeja}

    def take(self, day, feature, manual):
        with self._session() as db:
            row = self._row(db, day, lock=True)  # one process at a time decides and counts
            if row.shteruar_at:
                db.rollback()
                return "exhausted"
            refusal = budget_refusal(feature, manual, row.thirrje)
            if refusal is None:
                row.thirrje += 1
                by_feature = {**dict.fromkeys(FEATURES, 0), **(row.sipas_vecorise or {})}
                by_feature[feature] = by_feature.get(feature, 0) + 1
                row.sipas_vecorise = by_feature
            db.commit()
            return refusal

    def mark_exhausted(self, day, reason):
        with self._session() as db:
            row = self._row(db, day, lock=True)
            row.shteruar_at, row.arsyeja = now_utc().replace(tzinfo=None), reason[:255]
            db.commit()

    def cached(self, key):
        from app.db.models import AICache

        with self._session() as db:
            row = db.get(AICache, key)
            return row.pergjigja if row else None

    def save(self, key, feature, answer):
        from sqlalchemy.exc import IntegrityError

        from app.db.models import AICache

        with self._session() as db:
            try:
                db.add(AICache(celesi=key, vecoria=feature, pergjigja=answer))
                db.commit()
            except IntegrityError:  # the same answer stored by another call meanwhile
                db.rollback()

    def hit(self, day):
        with self._session() as db:
            row = self._row(db, day, lock=True)
            row.cache_goditje += 1
            db.commit()


store = DbStore()


# --- the per-minute limit ------------------------------------------------------------------------

class Throttle:
    """At most `limit` requests in any 60 s, in this process; a caller waits for a slot up to max_wait."""

    def __init__(self, limit=None, window=60.0, clock_=time.monotonic, sleep=time.sleep):
        self.limit, self.window, self.clock, self.sleep = limit, window, clock_, sleep
        self.sent = deque()
        self.lock = threading.Lock()

    def acquire(self, max_wait):
        limit = self.limit if self.limit is not None else config.GEMINI_LIMITI_MINUTE
        deadline = self.clock() + max_wait
        while True:
            with self.lock:
                now = self.clock()
                while self.sent and now - self.sent[0] >= self.window:
                    self.sent.popleft()
                if len(self.sent) < limit:
                    self.sent.append(now)
                    return True
                wait = self.sent[0] + self.window - now
            if now + wait > deadline:
                return False
            self.sleep(wait)


throttle = Throttle()


# --- the request ---------------------------------------------------------------------------------

@lru_cache(maxsize=8)
def _model(model_name, instructions, schema_json, temperature=0):
    genai.configure(api_key=config.GEMINI_API_KEY)
    return genai.GenerativeModel(
        model_name,
        system_instruction=instructions,
        generation_config=genai.GenerationConfig(
            response_mime_type="application/json", response_schema=json.loads(schema_json),
            temperature=temperature),
    )


def _first_line(error):
    text = str(error).splitlines()[0] if str(error) else ""
    return f"{type(error).__name__}: {text}"


def call(feature, request, *, instructions, schema, manual=False, model=None, retries=0, temperature=0):
    """One answer from Gemini as parsed JSON (from the cache when the same input was asked before).
    `retries`: extra attempts after a temporary error (timeout, server error, broken JSON); a
    per-minute 429 always gets one retry after Google's advised pause. Raises AIUnavailable when no
    request may be sent (the caller falls back), AIError when Gemini failed."""
    if feature not in PRIORITY:
        raise ValueError(feature)
    model = model or config.GEMINI_MODEL
    key = cache_key(feature, model, instructions, schema, request, temperature)
    answer = store.cached(key)
    if answer is not None:
        store.hit(quota_day())
        return answer
    if not manual and not config.AI_ENABLED:
        raise AIUnavailable("disabled")
    if not config.GEMINI_API_KEY:
        raise AIError("GEMINI_API_KEY mungon në backend/.env")

    global ATTEMPTS
    temporary_left, rate_retry_left = retries, 1
    while True:
        day = quota_day()
        if store.usage(day)["shteruar_at"]:
            raise AIUnavailable("exhausted", "Kuota ditore e Gemini është shteruar")
        if budget_refusal(feature, manual, store.usage(day)["thirrje"]):
            raise AIUnavailable("budget", "Buxheti ditor i Gemini për këtë veçori është mbaruar")
        if not throttle.acquire(config.GEMINI_PRITJA_MAX_SEK):
            raise AIUnavailable("throttled", "Kufiri për minutë i Gemini: provohet më vonë")
        refusal = store.take(day, feature, manual)  # decides again and counts, atomically
        if refusal:
            raise AIUnavailable(refusal)
        ATTEMPTS += 1
        try:
            response = _model(model, instructions, json.dumps(schema, sort_keys=True), temperature).generate_content(
                request, request_options={"timeout": config.AI_TIMEOUT_SECONDS, "retry": None})
            answer = json.loads(response.text)
        except RATE_ERRORS as error:
            line = _first_line(error)
            if is_daily_quota(error):
                log.warning("Gemini: daily quota used up (%s); no call until %s", line, next_reset().isoformat())
                store.mark_exhausted(day, line)
                raise AIUnavailable("exhausted", line) from error
            pause = retry_pause(error)
            if rate_retry_left and pause is not None:
                rate_retry_left -= 1
                log.warning("Gemini: per-minute limit (%s); retry in %.1f s", line, pause)
                sleep(pause)
                continue
            raise AIUnavailable("throttled", line) from error
        except TEMPORARY_ERRORS as error:
            log.warning("Gemini attempt failed: %s", _first_line(error))
            if temporary_left:
                temporary_left -= 1
                sleep(RETRY_PAUSE_SECONDS)
                continue
            raise AIError(_first_line(error)) from error
        except Exception as error:  # wrong key, blocked answer, bad request…: no retry
            raise AIError(f"{type(error).__name__}: {error}") from error
        store.save(key, feature, answer)
        return answer


# --- the admin's view ----------------------------------------------------------------------------

def status(now=None):
    """Today's usage for the admin dashboard."""
    now = now or now_utc()
    day = quota_day(now)
    usage = store.usage(day)
    limit, reserve = config.GEMINI_LIMITI_DITOR, config.GEMINI_REZERVA
    used = usage["thirrje"]
    exhausted = usage["shteruar_at"]
    return {
        "dita": day.isoformat(),
        "modeli": config.GEMINI_MODEL,
        "aktiv": config.AI_ENABLED and bool(config.GEMINI_API_KEY),
        "limiti_ditor": limit,
        "limiti_minute": config.GEMINI_LIMITI_MINUTE,
        "rezerva": reserve,
        "perdorur": used,
        "mbetur": max(limit - used, 0),
        "mbetur_automatike": max(limit - reserve - used, 0),
        "sipas_vecorise": usage["sipas_vecorise"],
        "cache_goditje": usage["cache_goditje"],
        "shteruar": bool(exhausted),
        "shteruar_at": exhausted.replace(tzinfo=timezone.utc).isoformat() if exhausted and not exhausted.tzinfo
        else (exhausted.isoformat() if exhausted else None),
        "rifillon_at": next_reset(now).isoformat(),
    }
