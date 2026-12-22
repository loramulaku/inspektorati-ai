"""The reasoning ("Arsyetim") of the fine decision, worded by Gemini (STEP 35): ONE request through the
gateway (app/ai/gateway.py, the report priority) when the draft is generated, and one more only when the
inspector asks "Rishkruaj arsyetimin".

The model gets ONLY the facts of the procesverbal and of the decision form (dates, how the case started,
the findings, the measure, the photos, the police owner verification, the articles) — never the fined
party's name, personal number, VIN or plates. It writes as many paragraphs as the template has, in the
same order. The guard (as for the work reports): a sentence with a number, a date, a name or a plate
that is not in the facts is dropped, and the template paragraph is used in its place. Without AI
(AI_ENABLED=false, no key), on an error or when the gateway refuses (budget, quota) every paragraph is
the template text built from the fields. Every paragraph stays editable. Tests replace generate().
"""

import json
import logging
import re

from app.ai import gateway
from app.core import config

log = logging.getLogger(__name__)

# Gemini requests sent by this module (the tests check "one call per decision")
CALLS = 0

INSTRUCTIONS = """Je jurist i Inspektoratit Komunal të Komunës së Vushtrrisë. Shkruan pjesën "Arsyetim" të një
vendimi për ndëshkim me gjobë, në gjuhë shqipe standarde, në stil zyrtar, në kohën e kryer.
Rregulla të detyrueshme:
- Përdor VETËM faktet që të jepen në JSON. Mos shto fakte, emra, vende, numra, data apo targa që nuk janë aty.
- Palën e ndëshkuar e quan "personi i lartcekur" ose "subjekti i lartcekur": mos shkruaj emrin e saj.
- Çdo datë shkruhet saktësisht si në fakte (DD.MM.YYYY); nenet saktësisht si në "baza_ligjore".
- Shkruaj saktësisht aq paragrafë sa kërkohen, sipas rendit të dhënë.
- Mos e shkruaj dispozitivin dhe mos e shkruaj fjalinë "Andaj, nga e gjithë kjo…" (shtohet vetë).
- Kthe vetëm JSON sipas skemës."""

STYLE = {
    "A": ("Person fizik, konstatim në terren sipas detyrës zyrtare. Shembull i stilit: \"Inspektorati Komunal për "
          "shërbime publike, me rastin e ushtrimit të veprimtarisë mbikëqyrëse në terren, duke vepruar sipas detyrës "
          "zyrtare, me datë … ka hasur në parregullsi … Një veprim i tillë është në kundërshtim me …, i cili është i "
          "ndëshkueshëm sipas … Konstatimi i gjendjes është bërë me procesverbalin e dt. …\" dhe \"Me qëllim të "
          "evitimit të kësaj parregullsie, nga ana e inspektoratit komunal janë marrë masa administrative duke "
          "ndëshkuar personin e lartcekur me qëllim të vetëdijesimit …\""),
    "B": ("Person juridik (biznes), pronar i automjetit: përshkruaj konstatimin në terren lidhur me automjetin e "
          "subjektit të lartcekur, bazën ligjore dhe masën e marrë."),
    "C": ("Person fizik, pronar i automjetit: rasti ka filluar me informacion me dëshmi fotografike; përmend "
          "dëshmitë fotografike dhe verifikimin e pronarit në MPB përmes Policisë së Kosovës – njësia Vushtrri "
          "(vetëm nëse data e verifikimit është në fakte), bazën ligjore dhe masën."),
    "D": ("Subjekt afarist që nuk e ka zbatuar urdhëresën: përshkruaj urdhëresën e dhënë më parë me procesverbal, "
          "kontrollin e përcjelljes dhe mosrespektimin e konstatuar, bazën ligjore dhe masën."),
}

SCHEMA = {
    "type": "object",
    "properties": {"paragrafet": {"type": "array", "items": {"type": "string"}}},
    "required": ["paragrafet"],
}

NUMBER = re.compile(r"\d+(?:[.,/:]\d+)*")
# a token with letters and digits (a plate "01-123-AB", a VIN, a code)
MIXED = re.compile(r"\b(?=[\w-]*\d)(?=[\w-]*[A-Za-z])[\w-]{4,}\b")
WORD = re.compile(r"[A-ZÇË][a-zçë]+(?:[-’'][A-Za-zçë]+)?")
SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-ZÇË„\"])")
# capitalised words a reasoning may always use (institutions, laws, places of the municipality)
ALLOWED = {
    "inspektorati", "komunal", "komunale", "komunës", "komuna", "vushtrri", "vushtrrisë", "rregullore",
    "rregullores", "rregullorja", "shërbime", "shërbimet", "shërbimeve", "publike", "republika", "republikës",
    "kosovës", "kosova", "ligji", "ligjit", "ministria", "ministrisë", "punëve", "brendshme", "mpb", "policia",
    "policisë", "policinë", "njësia", "njësisë", "drejtoria", "drejtorisë", "inspektime", "inspektimeve",
    "procedurën", "përgjithshme", "administrative", "kundërvajtje", "kundërvajtjet", "nr", "neni", "nenit",
    "nenin", "paragrafi", "konstatimi", "inspektori", "inspektorët", "procesverbali", "procesverbalin",
    "procesverbalit", "vendimi", "vendimit",
}
# ordinary words a sentence may start with (any other capitalised first word must be in the facts)
STARTERS = {
    "ky", "kjo", "këto", "këta", "subjekti", "personi", "pala", "gjithashtu", "prandaj", "sipas", "bazuar",
    "lidhur", "konform", "në", "me", "pas", "gjatë", "për", "nga", "një", "të", "si", "ndërsa", "rrjedhimisht",
    "meqë", "meqenëse", "pasi", "duke", "veprimi", "shkelja", "masa", "gjendja", "fotografitë", "dëshmitë",
    "automjeti", "urdhëresa", "kontrolli", "verifikimi", "mosrespektimi", "andaj", "me qëllim", "kështu",
}


def enabled():
    return config.AI_ENABLED and bool(config.GEMINI_API_KEY)


def generate(request):
    """ONE request through the gateway (priority 2: the report feature; no retry). The parsed JSON.
    AIUnavailable / AIError → the caller keeps the template text."""
    global CALLS
    CALLS += 1
    return gateway.call("raport", request, instructions=INSTRUCTIONS, schema=SCHEMA)


def _known_text(facts):
    return json.dumps(facts, ensure_ascii=False, default=str)


def sentence_ok(sentence, facts, corpus=""):
    """False when the sentence has a number / date, a plate-like code or a name that is not in the facts.
    `corpus`: the template text, whose words (not numbers) may be used too."""
    known = _known_text(facts)
    numbers = set(NUMBER.findall(known))
    if any(n not in numbers for n in NUMBER.findall(sentence)):
        return False
    squeezed = re.sub(r"[\s-]", "", known).lower()
    if any(re.sub(r"[\s-]", "", code).lower() not in squeezed for code in MIXED.findall(sentence)):
        return False
    vocabulary = set(re.findall(r"\w+", f"{known} {corpus}".lower())) | ALLOWED
    first = (re.findall(r"\w+", sentence) or [""])[0]
    for word in WORD.findall(sentence):
        lowered = word.lower()
        if lowered in vocabulary or (word == first and lowered in STARTERS):
            continue
        return False
    return True


def sentences(text):
    return [s for s in SENTENCE.split(" ".join((text or "").split())) if s]


def guard(paragraphs, template, facts):
    """The AI's paragraphs, each checked sentence by sentence: a paragraph with a dropped sentence (or a
    missing one) becomes the template paragraph. Returns (paragraphs, how many were replaced)."""
    result, replaced = [], 0
    corpus = re.sub(r"\d", " ", " ".join(template))
    for index, fallback in enumerate(template):
        text = paragraphs[index] if index < len(paragraphs) else ""
        parts = sentences(text)
        if parts and all(sentence_ok(s, facts, corpus) for s in parts):
            result.append(" ".join(parts)[:3000])
        else:
            result.append(fallback)
            replaced += 1
    return result, replaced


def write(facts, scenario, template):
    """The reasoning paragraphs: (paragraphs, "ai" | "shabllon"). The template without AI or on any failure."""
    if not enabled():
        return list(template), "shabllon"
    task = (f"Skenari: {STYLE.get(scenario, '')}\nShkruaj saktësisht {len(template)} paragrafë, sipas këtij rendi: "
            + "; ".join(f"{i + 1}) {part}" for i, part in enumerate(facts.get("paragrafet_rendi", [])))
            + f"\n\nFaktet (JSON):\n{_known_text({k: v for k, v in facts.items() if k != 'paragrafet_rendi'})}")
    try:
        answer = generate(task)
    except Exception as error:  # noqa: BLE001 — quota, timeout, bad answer: the template text is used
        log.warning("decision reasoning failed: %s", str(error).splitlines()[0] if str(error) else error)
        return list(template), "shabllon"
    paragraphs = [str(p) for p in (answer.get("paragrafet") or []) if str(p).strip()]
    if len(paragraphs) != len(template):
        return list(template), "shabllon"
    result, replaced = guard(paragraphs, template, facts)
    return result, "shabllon" if replaced == len(template) else "ai"
