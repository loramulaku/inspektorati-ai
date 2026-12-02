"""The real FastAPI app, but with a fake Gemini — used by the Selenium tests so
they never call the real API (and need no API key or quota).

Started by test/e2e/conftest.py as:  uvicorn fake_ai_app:app --app-dir test/e2e
A complaint whose text contains "PA-AI" simulates the AI being unavailable;
"PASIGURT" makes the AI unsure (confidence 0.45, below AI_MIN_CONFIDENCE).
The submission type (STEP 26) is chosen by keyword among the types offered: "kundërshtoj" /
"vendim" → the appeal type, "kopje" / "informat" → the information type, else the general
45-day type; "LLOJ-PASIGURT" makes the type suggestion unsure (0.40).
"""

import time

from app.ai import gemini
from app.main import app  # noqa: F401  (the app uvicorn serves)

FAKE_ANSWER = {
    "kategoria_propozuar": "Rrugë & Trotuar / Gërmime",
    "lokacioni_nxjerre": "Lagjja e re",
    "subjekti_nxjerre": "Firmë ndërtimi",
    "kohezgjatja": "~2 javë",
    "urgjenca_propozuar": "mesme",
    "info_mungon": ["Emri i firmës", "Adresa e saktë"],
    "besueshmeria": 0.94,
    "permbledhja": "Zënia e trotuarit me materiale ndërtimore pa lejen e organit kompetent.",
}


def fake_type(text, types):
    names = [t["emri"] for t in types or []]
    lowered = text.lower()
    if "kundërshtoj" in lowered or "vendim" in lowered:
        wanted = "Ankesë"
    elif "kopje" in lowered or "informat" in lowered:
        wanted = "Kërkesë për qasje"
    else:
        wanted = "Afat i përgjithshëm"
    name = next((n for n in names if n.startswith(wanted)), "")
    return {"lloji_parashtreses_propozuar": name, "besueshmeria_llojit": 0.40 if "LLOJ-PASIGURT" in text else 0.91}


def fake_classify(text, lokacioni=None, model_name=None, types=None):
    time.sleep(1.5)  # like a real call, so the loading state is visible
    if "PA-AI" in text:
        raise gemini.AIError("Simulim: AI nuk është i disponueshëm")
    answer = {**FAKE_ANSWER, **fake_type(text, types)}
    if "PASIGURT" in text and "LLOJ-PASIGURT" not in text:
        answer["besueshmeria"] = 0.45
    return answer


gemini.classify = fake_classify
