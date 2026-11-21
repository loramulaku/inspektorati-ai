"""Integration test (STEP 20): migrations 0007 + 0008 on a scratch database.

0007 turns every existing kerkesat.inspektori_id into a primary team row; 0008
seeds the 4 standard measures; both downgrade cleanly and upgrade again.
"""

import mysql.connector
import pytest
from alembic import command
from alembic.config import Config

from app.core import config
from helpers import BACKEND_DIR

SCRATCH = "inspektorati_test_step20"


@pytest.fixture
def scratch(monkeypatch):
    server = mysql.connector.connect(host=config.DB_HOST, port=config.DB_PORT, user=config.DB_USER,
                                     password=config.DB_PASSWORD, autocommit=True)
    cursor = server.cursor()
    cursor.execute(f"DROP DATABASE IF EXISTS `{SCRATCH}`")
    cursor.execute(f"CREATE DATABASE `{SCRATCH}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
    monkeypatch.setattr(config, "DB_NAME", SCRATCH)  # migrations/env.py reads it on every command
    cursor.execute(f"USE `{SCRATCH}`")
    yield cursor, Config(str(BACKEND_DIR / "alembic.ini"))
    cursor.execute(f"DROP DATABASE IF EXISTS `{SCRATCH}`")
    server.close()


def columns(cursor, table):
    cursor.execute(f"SHOW COLUMNS FROM {table}")
    return [row[0] for row in cursor.fetchall()]


def test_backfill_seed_downgrade_and_upgrade(scratch):
    cursor, alembic = scratch
    command.upgrade(alembic, "0006")
    cursor.execute("INSERT INTO perdoruesit (emri, mbiemri, email, password_hash, role) "
                   "VALUES ('A', 'B', 'a@example.com', 'x', 'inspektor')")
    inspector_id = cursor.lastrowid
    for numri, inspector in (("VU-2026-0001", inspector_id), ("VU-2026-0002", None)):
        cursor.execute(
            "INSERT INTO kerkesat (numri_gjurmimit, teksti_origjinal, lloji, aplikuesi_emri, aplikuesi_mbiemri, "
            "aplikuesi_numri_personal, aplikuesi_telefoni, deklarata_emri, status, inspektori_id) "
            "VALUES (%s, 't', 'ankese', 'a', 'b', '1234567890', '1', 'a b', 'caktuar', %s)", (numri, inspector))

    command.upgrade(alembic, "head")
    cursor.execute("SELECT k.numri_gjurmimit, ki.inspektori_id, ki.kryesor, ki.aktiv FROM kerkesa_inspektoret ki "
                   "JOIN kerkesat k ON k.id = ki.kerkesa_id")
    assert cursor.fetchall() == [("VU-2026-0001", inspector_id, 1, 1)]  # only the assigned one
    cursor.execute("SELECT rendi, emri FROM masat_shkallezimi ORDER BY rendi")
    assert cursor.fetchall() == [(1, "Vërejtje"), (2, "Afat"), (3, "Riinspektim"), (4, "Gjobë")]
    assert "nr_karteles" in columns(cursor, "perdoruesit")
    assert {"numri_serik", "status", "gjetjet", "ai_sugjerime"} <= set(columns(cursor, "procesverbalet"))

    command.downgrade(alembic, "0006")
    assert "konfirmuar" in columns(cursor, "procesverbalet") and "numri_serik" not in columns(cursor, "procesverbalet")
    assert "nr_karteles" not in columns(cursor, "perdoruesit")
    cursor.execute("SHOW TABLES LIKE 'kerkesa_inspektoret'")
    assert cursor.fetchall() == []
    cursor.execute("SELECT COUNT(*) FROM masat_shkallezimi")
    assert cursor.fetchone() == (0,)

    command.upgrade(alembic, "head")
    cursor.execute("SELECT COUNT(*) FROM kerkesa_inspektoret")
    assert cursor.fetchone() == (1,)
