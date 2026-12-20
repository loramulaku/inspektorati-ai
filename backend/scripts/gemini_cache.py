"""Shared cache of Gemini answers for the evaluation scripts (free tier: 20 calls/day).

eval_categorization.py and eval_rag.py share many complaints; with this cache a
complaint is sent to Gemini only once, and a run continued another day (--resume)
never pays twice. Only successful answers are kept. The key includes the model
and a fingerprint of the prompt, so changing the prompt (few-shot, rules,
schema) automatically asks again.

File: backend/data/eval_results/gemini_cache.json

Daily budget (--max-calls in both scripts): the free quota (20 requests/day) is
shared with manual testing of the app, so an evaluation run may be capped. Every
request also goes through the app's gateway (app/ai/gateway.py, STEP 31) as a
manual run, so it is counted in the app's daily budget too.
Every request really sent counts (retries included; cache hits are free), per
Google quota day (it resets at midnight Pacific time), in
backend/data/eval_results/gemini_usage.json, so both scripts share one budget.
With a budget set, the first quota refusal (429) also stops the day: the rest
is skipped without any request and continues with --resume the next day.
"""

import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.ai import gateway, gemini  # noqa: E402
from app.ai.prompt import RESPONSE_SCHEMA, build_instructions  # noqa: E402

CACHE_PATH = BACKEND_DIR / "data" / "eval_results" / "gemini_cache.json"
USAGE_PATH = BACKEND_DIR / "data" / "eval_results" / "gemini_usage.json"
QUOTA_TIMEZONE = ZoneInfo("America/Los_Angeles")  # Google resets the free daily quota at midnight Pacific

_max_calls = None  # None = no budget (a manual run)


class BudgetReached(gemini.AIError):
    """The day's evaluation budget is used up (or the quota refused): no request was sent."""


# --- the daily budget ------------------------------------------------------------------------

def quota_day(now=None):
    """The Google quota day (Pacific date) as YYYY-MM-DD."""
    return (now or datetime.now(QUOTA_TIMEZONE)).astimezone(QUOTA_TIMEZONE).date().isoformat()


def _usage():
    return json.loads(USAGE_PATH.read_text(encoding="utf-8")) if USAGE_PATH.exists() else {}


def today():
    """{"thirrje": requests sent today, "ndalur": why the day was stopped (or None)}."""
    return {"thirrje": 0, "ndalur": None, **_usage().get(quota_day(), {})}


def set_daily_budget(max_calls):
    global _max_calls
    _max_calls = max_calls


def budget_reached():
    if _max_calls is None:
        return False
    day = today()
    return bool(day["ndalur"]) or day["thirrje"] >= _max_calls


def _record(requests, stop=None):
    usage = _usage()
    day = {"thirrje": 0, "ndalur": None, **usage.get(quota_day(), {})}
    day["thirrje"] += requests
    day["ndalur"] = day["ndalur"] or stop
    usage[quota_day()] = day
    USAGE_PATH.parent.mkdir(parents=True, exist_ok=True)
    USAGE_PATH.write_text(json.dumps(usage, indent=1), encoding="utf-8")


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def prompt_fingerprint():
    return _sha(build_instructions() + json.dumps(RESPONSE_SCHEMA, sort_keys=True, ensure_ascii=False))


def _load():
    return json.loads(CACHE_PATH.read_text(encoding="utf-8")) if CACHE_PATH.exists() else {}


def _save(cache):
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")


def cached(kind, model, fingerprint, text, call):
    """(answer, from_cache). `call()` is made only when the answer is not cached yet;
    its exception (e.g. the quota) propagates and nothing is stored."""
    key = f"{kind}:{model}:{fingerprint}:{_sha(text)}"
    cache = _load()
    if key in cache:
        return cache[key], True
    if budget_reached():
        day = today()
        reason = day["ndalur"] or f"limiti ditor {day['thirrje']}/{_max_calls}"
        raise BudgetReached(f"BudgetReached: {reason} — vazhdon nesër me --resume")
    before = gateway.ATTEMPTS
    try:
        answer = call()
    except gateway.AIUnavailable as error:
        # the app's gateway sent nothing (its daily budget) or Google refused the daily quota
        sent = gateway.ATTEMPTS - before
        if sent or error.reason == "exhausted":
            _record(sent, "kuota (429)" if _max_calls is not None else None)
        raise
    except Exception as error:
        quota = "ResourceExhausted" in str(error) or "429" in str(error)
        _record(max(gateway.ATTEMPTS - before, 1), "kuota (429)" if quota and _max_calls is not None else None)
        raise
    _record(max(gateway.ATTEMPTS - before, 1))
    cache = _load()  # another script may have written meanwhile
    cache[key] = answer
    _save(cache)
    return answer, False


def classify(text, model):
    """The app's own categorization call (subcategory, urgency, summary, …), cached."""
    # through the app's gateway as a manual run (it may use the reserve of the daily budget)
    return cached("classify", model, prompt_fingerprint(), text,
                  lambda: gemini.classify(text, model_name=model, manual=True))
