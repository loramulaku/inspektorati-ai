"""STEP 46: VU-2026-0236 ("gerrmime ne rrug") showed "AI-ja po e analizon ankesën" for 30 minutes: its Gemini
call never returned, and the backend's restart lost the job. Now an analysis has a hard time limit (the
local model answers past it) and a complaint left without any AI row is picked up again. Gemini is a fake
that hangs; the local model is the real one."""

import threading
import time
from datetime import timedelta

from sqlalchemy import select, update

from app.ai import lokal
from app.core import config
from app.db.models import Kerkese, KerkeseAI
from app.services import kategorizim
from test_ai_gateway import submit
from test_step45_lokal import director, model  # noqa: F401 (fixtures)

ROAD = "Rrugë & Trotuar / Gërmime"


class Hanging:
    """A Gemini call that never answers (until the test ends)."""

    def __init__(self):
        self.release = threading.Event()
        self.calls = 0

    def generate_content(self, request, request_options=None):
        self.calls += 1
        self.release.wait(30)
        raise TimeoutError("released")


def test_a_hanging_gemini_call_falls_back_to_the_local_model_within_the_limit(client, db, model, monkeypatch):
    from app.ai import gateway

    hanging = Hanging()
    monkeypatch.setattr(gateway, "_model", lambda *args: hanging)
    monkeypatch.setattr(config, "AI_KATEGORIZIM_LIMIT_SEK", 1.0)
    lokal.prototypes()  # the local model is loaded beforehand, as the backend's warm-up does
    try:
        start = time.perf_counter()
        kerkese = submit(client, db, "gerrmime ne rrug")  # VU-2026-0236's text, short and misspelled
        took = time.perf_counter() - start
    finally:
        hanging.release.set()
    db.commit()
    row = db.scalar(select(KerkeseAI).where(KerkeseAI.kerkesa_id == kerkese.id))
    db.refresh(kerkese)
    assert hanging.calls == 1
    assert took < 10, took  # the limit (1 s) plus the local model, not the hanging call
    assert row.model_perdorur == lokal.MODEL_NAME and row.ne_pritje is True  # Gemini tries again later
    assert row.kategoria_propozuar == ROAD and kerkese.kategori_id == kategorizim.subcategory_id(db, ROAD)
    assert kerkese.status == "per_caktim"


def test_a_complaint_left_without_categorization_is_picked_up_again(client, db, model, monkeypatch):
    from app.api.routes import kerkesa as intake

    real = intake.run_in_background
    intake.run_in_background = lambda kerkesa_id: None  # the job is "lost" (the backend stopped)
    try:
        kerkese = submit(client, db, "Gërmime në rrugë pa leje, prej një jave.")
    finally:
        intake.run_in_background = real
    monkeypatch.setattr(config, "AI_ENABLED", False)  # Gemini off: the local model answers
    monkeypatch.setattr(config, "AI_LOKAL", True)
    assert db.scalar(select(KerkeseAI).where(KerkeseAI.kerkesa_id == kerkese.id)) is None
    assert kerkese.id not in kategorizim.stuck(db)  # just submitted: its job may still be running

    db.execute(update(Kerkese).where(Kerkese.id == kerkese.id)
               .values(created_at=kerkese.created_at - timedelta(minutes=5)))
    db.commit()
    assert kerkese.id in kategorizim.stuck(db)
    assert kerkese.id in kategorizim.recover_stuck()
    db.commit()
    db.refresh(kerkese)
    row = db.scalar(select(KerkeseAI).where(KerkeseAI.kerkesa_id == kerkese.id))
    assert row is not None and row.kategoria_propozuar == ROAD and kerkese.status == "per_caktim"
    assert kerkese.id not in kategorizim.stuck(db)
