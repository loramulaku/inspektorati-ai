"""The migrations build exactly the schema the models declare (STEP 37, phase 2).

"alembic check" on the real database found three differences (two foreign keys without their declared
index, one index twice): fixed by 0022. This runs the same comparison on the test database, which the
suite migrates from nothing to head, so a model change without its migration (or a migration that
differs from the model) fails here.
"""

from pathlib import Path

from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory

from app.db.models import Base
from app.db.session import engine

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"


def test_the_migrations_and_the_models_agree():
    with engine.connect() as conn:
        context = MigrationContext.configure(conn, opts={"compare_type": True})
        differences = compare_metadata(context, Base.metadata)
    assert differences == []


def test_the_database_is_at_the_last_migration():
    head = ScriptDirectory.from_config(Config(str(BACKEND_DIR / "alembic.ini"))).get_current_head()
    with engine.connect() as conn:
        assert MigrationContext.configure(conn).get_current_revision() == head
