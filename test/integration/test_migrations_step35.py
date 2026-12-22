"""Integration test (STEP 35): migration 0019 on a scratch database — the template table with version 1
(the official defaults), the decisions table (one active decision per procesverbal, the number unique per
year), njoftimet.lloji + 'vendim'. Downgrade drops them (a 'vendim' notification first), upgrade adds them
again. The real database is backed up as a .sql dump before the migration is applied to it (docs/35)."""

import json

import mysql.connector
import pytest
from alembic import command

from test_migrations_step24 import columns, scratch  # noqa: F401 (fixture)


def tables(cursor):
    cursor.execute("SHOW TABLES")
    return {row[0] for row in cursor.fetchall()}


def kinds(cursor):
    cursor.execute("SHOW COLUMNS FROM njoftimet LIKE 'lloji'")
    return cursor.fetchone()[1]


def test_upgrade_downgrade_and_upgrade(scratch):  # noqa: F811
    cursor, alembic = scratch
    command.upgrade(alembic, "0018")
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

    command.upgrade(alembic, "head")
    assert {"shabllonet_vendimit", "vendimet_gjobe"} <= tables(cursor)
    cursor.execute("SELECT versioni, vlerat FROM shabllonet_vendimit")
    version, values = cursor.fetchone()
    values = json.loads(values)
    assert version == 1 and values["prefiksi"] == "13" and values["llogaria"] == "1000650310000041"
    assert (values["dite_pagese"], values["dite_ankese"]) == (15, 8)
    assert values["shperndarja"] == ["1x1 Palës", "1x1 Arkivës"]
    assert values["baza_ligjore"].startswith("Bazuar në nenet 44 dhe 83")
    assert "'vendim'" in kinds(cursor)
    assert {"procesverbal_aktiv", "numri_viti", "numri_rendor", "pala", "automjeti", "arsyetimi", "shablloni",
            "paguar_50", "arsyeja_anulimit"} <= columns(cursor, "vendimet_gjobe")

    insert = ("INSERT INTO vendimet_gjobe (procesverbal_id, procesverbal_aktiv, kerkesa_id, skenari, fillimi, "
              "nr_katalogut, neni_shkelur, numri_viti, numri_rendor) VALUES (%s, %s, %s, 'A', 'detyre_zyrtare', 241, "
              "'Neni 126.3', %s, %s)")
    cursor.execute(insert, (pv, pv, case, 2026, 1))
    with pytest.raises(mysql.connector.errors.IntegrityError):  # one active decision per procesverbal
        cursor.execute(insert, (pv, pv, case, 2026, 2))
    with pytest.raises(mysql.connector.errors.IntegrityError):  # the number is unique in its year
        cursor.execute(insert, (pv, None, case, 2026, 1))
    cursor.execute(insert, (pv, None, case, 2027, 1))  # annulled (no active key), another year: fine
    cursor.execute("INSERT INTO njoftimet (perdoruesi_id, lloji, teksti) VALUES (%s, 'vendim', 't')", (user,))
    cursor.execute("INSERT INTO njoftimet (perdoruesi_id, lloji, teksti) VALUES (%s, 'afat', 't')", (user,))

    command.downgrade(alembic, "0018")
    assert not {"shabllonet_vendimit", "vendimet_gjobe"} & tables(cursor)
    assert "'vendim'" not in kinds(cursor)
    cursor.execute("SELECT lloji FROM njoftimet")
    assert [row[0] for row in cursor.fetchall()] == ["afat"]
    cursor.execute("SELECT status FROM procesverbalet")
    assert cursor.fetchone()[0] == "perfunduar"  # the procesverbal stays

    command.upgrade(alembic, "head")
    assert {"shabllonet_vendimit", "vendimet_gjobe"} <= tables(cursor)
    cursor.execute("SELECT COUNT(*) FROM shabllonet_vendimit")
    assert cursor.fetchone()[0] == 1
