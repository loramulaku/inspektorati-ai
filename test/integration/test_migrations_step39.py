"""Integration test (STEP 39): migration 0023 on a scratch database — vendimet_gjobe.tekste (NULL = every
paragraph from the template) and .versioni (1 for every decision made before), the version history table (one
row per decision and version; deleted with its decision). Downgrade drops them, the decision stays; upgrade
adds them again. The real database is backed up as a .sql dump before the migration is applied to it."""

import mysql.connector
import pytest
from alembic import command

from test_migrations_step24 import columns, scratch  # noqa: F401 (fixture)
from test_migrations_step35 import tables


def test_upgrade_downgrade_and_upgrade(scratch):  # noqa: F811
    cursor, alembic = scratch
    command.upgrade(alembic, "0022")
    cursor.execute("INSERT INTO perdoruesit (emri, mbiemri, email, password_hash, role) "
                   "VALUES ('Arta', 'Inspektore', 'arta@example.com', 'x', 'inspektor')")
    user = cursor.lastrowid
    cursor.execute("INSERT INTO kerkesat (numri_gjurmimit, teksti_origjinal, lloji, aplikuesi_emri, aplikuesi_mbiemri, "
                   "aplikuesi_numri_personal, aplikuesi_telefoni, deklarata_emri, status) "
                   "VALUES ('VU-2026-0001', 't', 'ankese', 'a', 'b', '1234567890', '1', 'a b', 'procesverbal')")
    case = cursor.lastrowid
    cursor.execute("INSERT INTO procesverbalet (kerkesa_id, inspektori_id, numri_serik, status) "
                   "VALUES (%s, %s, 'PV-2026-0001', 'perfunduar')", (case, user))
    pv = cursor.lastrowid
    cursor.execute("INSERT INTO vendimet_gjobe (procesverbal_id, procesverbal_aktiv, kerkesa_id, skenari, fillimi, "
                   "nr_katalogut, neni_shkelur, numri_viti, numri_rendor, statusi) VALUES (%s, %s, %s, 'A', "
                   "'detyre_zyrtare', 241, 'Neni 126.3', 2026, 1, 'leshuar')", (pv, pv, case))
    decision = cursor.lastrowid

    command.upgrade(alembic, "head")
    assert {"tekste", "versioni"} <= columns(cursor, "vendimet_gjobe")
    assert "vendimet_gjobe_versionet" in tables(cursor)
    cursor.execute("SELECT tekste, versioni FROM vendimet_gjobe WHERE id = %s", (decision,))
    assert cursor.fetchone() == (None, 1)  # a decision made before: the template's texts, version 1

    insert = ("INSERT INTO vendimet_gjobe_versionet (vendim_id, versioni, te_dhenat, arsyeja, ndryshuar_nga, ndryshuar_at) "
              "VALUES (%s, %s, '{}', %s, %s, NOW(6))")
    cursor.execute(insert, (decision, 1, None, user))
    cursor.execute(insert, (decision, 2, "Rruga ishte gabim.", user))
    with pytest.raises(mysql.connector.errors.IntegrityError):  # one row per decision and version
        cursor.execute(insert, (decision, 2, "x", user))
    cursor.execute("UPDATE vendimet_gjobe SET versioni = 2 WHERE id = %s", (decision,))

    command.downgrade(alembic, "0022")
    assert "vendimet_gjobe_versionet" not in tables(cursor)
    assert not {"tekste", "versioni"} & columns(cursor, "vendimet_gjobe")
    cursor.execute("SELECT statusi FROM vendimet_gjobe WHERE id = %s", (decision,))
    assert cursor.fetchone()[0] == "leshuar"  # the decision stays

    command.upgrade(alembic, "head")
    assert "vendimet_gjobe_versionet" in tables(cursor)
    cursor.execute("SELECT versioni FROM vendimet_gjobe WHERE id = %s", (decision,))
    assert cursor.fetchone()[0] == 1
    # the history goes with its decision
    cursor.execute(insert, (decision, 1, None, None))
    cursor.execute("DELETE FROM vendimet_gjobe WHERE id = %s", (decision,))
    cursor.execute("SELECT COUNT(*) FROM vendimet_gjobe_versionet")
    assert cursor.fetchone()[0] == 0
