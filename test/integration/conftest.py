"""Fixtures for the integration tests: the real FastAPI app (TestClient) on the
MySQL test database. The tables the tests write to are emptied before each test.
"""

import importlib.util
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.security import hash_password
from app.db.models import Kategori, Perdorues
from app.db.session import SessionLocal, engine
from app.services.admin import PROTECTED_CATEGORIES
from app.main import app
from helpers import BACKEND_DIR, PASSWORD
from app.core import config

# STEP 44: the automatic decision draft is off for the tests that generate the decision themselves (a scenario of
# their own); test_step44_vendim_auto.py switches it on
config.VENDIM_AUTO = False
config.AI_LOKAL = False  # STEP 45: on only in the tests of the local fallback (it loads bge-m3)

# kategorite is NOT emptied: it holds the seeded "Shërbime Publike" + 13 subcategories (migration 0003).
TABLES_TO_EMPTY = [
    "demo_te_dhena", "vendimet_gjobe_versionet", "vendimet_gjobe", "shabllonet_vendimit", "vendet_e_mesuara", "biseda_lexuar", "biseda_mesazhet", "ai_cache", "ai_kuota_ditore",
    "raport_rreshtat", "raportet", "ankesat", "vendimet", "kerkesa_nenet", "procesverbal_mostrat", "procesverbal_bazat", "procesverbal_inspektoret", "procesverbalet",
    "bazat_ligjore", "kerkesa_inspektoret", "audit_log", "njoftimet", "pushimet", "kerkesa_ai", "attachments",
    "kerkesat", "lokacionet", "refresh_tokens", "perdoruesit",
]


def _migration(name):
    spec = importlib.util.spec_from_file_location(name, BACKEND_DIR / "migrations" / "versions" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# The seeds restored before every test (tests add / edit entries).
_m0014 = _migration("0014_lloji_sugjerimi_ligjet")
# submission types: the seed of migration 0010 with the descriptions + the information type of 0014
SEED_TYPES = [(*row, _m0014.DESCRIPTIONS.get(row[0])) for row in _migration("0010_afatet_evidenca").SEED]
SEED_TYPES.append(_m0014.INFO_TYPE)
_m0011 = _migration("0011_procesverbal_konfigurimi")
SEED_DEVIATIONS = [(name,) for _, name in _m0011.DEVIATIONS]
SEED_SAMPLES = [(name,) for name in _m0011.SAMPLES]
SEED_INSPECTION_TYPES = [(title, text) for _, title, text in _m0011.INSPECTION_TYPES]
SEED_MEASURES = [(name, text, rendi) for rendi, name, text in _migration("0008_procesverbal").MEASURES]
_m0019 = _migration("0019_vendim_gjobe")
# titujt_pozites keeps only the title seeded by migration 0005.
SEEDED_TITLE = "Inspektor i Shërbimeve Publike"


@pytest.fixture(autouse=True)
def empty_tables(test_database):
    with engine.begin() as conn:
        conn.exec_driver_sql("SET FOREIGN_KEY_CHECKS = 0")
        for table in TABLES_TO_EMPTY:
            conn.exec_driver_sql(f"TRUNCATE TABLE `{table}`")
        conn.exec_driver_sql("DELETE FROM titujt_pozites WHERE emri <> %s", (SEEDED_TITLE,))
        # kategorite keeps only the 14 seeded rows (tests may add their own)
        names = sorted(PROTECTED_CATEGORIES)
        conn.exec_driver_sql(
            f"DELETE FROM kategorite WHERE parent_id IS NOT NULL AND emri NOT IN ({', '.join(['%s'] * len(names))})", tuple(names))
        conn.exec_driver_sql(
            f"DELETE FROM kategorite WHERE emri NOT IN ({', '.join(['%s'] * len(names))})", tuple(names))
        # llojet_parashtreses: back to the seed of migrations 0010 + 0014 (tests add / edit types)
        conn.exec_driver_sql("TRUNCATE TABLE llojet_parashtreses")
        conn.exec_driver_sql(
            "INSERT INTO llojet_parashtreses (emri, afati_dite, baza_ligjore, parazgjedhur_per, pershkrimi) "
            "VALUES (%s, %s, %s, %s, %s)", SEED_TYPES)
        # the procesverbal lists of migration 0011, and the 4 measures without a date
        for table in ("arsyet_devijimit", "llojet_mostrave", "llojet_inspektimit"):
            conn.exec_driver_sql(f"TRUNCATE TABLE `{table}`")
        conn.exec_driver_sql("INSERT INTO arsyet_devijimit (emri) VALUES (%s)", SEED_DEVIATIONS)
        conn.exec_driver_sql("INSERT INTO llojet_mostrave (emri) VALUES (%s)", SEED_SAMPLES)
        conn.exec_driver_sql("INSERT INTO llojet_inspektimit (titulli, pershkrimi) VALUES (%s, %s)",
                             SEED_INSPECTION_TYPES)
        conn.exec_driver_sql("UPDATE masat_shkallezimi SET emri = %s, pershkrimi = %s, kerkon_date = FALSE, "
                             "emri_dates = NULL WHERE rendi = %s", SEED_MEASURES)
        # the fine decision's template: back to version 1 of migration 0019 (STEP 35)
        conn.exec_driver_sql("INSERT INTO shabllonet_vendimit (versioni, vlerat) VALUES (1, %s)",
                             (json.dumps(_m0019.DEFAULTS, ensure_ascii=False),))
        conn.exec_driver_sql("SET FOREIGN_KEY_CHECKS = 1")


@pytest.fixture(autouse=True)
def outbox():
    """Emails captured during the test (nothing is ever really sent)."""
    from app.services import email

    email.OUTBOX.clear()
    return email.OUTBOX


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


@pytest.fixture
def make_user(db):
    """Insert a user straight into the DB and return it."""
    counter = {"n": 0}

    def _make(role="inspektor", aktiv=True, email=None):
        counter["n"] += 1
        user = Perdorues(
            emri="Test",
            mbiemri=role.capitalize(),
            email=email or f"{role}{counter['n']}@example.com",
            password_hash=hash_password(PASSWORD),
            role=role,
            aktiv=aktiv,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        # End the transaction so later reads in the test see what the API wrote.
        db.commit()
        return user

    return _make


@pytest.fixture
def login(client):
    """Log a user in and return the token response as a dict."""

    def _login(email, password=PASSWORD):
        response = client.post("/auth/login", json={"email": email, "password": password})
        assert response.status_code == 200, response.text
        return response.json()

    return _login


@pytest.fixture
def auth_header():
    def _header(token):
        return {"Authorization": f"Bearer {token}"}

    return _header


@pytest.fixture
def sector(db):
    """The seeded sector "Shërbime Publike"."""
    sector = db.scalar(select(Kategori).where(Kategori.emri == "Shërbime Publike", Kategori.parent_id.is_(None)))
    db.commit()
    return sector
