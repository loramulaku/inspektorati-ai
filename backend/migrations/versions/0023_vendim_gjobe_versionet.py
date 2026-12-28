"""The fine decision's own texts and its corrections (STEP 39)

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-28 21:00:00

- vendimet_gjobe.tekste: the decision's own wording of the fixed paragraphs ({"baza": "...", ...}); a paragraph
  not in it keeps the template's text. NULL = all from the template (every decision made before).
- vendimet_gjobe.versioni: 1 when issued, +1 with each "Korrigjo vendimin".
- vendimet_gjobe_versionet: every version of a corrected decision — what it said (te_dhenat: the fields and the
  template the document is built from), who made it, when and why. Version 1 is written on the first
  correction, from the decision as it was issued.
Downgrade: the history and the two columns are dropped (corrected decisions keep their current text).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql


# revision identifiers, used by Alembic.
revision: str = '0023'
down_revision: Union[str, Sequence[str], None] = '0022'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE_OPTIONS = dict(mysql_engine='InnoDB', mysql_charset='utf8mb4', mysql_collate='utf8mb4_unicode_ci')


def upgrade() -> None:
    op.add_column('vendimet_gjobe', sa.Column('tekste', sa.JSON(), nullable=True))
    op.add_column('vendimet_gjobe', sa.Column('versioni', sa.Integer(), server_default='1', nullable=False))
    op.create_table(
        'vendimet_gjobe_versionet',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('vendim_id', sa.Integer(), nullable=False),
        sa.Column('versioni', sa.Integer(), nullable=False),
        sa.Column('te_dhenat', sa.JSON(), nullable=False),
        sa.Column('arsyeja', sa.Text(), nullable=True),
        sa.Column('ndryshuar_nga', sa.Integer(), nullable=True),
        sa.Column('ndryshuar_at', mysql.DATETIME(fsp=6), nullable=False),
        sa.ForeignKeyConstraint(['vendim_id'], ['vendimet_gjobe.id'], ondelete='CASCADE',
                                name='fk_vendimet_gjobe_versionet_vendim_id_vendimet_gjobe'),
        sa.ForeignKeyConstraint(['ndryshuar_nga'], ['perdoruesit.id'], ondelete='SET NULL',
                                name='fk_vendimet_gjobe_versionet_ndryshuar_nga_perdoruesit'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_vendimet_gjobe_versionet')),
        sa.UniqueConstraint('vendim_id', 'versioni', name=op.f('uq_vendimet_gjobe_versionet_vendim_id')),
        **TABLE_OPTIONS,
    )
    op.create_index(op.f('ix_vendimet_gjobe_versionet_ndryshuar_nga'), 'vendimet_gjobe_versionet', ['ndryshuar_nga'])


def downgrade() -> None:
    # the table's index goes with it (MySQL refuses to drop it alone: the foreign key needs it)
    op.drop_table('vendimet_gjobe_versionet')
    op.drop_column('vendimet_gjobe', 'versioni')
    op.drop_column('vendimet_gjobe', 'tekste')
