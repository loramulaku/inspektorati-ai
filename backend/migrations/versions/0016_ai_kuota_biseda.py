"""Gemini within the free tier; the team chat (STEP 31)

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-20 12:00:00

- ai_kuota_ditore: the Gemini requests of one Google quota day (the Pacific date; the free daily
  quota resets at midnight Pacific time): the total, per feature, cache hits, and when Google refused
  the daily quota (no call until the reset).
- ai_cache: the answers by the hash of their input (never the same request twice).
- kerkesa_ai.ne_pritje: the AI was skipped for the budget / quota; analyzed after the reset.
- biseda_mesazhet, biseda_lexuar: the team chat "Drejtoria e Inspekcionit" (every active inspector
  and director) and the last message each person read.
- njoftimet.lloji gets 'biseda' (an @mention).
Downgrade: the tables and the column are dropped; 'biseda' notifications become 'mesazh'.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql


# revision identifiers, used by Alembic.
revision: str = '0016'
down_revision: Union[str, Sequence[str], None] = '0015'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE_OPTIONS = dict(mysql_engine='InnoDB', mysql_charset='utf8mb4', mysql_collate='utf8mb4_unicode_ci')
NOTE_TYPES = ('caktim', 'afat', 'ndryshim_statusi', 'aprovim', 'ankese', 'mesazh', 'anulim', 'raport')
WITH_CHAT = NOTE_TYPES + ('biseda',)
UPDATED = sa.text('CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP')


def upgrade() -> None:
    op.create_table(
        'ai_kuota_ditore',
        sa.Column('dita', sa.Date(), nullable=False),
        sa.Column('thirrje', sa.Integer(), server_default=sa.text('0'), nullable=False),
        sa.Column('sipas_vecorise', sa.JSON(), nullable=True),
        sa.Column('cache_goditje', sa.Integer(), server_default=sa.text('0'), nullable=False),
        sa.Column('shteruar_at', mysql.DATETIME(fsp=6), nullable=True),
        sa.Column('arsyeja', sa.String(255), nullable=True),
        sa.Column('updated_at', sa.TIMESTAMP(), server_default=UPDATED, nullable=True),
        sa.PrimaryKeyConstraint('dita', name=op.f('pk_ai_kuota_ditore')),
        **TABLE_OPTIONS,
    )
    op.create_table(
        'ai_cache',
        sa.Column('celesi', sa.String(64), nullable=False),
        sa.Column('vecoria', sa.String(20), nullable=False),
        sa.Column('pergjigja', sa.JSON(), nullable=False),
        sa.Column('created_at', sa.TIMESTAMP(), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=True),
        sa.PrimaryKeyConstraint('celesi', name=op.f('pk_ai_cache')),
        **TABLE_OPTIONS,
    )
    op.add_column('kerkesa_ai', sa.Column('ne_pritje', sa.Boolean(), server_default=sa.text('FALSE'), nullable=False))
    op.create_index(op.f('ix_kerkesa_ai_ne_pritje'), 'kerkesa_ai', ['ne_pritje'])

    op.create_table(
        'biseda_mesazhet',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('autori_id', sa.Integer(), nullable=False),
        sa.Column('teksti', sa.Text(), nullable=True),
        sa.Column('attachment_id', sa.Integer(), nullable=True),
        sa.Column('skedari_emri', sa.String(length=255), nullable=True),
        sa.Column('permendjet', sa.JSON(), nullable=True),
        sa.Column('ndryshuar_at', mysql.DATETIME(fsp=6), nullable=True),
        sa.Column('fshire_at', mysql.DATETIME(fsp=6), nullable=True),
        sa.Column('ngulur_nga', sa.Integer(), nullable=True),
        sa.Column('ngulur_at', mysql.DATETIME(fsp=6), nullable=True),
        sa.Column('perditesuar_at', mysql.DATETIME(fsp=6), nullable=True),
        sa.Column('created_at', mysql.DATETIME(fsp=6), server_default=sa.text('CURRENT_TIMESTAMP(6)'), nullable=False),
        sa.ForeignKeyConstraint(['autori_id'], ['perdoruesit.id'], ondelete='CASCADE',
                                name=op.f('fk_biseda_mesazhet_autori_id_perdoruesit')),
        sa.ForeignKeyConstraint(['attachment_id'], ['attachments.id'], ondelete='SET NULL',
                                name=op.f('fk_biseda_mesazhet_attachment_id_attachments')),
        sa.ForeignKeyConstraint(['ngulur_nga'], ['perdoruesit.id'], ondelete='SET NULL',
                                name=op.f('fk_biseda_mesazhet_ngulur_nga_perdoruesit')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_biseda_mesazhet')),
        **TABLE_OPTIONS,
    )
    for column in ('autori_id', 'attachment_id', 'ngulur_nga', 'ngulur_at', 'perditesuar_at'):
        op.create_index(op.f(f'ix_biseda_mesazhet_{column}'), 'biseda_mesazhet', [column])

    op.create_table(
        'biseda_lexuar',
        sa.Column('perdoruesi_id', sa.Integer(), nullable=False),
        sa.Column('mesazhi_fundit_id', sa.Integer(), server_default=sa.text('0'), nullable=False),
        sa.Column('updated_at', sa.TIMESTAMP(), server_default=UPDATED, nullable=True),
        sa.ForeignKeyConstraint(['perdoruesi_id'], ['perdoruesit.id'], ondelete='CASCADE',
                                name=op.f('fk_biseda_lexuar_perdoruesi_id_perdoruesit')),
        sa.PrimaryKeyConstraint('perdoruesi_id', name=op.f('pk_biseda_lexuar')),
        **TABLE_OPTIONS,
    )

    op.alter_column('njoftimet', 'lloji', existing_type=sa.Enum(*NOTE_TYPES), type_=sa.Enum(*WITH_CHAT),
                    existing_nullable=False)


def downgrade() -> None:
    op.execute("UPDATE njoftimet SET lloji = 'mesazh' WHERE lloji = 'biseda'")
    op.alter_column('njoftimet', 'lloji', existing_type=sa.Enum(*WITH_CHAT), type_=sa.Enum(*NOTE_TYPES),
                    existing_nullable=False)
    op.drop_table('biseda_lexuar')
    op.drop_table('biseda_mesazhet')
    op.drop_index(op.f('ix_kerkesa_ai_ne_pritje'), table_name='kerkesa_ai')
    op.drop_column('kerkesa_ai', 'ne_pritje')
    op.drop_table('ai_cache')
    op.drop_table('ai_kuota_ditore')
