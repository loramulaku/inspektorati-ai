"""Shared cache of Gemini answers for the evaluation scripts (free tier: 20 calls/day).

eval_categorization.py and eval_rag.py share many complaints; with this cache a
complaint is sent to Gemini only once, and a run continued another day (--resume)
never pays twice. Only successful answers are kept. The key includes the model
and a fingerprint of the prompt, so changing the prompt (few-shot, rules,
schema) automatically asks again.

File: backend/data/eval_results/gemini_cache.json
"""

import hashlib
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.ai import gemini  # noqa: E402
from app.ai.prompt import RESPONSE_SCHEMA, build_instructions  # noqa: E402

CACHE_PATH = BACKEND_DIR / "data" / "eval_results" / "gemini_cache.json"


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
    answer = call()
    cache = _load()  # another script may have written meanwhile
    cache[key] = answer
    _save(cache)
    return answer, False


def classify(text, model):
    """The app's own categorization call (subcategory, urgency, summary, …), cached."""
    return cached("classify", model, prompt_fingerprint(), text, lambda: gemini.classify(text, model_name=model))
