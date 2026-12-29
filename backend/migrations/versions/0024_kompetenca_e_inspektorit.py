"""The inspector chooses the urgency and the escalation step of an assigned request (STEP 41)

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-29 02:00:00

- kerkesat.kompetenca_zgjedhur_nga: the team inspector who chose "Kompetenca & shkallëzimi" (urgency + step)
  on the assigned request; NULL = not chosen yet (the AI's urgency / an earlier categorization only).
- kerkesat.kompetenca_zgjedhur_at: when.
Downgrade: both columns are dropped (the chosen values stay in kerkesat.urgjenca / shkallezim_nivel).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql


# revision identifiers, used by Alembic.
revision: str = '0024'
down_revision: Union[str, Sequence[str], None] = '0023'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('kerkesat', sa.Column('kompetenca_zgjedhur_nga', sa.Integer(), nullable=True))
    op.add_column('kerkesat', sa.Column('kompetenca_zgjedhur_at', mysql.DATETIME(fsp=6), nullable=True))
    op.create_foreign_key(op.f('fk_kerkesat_kompetenca_zgjedhur_nga_perdoruesit'), 'kerkesat', 'perdoruesit',
                          ['kompetenca_zgjedhur_nga'], ['id'], ondelete='SET NULL')
    op.create_index(op.f('ix_kerkesat_kompetenca_zgjedhur_nga'), 'kerkesat', ['kompetenca_zgjedhur_nga'], unique=False)


def downgrade() -> None:
    op.drop_constraint(op.f('fk_kerkesat_kompetenca_zgjedhur_nga_perdoruesit'), 'kerkesat', type_='foreignkey')
    op.drop_index(op.f('ix_kerkesat_kompetenca_zgjedhur_nga'), table_name='kerkesat')
    op.drop_column('kerkesat', 'kompetenca_zgjedhur_at')
    op.drop_column('kerkesat', 'kompetenca_zgjedhur_nga')
