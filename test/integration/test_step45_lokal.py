"""STEP 45: when Gemini cannot answer (its 504 on kerkesa 672, a 429), the complaint is categorized at once
by the LOCAL bge-m3 model ("Kategorizuar lokalisht (AI në pritje)"), and the re-analysis replaces it with
Gemini's answer when Gemini answers again, keeping what a person changed. The model is always a fake:
no request reaches Google; the local model is the real one."""

import pytest
from google.api_core import exceptions as google_errors
from sqlalchemy import select

from app.ai import gateway, lokal
from app.core import config
from app.db.models import AuditLog, KerkeseAI
from app.services import kategorizim
from test_ai_gateway import CLASSIFICATION, PER_DAY_429, FakeModel, queue_item, submit

TIMEOUT_504 = google_errors.DeadlineExceeded("504 Deadline expired before operation could complete.")
SEWAGE = "Ujërat e zeza rrjedhin nga puseta e kanalizimit në mes të rrugës, era është e padurueshme."


@pytest.fixture
def model(monkeypatch):
    fake = FakeModel()
    monkeypatch.setattr(config, "AI_ENABLED", True)
    monkeypatch.setattr(config, "AI_LOKAL", True)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(config, "GEMINI_LIMITI_DITOR", 20)
    monkeypatch.setattr(config, "GEMINI_REZERVA", 3)
    monkeypatch.setattr(gateway, "store", gateway.DbStore())
    monkeypatch.setattr(gateway, "throttle", gateway.Throttle(limit=1000))
    monkeypatch.setattr(gateway, "sleep", lambda seconds: None)
    monkeypatch.setattr(gateway, "_model", lambda *args: fake)
    return fake


@pytest.fixture
def director(make_user, login, auth_header):
    return auth_header(login(make_user("drejtor").email)["access_token"])


def ai_of(db, kerkese):
    db.commit()
    return db.scalar(select(KerkeseAI).where(KerkeseAI.kerkesa_id == kerkese.id))


@pytest.mark.parametrize("error", [PER_DAY_429, TIMEOUT_504], ids=["429", "504"])
def test_gemini_unavailable_categorizes_locally_at_once(client, db, model, director, error):
    model.errors.extend([error, error])  # the 504 is retried once by the gateway
    kerkese = submit(client, db, SEWAGE)
    row = ai_of(db, kerkese)
    db.refresh(kerkese)
    assert row.model_perdorur == lokal.MODEL_NAME and row.ne_pritje is True
    assert row.kategoria_propozuar == "Ujë & Kanalizim"
    assert row.urgjenca_propozuar == "e_larte"  # sewage in the street: prompt rule 5
    assert 0 < row.besueshmeria <= lokal.MAX_CONFIDENCE < config.AI_MIN_CONFIDENCE  # "verify the subcategory"
    assert kerkese.kategori_id == kategorizim.subcategory_id(db, "Ujë & Kanalizim")
    assert kerkese.urgjenca == "e_larte" and kerkese.status == "per_caktim"

    detail = client.get(f"/kerkesa/{kerkese.id}", headers=director).json()["ai"]
    assert detail["lokal"] is True and detail["ne_pritje"] is True and detail["deshtoi"] is False
    assert queue_item(client, director, kerkese)["ai_ne_pritje"] is True
    actions = db.scalars(select(AuditLog.veprimi).where(AuditLog.kerkesa_id == kerkese.id)).all()
    assert "ai_kategorizim_lokal" in actions and "ai_kategorizim_deshtoi" not in actions


def test_the_reanalysis_replaces_the_local_answer_and_keeps_a_persons_change(client, db, model, director,
                                                                          monkeypatch):
    model.errors.extend([TIMEOUT_504, TIMEOUT_504])
    untouched = submit(client, db, SEWAGE)
    model.errors.extend([TIMEOUT_504, TIMEOUT_504])
    changed = submit(client, db, "Pemët e parkut janë prerë pa leje dhe degët kanë mbetur në shteg.")
    calls = len(model.calls)
    # a person changes the urgency of the second one meanwhile (the inspector's "Kompetenca & shkallëzimi")
    changed_row = ai_of(db, changed)
    own_urgency = next(u for u in ("e_ulet", "mesme", "e_larte") if u != changed_row.urgjenca_propozuar)
    db.refresh(changed)
    changed.urgjenca = own_urgency
    db.commit()

    # Gemini answers again: both are analyzed, one request each, no more
    assert kategorizim.reanalyze_pending(db) == 2
    assert len(model.calls) == calls + 2
    for kerkese in (untouched, changed):
        row = ai_of(db, kerkese)
        db.refresh(kerkese)
        assert row.model_perdorur == config.GEMINI_MODEL and row.ne_pritje is False
        assert row.kategoria_propozuar == CLASSIFICATION["kategoria_propozuar"]
    assert untouched.kategori_id == kategorizim.subcategory_id(db, CLASSIFICATION["kategoria_propozuar"])
    assert untouched.urgjenca == CLASSIFICATION["urgjenca_propozuar"]
    assert changed.urgjenca == own_urgency  # the person's change stays
    assert kategorizim.pending_count(db) == 0
    assert kategorizim.reanalyze_pending(db) == 0 and len(model.calls) == calls + 2  # nothing more is sent
