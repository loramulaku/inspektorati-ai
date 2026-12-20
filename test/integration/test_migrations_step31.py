"""Integration test (STEP 31): migration 0016 on a scratch database — the Gemini gateway's day counter
and cache, kerkesa_ai.ne_pritje, the team-chat tables and the 'biseda' notification type are added;
the downgrade drops them and turns chat notifications into messages; the upgrade adds everything again."""

import mysql.connector
import pytest
from alembic import command

from test_migrations_step24 import columns, scratch  # noqa: F401 (fixture)
from test_migrations_step30 import note_types, tables

TABLES = {"ai_kuota_ditore", "ai_cache", "biseda_mesazhet", "biseda_lexuar"}


def test_upgrade_downgrade_and_upgrade(scratch):  # noqa: F811
    cursor, alembic = scratch
    command.upgrade(alembic, "0015")
    assert not TABLES & tables(cursor)
    assert "ne_pritje" not in columns(cursor, "kerkesa_ai")
    assert "'biseda'" not in note_types(cursor)

    command.upgrade(alembic, "head")
    assert TABLES <= tables(cursor)
    assert "ne_pritje" in columns(cursor, "kerkesa_ai")
    assert "'biseda'" in note_types(cursor)
    assert {"dita", "thirrje", "sipas_vecorise", "cache_goditje", "shteruar_at", "arsyeja"} <= columns(cursor, "ai_kuota_ditore")
    assert {"celesi", "vecoria", "pergjigja", "created_at"} <= columns(cursor, "ai_cache")
    assert {"autori_id", "teksti", "attachment_id", "skedari_emri", "permendjet", "ndryshuar_at", "fshire_at",
            "ngulur_nga", "ngulur_at", "perditesuar_at", "created_at"} <= columns(cursor, "biseda_mesazhet")
    assert {"perdoruesi_id", "mesazhi_fundit_id"} <= columns(cursor, "biseda_lexuar")

    cursor.execute("INSERT INTO ai_kuota_ditore (dita, thirrje, cache_goditje) VALUES ('2026-12-20', 0, 0)")
    with pytest.raises(mysql.connector.errors.IntegrityError):  # one row per quota day
        cursor.execute("INSERT INTO ai_kuota_ditore (dita, thirrje, cache_goditje) VALUES ('2026-12-20', 0, 0)")
    cursor.execute("INSERT INTO perdoruesit (emri, mbiemri, email, password_hash, role) "
                   "VALUES ('Arta', 'Inspektore', 'arta@example.com', 'x', 'inspektor')")
    inspector = cursor.lastrowid
    cursor.execute("INSERT INTO biseda_mesazhet (autori_id, teksti) VALUES (%s, 'Përshëndetje')", (inspector,))
    cursor.execute("SELECT created_at FROM biseda_mesazhet")
    assert cursor.fetchone()[0].microsecond is not None  # DATETIME(6): the order within a second
    cursor.execute("INSERT INTO biseda_lexuar (perdoruesi_id, mesazhi_fundit_id) VALUES (%s, 1)", (inspector,))
    cursor.execute("INSERT INTO njoftimet (perdoruesi_id, lloji, teksti) VALUES (%s, 'biseda', 'x')", (inspector,))
    cursor.execute("DELETE FROM perdoruesit WHERE id = %s", (inspector,))  # the person's chat rows go with them
    cursor.execute("SELECT COUNT(*) FROM biseda_mesazhet")
    assert cursor.fetchone() == (0,)
    cursor.execute("INSERT INTO perdoruesit (emri, mbiemri, email, password_hash, role) "
                   "VALUES ('Besa', 'Inspektore', 'besa@example.com', 'x', 'inspektor')")
    cursor.execute("INSERT INTO njoftimet (perdoruesi_id, lloji, teksti) VALUES (%s, 'biseda', 'x')", (cursor.lastrowid,))

    command.downgrade(alembic, "0015")
    assert not TABLES & tables(cursor)
    assert "ne_pritje" not in columns(cursor, "kerkesa_ai")
    assert "'biseda'" not in note_types(cursor)
    cursor.execute("SELECT lloji FROM njoftimet")
    assert cursor.fetchall() == [("mesazh",)]

    command.upgrade(alembic, "head")
    assert TABLES <= tables(cursor)
    assert "ne_pritje" in columns(cursor, "kerkesa_ai")
