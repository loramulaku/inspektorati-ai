"""Local categorization when Gemini cannot answer (quota, network, timeout, error).

The bge-m3 model on this machine (the one the RAG search uses) compares the complaint with the 13
subcategories: each one's description and its catalog examples (app/ai/prompt.py FEW_SHOT), plus
the closest rows of the legal knowledge base (Chroma), which carry their subcategory. The urgency
comes from the same rule the AI follows (prompt rule 5) as keywords. No Gemini call, no network.

The result is shown as "Kategorizuar lokalisht (AI në pritje)": the complaint waits, and the
re-analysis (app/services/kategorizim.reanalyze_pending) asks Gemini when it answers again.
"""

import logging
import re
import threading

from app.ai.catalog import load_catalog
from app.ai.prompt import FALLBACK_SUBCATEGORY, FEW_SHOT, SUBCATEGORIES

log = logging.getLogger(__name__)

MODEL_NAME = "lokal (bge-m3)"
# always below AI_MIN_CONFIDENCE (0.70): the screen asks to verify the subcategory
MAX_CONFIDENCE = 0.6
PROTOTYPE_WEIGHT, RAG_WEIGHT = 0.7, 0.3
RAG_K = 5
MAX_TEXT = 600  # characters of the complaint (and of an example) that are embedded

HIGH = re.compile(
    r"grop|kabll|tela\s+(t[eë]\s+)?zhvesh|rrym|uj[eë]ra?t?\s+(t[eë]\s+|e\s+)?zeza|vërshim|vershim|puset\w*\s+(e\s+)?hapur|"
    r"pa\s+ujë|pa\s+uje|s'?ka\s+ujë|nuk\s+ka\s+ujë|mungon\s+uji|pa\s+ngrohje|nuk\s+ka\s+ngrohje|ngrohja\s+nuk|"
    r"qen\w*\s+(endacak|t[eë]\s+rrezikshëm|sulm)|kafsh\w*\s+t[eë]\s+rrezikshme|rrezik|aksident|plagos|"
    r"ndriçim\w*\s+(i\s+)?fikur|errësir|erresir|shtyll\w*\s+(e\s+)?rr[eë]zuar",
    re.IGNORECASE)
LOW = re.compile(r"reklam|poster|afish|mbishkrim|grafit|fasad|vitrin|estetik|lule|bari\s+i\s+lart", re.IGNORECASE)

_lock = threading.Lock()
_prototypes = None  # [(subcategory, vector)], built once


def urgency(text):
    """Prompt rule 5 as keywords: a direct danger is "e_larte", an aesthetic matter "e_ulet", else "mesme"."""
    if HIGH.search(text or ""):
        return "e_larte"
    if LOW.search(text or ""):
        return "e_ulet"
    return "mesme"


def _texts():
    catalog = load_catalog()
    for name, description in SUBCATEGORIES:
        yield name, f"{name}: {description}"
        for nr in FEW_SHOT.get(name, []):
            # only the violation's short title (≤ 240 characters): the long descriptions (up to 3 100) made
            # the start-up embedding take minutes on the CPU, and a fallback waited for it (STEP 46)
            example = ((catalog.get(nr) or {}).get("shkelja") or "")[:MAX_TEXT]
            if example:
                yield name, f"{name}: {example}"


def prototypes():
    global _prototypes
    with _lock:
        if _prototypes is None:
            from app.ai import rag

            pairs = list(_texts())
            vectors = rag.embed([text for _, text in pairs])
            _prototypes = [(name, vector) for (name, _), vector in zip(pairs, vectors)]
        return _prototypes


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def scores(text):
    """{subcategory: score 0..1}: the closest description/example, plus the legal knowledge base's vote."""
    from app.ai import rag

    text = (text or "")[:MAX_TEXT]
    query = rag.embed([text], query=True)[0]
    best = {}
    for name, vector in prototypes():
        best[name] = max(best.get(name, 0.0), _dot(query, vector))
    votes = dict.fromkeys(best, 0.0)
    try:
        for found in rag.search(text, k=RAG_K):
            if found.get("nenkategoria") in votes:
                votes[found["nenkategoria"]] += found["ngjashmeria"] / RAG_K
    except Exception as error:  # the index is missing: the descriptions alone decide
        log.info("Local categorization without the legal index: %s", error)
    return {name: PROTOTYPE_WEIGHT * best[name] + RAG_WEIGHT * votes[name] for name in best}


def classify(text):
    """The same shape as gemini.classify's answer (only what the text can give without Gemini)."""
    ranked = sorted(scores(text).items(), key=lambda item: item[1], reverse=True)
    name, score = ranked[0] if ranked else (FALLBACK_SUBCATEGORY, 0.0)
    return {
        "kategoria_propozuar": name,
        "urgjenca_propozuar": urgency(text),
        "besueshmeria": round(max(0.0, min(score, MAX_CONFIDENCE)), 2),
        "info_mungon": [],
    }
