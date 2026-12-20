"""The map of complaints (STEP 32): how exact each location is and the settlement it lies in

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-20 18:00:00

lokacionet already has latitude / longitude (never filled before). It gets:
- saktesia: 'e_sakte' (a pin set by the citizen or placed by the director), 'e_perafert' (found from
  the location text, offline) or 'pa_vendndodhje' (tried, nothing found). NULL = not tried yet.
- vendbanimi: the town or village the point lies in (the map's village filter and village layer).
Downgrade: both columns are dropped (latitude / longitude stay, as before this step).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0017'
down_revision: Union[str, Sequence[str], None] = '0016'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PRECISION = ('e_sakte', 'e_perafert', 'pa_vendndodhje')


def upgrade() -> None:
    op.add_column('lokacionet', sa.Column('saktesia', sa.Enum(*PRECISION), nullable=True))
    op.add_column('lokacionet', sa.Column('vendbanimi', sa.String(length=120), nullable=True))
    op.create_index(op.f('ix_lokacionet_saktesia'), 'lokacionet', ['saktesia'], unique=False)
    op.create_index(op.f('ix_lokacionet_vendbanimi'), 'lokacionet', ['vendbanimi'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_lokacionet_vendbanimi'), table_name='lokacionet')
    op.drop_index(op.f('ix_lokacionet_saktesia'), table_name='lokacionet')
    op.drop_column('lokacionet', 'vendbanimi')
    op.drop_column('lokacionet', 'saktesia')
