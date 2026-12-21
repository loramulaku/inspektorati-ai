"""Integration test (STEP 33): migration 0018 on a scratch database — lokacionet.burimi (the six
sources only, indexed) backfilled from the existing rows (a point the director placed → drejtori,
another exact point → qytetari, an approximate one → tekst, not located → NULL); kerkesa_ai's four
place fields; the vendet_e_mesuara table with a unique phrase. Downgrade drops them all, upgrade adds
them again."""

import mysql.connector
import pytest
from alembic import command

from test_migrations_step24 import columns, scratch  # noqa: F401 (fixture)

PLACE = {"vendi_fshati", "vendi_rruga", "vendi_numri", "vendi_pika"}


def tables(cursor):
    cursor.execute("SHOW TABLES")
    return {row[0] for row in cursor.fetchall()}


def indexes(cursor, table):
    cursor.execute(f"SHOW INDEX FROM {table}")
    return {row[2] for row in cursor.fetchall()}


def complaint(cursor, number, location_id):
    cursor.execute(
        "INSERT INTO kerkesat (numri_gjurmimit, teksti_origjinal, lloji, aplikuesi_emri, aplikuesi_mbiemri, "
        "aplikuesi_numri_personal, aplikuesi_telefoni, deklarata_emri, status, lokacion_id) "
        "VALUES (%s, 't', 'ankese', 'a', 'b', '1234567890', '1', 'a b', 'per_caktim', %s)", (number, location_id))
    return cursor.lastrowid


def test_upgrade_backfills_downgrade_and_upgrade(scratch):  # noqa: F811
    cursor, alembic = scratch
    command.upgrade(alembic, "0017")
    rows = {}
    for name, precision in (("placed", "e_sakte"), ("pin", "e_sakte"), ("text", "e_perafert"),
                            ("none", "pa_vendndodhje"), ("untried", None)):
        cursor.execute("INSERT INTO lokacionet (pershkrimi, latitude, longitude, saktesia) VALUES (%s, %s, %s, %s)",
                       (name, 42.82 if precision in ("e_sakte", "e_perafert") else None,
                        20.96 if precision in ("e_sakte", "e_perafert") else None, precision))
        rows[name] = cursor.lastrowid
    placed_case = complaint(cursor, "VU-2026-0001", rows["placed"])
    complaint(cursor, "VU-2026-0002", rows["pin"])
    cursor.execute("INSERT INTO audit_log (veprimi, entiteti, entitet_id, kerkesa_id) "
                   "VALUES ('vendndodhja_vendosur', 'kerkesa', %s, %s)", (placed_case, placed_case))

    command.upgrade(alembic, "head")
    assert "burimi" in columns(cursor, "lokacionet") and "ix_lokacionet_burimi" in indexes(cursor, "lokacionet")
    cursor.execute("SELECT pershkrimi, burimi FROM lokacionet")
    assert dict(cursor.fetchall()) == {"placed": "drejtori", "pin": "qytetari", "text": "tekst", "none": None,
                                       "untried": None}
    with pytest.raises(mysql.connector.errors.DatabaseError):  # only the six sources
        cursor.execute("UPDATE lokacionet SET burimi = 'diku'")
    assert PLACE <= columns(cursor, "kerkesa_ai")
    assert "vendet_e_mesuara" in tables(cursor)
    assert {"uq_vendet_e_mesuara_fraza_norm", "ix_vendet_e_mesuara_krijuar_nga_id"} <= indexes(cursor, "vendet_e_mesuara")
    cursor.execute("INSERT INTO vendet_e_mesuara (fraza, fraza_norm, latitude, longitude) "
                   "VALUES ('te ura', 'ura', 42.8, 20.9)")
    with pytest.raises(mysql.connector.errors.IntegrityError):  # one alias per phrase
        cursor.execute("INSERT INTO vendet_e_mesuara (fraza, fraza_norm, latitude, longitude) "
                       "VALUES ('Te ura', 'ura', 42.7, 20.8)")

    command.downgrade(alembic, "0017")
    assert "burimi" not in columns(cursor, "lokacionet")
    assert not PLACE & columns(cursor, "kerkesa_ai")
    assert "vendet_e_mesuara" not in tables(cursor)
    cursor.execute("SELECT COUNT(*) FROM lokacionet WHERE saktesia IS NOT NULL")
    assert cursor.fetchone()[0] == 4  # the STEP 32 data stays

    command.upgrade(alembic, "head")
    assert "burimi" in columns(cursor, "lokacionet") and PLACE <= columns(cursor, "kerkesa_ai")
    assert "vendet_e_mesuara" in tables(cursor)
