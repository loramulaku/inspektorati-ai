"""Integration test (STEP 30): migration 0015 on a scratch database — the work-report tables and
the 'raport' notification type are added; one report per inspector per period (celesi UNIQUE);
the downgrade drops the tables and turns report notifications into messages; the upgrade adds
everything again."""

import mysql.connector
import pytest
from alembic import command

from test_migrations_step24 import columns, scratch  # noqa: F401 (fixture)

TABLES = {"raportet", "raport_rreshtat"}


def tables(cursor):
    cursor.execute("SHOW TABLES")
    return {row[0] for row in cursor.fetchall()}


def note_types(cursor):
    cursor.execute("SHOW COLUMNS FROM njoftimet LIKE 'lloji'")
    return cursor.fetchone()[1]


def test_upgrade_downgrade_and_upgrade(scratch):  # noqa: F811
    cursor, alembic = scratch
    command.upgrade(alembic, "0014")
    assert not TABLES & tables(cursor)
    assert "'raport'" not in note_types(cursor)

    command.upgrade(alembic, "head")
    assert TABLES <= tables(cursor)
    assert "'raport'" in note_types(cursor)
    assert {"lloji", "inspektori_id", "periudha_nga", "periudha_deri", "celesi", "status", "permbledhja",
            "aktivitetet", "sfidat", "shenime", "shifrat", "ndryshuar", "derguar_at", "pranuar_nga",
            "kthyer_nga", "koment_kthimi"} <= columns(cursor, "raportet")
    assert {"raport_id", "procesverbal_id", "manual", "data", "subjekti_vendi", "aktiviteti", "veprimi",
            "hapi_pasues", "emri_inspektorit", "sugjeruar", "ndryshuar"} <= columns(cursor, "raport_rreshtat")

    cursor.execute("INSERT INTO perdoruesit (emri, mbiemri, email, password_hash, role) "
                   "VALUES ('Arta', 'Inspektore', 'arta@example.com', 'x', 'inspektor')")
    inspector = cursor.lastrowid
    insert = ("INSERT INTO raportet (lloji, inspektori_id, periudha_nga, periudha_deri, celesi) "
              "VALUES ('javor', %s, '2026-11-23', '2026-11-27', %s)")
    cursor.execute(insert, (inspector, f"javor:{inspector}:2026-11-23"))
    report = cursor.lastrowid
    cursor.execute("SELECT status FROM raportet WHERE id = %s", (report,))
    assert cursor.fetchone() == ("draft",)
    with pytest.raises(mysql.connector.errors.IntegrityError):  # one report per inspector per period
        cursor.execute(insert, (inspector, f"javor:{inspector}:2026-11-23"))
    cursor.execute("INSERT INTO raport_rreshtat (raport_id, manual, data, aktiviteti) "
                   "VALUES (%s, 1, '2026-11-24', 'Punë administrative.')", (report,))
    cursor.execute("INSERT INTO njoftimet (perdoruesi_id, lloji, teksti) VALUES (%s, 'raport', 'x')", (inspector,))

    command.downgrade(alembic, "0014")
    assert not TABLES & tables(cursor)
    assert "'raport'" not in note_types(cursor)
    cursor.execute("SELECT lloji FROM njoftimet")
    assert cursor.fetchall() == [("mesazh",)]

    command.upgrade(alembic, "head")
    assert TABLES <= tables(cursor)
    assert "'raport'" in note_types(cursor)
