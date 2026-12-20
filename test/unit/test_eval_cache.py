"""Unit tests: the shared Gemini cache of the evaluation scripts (no real calls)."""

import pytest

from app.ai import gateway, gemini
from scripts import gemini_cache


@pytest.fixture(autouse=True)
def cache_file(tmp_path, monkeypatch):
    monkeypatch.setattr(gemini_cache, "CACHE_PATH", tmp_path / "gemini_cache.json")
    monkeypatch.setattr(gemini_cache, "USAGE_PATH", tmp_path / "gemini_usage.json")
    yield
    gemini_cache.set_daily_budget(None)


def fake_gemini(monkeypatch, requests_per_call=1, error=None):
    """A fake classify that 'sends' N requests (like a retry) and answers or raises."""
    calls = []

    def classify(text, model_name=None, manual=False):
        gateway.ATTEMPTS += requests_per_call
        calls.append(text)
        if error:
            raise gemini.AIError(error)
        return {"kategoria_propozuar": "Parkim"}

    monkeypatch.setattr(gemini, "classify", classify)
    return calls


def test_a_complaint_is_sent_to_gemini_only_once(monkeypatch):
    calls = []
    monkeypatch.setattr(gemini, "classify", lambda text, model_name=None, manual=False: calls.append(text) or {"kategoria_propozuar": "Parkim"})
    first, cached_first = gemini_cache.classify("Makina mbi trotuar", "gemini-x")
    second, cached_second = gemini_cache.classify("Makina mbi trotuar", "gemini-x")
    assert first == second == {"kategoria_propozuar": "Parkim"}
    assert (cached_first, cached_second) == (False, True)
    assert calls == ["Makina mbi trotuar"]
    gemini_cache.classify("Makina mbi trotuar", "gemini-y")  # another model: asked again
    assert len(calls) == 2


def test_a_changed_prompt_asks_again(monkeypatch):
    calls = []
    monkeypatch.setattr(gemini, "classify", lambda text, model_name=None, manual=False: calls.append(text) or {"ok": True})
    gemini_cache.classify("Tekst", "m")
    monkeypatch.setattr(gemini_cache, "prompt_fingerprint", lambda: "another-prompt")
    gemini_cache.classify("Tekst", "m")
    assert len(calls) == 2


def test_a_failed_call_is_not_cached(monkeypatch):
    def refuse(text, model_name=None, manual=False):
        raise gemini.AIError("429 quota")

    monkeypatch.setattr(gemini, "classify", refuse)
    with pytest.raises(gemini.AIError):
        gemini_cache.classify("Tekst", "m")
    monkeypatch.setattr(gemini, "classify", lambda text, model_name=None, manual=False: {"ok": True})
    assert gemini_cache.classify("Tekst", "m") == ({"ok": True}, False)


# --- the daily budget (--max-calls) -------------------------------------------------------------------

def test_the_budget_stops_requests_but_not_cached_answers(monkeypatch):
    calls = fake_gemini(monkeypatch)
    gemini_cache.set_daily_budget(2)
    gemini_cache.classify("a", "m")
    gemini_cache.classify("b", "m")
    with pytest.raises(gemini_cache.BudgetReached, match="limiti ditor 2/2"):
        gemini_cache.classify("c", "m")
    assert calls == ["a", "b"]  # nothing was sent for "c"
    assert gemini_cache.classify("a", "m") == ({"kategoria_propozuar": "Parkim"}, True)  # the cache is free
    assert gemini_cache.today()["thirrje"] == 2 and gemini_cache.budget_reached()


def test_a_budget_stop_is_a_failed_answer_for_the_scripts():
    assert issubclass(gemini_cache.BudgetReached, gemini.AIError)  # caught like any refused call


def test_retries_count_as_requests(monkeypatch):
    fake_gemini(monkeypatch, requests_per_call=2)
    gemini_cache.set_daily_budget(3)
    gemini_cache.classify("a", "m")
    assert gemini_cache.today()["thirrje"] == 2
    gemini_cache.classify("b", "m")  # 2 < 3: still allowed
    assert gemini_cache.today()["thirrje"] == 4
    with pytest.raises(gemini_cache.BudgetReached):
        gemini_cache.classify("c", "m")


def test_the_first_quota_refusal_stops_the_day(monkeypatch):
    calls = fake_gemini(monkeypatch, error="ResourceExhausted: 429 You exceeded your current quota")
    gemini_cache.set_daily_budget(16)
    with pytest.raises(gemini.AIError, match="429"):
        gemini_cache.classify("a", "m")
    with pytest.raises(gemini_cache.BudgetReached, match="kuota"):
        gemini_cache.classify("b", "m")
    assert calls == ["a"] and gemini_cache.today() == {"thirrje": 1, "ndalur": "kuota (429)"}


def test_a_timeout_counts_but_does_not_stop_the_day(monkeypatch):
    fake_gemini(monkeypatch, error="DeadlineExceeded: 504 Deadline expired")
    gemini_cache.set_daily_budget(16)
    with pytest.raises(gemini.AIError):
        gemini_cache.classify("a", "m")
    assert gemini_cache.today() == {"thirrje": 1, "ndalur": None} and not gemini_cache.budget_reached()


def test_without_a_budget_nothing_is_stopped(monkeypatch):
    fake_gemini(monkeypatch, error="ResourceExhausted: 429")
    for text in ("a", "b"):
        with pytest.raises(gemini.AIError, match="429"):
            gemini_cache.classify(text, "m")
    assert gemini_cache.today()["ndalur"] is None and not gemini_cache.budget_reached()


def test_the_budget_is_per_google_quota_day(monkeypatch):
    from datetime import datetime
    from zoneinfo import ZoneInfo

    kosovo = ZoneInfo("Europe/Belgrade")
    assert gemini_cache.quota_day(datetime(2026, 11, 18, 8, 30, tzinfo=kosovo)) == "2026-11-17"  # before the reset
    assert gemini_cache.quota_day(datetime(2026, 11, 18, 9, 0, tzinfo=kosovo)) == "2026-11-18"  # midnight Pacific
    fake_gemini(monkeypatch)
    gemini_cache.set_daily_budget(1)
    gemini_cache.classify("a", "m")
    assert gemini_cache.budget_reached()
    monkeypatch.setattr(gemini_cache, "quota_day", lambda now=None: "2099-01-01")  # the next day
    assert not gemini_cache.budget_reached()
    gemini_cache.classify("b", "m")
