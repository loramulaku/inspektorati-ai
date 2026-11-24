"""Integration test (STEP 24): migration 0012 on a scratch database.

It creates kerkesa_nenet, copies an article an existing procesverbal already had (as confirmed by
the procesverbal's author), drops the penalty and AI-article columns, downgrades back (the
request's first confirmed article goes back into the procesverbal) and upgrades again.
"""

import mysql.connector
import pytest
from alembic import command
from alembic.config import Config

from app.ai.catalog import load_catalog
from app.core import config
from helpers import BACKEND_DIR

SCRATCH = "inspektorati_test_step24"
DROPPED = {"vendimi_gjoba", "vendimi_duhet_verifikuar", "vendimi_neni", "vendimi_nr_katalogut"}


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
    return {row[0] for row in cursor.fetchall()}


def test_create_copy_downgrade_and_upgrade(scratch):
    cursor, alembic = scratch
    command.upgrade(alembic, "0011")
    cursor.execute("INSERT INTO perdoruesit (emri, mbiemri, email, password_hash, role) "
                   "VALUES ('Arta', 'Inspektore', 'arta@example.com', 'x', 'inspektor')")
    author = cursor.lastrowid
    for index, nr in ((1, 120), (2, None)):
        cursor.execute(
            "INSERT INTO kerkesat (numri_gjurmimit, teksti_origjinal, lloji, aplikuesi_emri, aplikuesi_mbiemri, "
            "aplikuesi_numri_personal, aplikuesi_telefoni, deklarata_emri, status) "
            "VALUES (%s, 't', 'ankese', 'a', 'b', '1234567890', '1', 'a b', 'caktuar')", (f"VU-2026-000{index}",))
        cursor.execute("INSERT INTO procesverbalet (kerkesa_id, inspektori_id, numri_serik, vendimi_nr_katalogut, "
                       "vendimi_neni, vendimi_gjoba, vendimi_duhet_verifikuar) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                       (cursor.lastrowid, author, f"PV-2026-000{index}", nr, "Neni 64" if nr else None,
                        "100 €" if nr else None, bool(nr)))

    command.upgrade(alembic, "head")
    assert not DROPPED & columns(cursor, "procesverbalet")
    assert {"kerkesa_id", "nr_katalogut", "neni", "shkelja", "konfirmuar_nga", "konfirmuar_at"} <= columns(
        cursor, "kerkesa_nenet")
    cursor.execute("SELECT kerkesa_id, nr_katalogut, neni, shkelja, konfirmuar_nga FROM kerkesa_nenet")
    row = load_catalog()[120]
    assert cursor.fetchall() == [(1, 120, row["neni"], row["shkelja"], author)]  # only the one that had an article

    cursor.execute("INSERT INTO kerkesa_nenet (kerkesa_id, nr_katalogut, neni, konfirmuar_nga, konfirmuar_at) "
                   "VALUES (2, 241, 'Neni 10', %s, NOW())", (author,))
    command.downgrade(alembic, "0011")
    assert DROPPED <= columns(cursor, "procesverbalet")
    cursor.execute("SHOW TABLES LIKE 'kerkesa_nenet'")
    assert cursor.fetchall() == []
    cursor.execute("SELECT vendimi_nr_katalogut, vendimi_neni, vendimi_gjoba FROM procesverbalet ORDER BY id")
    assert cursor.fetchall() == [(120, row["neni"], None), (241, "Neni 10", None)]

    command.upgrade(alembic, "head")
    cursor.execute("SELECT kerkesa_id, nr_katalogut FROM kerkesa_nenet ORDER BY kerkesa_id")
    assert cursor.fetchall() == [(1, 120), (2, 241)]
