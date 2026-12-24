"""STEP 31: the Gemini gateway on MySQL — the day's counter per feature, the cache, priorities and the
manual reserve, the daily-quota 429, complaints waiting for the budget and their re-analysis after the
reset, the admin widget, and a guard that nothing but app/ai/gateway.py talks to Gemini.
The model is always a fake: no request reaches Google."""

import json
import re
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from google.api_core import exceptions as google_errors
from sqlalchemy import select

from app.ai import gateway, gemini, raporti
from app.core import config
from app.db.models import AICache, AIKuotaDitore, AuditLog, Kerkese, KerkeseAI
from app.services import kategorizim
from helpers import BACKEND_DIR

CLASSIFICATION = {
    "kategoria_propozuar": "Rrugë & Trotuar / Gërmime", "lokacioni_nxjerre": "Lagjja e re",
    "subjekti_nxjerre": "Firmë ndërtimi", "kohezgjatja": "~2 javë", "urgjenca_propozuar": "mesme",
    "info_mungon": [], "besueshmeria": 0.94, "permbledhja": "Zënia e trotuarit me materiale ndërtimore.",
}
PER_DAY_429 = google_errors.ResourceExhausted(
    "429 Quota exceeded … quotaId: GenerateRequestsPerDayPerProjectPerModel-FreeTier, limit: 20. "
    "Please retry in 25.2s.")


class FakeModel:
    """Answers every request (or raises the next queued error); counts the requests by feature."""

    def __init__(self):
        self.calls, self.errors = [], []

    def generate_content(self, request, request_options=None):
        self.calls.append(request)
        if self.errors:
            raise self.errors.pop(0)
        if request.startswith(raporti.WEEKLY_TASK):
            return SimpleNamespace(text=json.dumps({"rreshtat": []}))
        return SimpleNamespace(text=json.dumps(CLASSIFICATION))


@pytest.fixture
def model(monkeypatch):
    """The real gateway (DbStore) with AI on and a fake model: 20/day, reserve 3, keep 5."""
    fake = FakeModel()
    monkeypatch.setattr(config, "AI_ENABLED", True)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(config, "GEMINI_LIMITI_DITOR", 20)
    monkeypatch.setattr(config, "GEMINI_REZERVA", 3)
    monkeypatch.setattr(config, "GEMINI_RUAJ_KATEGORIZIMIN", 5)
    monkeypatch.setattr(gateway, "store", gateway.DbStore())
    monkeypatch.setattr(gateway, "throttle", gateway.Throttle(limit=1000))
    monkeypatch.setattr(gateway, "sleep", lambda seconds: None)
    monkeypatch.setattr(gateway, "_model", lambda *args: fake)
    return fake


@pytest.fixture
def director(make_user, login, auth_header):
    return auth_header(login(make_user("drejtor").email)["access_token"])


@pytest.fixture
def inspector(make_user, login, auth_header):
    return auth_header(login(make_user("inspektor").email)["access_token"])


@pytest.fixture
def admin(make_user, login, auth_header):
    return auth_header(login(make_user("admin").email)["access_token"])


def submit(client, db, text):
    """A citizen's complaint (the AI runs as a background task right after the answer)."""
    form = {"lloji": "ankese", "emri": "Arben", "mbiemri": "Krasniqi", "numri_personal": "1234567890",
            "telefoni": "+383 44 123 456", "lokacioni": "Lagjja e re", "pershkrimi": text,
            "deklarata_pranuar": "true"}
    assert client.post("/kerkesa", data=form).status_code == 201
    db.commit()
    return db.scalar(select(Kerkese).order_by(Kerkese.id.desc()))


def today_row(db):
    db.commit()
    return db.get(AIKuotaDitore, gateway.quota_day())


def use_up(feature, times):
    """Spend calls of today's budget without a request (as earlier calls of the day)."""
    for _ in range(times):
        assert gateway.store.take(gateway.quota_day(), feature, False) is None


def queue_item(client, director, kerkese):
    items = client.get("/kerkesa/per-caktim", headers=director).json()["kerkesat"]
    return next(item for item in items if item["id"] == kerkese.id)


# --- the counter and the cache --------------------------------------------------------------------

def test_every_request_is_counted_per_quota_day_and_feature(client, db, model):
    submit(client, db, "Një firmë ndërtimi ka lënë materialet në trotuar te shkolla.")
    submit(client, db, "Gropë e madhe në rrugën kryesore pranë tregut.")
    raporti.generate("javor", raporti.WEEKLY_TASK, {"rreshtat": [{"id": 1}]})
    row = today_row(db)
    assert len(model.calls) == 3
    assert row.thirrje == 3
    assert row.sipas_vecorise == {"kategorizim": 2, "raport": 1, "tjeter": 0}
    assert row.shteruar_at is None


def test_a_cached_input_costs_no_request(client, db, model):
    text = "Kontejneri i mbeturinave nuk është zbrazur dy javë."
    first = submit(client, db, text)
    second = submit(client, db, text)  # the same complaint text: the same request
    assert len(model.calls) == 1
    row = today_row(db)
    assert (row.thirrje, row.cache_goditje) == (1, 1)
    assert db.scalar(select(AICache.vecoria)) == "kategorizim"
    for kerkese in (first, second):
        db.refresh(kerkese)
        assert kerkese.kategori_id is not None  # both categorized


# --- priorities and the reserve -------------------------------------------------------------------

def test_report_wording_falls_back_while_categorization_still_gets_requests(client, db, model):
    use_up("kategorizim", 12)  # 5 automatic calls left: all kept for categorization
    assert raporti.phrase_weekly([{"id": 1, "teksti": "x"}]) == {}  # the template text
    assert model.calls == []
    kerkese = submit(client, db, "Ndriçimi publik nuk punon në rrugën e spitalit.")
    assert len(model.calls) == 1
    db.refresh(kerkese)
    assert kerkese.kategori_id is not None


def test_the_reserve_is_left_for_the_analyze_button(client, db, model, director, inspector):
    use_up("kategorizim", 17)  # the automatic budget is used: 3 left, the reserve
    kerkese = submit(client, db, "Qentë endacakë te parku i qytetit.")
    assert model.calls == []
    assert queue_item(client, director, kerkese)["ai_ne_pritje"] is True
    body = client.post(f"/kerkesa/{kerkese.id}/analyze", headers=inspector).json()  # a person: the reserve
    assert len(model.calls) == 1
    assert body["ai"]["ne_pritje"] is False and body["ai"]["deshtoi"] is False
    assert today_row(db).thirrje == 18


# --- the daily quota and the waiting complaints ---------------------------------------------------

def test_a_daily_429_stops_all_requests_and_the_complaint_waits_in_the_queue(client, db, model, director):
    model.errors.append(PER_DAY_429)
    first = submit(client, db, "Uji rrjedh nga gypi në rrugë që tre ditë.")
    second = submit(client, db, "Zhurmë nga lokali deri në mesnatë.")
    assert len(model.calls) == 1  # the second one did not even try
    row = today_row(db)
    assert row.shteruar_at is not None and "PerDay" in row.arsyeja
    for kerkese in (first, second):
        db.refresh(kerkese)
        assert kerkese.status == "per_caktim"  # it reached the director's queue as before
        item = queue_item(client, director, kerkese)
        assert item["ai_ne_pritje"] is True and item["ai_deshtoi"] is False
    actions = db.scalars(select(AuditLog.veprimi).where(AuditLog.kerkesa_id == first.id)).all()
    assert "ai_kategorizim_ne_pritje" in actions
    assert kategorizim.pending_count(db) == 2


def test_pending_complaints_are_analyzed_after_the_reset(client, db, model, director, monkeypatch):
    model.errors.append(PER_DAY_429)
    kerkese = submit(client, db, "Pemët e prera pa leje në parkun e lagjes.")
    db.refresh(kerkese)
    assert kerkese.kategori_id is None
    calls_before = len(model.calls)

    assert kategorizim.reanalyze_pending(db) == 0  # the same day: still exhausted, nothing sent
    assert len(model.calls) == calls_before
    audits = db.scalars(select(AuditLog.veprimi).where(AuditLog.kerkesa_id == kerkese.id)).all()
    assert audits.count("ai_kategorizim_ne_pritje") == 1  # a refused re-analysis adds nothing

    reset = gateway.next_reset()
    monkeypatch.setattr(gateway, "now_utc", lambda: reset.replace(minute=1))
    assert kategorizim.reanalyze_pending(db) == 1
    db.refresh(kerkese)
    row = db.scalar(select(KerkeseAI).where(KerkeseAI.kerkesa_id == kerkese.id))
    assert row.ne_pritje is False and row.kategoria_propozuar == CLASSIFICATION["kategoria_propozuar"]
    assert kerkese.kategori_id is not None and kerkese.status == "per_caktim"
    assert queue_item(client, director, kerkese)["ai_ne_pritje"] is False
    assert kategorizim.pending_count(db) == 0


def test_a_demo_complaint_waiting_never_spends_the_quota(client, db, model, monkeypatch):
    """STEP 37: the demo data shows a complaint waiting for the AI; after the reset the job sent every such
    demo complaint to Gemini (6 real requests of the free day on 2026-12-23). A demo one now just waits."""
    from app.db.models import DemoRresht

    model.errors.append(PER_DAY_429)
    demo = submit(client, db, "Kontejneri pranë shkollës nuk është zbrazur prej një jave.")
    db.add(DemoRresht(tabela="kerkesat", rresht_id=demo.id))
    db.commit()
    assert kategorizim.pending_count(db) == 0
    reset = gateway.next_reset()
    monkeypatch.setattr(gateway, "now_utc", lambda: reset.replace(minute=1))
    calls_before = len(model.calls)
    assert kategorizim.reanalyze_pending(db) == 0
    assert len(model.calls) == calls_before  # no request
    row = db.scalar(select(KerkeseAI).where(KerkeseAI.kerkesa_id == demo.id))
    assert row.ne_pritje is True  # the demo still shows it waiting
    # a real one waiting next to it is analyzed as before
    model.errors.append(PER_DAY_429)
    monkeypatch.setattr(gateway, "now_utc", lambda: reset.replace(minute=2))
    real = submit(client, db, "Ndriçimi publik në rrugën kryesore nuk punon.")
    assert kategorizim.pending_count(db) == 1


def test_a_case_categorized_by_hand_meanwhile_just_stops_waiting(client, db, model, inspector, monkeypatch):
    model.errors.append(PER_DAY_429)
    kerkese = submit(client, db, "Reklamë e vendosur pa leje mbi trotuar.")
    subcategory = kategorizim.subcategories(db)[0]
    response = client.patch(f"/kerkesa/{kerkese.id}/kategorizim", headers=inspector,
                           json={"kategori_id": subcategory.id, "urgjenca": "e_ulet", "shkallezim_nivel": 1})
    assert response.status_code == 200, response.text
    reset = gateway.next_reset()
    monkeypatch.setattr(gateway, "now_utc", lambda: reset.replace(minute=1))
    calls_before = len(model.calls)
    db.commit()  # a new transaction, as the loop's own session has (MySQL: repeatable read)
    assert kategorizim.reanalyze_pending(db) == 0
    assert len(model.calls) == calls_before  # no request for a case a person already decided
    db.refresh(kerkese)
    assert kerkese.kategori_id == subcategory.id
    assert kategorizim.pending_count(db) == 0


# --- the admin widget -----------------------------------------------------------------------------

def test_the_admin_sees_todays_usage(client, db, model, admin, inspector, director):
    model.errors.append(PER_DAY_429)
    submit(client, db, "Kanali i ujërave të zeza është i hapur.")
    body = client.get("/admin/ai-perdorimi", headers=admin).json()
    assert body["dita"] == gateway.quota_day().isoformat()
    assert (body["limiti_ditor"], body["limiti_minute"], body["rezerva"]) == (20, config.GEMINI_LIMITI_MINUTE, 3)
    assert (body["perdorur"], body["mbetur"]) == (1, 19)
    assert body["sipas_vecorise"] == {"kategorizim": 1, "raport": 0, "tjeter": 0}
    assert body["shteruar"] is True and body["shteruar_at"]
    assert datetime.fromisoformat(body["rifillon_at"]) == gateway.next_reset()
    assert datetime.fromisoformat(body["rifillon_at"]) > datetime.now(timezone.utc)
    assert body["ne_pritje"] == 1
    assert client.get("/admin/ai-perdorimi", headers=inspector).status_code == 403
    assert client.get("/admin/ai-perdorimi", headers=director).status_code == 403
    assert client.get("/admin/ai-perdorimi").status_code == 401


# --- nothing talks to Gemini outside the gateway --------------------------------------------------

GEMINI_CODE = re.compile(r"google\.generativeai|google\s*import\s+generativeai|generate_content\(|GenerativeModel\(")


def test_no_code_outside_the_gateway_talks_to_gemini():
    allowed = BACKEND_DIR / "app" / "ai" / "gateway.py"
    offenders = []
    for folder in ("app", "scripts"):
        for path in (BACKEND_DIR / folder).rglob("*.py"):
            if path != allowed and GEMINI_CODE.search(path.read_text(encoding="utf-8")):
                offenders.append(str(path.relative_to(BACKEND_DIR)))
    assert offenders == [], f"Gemini is called outside app/ai/gateway.py: {offenders}"
    assert GEMINI_CODE.search(allowed.read_text(encoding="utf-8"))  # the scan does find real calls


def test_every_caller_reaches_gemini_only_through_the_gateway(monkeypatch, tmp_path):
    """At run time: the Google client itself refuses, so a caller that bypassed the gateway fails."""
    import google.generativeai as genai

    from scripts import gemini_cache

    def refuse(*args, **kwargs):
        raise AssertionError("Gemini called outside the gateway")

    monkeypatch.setattr(genai.GenerativeModel, "generate_content", refuse)
    features = []
    monkeypatch.setattr(gateway, "call", lambda feature, request, **kwargs: features.append(
        (feature, kwargs.get("manual", False))) or (dict(CLASSIFICATION) if feature == "kategorizim" else {}))
    monkeypatch.setattr(config, "AI_ENABLED", True)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(gemini_cache, "CACHE_PATH", tmp_path / "cache.json")
    monkeypatch.setattr(gemini_cache, "USAGE_PATH", tmp_path / "usage.json")

    gemini.classify("Gropë në rrugë")
    raporti.phrase_weekly([{"id": 1}])
    raporti.phrase_period({"grupet": []})
    gemini_cache.classify("Gropë në trotuar", config.GEMINI_MODEL)
    assert features == [("kategorizim", False), ("raport", False), ("raport", False), ("kategorizim", True)]
