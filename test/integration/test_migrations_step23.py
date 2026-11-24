"""Integration test (STEP 23): migration 0011 on a scratch database.

It seeds the admin's lists, carries the old enum values (inspection type, deviation reason)
over to the seeded entries, drops devijimi_shenim and the free-text mostrat, downgrades back
(the values mapped back, the samples as text) and upgrades again.
"""

import mysql.connector
import pytest
from alembic import command
from alembic.config import Config

from app.core import config
from helpers import BACKEND_DIR

SCRATCH = "inspektorati_test_step23"
NEW_PV_FIELDS = {"lloji_inspektimit_id", "devijimi_arsyeja_id", "devijimi_tjeter", "masa_data", "masa_emri_dates"}
OLD_PV_FIELDS = {"lloji_inspektimit", "devijimi_arsyeja", "devijimi_shenim", "mostrat"}
NEW_TABLES = {"arsyet_devijimit", "llojet_mostrave", "llojet_inspektimit", "procesverbal_mostrat"}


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


def tables(cursor):
    cursor.execute("SHOW TABLES")
    return {row[0] for row in cursor.fetchall()}


def test_seed_carry_over_downgrade_and_upgrade(scratch):
    cursor, alembic = scratch
    command.upgrade(alembic, "0010")
    for index, (kind, reason, note, samples) in enumerate((
        ("sipas_ankeses", "siguria_publike", "Shënim i vjetër", "kutija"),
        ("rikontroll", None, None, None),
    ), start=1):
        cursor.execute(
            "INSERT INTO kerkesat (numri_gjurmimit, teksti_origjinal, lloji, aplikuesi_emri, aplikuesi_mbiemri, "
            "aplikuesi_numri_personal, aplikuesi_telefoni, deklarata_emri, status) "
            "VALUES (%s, 't', 'ankese', 'a', 'b', '1234567890', '1', 'a b', 'procesverbal')", (f"VU-2026-000{index}",))
        cursor.execute("INSERT INTO procesverbalet (kerkesa_id, numri_serik, lloji_inspektimit, devijimi_arsyeja, "
                       "devijimi_shenim, mostrat) VALUES (%s, %s, %s, %s, %s, %s)",
                       (cursor.lastrowid, f"PV-2026-000{index}", kind, reason, note, samples))

    command.upgrade(alembic, "head")
    assert NEW_TABLES <= tables(cursor)
    cursor.execute("SELECT COUNT(*) FROM arsyet_devijimit WHERE aktiv")
    assert cursor.fetchone() == (4,)
    cursor.execute("SELECT emri FROM llojet_mostrave ORDER BY id")
    assert [r[0] for r in cursor.fetchall()][-1] == "Nuk janë marrë mostra"
    cursor.execute("SELECT titulli, attachment_id FROM llojet_inspektimit ORDER BY id")
    rows = cursor.fetchall()
    assert len(rows) == 6 and all(a is None for _, a in rows)
    assert NEW_PV_FIELDS <= columns(cursor, "procesverbalet") and not OLD_PV_FIELDS & columns(cursor, "procesverbalet")
    assert {"kerkon_date", "emri_dates"} <= columns(cursor, "masat_shkallezimi")
    assert "vullnetar" in columns(cursor, "procesverbal_inspektoret")
    cursor.execute("SELECT p.numri_serik, l.titulli, a.emri FROM procesverbalet p "
                   "LEFT JOIN llojet_inspektimit l ON l.id = p.lloji_inspektimit_id "
                   "LEFT JOIN arsyet_devijimit a ON a.id = p.devijimi_arsyeja_id ORDER BY p.id")
    assert cursor.fetchall() == [("PV-2026-0001", "Inspektim sipas ankesës/parashtresës", "Mbrojtja e sigurisë publike"),
                                 ("PV-2026-0002", "Riinspektim", None)]

    # the downgrade maps the values back (and writes the picked samples / the "Tjetër" text as text)
    cursor.execute("SELECT id FROM llojet_mostrave WHERE emri IN ('Mostra mallrash', 'Dokumentacion') ORDER BY id")
    for (sample_id,) in cursor.fetchall():
        cursor.execute("INSERT INTO procesverbal_mostrat (procesverbal_id, lloji_mostres_id) VALUES (2, %s)", (sample_id,))
    cursor.execute("UPDATE procesverbalet SET devijimi_tjeter = 'Arsye tjetër' WHERE id = 2")
    command.downgrade(alembic, "0010")
    assert not NEW_TABLES & tables(cursor)
    assert OLD_PV_FIELDS <= columns(cursor, "procesverbalet") and not NEW_PV_FIELDS & columns(cursor, "procesverbalet")
    assert "kerkon_date" not in columns(cursor, "masat_shkallezimi")
    cursor.execute("SELECT lloji_inspektimit, devijimi_arsyeja, devijimi_shenim, mostrat FROM procesverbalet ORDER BY id")
    assert cursor.fetchall() == [("sipas_ankeses", "siguria_publike", None, None),
                                 ("rikontroll", None, "Arsye tjetër", "Mostra mallrash, Dokumentacion")]

    command.upgrade(alembic, "head")
    cursor.execute("SELECT COUNT(*) FROM procesverbalet WHERE lloji_inspektimit_id IS NOT NULL")
    assert cursor.fetchone() == (2,)
