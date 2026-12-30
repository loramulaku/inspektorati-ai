"""The admin manages the measures fully (STEP 44): an added measure can be deactivated

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-30 02:30:00

- masat_shkallezimi.aktiv: FALSE = no longer offered in a new procesverbal (it stays on the procesverbals that
  already picked it). The 4 escalation steps stay active.
Downgrade: the column is dropped.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0025'
down_revision: Union[str, Sequence[str], None] = '0024'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('masat_shkallezimi', sa.Column('aktiv', sa.Boolean(), server_default=sa.text('TRUE'), nullable=False))


def downgrade() -> None:
    op.drop_column('masat_shkallezimi', 'aktiv')
