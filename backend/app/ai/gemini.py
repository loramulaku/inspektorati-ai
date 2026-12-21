"""Complaint categorization by Gemini (+ the submission type, same call).

classify() sends one complaint and returns the cleaned structured answer. The request goes through
app/ai/gateway.py (STEP 31), the only door to Gemini: free-tier budget, priorities, cache,
per-minute limit. It retries ONCE on temporary problems (timeout, server error, broken JSON) and
otherwise raises AIError — or AIUnavailable (a kind of AIError) when no request may be sent today;
callers never see a crash. Tests replace this function (or the gateway's model) with a fake.
"""

from app.ai import gateway
from app.ai.gateway import AIError, AIUnavailable  # noqa: F401 (the callers' names)
from app.ai.prompt import (
    FALLBACK_SUBCATEGORY,
    PLACE_FIELDS,
    RESPONSE_SCHEMA,
    SUBCATEGORY_NAMES,
    URGENCIES,
    build_instructions,
    build_request,
)
from app.core import config


def _text(value, limit):
    return str(value or "").strip()[:limit] or None


def _unit(value):
    """A confidence clamped to 0..1, or None."""
    try:
        return min(1.0, max(0.0, float(value)))
    except (TypeError, ValueError):
        return None


PLACE_LIMITS = {"fshati": 120, "rruga": 160, "numri": 20, "pika_referimit": 160}


def clean_place(raw, source=None):
    """The place the complaint names (STEP 33): trimmed, and — with the complaint's own text as
    `source` — only the parts that text really mentions (app/services/harta.mentioned): the model may
    extract a place, never invent one."""
    raw = raw if isinstance(raw, dict) else {}
    place = {key: _text(raw.get(key), PLACE_LIMITS[key]) for key in PLACE_FIELDS}
    if source is not None:
        from app.services import harta  # the map module (it imports the services that import this one)

        for key, value in place.items():
            if value and not harta.mentioned(value, source, number=key == "numri"):
                place[key] = None
    return place


def clean_result(raw, source=None):
    """Make the model's JSON safe to store: valid names, lengths, ranges. `source`: the complaint's
    text and location field, which the extracted place is checked against."""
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
        "vendi": clean_place(raw.get("vendi"), source),
    }


def classify(text, lokacioni=None, model_name=None, types=None, manual=False):
    """Structured categorization of one complaint (dict), or AIError / AIUnavailable. `types`: the
    active submission types to choose from (dicts: emri, pershkrimi, afati_dite, baza_ligjore).
    manual=True: a person asked for it (the case screen's button, an evaluation run): it may use the
    reserve of the daily budget."""
    raw = gateway.call("kategorizim", build_request(text, lokacioni, types), instructions=build_instructions(),
                       schema=RESPONSE_SCHEMA, manual=manual, model=model_name or config.GEMINI_MODEL, retries=1)
    return clean_result(raw, source="\n".join(part for part in (text, lokacioni) if part))
