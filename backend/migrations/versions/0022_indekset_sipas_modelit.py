"""The indexes as the models declare them (STEP 37: "alembic check" found three differences)

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-24 02:00:00

- kerkesa_ai.lloji_propozuar_id and kerkesat.lloji_konfirmuar_nga (0014) had only the index MySQL makes by
  itself for a foreign key (named after the constraint); the models declare ix_… indexes. The ix_ index is
  created, then the constraint-named one dropped when it is still there (MySQL drops its implicit index by
  itself, but a database restored from a dump has it as an ordinary index), so nothing is indexed twice.
- procesverbalet.kerkesa_id had a plain index next to its UNIQUE one (0008): the unique index already
  serves every lookup by case, the plain one only cost every insert. Dropped.
Downgrade: the earlier state (the foreign keys' own indexes back under their constraint names).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0022'
down_revision: Union[str, Sequence[str], None] = '0021'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

FK_INDEXES = (
    ('kerkesa_ai', 'lloji_propozuar_id', 'fk_kerkesa_ai_lloji_propozuar_id_llojet_parashtreses'),
    ('kerkesat', 'lloji_konfirmuar_nga', 'fk_kerkesat_lloji_konfirmuar_nga_perdoruesit'),
)


def _indexes(table):
    return {index['name'] for index in sa.inspect(op.get_bind()).get_indexes(table)}


def upgrade() -> None:
    for table, column, fk_index in FK_INDEXES:
        op.create_index(op.f(f'ix_{table}_{column}'), table, [column], unique=False)
        if fk_index in _indexes(table):
            op.drop_index(fk_index, table_name=table)
    op.drop_index(op.f('ix_procesverbalet_kerkesa_id'), table_name='procesverbalet')


def downgrade() -> None:
    op.create_index(op.f('ix_procesverbalet_kerkesa_id'), 'procesverbalet', ['kerkesa_id'], unique=False)
    for table, column, fk_index in FK_INDEXES:
        # the foreign key needs an index: its own one first, then the model's may go
        if fk_index not in _indexes(table):
            op.create_index(fk_index, table, [column], unique=False)
        op.drop_index(op.f(f'ix_{table}_{column}'), table_name=table)
