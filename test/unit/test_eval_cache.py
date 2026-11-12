"""Unit tests: the shared Gemini cache of the evaluation scripts (no real calls)."""

import pytest

from app.ai import gemini
from scripts import gemini_cache


@pytest.fixture(autouse=True)
def cache_file(tmp_path, monkeypatch):
    monkeypatch.setattr(gemini_cache, "CACHE_PATH", tmp_path / "gemini_cache.json")


def test_a_complaint_is_sent_to_gemini_only_once(monkeypatch):
    calls = []
    monkeypatch.setattr(gemini, "classify", lambda text, model_name=None: calls.append(text) or {"kategoria_propozuar": "Parkim"})
    first, cached_first = gemini_cache.classify("Makina mbi trotuar", "gemini-x")
    second, cached_second = gemini_cache.classify("Makina mbi trotuar", "gemini-x")
    assert first == second == {"kategoria_propozuar": "Parkim"}
    assert (cached_first, cached_second) == (False, True)
    assert calls == ["Makina mbi trotuar"]
    gemini_cache.classify("Makina mbi trotuar", "gemini-y")  # another model: asked again
    assert len(calls) == 2


def test_a_changed_prompt_asks_again(monkeypatch):
    calls = []
    monkeypatch.setattr(gemini, "classify", lambda text, model_name=None: calls.append(text) or {"ok": True})
    gemini_cache.classify("Tekst", "m")
    monkeypatch.setattr(gemini_cache, "prompt_fingerprint", lambda: "another-prompt")
    gemini_cache.classify("Tekst", "m")
    assert len(calls) == 2


def test_a_failed_call_is_not_cached(monkeypatch):
    def refuse(text, model_name=None):
        raise gemini.AIError("429 quota")

    monkeypatch.setattr(gemini, "classify", refuse)
    with pytest.raises(gemini.AIError):
        gemini_cache.classify("Tekst", "m")
    monkeypatch.setattr(gemini, "classify", lambda text, model_name=None: {"ok": True})
    assert gemini_cache.classify("Tekst", "m") == ({"ok": True}, False)
