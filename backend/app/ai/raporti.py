"""The wording of the work reports by Gemini (STEP 30): ONE call per generated report (and one per
"Rifresko nga sistemi" that brings new rows), never one per row.

The model gets ONLY the facts of the report (the rows / the period's numbers and activities) and
writes formal Albanian sentences from them. It may not add facts: a sentence that contains a
number or a date that is not in the facts is dropped and the template text is used instead.
Without AI (AI_ENABLED=false, no key), on an error or when the quota is used up, every text is
the template text built from the data (app/services/raportet.py) — the report never waits for AI.
Tests replace generate() with a fake.
"""

import json
import logging
import re
import warnings
from functools import lru_cache

with warnings.catch_warnings():
    warnings.simplefilter("ignore", FutureWarning)
    import google.generativeai as genai

from app.core import config

log = logging.getLogger(__name__)

# Gemini requests sent by this process (the tests check "one call per report")
CALLS = 0

INSTRUCTIONS = """Je zyrtar i Drejtorisë së Inspekcionit të Komunës së Vushtrrisë. Shkruan pjesët tekstuale
të raportit të punës së inspektorit, në gjuhë shqipe standarde, në stil zyrtar, të shkurtër dhe të qartë.
Rregulla të detyrueshme:
- Përdor VETËM faktet që të jepen në JSON. Mos shto fakte, emra, vende, numra ose data që nuk janë aty.
- Mos shkruaj emrin e plotë të parashtruesit: përdor vetëm inicialet, siç janë në fakte.
- Çdo numër dhe datë që shkruan duhet të jetë saktësisht si në fakte (data në formatin DD.MM.YYYY).
- Kthe vetëm JSON sipas skemës."""

WEEKLY_TASK = """Për secilin rresht shkruaj:
- "veprimi": një ose dy fjali zyrtare për veprimin e ndërmarrë (çfarë u konstatua dhe cila masë u mor);
- "hapi_pasues": hapi pasues dhe afati, nëse ka afat (p.sh. "Urdhëresa mbetet në përcjellje; do të
  verifikohet në terren zbatimi i saj (afati: 04.12.2026)"); nëse s'ka masë me afat: "Vazhdon monitorimi."
Ruaj "id" e secilit rresht."""

PERIOD_TASK = """Shkruaj:
- "permbledhja": një përmbledhje narrative (3–6 fjali) e punës së periudhës, nga numrat e dhënë;
- "aktivitetet": për secilin grup, një paragraf i shkurtër që përmbledh aktivitetet kryesore të grupit
  (nga rreshtat e raporteve javore). Ruaj emrin e grupit ("grupi") siç është."""

WEEKLY_SCHEMA = {
    "type": "object",
    "properties": {"rreshtat": {"type": "array", "items": {
        "type": "object",
        "properties": {"id": {"type": "integer"}, "veprimi": {"type": "string"}, "hapi_pasues": {"type": "string"}},
        "required": ["id", "veprimi", "hapi_pasues"]}}},
    "required": ["rreshtat"],
}
PERIOD_SCHEMA = {
    "type": "object",
    "properties": {
        "permbledhja": {"type": "string"},
        "aktivitetet": {"type": "array", "items": {
            "type": "object", "properties": {"grupi": {"type": "string"}, "teksti": {"type": "string"}},
            "required": ["grupi", "teksti"]}},
    },
    "required": ["permbledhja", "aktivitetet"],
}

NUMBER = re.compile(r"\d+(?:[.,/]\d+)*")


def enabled():
    return config.AI_ENABLED and bool(config.GEMINI_API_KEY)


@lru_cache(maxsize=4)
def _model(model_name, schema_name):
    genai.configure(api_key=config.GEMINI_API_KEY)
    schema = WEEKLY_SCHEMA if schema_name == "javor" else PERIOD_SCHEMA
    return genai.GenerativeModel(model_name, system_instruction=INSTRUCTIONS, generation_config=genai.GenerationConfig(
        response_mime_type="application/json", response_schema=schema, temperature=0))


def generate(kind, task, facts):
    """ONE request to Gemini (no retry: a second request would be a second call); the parsed JSON."""
    global CALLS
    CALLS += 1
    request = f"{task}\n\nFaktet (JSON):\n{json.dumps(facts, ensure_ascii=False, default=str)}"
    response = _model(config.GEMINI_MODEL, kind).generate_content(
        request, request_options={"timeout": config.AI_TIMEOUT_SECONDS})
    return json.loads(response.text)


def only_known_numbers(text, facts):
    """True when every number / date in `text` also appears in the facts (no invented numbers)."""
    known = set(NUMBER.findall(json.dumps(facts, ensure_ascii=False, default=str)))
    return all(number in known for number in NUMBER.findall(text or ""))


def _clean(text, facts, limit=2000):
    text = " ".join(str(text or "").split())[:limit]
    return text if text and only_known_numbers(text, facts) else None


def phrase_weekly(rows):
    """rows: [{"id", facts…}] → {id: {"veprimi": str|None, "hapi_pasues": str|None}} (None = use the
    template text). {} without AI or on any failure."""
    if not rows or not enabled():
        return {}
    try:
        answer = generate("javor", WEEKLY_TASK, {"rreshtat": rows})
    except Exception as error:  # noqa: BLE001 — quota, timeout, bad answer: the template text is used
        log.warning("report wording (weekly) failed: %s", str(error).splitlines()[0] if str(error) else error)
        return {}
    by_id = {row["id"]: row for row in rows}
    result = {}
    for item in answer.get("rreshtat") or []:
        facts = by_id.get(item.get("id"))
        if facts is None:
            continue
        result[facts["id"]] = {"veprimi": _clean(item.get("veprimi"), facts),
                               "hapi_pasues": _clean(item.get("hapi_pasues"), facts)}
    return result


def phrase_period(facts):
    """facts: the period's numbers and grouped activities → {"permbledhja": str|None,
    "aktivitetet": {grupi: str}} (missing = use the template text). {} without AI or on failure."""
    if not enabled():
        return {}
    try:
        answer = generate("periudhe", PERIOD_TASK, facts)
    except Exception as error:  # noqa: BLE001
        log.warning("report wording (period) failed: %s", str(error).splitlines()[0] if str(error) else error)
        return {}
    groups = {g["grupi"]: g for g in facts.get("grupet", [])}
    activities = {}
    for item in answer.get("aktivitetet") or []:
        group = groups.get(item.get("grupi"))
        if group is not None:
            text = _clean(item.get("teksti"), group)
            if text:
                activities[group["grupi"]] = text
    return {"permbledhja": _clean(answer.get("permbledhja"), facts), "aktivitetet": activities}
