"""refresh token rotation: revoked_at and replaced_by_id on refresh_tokens

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-18 10:00:00

Every refresh now issues a new refresh token and revokes the old one.
- revoked_at: when the token was revoked.
- replaced_by_id: the token that replaced it on a refresh (NULL = revoked by
  logout or deactivation). A rotated token used again within a few seconds is
  two tabs refreshing together; later it is treated as theft and every session
  of the user ends.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0009'
down_revision: Union[str, Sequence[str], None] = '0008'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('refresh_tokens', sa.Column('revoked_at', sa.DateTime(), nullable=True))
    op.add_column('refresh_tokens', sa.Column('replaced_by_id', sa.Integer(), nullable=True))
    op.create_foreign_key(op.f('fk_refresh_tokens_replaced_by_id_refresh_tokens'), 'refresh_tokens',
                          'refresh_tokens', ['replaced_by_id'], ['id'], ondelete='SET NULL')
    op.create_index(op.f('ix_refresh_tokens_replaced_by_id'), 'refresh_tokens', ['replaced_by_id'])


def downgrade() -> None:
    # MySQL keeps an index while a foreign key needs it: the foreign key goes first.
    op.drop_constraint(op.f('fk_refresh_tokens_replaced_by_id_refresh_tokens'), 'refresh_tokens',
                       type_='foreignkey')
    op.drop_index(op.f('ix_refresh_tokens_replaced_by_id'), table_name='refresh_tokens')
    op.drop_column('refresh_tokens', 'replaced_by_id')
    op.drop_column('refresh_tokens', 'revoked_at')
