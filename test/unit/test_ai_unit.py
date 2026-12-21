"""Unit tests for the AI layer: prompt, catalog few-shot, answer cleaning and
the retry logic. Gemini is replaced by fakes; nothing calls the real API."""

import json
from types import SimpleNamespace

import pytest
from google.api_core import exceptions as google_errors

from app.ai import gateway, gemini
from app.ai.catalog import load_catalog
from app.ai.prompt import (
    FALLBACK_SUBCATEGORY,
    FEW_SHOT,
    RESPONSE_SCHEMA,
    SUBCATEGORY_NAMES,
    URGENCIES,
    build_instructions,
    build_request,
)
from app.core import config
from helpers import BACKEND_DIR

EXPECTED_SUBCATEGORIES = [
    "Ujë & Kanalizim", "Mbeturina & Pastërti", "Rrugë & Trotuar / Gërmime", "Gjelbërim & Parqe",
    "Kafshë & Qarkullim", "Parkim", "Transport publik", "Reklama & Dekor", "Varreza",
    "Ngrohje qendrore", "Ndriçim publik", "Tregje", "Të tjera",
]


# --- catalog & prompt ------------------------------------------------------------

def test_catalog_has_343_rows():
    assert len(load_catalog()) == 343


def test_the_13_subcategories_in_the_specified_order():
    assert SUBCATEGORY_NAMES == EXPECTED_SUBCATEGORIES


def test_every_subcategory_has_few_shot_examples_from_the_catalog():
    catalog = load_catalog()
    assert set(FEW_SHOT) == set(SUBCATEGORY_NAMES)
    for name, numbers in FEW_SHOT.items():
        assert 1 <= len(numbers) <= 4, name  # 4 for the subcategories that were weak (STEP 19)
        for nr in numbers:
            assert nr in catalog, f"{name}: catalog has no nr {nr}"


def test_instructions_contain_rules_subcategories_and_examples():
    catalog = load_catalog()
    text = build_instructions()
    for name in SUBCATEGORY_NAMES:
        assert f'"{name}"' in text
    for name, numbers in FEW_SHOT.items():
        for nr in numbers:
            assert f'"{catalog[nr]["shkelja"]}" → {name}' in text
    assert "rrezikut për sigurinë dhe shëndetin" in text  # urgency by safety / health risk
    assert "info_mungon" in text


def test_request_contains_the_text_and_the_form_location():
    request = build_request("  Gropë e madhe në rrugë.  ", "Lagjja e re")
    assert '"""Gropë e madhe në rrugë."""' in request
    assert "Lagjja e re" in request
    assert "Lokacioni" not in build_request("Tekst")


def test_schema_only_allows_the_13_names_and_3_urgencies():
    properties = RESPONSE_SCHEMA["properties"]
    assert properties["kategoria_propozuar"]["enum"] == SUBCATEGORY_NAMES
    assert properties["urgjenca_propozuar"]["enum"] == URGENCIES == ["e_ulet", "mesme", "e_larte"]
    assert set(RESPONSE_SCHEMA["required"]) == set(properties)


def test_evaluation_set_does_not_reuse_few_shot_examples():
    dataset = json.loads((BACKEND_DIR / "data" / "eval_categorization.json").read_text(encoding="utf-8"))
    few_shot_numbers = {nr for numbers in FEW_SHOT.values() for nr in numbers}
    assert 20 <= len(dataset) <= 30
    for item in dataset:
        assert item["kategoria_e_sakte"] in SUBCATEGORY_NAMES
        assert item["nr_burimi"] not in few_shot_numbers, item["id"]
        if item["nr_burimi"] is not None:
            assert item["nr_burimi"] in load_catalog()
    assert {item["kategoria_e_sakte"] for item in dataset} == set(SUBCATEGORY_NAMES)


def test_rag_evaluation_answers_are_not_few_shot_examples():
    """The AI summary is used as the RAG query: a few-shot row that is also a correct
    article of the RAG evaluation would leak the answer into the prompt."""
    dataset = json.loads((BACKEND_DIR / "data" / "eval_rag.json").read_text(encoding="utf-8"))
    few_shot_numbers = {nr for numbers in FEW_SHOT.values() for nr in numbers}
    assert not few_shot_numbers & {item["nr_e_sakte"] for item in dataset}


# --- cleaning the model's answer ---------------------------------------------------

def test_clean_result_keeps_a_valid_answer():
    raw = {
        "kategoria_propozuar": "Parkim", "lokacioni_nxjerre": " Lagjja e re ", "subjekti_nxjerre": "",
        "kohezgjatja": "~2 javë", "urgjenca_propozuar": "mesme", "info_mungon": ["Targa e makinës", " "],
        "besueshmeria": 0.94, "permbledhja": " Parkimi i automjeteve në trotuar. ",
    }
    assert gemini.clean_result(raw) == {
        "kategoria_propozuar": "Parkim", "lokacioni_nxjerre": "Lagjja e re", "subjekti_nxjerre": None,
        "kohezgjatja": "~2 javë", "urgjenca_propozuar": "mesme", "info_mungon": ["Targa e makinës"],
        "besueshmeria": 0.94, "permbledhja": "Parkimi i automjeteve në trotuar.",
        "lloji_parashtreses_propozuar": None, "besueshmeria_llojit": None,  # no type list was given
        # STEP 33: no place in the answer → every part of it empty
        "vendi": {"fshati": None, "rruga": None, "numri": None, "pika_referimit": None},
    }


def test_summary_is_optional_and_limited_to_500_characters():
    assert gemini.clean_result({})["permbledhja"] is None
    assert len(gemini.clean_result({"permbledhja": "x" * 900})["permbledhja"]) == 500


def test_prompt_asks_for_a_formal_summary():
    assert "permbledhja" in build_instructions()
    assert "permbledhja" in RESPONSE_SCHEMA["required"]


def test_clean_result_repairs_invalid_values():
    cleaned = gemini.clean_result({
        "kategoria_propozuar": "Ndërtim", "urgjenca_propozuar": "shumë urgjente",
        "besueshmeria": 7, "info_mungon": [f"x{i}" for i in range(20)], "lokacioni_nxjerre": "L" * 500,
    })
    assert cleaned["kategoria_propozuar"] == FALLBACK_SUBCATEGORY
    assert cleaned["urgjenca_propozuar"] is None
    assert cleaned["besueshmeria"] == 1.0
    assert len(cleaned["info_mungon"]) == 8
    assert len(cleaned["lokacioni_nxjerre"]) == 160
    assert gemini.clean_result({"besueshmeria": "jo"})["besueshmeria"] is None


# --- classify(): retry once, then AIError ---------------------------------------------

GOOD_JSON = json.dumps({
    "kategoria_propozuar": "Ndriçim publik", "lokacioni_nxjerre": "Rruga A", "subjekti_nxjerre": "",
    "kohezgjatja": "", "urgjenca_propozuar": "e_larte", "info_mungon": [], "besueshmeria": 0.9,
})


class FakeModel:
    """Plays back a list of outcomes: an exception to raise or a JSON text to return."""

    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0

    def generate_content(self, request, request_options=None):
        self.calls += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return SimpleNamespace(text=outcome)


@pytest.fixture(autouse=True)
def gateway_in_memory(monkeypatch):
    """classify() goes through the gateway (STEP 31): its counter and cache in memory, AI on."""
    monkeypatch.setattr(gateway, "store", gateway.MemoryStore())
    monkeypatch.setattr(gateway, "throttle", gateway.Throttle(limit=1000))
    monkeypatch.setattr(config, "AI_ENABLED", True)


@pytest.fixture
def fake_model(monkeypatch):
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(gateway, "RETRY_PAUSE_SECONDS", 0)

    def install(*outcomes):
        model = FakeModel(outcomes)
        monkeypatch.setattr(gateway, "_model", lambda *args: model)
        return model

    return install


def test_classify_returns_the_cleaned_answer(fake_model):
    model = fake_model(GOOD_JSON)
    assert gemini.classify("Llamba e djegur")["kategoria_propozuar"] == "Ndriçim publik"
    assert model.calls == 1


@pytest.mark.parametrize("first_error", [
    google_errors.DeadlineExceeded("timeout"),
    google_errors.ResourceExhausted("429 quota"),
    google_errors.ServiceUnavailable("503"),
])
def test_classify_retries_once_after_a_temporary_error(fake_model, first_error):
    model = fake_model(first_error, GOOD_JSON)
    assert gemini.classify("tekst")["urgjenca_propozuar"] == "e_larte"
    assert model.calls == 2


def test_classify_retries_once_after_broken_json(fake_model):
    model = fake_model("{not json", GOOD_JSON)
    assert gemini.classify("tekst")["kategoria_propozuar"] == "Ndriçim publik"
    assert model.calls == 2


def test_classify_gives_up_after_two_temporary_errors(fake_model):
    model = fake_model(google_errors.DeadlineExceeded("t1"), google_errors.DeadlineExceeded("t2"))
    with pytest.raises(gemini.AIError, match="DeadlineExceeded"):
        gemini.classify("tekst")
    assert model.calls == 2


def test_classify_does_not_retry_permanent_errors(fake_model):
    model = fake_model(google_errors.PermissionDenied("bad key"), GOOD_JSON)
    with pytest.raises(gemini.AIError, match="PermissionDenied"):
        gemini.classify("tekst")
    assert model.calls == 1


def test_retry_pause_follows_google_rate_limit_hint():
    per_minute = google_errors.ResourceExhausted("Quota exceeded … Please retry in 10.885s. [links …]")
    per_day = google_errors.ResourceExhausted("Quota exceeded … Please retry in 10h57m36.8s.")
    assert gateway.retry_pause(per_minute) == pytest.approx(11.885)
    assert gateway.retry_pause(per_day) is None  # waiting hours is pointless
    assert gateway.retry_pause(google_errors.DeadlineExceeded("x")) == gateway.RETRY_PAUSE_SECONDS


def test_classify_does_not_retry_when_the_daily_quota_is_used_up(fake_model):
    model = fake_model(google_errors.ResourceExhausted("per day … Please retry in 10h57m36.8s."), GOOD_JSON)
    with pytest.raises(gemini.AIError, match="ResourceExhausted"):
        gemini.classify("tekst")
    assert model.calls == 1


def test_classify_without_api_key(monkeypatch):
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    with pytest.raises(gemini.AIError, match="GEMINI_API_KEY"):
        gemini.classify("tekst")
