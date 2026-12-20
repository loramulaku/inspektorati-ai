"""STEP 31: the Gemini gateway's rules — the quota day and its reset, the budget per priority with the
manual reserve, the per-minute throttle, the two kinds of 429 and the cache. The store is in memory and
the model is a fake: nothing reaches Google."""

import json
from datetime import date, datetime, timezone
from types import SimpleNamespace

import pytest
from google.api_core import exceptions as google_errors

from app.ai import gateway, raporti
from app.core import config

SCHEMA = {"type": "object", "properties": {"ok": {"type": "boolean"}}}
PER_MINUTE_429 = google_errors.ResourceExhausted(
    "429 Quota exceeded for metric generate_content_free_tier_requests, limit: 5. Please retry in 10.885s.")
PER_DAY_429 = google_errors.ResourceExhausted(
    "429 Quota exceeded … quotaId: GenerateRequestsPerDayPerProjectPerModel-FreeTier, limit: 20. "
    "Please retry in 25.2s.")


def utc(*args):
    return datetime(*args, tzinfo=timezone.utc)


class FakeModel:
    """Plays back outcomes: an exception to raise or a JSON text to return."""

    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0

    def generate_content(self, request, request_options=None):
        self.calls += 1
        outcome = self.outcomes.pop(0) if self.outcomes else '{"ok": true}'
        if isinstance(outcome, Exception):
            raise outcome
        return SimpleNamespace(text=outcome)


@pytest.fixture
def gw(monkeypatch):
    """The gateway on an in-memory store, 20/day, reserve 3, keep 5 for categorization."""
    monkeypatch.setattr(gateway, "store", gateway.MemoryStore())
    monkeypatch.setattr(gateway, "throttle", gateway.Throttle(limit=1000))
    monkeypatch.setattr(config, "AI_ENABLED", True)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(config, "GEMINI_LIMITI_DITOR", 20)
    monkeypatch.setattr(config, "GEMINI_REZERVA", 3)
    monkeypatch.setattr(config, "GEMINI_RUAJ_KATEGORIZIMIN", 5)
    pauses = []
    monkeypatch.setattr(gateway, "sleep", pauses.append)

    def install(*outcomes):
        model = FakeModel(outcomes)
        monkeypatch.setattr(gateway, "_model", lambda *args: model)
        return model

    return SimpleNamespace(install=install, pauses=pauses)


def ask(feature="kategorizim", request="tekst", manual=False):
    return gateway.call(feature, request, instructions="udhëzime", schema=SCHEMA, manual=manual)


# --- the quota day --------------------------------------------------------------------------------

def test_the_quota_day_is_the_pacific_date():
    assert gateway.quota_day(utc(2026, 12, 20, 7, 59)) == date(2026, 12, 19)  # 23:59 PST
    assert gateway.quota_day(utc(2026, 12, 20, 8, 0)) == date(2026, 12, 20)  # midnight PST


@pytest.mark.parametrize(("now", "reset"), [
    (utc(2026, 12, 20, 10, 0), utc(2026, 12, 21, 8, 0)),  # winter: midnight PST = 08:00 UTC
    (utc(2026, 7, 1, 10, 0), utc(2026, 7, 2, 7, 0)),  # summer: midnight PDT = 07:00 UTC
    (utc(2026, 3, 7, 12, 0), utc(2026, 3, 8, 8, 0)),  # the night clocks go forward: still PST
    (utc(2026, 3, 8, 12, 0), utc(2026, 3, 9, 7, 0)),  # the day after: PDT
    (utc(2026, 11, 1, 12, 0), utc(2026, 11, 2, 8, 0)),  # clocks went back that morning: PST again
])
def test_the_quota_resets_at_the_next_pacific_midnight(now, reset):
    assert gateway.next_reset(now) == reset


# --- the budget by priority -------------------------------------------------------------------------

@pytest.mark.parametrize(("feature", "last_allowed"), [
    ("kategorizim", 16),  # may use all 17 automatic calls (20 − reserve 3)
    ("raport", 11),  # stops while fewer than 5 + 1 automatic calls are left
    ("tjeter", 6),  # stops while fewer than 2 × 5 + 1 are left
])
def test_each_priority_stops_earlier_than_the_one_above(feature, last_allowed):
    def refusal(used):
        return gateway.budget_refusal(feature, False, used, limit=20, reserve=3, keep=5)

    assert refusal(last_allowed) is None
    assert refusal(last_allowed + 1) == "budget"


def test_the_reserve_is_only_for_manual_runs():
    assert gateway.budget_refusal("kategorizim", False, 17, limit=20, reserve=3, keep=5) == "budget"
    assert gateway.budget_refusal("kategorizim", True, 17, limit=20, reserve=3, keep=5) is None
    assert gateway.budget_refusal("kategorizim", True, 19, limit=20, reserve=3, keep=5) is None
    assert gateway.budget_refusal("kategorizim", True, 20, limit=20, reserve=3, keep=5) == "budget"


def test_the_counter_refuses_by_priority_and_never_calls_gemini_when_refused(gw, monkeypatch):
    monkeypatch.setattr(config, "GEMINI_LIMITI_DITOR", 4)
    monkeypatch.setattr(config, "GEMINI_REZERVA", 1)
    monkeypatch.setattr(config, "GEMINI_RUAJ_KATEGORIZIMIN", 1)
    model = gw.install()
    ask("raport", "r1")
    ask("raport", "r2")  # 1 automatic call left: kept for categorization
    with pytest.raises(gateway.AIUnavailable) as refused:
        ask("raport", "r3")
    assert refused.value.reason == "budget"
    ask("kategorizim", "k1")  # the last automatic call
    with pytest.raises(gateway.AIUnavailable):
        ask("kategorizim", "k2")
    ask("kategorizim", "k3", manual=True)  # the reserve
    with pytest.raises(gateway.AIUnavailable):
        ask("kategorizim", "k4", manual=True)  # the whole day is used
    assert model.calls == 4
    usage = gateway.status()
    assert (usage["perdorur"], usage["mbetur"], usage["mbetur_automatike"]) == (4, 0, 0)
    assert usage["sipas_vecorise"] == {"kategorizim": 2, "raport": 2, "tjeter": 0}


def test_a_new_quota_day_starts_from_zero(gw, monkeypatch):
    monkeypatch.setattr(config, "GEMINI_LIMITI_DITOR", 1)
    monkeypatch.setattr(config, "GEMINI_REZERVA", 0)
    model = gw.install()
    monkeypatch.setattr(gateway, "now_utc", lambda: utc(2026, 12, 20, 7, 0))  # Dec 19 in Pacific
    ask(request="a")
    with pytest.raises(gateway.AIUnavailable):
        ask(request="b")
    monkeypatch.setattr(gateway, "now_utc", lambda: utc(2026, 12, 20, 8, 1))  # after the reset
    ask(request="b")
    assert model.calls == 2
    assert gateway.status()["perdorur"] == 1


def test_disabled_ai_refuses_automatic_calls_but_not_manual_ones(gw, monkeypatch):
    monkeypatch.setattr(config, "AI_ENABLED", False)
    model = gw.install()
    with pytest.raises(gateway.AIUnavailable) as refused:
        ask()
    assert refused.value.reason == "disabled"
    ask(manual=True)
    assert model.calls == 1


def test_an_unknown_feature_is_a_programming_error(gw):
    with pytest.raises(ValueError):
        ask("diçka")


# --- the cache ------------------------------------------------------------------------------------

def test_the_same_input_is_never_sent_twice(gw):
    model = gw.install('{"ok": true}')
    assert ask(request="njëjtë") == {"ok": True}
    assert ask(request="njëjtë") == {"ok": True}
    assert model.calls == 1
    usage = gateway.status()
    assert (usage["perdorur"], usage["cache_goditje"]) == (1, 1)


def test_the_cache_key_covers_the_whole_input():
    base = ("kategorizim", "m", "udhëzime", SCHEMA, "tekst")
    key = gateway.cache_key(*base)
    assert key == gateway.cache_key(*base) and len(key) == 64
    for i, other in enumerate(["raport", "m2", "tjetër", {"type": "string"}, "tekst 2"]):
        changed = list(base)
        changed[i] = other
        assert gateway.cache_key(*changed) != key


def test_a_failed_answer_is_not_cached(gw):
    model = gw.install(google_errors.PermissionDenied("bad key"), '{"ok": true}')
    with pytest.raises(gateway.AIError):
        ask()
    assert ask() == {"ok": True}
    assert model.calls == 2


# --- the two kinds of 429 -------------------------------------------------------------------------

def test_daily_and_per_minute_429_are_told_apart():
    assert gateway.is_daily_quota(PER_DAY_429)
    assert not gateway.is_daily_quota(PER_MINUTE_429)
    assert gateway.is_daily_quota(google_errors.ResourceExhausted("Please retry in 10h57m36.8s."))


def test_a_daily_429_marks_the_day_exhausted_and_stops_all_calls(gw):
    model = gw.install(PER_DAY_429)
    with pytest.raises(gateway.AIUnavailable) as refused:
        ask(request="a")
    assert refused.value.reason == "exhausted"
    for feature, manual in [("kategorizim", False), ("raport", False), ("kategorizim", True)]:
        with pytest.raises(gateway.AIUnavailable, match="shteruar"):
            ask(feature, "b", manual)
    assert model.calls == 1  # no call until the reset, not even a manual one
    assert gw.pauses == []  # and no waiting
    usage = gateway.status()
    assert usage["shteruar"] and "PerDay" in gateway.store.usage(gateway.quota_day())["arsyeja"]


def test_a_per_minute_429_waits_the_advised_pause_and_retries_once(gw):
    model = gw.install(PER_MINUTE_429, '{"ok": true}')
    assert ask() == {"ok": True}
    assert model.calls == 2
    assert gw.pauses == [pytest.approx(11.885)]
    assert not gateway.status()["shteruar"]


def test_a_second_per_minute_429_falls_back_without_marking_the_day(gw):
    model = gw.install(PER_MINUTE_429, PER_MINUTE_429, '{"ok": true}')
    with pytest.raises(gateway.AIUnavailable) as refused:
        ask()
    assert refused.value.reason == "throttled"
    assert model.calls == 2
    assert not gateway.status()["shteruar"]


# --- the per-minute throttle ----------------------------------------------------------------------

class FakeClock:
    def __init__(self):
        self.now = 1000.0
        self.slept = []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds


def test_the_throttle_waits_for_a_free_slot_within_the_limit():
    clock = FakeClock()
    throttle = gateway.Throttle(limit=2, clock_=clock, sleep=clock.sleep)
    assert throttle.acquire(0) and throttle.acquire(0)
    clock.now += 15
    assert not throttle.acquire(20)  # the next slot frees in 45 s: more than the 20 s allowed
    assert clock.slept == []
    assert throttle.acquire(60)
    assert clock.slept == [pytest.approx(45)]


def test_a_throttled_call_falls_back_and_is_not_counted(gw, monkeypatch):
    clock = FakeClock()
    monkeypatch.setattr(gateway, "throttle", gateway.Throttle(limit=1, clock_=clock, sleep=clock.sleep))
    monkeypatch.setattr(config, "GEMINI_PRITJA_MAX_SEK", 20)
    model = gw.install()
    ask(request="a")
    with pytest.raises(gateway.AIUnavailable) as refused:
        ask(request="b")
    assert refused.value.reason == "throttled"
    assert model.calls == 1 and gateway.status()["perdorur"] == 1


# --- callers and the admin view ---------------------------------------------------------------------

def test_report_wording_goes_through_the_gateway_as_priority_2(gw):
    model = gw.install(json.dumps({"rreshtat": []}))
    assert raporti.generate("javor", "detyra", {"rreshtat": []}) == {"rreshtat": []}
    assert model.calls == 1
    assert gateway.status()["sipas_vecorise"]["raport"] == 1


def test_status_reports_the_day_the_remaining_calls_and_the_reset(gw, monkeypatch):
    monkeypatch.setattr(gateway, "now_utc", lambda: utc(2026, 12, 20, 15, 0))
    gw.install()
    ask()
    usage = gateway.status()
    assert usage["dita"] == "2026-12-20"
    assert (usage["limiti_ditor"], usage["rezerva"], usage["perdorur"]) == (20, 3, 1)
    assert (usage["mbetur"], usage["mbetur_automatike"]) == (19, 16)
    assert usage["rifillon_at"] == "2026-12-21T08:00:00+00:00"
    assert usage["shteruar"] is False and usage["shteruar_at"] is None
