"""kerkesa_ai.permbledhja: one formal sentence describing the violation

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-07 10:00:00

The AI categorization (same single Gemini call) now also returns a short
summary of the violation written in the regulation's formal style. The RAG
search for the legal article (EPIC 5) embeds this sentence instead of the
citizen's informal text.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0004'
down_revision: Union[str, Sequence[str], None] = '0003'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('kerkesa_ai', sa.Column('permbledhja', sa.String(length=500), nullable=True))


def downgrade() -> None:
    op.drop_column('kerkesa_ai', 'permbledhja')
