"""The real FastAPI app, but with a fake Gemini — used by the Selenium tests so
they never call the real API (and need no API key or quota).

Started by test/e2e/conftest.py as:  uvicorn fake_ai_app:app --app-dir test/e2e
A complaint whose text contains "PA-AI" simulates the AI being unavailable;
"PASIGURT" makes the AI unsure (confidence 0.45, below AI_MIN_CONFIDENCE).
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


def fake_classify(text, lokacioni=None, model_name=None):
    time.sleep(1.5)  # like a real call, so the loading state is visible
    if "PA-AI" in text:
        raise gemini.AIError("Simulim: AI nuk është i disponueshëm")
    if "PASIGURT" in text:
        return {**FAKE_ANSWER, "besueshmeria": 0.45}
    return dict(FAKE_ANSWER)


gemini.classify = fake_classify
