"""Shared pytest setup for all backend tests.

Three layers, each in its own folder (and marked automatically):
    test/unit/         unit tests: single functions, no database, no server
    test/integration/  API + real MySQL test database (FastAPI TestClient)
    test/e2e/          Selenium: real browser, real backend and frontend servers

Every layer that needs a database uses `inspektorati_test`, never the real
`inspektorati`. It is dropped, recreated and migrated with Alembic once per
test run.

Run from the project root:
    backend\\venv\\Scripts\\python.exe -m pytest                  (everything)
    backend\\venv\\Scripts\\python.exe -m pytest test\\unit       (one layer)
"""

import hashlib
import json
import os
import sys
import tempfile

from helpers import BACKEND_DIR, RAG_TEST_LABELS, RAG_TEST_ROWS, TEST_DB_NAME

# Must be set before any app module is imported: app.core.config reads them.
os.environ["DB_NAME"] = TEST_DB_NAME
# Uploaded test files go to a throw-away folder, never to backend/uploads.
os.environ["UPLOAD_DIR"] = tempfile.mkdtemp(prefix="inspektorati-test-uploads-")
# Never call Gemini automatically in tests; tests that need the AI use a fake.
os.environ["AI_ENABLED"] = "false"
# Never send real email in tests; messages are captured in app.services.email.OUTBOX.
os.environ["EMAIL_ENABLED"] = "false"
# No daily deadline-alert job in the test servers; the tests call send_daily_alerts themselves.
os.environ["AFAT_NJOFTIME_AKTIVE"] = "false"
# Nor the work-report reminders (STEP 30); the tests call send_report_reminders themselves.
os.environ["RAPORT_KUJTESE_AKTIVE"] = "false"
# Nor the re-analysis of complaints that waited for the Gemini budget (STEP 31); tests call it.
os.environ["AI_RIANALIZA_AKTIVE"] = "false"
# The gateway's per-minute limit lives in the process: a test run makes many (fake) calls quickly.
# The throttle and budget tests set their own limits.
os.environ["GEMINI_LIMITI_MINUTE"] = "1000"
# The test servers load the embedding model on the first search (test/e2e warms it up itself).
os.environ["RAG_WARMUP"] = "false"
# the suites log in and file complaints far more often than a person could: the rate limits (STEP 37) are
# tested on their own (test_rate_limits) with small limits
os.environ["KUFIRI_KYCJE"] = "100000"
os.environ["KUFIRI_KYCJE_IP"] = "100000"
os.environ["KUFIRI_KERKESA_ORE"] = "100000"
# The RAG tests build their own small index here, never in backend/data/chroma.
# It is kept between runs (see rag_index): embedding is slow on CPU.
# (one per test database, so two runs at the same time never share it)
os.environ["CHROMA_DIR"] = os.path.join(tempfile.gettempdir(), "inspektorati-test-chroma" + TEST_DB_NAME[len("inspektorati_test"):])
sys.path.insert(0, str(BACKEND_DIR))

import mysql.connector
import pytest
from alembic import command
from alembic.config import Config

from app.core import config
from app.db.session import engine

LAYERS = ("unit", "integration", "e2e")


def pytest_collection_modifyitems(items):
    """Mark each test with its layer (folder name), so `-m unit` etc. works."""
    for item in items:
        for layer in LAYERS:
            if layer in item.path.parts:
                item.add_marker(getattr(pytest.mark, layer))


@pytest.fixture(scope="session")
def test_database():
    """A fresh, fully migrated `inspektorati_test` database for this test run."""
    assert config.DB_NAME == TEST_DB_NAME, "Tests must never run on the real database"
    server = mysql.connector.connect(
        host=config.DB_HOST, port=config.DB_PORT, user=config.DB_USER, password=config.DB_PASSWORD
    )
    cursor = server.cursor()
    cursor.execute(f"DROP DATABASE IF EXISTS `{TEST_DB_NAME}`")
    cursor.execute(
        f"CREATE DATABASE `{TEST_DB_NAME}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
    )
    server.close()

    command.upgrade(Config(str(BACKEND_DIR / "alembic.ini")), "head")
    yield TEST_DB_NAME
    engine.dispose()


@pytest.fixture(scope="session")
def rag_index():
    """A small RAG index (RAG_TEST_ROWS) in CHROMA_DIR, built with the LOCAL embedding
    model, with only the subcategory labels of RAG_TEST_LABELS as enrichment (results
    do not depend on shp_catalog_enriched.json).
    Embedding takes minutes on CPU, so the index is reused by the next test run
    unless the model, the test rows or the catalog changed."""
    from app.ai import rag
    from app.ai.catalog import CATALOG_PATH, load_catalog

    stamp_path = config.CHROMA_DIR / "test-index.json"
    stamp = {
        "model": config.EMBEDDING_MODEL,
        "rows": RAG_TEST_ROWS,
        "labels": {str(k): v for k, v in RAG_TEST_LABELS.items()},
        "catalog": hashlib.sha256(CATALOG_PATH.read_bytes()).hexdigest(),
    }
    try:
        reusable = json.loads(stamp_path.read_text(encoding="utf-8")) == stamp and             rag.client().get_collection(rag.COLLECTION).count() == len(RAG_TEST_ROWS)
    except Exception:
        reusable = False
    if not reusable:
        catalog = load_catalog()
        rows = [catalog[nr] for nr in RAG_TEST_ROWS]
        labels = {nr: {"nenkategoria": name} for nr, name in RAG_TEST_LABELS.items()}
        result = rag.build_index(rows, rebuild=True, enrichment=labels, log=lambda _: None)
        assert result["count"] == len(RAG_TEST_ROWS)
        stamp_path.write_text(json.dumps(stamp), encoding="utf-8")
    return config.CHROMA_DIR


@pytest.fixture(scope="session")
def legal_kb(test_database):
    """The legal knowledge base (STEP 26) of this test run: the reference's laws stored in the
    fresh test database and embedded with the LOCAL model into the "ligjet" collection of
    CHROMA_DIR (about twenty articles: a few seconds)."""
    from app.ai import ligjet
    from app.db.session import SessionLocal

    with SessionLocal() as db:
        stored = ligjet.ingest(db, ligjet.load_reference(), skedari=ligjet.REFERENCE.name)
        index = ligjet.build_index(db, rebuild=True)
    assert index["count"] == stored["nene"]
    return {**stored, **index}
