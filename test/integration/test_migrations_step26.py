"""Integration test (STEP 26): migration 0014 on a scratch database — the type descriptions and
the information-request type are seeded, the suggestion / confirmation / knowledge-base columns
added; the downgrade removes them (and the added type), the upgrade adds them again."""

from alembic import command

from test_migrations_step24 import columns, scratch  # noqa: F401 (fixture)

INFO = "Kërkesë për qasje në dokumente publike / informatë"
NEW = {"llojet_parashtreses": {"pershkrimi"}, "kerkesa_ai": {"lloji_propozuar_id", "besueshmeria_llojit"},
       "kerkesat": {"lloji_konfirmuar_nga", "lloji_konfirmuar_at"}, "dokumentet_ligjore": {"numri"},
       "nenet_ligjore": {"tekst_zyrtar"}}


def test_upgrade_downgrade_and_upgrade(scratch):  # noqa: F811
    cursor, alembic = scratch
    command.upgrade(alembic, "0013")
    for table, added in NEW.items():
        assert not added & columns(cursor, table), table
    cursor.execute("UPDATE llojet_parashtreses SET emri = 'Ankesë (30 ditë) - e ndryshuar' WHERE emri = 'Ankesë (30 ditë)'")

    command.upgrade(alembic, "head")
    for table, added in NEW.items():
        assert added <= columns(cursor, table), table
    cursor.execute("SELECT emri, afati_dite, baza_ligjore, parazgjedhur_per, pershkrimi FROM llojet_parashtreses")
    rows = {row[0]: row for row in cursor.fetchall()}
    assert len(rows) == 8
    assert rows[INFO][1:4] == (7, rows[INFO][2], None) and "06/L-081" in rows[INFO][2] and rows[INFO][4]
    assert rows["Afat i përgjithshëm (45 ditë)"][4].startswith("Kërkesë e përgjithshme")
    assert rows["Ankesë (30 ditë) - e ndryshuar"][4] is None  # a type the admin renamed keeps no description

    command.downgrade(alembic, "0013")
    for table, added in NEW.items():
        assert not added & columns(cursor, table), table
    cursor.execute("SELECT COUNT(*) FROM llojet_parashtreses WHERE emri = %s", (INFO,))
    assert cursor.fetchone() == (0,)
    command.upgrade(alembic, "head")
    cursor.execute("SELECT COUNT(*) FROM llojet_parashtreses WHERE emri = %s", (INFO,))
    assert cursor.fetchone() == (1,)
