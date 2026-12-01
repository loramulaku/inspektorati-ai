"""the refusal of the inspection in words

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-01 10:00:00

- procesverbalet.pranimi_refuzuar_pershkrimi: when "Pranimi i inspektimit u refuzua" is "Po",
  the inspector may record the refusal in words (the subject's statement, who refused).
  Optional; cleared when the toggle is "Jo".
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0013'
down_revision: Union[str, Sequence[str], None] = '0012'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('procesverbalet', sa.Column('pranimi_refuzuar_pershkrimi', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column('procesverbalet', 'pranimi_refuzuar_pershkrimi')
