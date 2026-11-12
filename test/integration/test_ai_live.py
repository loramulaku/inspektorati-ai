"""Optional live smoke test: ONE real call to Gemini.

Skipped unless RUN_LIVE_AI=1 (it needs internet and GEMINI_API_KEY in
backend/.env, and uses the API quota). Run it with:
    $env:RUN_LIVE_AI = "1"; backend\\venv\\Scripts\\python.exe -m pytest test\\integration\\test_ai_live.py -v
"""

import os

import pytest

from app.ai import gemini
from app.ai.prompt import SUBCATEGORY_NAMES, URGENCIES

pytestmark = pytest.mark.skipif(os.getenv("RUN_LIVE_AI") != "1", reason="live Gemini test: set RUN_LIVE_AI=1")


def test_real_gemini_returns_a_valid_structured_answer():
    result = gemini.classify(
        "Te rruga Dëshmorët prej një muaji gjysma e llambave të ndriçimit janë të djegura, natën është terr.",
        lokacioni="Rruga Dëshmorët",
    )
    assert result["kategoria_propozuar"] in SUBCATEGORY_NAMES
    assert result["urgjenca_propozuar"] in URGENCIES
    assert 0 <= result["besueshmeria"] <= 1
    assert isinstance(result["info_mungon"], list)
    # a clear street-lighting complaint
    assert result["kategoria_propozuar"] == "Ndriçim publik"
