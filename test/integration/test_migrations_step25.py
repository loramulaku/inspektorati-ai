"""Integration test (STEP 25): migration 0013 on a scratch database — the refusal in words is
added to procesverbalet, a value survives, the downgrade drops the column, the upgrade adds it again."""

from alembic import command

from test_migrations_step24 import columns, scratch  # noqa: F401 (fixture)

COLUMN = "pranimi_refuzuar_pershkrimi"


def test_upgrade_downgrade_and_upgrade(scratch):  # noqa: F811
    cursor, alembic = scratch
    command.upgrade(alembic, "0012")
    assert COLUMN not in columns(cursor, "procesverbalet")
    command.upgrade(alembic, "head")
    assert COLUMN in columns(cursor, "procesverbalet")
    cursor.execute("INSERT INTO perdoruesit (emri, mbiemri, email, password_hash, role) "
                   "VALUES ('Arta', 'Inspektore', 'arta@example.com', 'x', 'inspektor')")
    author = cursor.lastrowid
    cursor.execute(
        "INSERT INTO kerkesat (numri_gjurmimit, teksti_origjinal, lloji, aplikuesi_emri, aplikuesi_mbiemri, "
        "aplikuesi_numri_personal, aplikuesi_telefoni, deklarata_emri, status) "
        "VALUES ('VU-2026-0001', 't', 'ankese', 'a', 'b', '1234567890', '1', 'a b', 'caktuar')")
    cursor.execute("INSERT INTO procesverbalet (kerkesa_id, inspektori_id, numri_serik, pranimi_refuzuar, "
                   f"{COLUMN}) VALUES (%s, %s, 'PV-2026-0001', TRUE, 'Refuzoi pronari')", (cursor.lastrowid, author))
    cursor.execute(f"SELECT pranimi_refuzuar, {COLUMN} FROM procesverbalet")
    assert cursor.fetchall() == [(1, "Refuzoi pronari")]

    command.downgrade(alembic, "0012")
    assert COLUMN not in columns(cursor, "procesverbalet")
    cursor.execute("SELECT pranimi_refuzuar FROM procesverbalet")
    assert cursor.fetchall() == [(1,)]  # the yes/no itself is kept
    command.upgrade(alembic, "head")
    assert COLUMN in columns(cursor, "procesverbalet")
