"""Cancelling a planned leave (STEP 36)

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-23 18:00:00

- pushimet: anuluar_me (when), anuluar_nga (who), arsyeja_anulimit (the optional reason). A cancelled
  leave stays in the table (its history) but counts nowhere: not in the calendar, the availability,
  the overlap check or the reports.
- njoftimet.lloji: + 'pushim' (the inspector is told that the leave was cancelled).
Downgrade: the cancelled leaves are deleted (they never happened), then the columns; notifications of
the kind 'pushim' are deleted first.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0020'
down_revision: Union[str, Sequence[str], None] = '0019'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

KINDS = ('caktim', 'afat', 'ndryshim_statusi', 'aprovim', 'ankese', 'mesazh', 'anulim', 'raport', 'biseda',
         'vendim')
FK = 'fk_pushimet_anuluar_nga_perdoruesit'


def upgrade() -> None:
    op.add_column('pushimet', sa.Column('anuluar_me', sa.DateTime(), nullable=True))
    op.add_column('pushimet', sa.Column('anuluar_nga', sa.Integer(), nullable=True))
    op.add_column('pushimet', sa.Column('arsyeja_anulimit', sa.Text(), nullable=True))
    op.create_foreign_key(op.f(FK), 'pushimet', 'perdoruesit', ['anuluar_nga'], ['id'], ondelete='SET NULL')
    op.create_index(op.f('ix_pushimet_anuluar_nga'), 'pushimet', ['anuluar_nga'], unique=False)
    op.alter_column('njoftimet', 'lloji', existing_type=sa.Enum(*KINDS), type_=sa.Enum(*KINDS, 'pushim'),
                    existing_nullable=False, nullable=False)


def downgrade() -> None:
    op.execute("DELETE FROM njoftimet WHERE lloji = 'pushim'")
    op.alter_column('njoftimet', 'lloji', existing_type=sa.Enum(*KINDS, 'pushim'), type_=sa.Enum(*KINDS),
                    existing_nullable=False, nullable=False)
    op.execute("DELETE FROM pushimet WHERE anuluar_me IS NOT NULL")
    op.drop_constraint(op.f(FK), 'pushimet', type_='foreignkey')
    op.drop_index(op.f('ix_pushimet_anuluar_nga'), table_name='pushimet')
    op.drop_column('pushimet', 'arsyeja_anulimit')
    op.drop_column('pushimet', 'anuluar_nga')
    op.drop_column('pushimet', 'anuluar_me')
