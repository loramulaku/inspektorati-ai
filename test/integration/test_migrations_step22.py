"""Integration test (STEP 22): migration 0010 on a scratch database.

It seeds the submission types (45 = default for kërkesa, Ankesë 30 for ankesa), adds the
deadline fields to kerkesat AND ankesat, backfills existing cases with the default type of
their lloji, its days and the day they were created, downgrades cleanly and upgrades again.
"""

from datetime import date

import mysql.connector
import pytest
from alembic import command
from alembic.config import Config

from app.core import config
from helpers import BACKEND_DIR

SCRATCH = "inspektorati_test_step22"
FIELDS = {"numri_protokollit", "lloji_parashtreses_id", "afati_dite", "data_fillimit", "data_perfundimit",
          "rezultati", "afat_shtyrje_data", "afat_shtyrje_arsye", "numri_references_dokumentit", "zyrtari_vendosi_id"}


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


def test_seed_backfill_downgrade_and_upgrade(scratch):
    cursor, alembic = scratch
    command.upgrade(alembic, "0009")
    for numri, lloji, created in (("VU-2026-0001", "kerkese", "2026-03-04 10:00:00"),
                                  ("VU-2026-0002", "ankese", "2026-05-06 11:00:00")):
        cursor.execute(
            "INSERT INTO kerkesat (numri_gjurmimit, teksti_origjinal, lloji, aplikuesi_emri, aplikuesi_mbiemri, "
            "aplikuesi_numri_personal, aplikuesi_telefoni, deklarata_emri, status, created_at) "
            "VALUES (%s, 't', %s, 'a', 'b', '1234567890', '1', 'a b', 'caktuar', %s)", (numri, lloji, created))

    command.upgrade(alembic, "head")
    cursor.execute("SELECT emri, afati_dite, parazgjedhur_per FROM llojet_parashtreses ORDER BY id")
    types = cursor.fetchall()
    assert [t[1] for t in types] == [7, 10, 15, 30, 45, 60, 30, 7]  # + 0014's information-request type
    assert ("Afat i përgjithshëm (45 ditë)", 45, "kerkese") in types and ("Ankesë (30 ditë)", 30, "ankese") in types
    assert FIELDS <= columns(cursor, "kerkesat") and FIELDS <= columns(cursor, "ankesat")
    assert "parametrat" in columns(cursor, "njoftimet")
    cursor.execute("SELECT k.numri_gjurmimit, l.parazgjedhur_per, k.afati_dite, k.data_fillimit, k.rezultati "
                   "FROM kerkesat k JOIN llojet_parashtreses l ON l.id = k.lloji_parashtreses_id ORDER BY k.id")
    assert cursor.fetchall() == [("VU-2026-0001", "kerkese", 45, date(2026, 3, 4), "ne_proces"),
                                 ("VU-2026-0002", "ankese", 30, date(2026, 5, 6), "ne_proces")]

    command.downgrade(alembic, "0009")
    assert not FIELDS & columns(cursor, "kerkesat") and not FIELDS & columns(cursor, "ankesat")
    assert "parametrat" not in columns(cursor, "njoftimet")
    cursor.execute("SHOW TABLES LIKE 'llojet_parashtreses'")
    assert cursor.fetchall() == []

    command.upgrade(alembic, "head")
    cursor.execute("SELECT COUNT(*) FROM kerkesat WHERE lloji_parashtreses_id IS NOT NULL")
    assert cursor.fetchone() == (2,)
