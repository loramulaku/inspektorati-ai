"""The only place that talks to Gemini (google-generativeai).

classify() sends one complaint and returns the cleaned structured answer.
It retries ONCE on temporary problems (timeout, rate limit, server error,
broken JSON) and otherwise raises AIError — callers never see a crash.
Tests replace this function with a fake, so the test suite never calls the API.
"""

import json
import logging
import re
import time
import warnings
from functools import lru_cache

with warnings.catch_warnings():
    # The package prints an end-of-support notice on import (see docs/14).
    warnings.simplefilter("ignore", FutureWarning)
    import google.generativeai as genai
from google.api_core import exceptions as google_errors

from app.ai.prompt import (
    FALLBACK_SUBCATEGORY,
    RESPONSE_SCHEMA,
    SUBCATEGORY_NAMES,
    URGENCIES,
    build_instructions,
    build_request,
)
from app.core import config

log = logging.getLogger(__name__)

# Requests actually sent to Gemini by this process (retries included); the
# evaluation scripts use it for their daily call budget (scripts/gemini_cache.py).
ATTEMPTS = 0

# Worth one more try: the next attempt may well succeed.
TEMPORARY_ERRORS = (
    google_errors.DeadlineExceeded,
    google_errors.ResourceExhausted,  # 429 rate limit / quota
    google_errors.ServiceUnavailable,
    google_errors.InternalServerError,
    google_errors.TooManyRequests,
    TimeoutError,
    ConnectionError,
    json.JSONDecodeError,
)
RETRY_PAUSE_SECONDS = 2
MAX_RETRY_PAUSE_SECONDS = 30  # a longer wait (e.g. the daily quota) is not worth it


def retry_pause(error):
    """Seconds to wait before the retry. On a rate limit Google says how long
    ("Please retry in 10.8s"); waits longer than 30 s are not worth it."""
    match = re.search(r"retry in ((?:[\d.]+[hms])+)", str(error))
    if isinstance(error, google_errors.ResourceExhausted) and match:
        units = {"h": 3600, "m": 60, "s": 1}
        seconds = sum(float(n) * units[u] for n, u in re.findall(r"([\d.]+)([hms])", match.group(1)))
        return seconds + 1 if seconds <= MAX_RETRY_PAUSE_SECONDS else None
    return RETRY_PAUSE_SECONDS


class AIError(Exception):
    """The AI could not produce an answer; the complaint needs manual categorization."""


@lru_cache(maxsize=4)
def _model(model_name):
    genai.configure(api_key=config.GEMINI_API_KEY)
    return genai.GenerativeModel(
        model_name,
        system_instruction=build_instructions(),
        generation_config=genai.GenerationConfig(
            response_mime_type="application/json",
            response_schema=RESPONSE_SCHEMA,
            temperature=0,
        ),
    )


def _text(value, limit):
    return str(value or "").strip()[:limit] or None


def _unit(value):
    """A confidence clamped to 0..1, or None."""
    try:
        return min(1.0, max(0.0, float(value)))
    except (TypeError, ValueError):
        return None


def clean_result(raw):
    """Make the model's JSON safe to store: valid names, lengths, ranges."""
    category = raw.get("kategoria_propozuar")
    urgency = raw.get("urgjenca_propozuar")
    missing = raw.get("info_mungon") or []
    confidence = _unit(raw.get("besueshmeria"))
    return {
        "kategoria_propozuar": category if category in SUBCATEGORY_NAMES else FALLBACK_SUBCATEGORY,
        "lokacioni_nxjerre": _text(raw.get("lokacioni_nxjerre"), 160),
        "subjekti_nxjerre": _text(raw.get("subjekti_nxjerre"), 160),
        "kohezgjatja": _text(raw.get("kohezgjatja"), 80),
        "urgjenca_propozuar": urgency if urgency in URGENCIES else None,
        "info_mungon": [str(item).strip()[:80] for item in missing if str(item).strip()][:8],
        "besueshmeria": confidence,
        "permbledhja": _text(raw.get("permbledhja"), 500),
        # only a suggestion: the caller maps the name to an active type (STEP 26)
        "lloji_parashtreses_propozuar": _text(raw.get("lloji_parashtreses_propozuar"), 120),
        "besueshmeria_llojit": _unit(raw.get("besueshmeria_llojit")),
    }


def classify(text, lokacioni=None, model_name=None, types=None):
    """Structured categorization of one complaint (dict), or AIError. `types`: the active
    submission types to choose from (dicts: emri, pershkrimi, afati_dite, baza_ligjore)."""
    if not config.GEMINI_API_KEY:
        raise AIError("GEMINI_API_KEY mungon në backend/.env")
    model_name = model_name or config.GEMINI_MODEL
    request = build_request(text, lokacioni, types)
    global ATTEMPTS
    last_error = None
    for attempt in (1, 2):
        try:
            ATTEMPTS += 1
            response = _model(model_name).generate_content(
                request, request_options={"timeout": config.AI_TIMEOUT_SECONDS}
            )
            return clean_result(json.loads(response.text))
        except TEMPORARY_ERRORS as error:
            last_error = error
            log.warning("Gemini attempt %s failed: %s", attempt, str(error).splitlines()[0])
            if attempt == 1:
                pause = retry_pause(error)
                if pause is None:  # e.g. the daily quota: retrying now cannot help
                    break
                time.sleep(pause)
        except Exception as error:  # wrong key, blocked answer, bad request…: no retry
            raise AIError(f"{type(error).__name__}: {error}") from error
    first_line = str(last_error).splitlines()[0]
    raise AIError(f"{type(last_error).__name__}: {first_line}") from last_error
