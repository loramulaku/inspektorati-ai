"""The register of demo data (STEP 36)

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-23 18:30:00

- demo_te_dhena: one row per row that scripts/seed_demo.py created (the table and the row's id), in the
  order they were made. `seed_demo.py --remove` deletes exactly these rows, newest first, and nothing else.
Downgrade: the register is dropped (the demo rows themselves stay: remove them first if needed).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0021'
down_revision: Union[str, Sequence[str], None] = '0020'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'demo_te_dhena',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('tabela', sa.String(length=64), nullable=False),
        sa.Column('rresht_id', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.TIMESTAMP(), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=True),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_demo_te_dhena')),
        sa.UniqueConstraint('tabela', 'rresht_id', name=op.f('uq_demo_te_dhena_tabela')),
        mysql_engine='InnoDB', mysql_charset='utf8mb4', mysql_collate='utf8mb4_unicode_ci',
    )


def downgrade() -> None:
    op.drop_table('demo_te_dhena')
