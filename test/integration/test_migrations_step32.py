"""Integration test (STEP 32): migration 0017 on a scratch database — lokacionet gets saktesia (the
three precision values only) and vendbanimi, both indexed; the downgrade drops them and keeps the
existing latitude / longitude; the upgrade adds them again."""

import mysql.connector
import pytest
from alembic import command

from test_migrations_step24 import columns, scratch  # noqa: F401 (fixture)

NEW = {"saktesia", "vendbanimi"}


def indexes(cursor, table):
    cursor.execute(f"SHOW INDEX FROM {table}")
    return {row[2] for row in cursor.fetchall()}


def test_upgrade_downgrade_and_upgrade(scratch):  # noqa: F811
    cursor, alembic = scratch
    command.upgrade(alembic, "0016")
    assert not NEW & columns(cursor, "lokacionet")
    cursor.execute("INSERT INTO lokacionet (pershkrimi, latitude, longitude) VALUES ('Rruga Adem Jashari', 42.823, 20.967)")

    command.upgrade(alembic, "head")
    assert NEW <= columns(cursor, "lokacionet")
    assert {"ix_lokacionet_saktesia", "ix_lokacionet_vendbanimi"} <= indexes(cursor, "lokacionet")
    cursor.execute("SELECT saktesia, vendbanimi FROM lokacionet")
    assert cursor.fetchall() == [(None, None)]  # an existing location is "not located yet"
    cursor.execute("UPDATE lokacionet SET saktesia = 'e_perafert', vendbanimi = 'Vushtrri'")
    with pytest.raises(mysql.connector.errors.DatabaseError):  # only the three precision values
        cursor.execute("UPDATE lokacionet SET saktesia = 'diku'")

    command.downgrade(alembic, "0016")
    assert not NEW & columns(cursor, "lokacionet")
    cursor.execute("SELECT pershkrimi, latitude, longitude FROM lokacionet")
    assert [(text, float(lat), float(lng)) for text, lat, lng in cursor.fetchall()] == [("Rruga Adem Jashari", 42.823, 20.967)]

    command.upgrade(alembic, "head")
    assert NEW <= columns(cursor, "lokacionet")
    assert {"ix_lokacionet_saktesia", "ix_lokacionet_vendbanimi"} <= indexes(cursor, "lokacionet")
