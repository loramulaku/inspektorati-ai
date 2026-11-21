"""case teams, inspector card number, legal-basis library

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-13 10:00:00

- kerkesa_inspektoret: the inspectors of a case (a case can have more than one).
  kryesor = the primary one; kerkesat.inspektori_id stays the primary pointer and
  is kept in sync. aktiv = false once an inspector was removed / replaced (the row
  stays as history). Every existing kerkesat.inspektori_id becomes one row
  (kryesor, aktiv).
- perdoruesit.nr_karteles: the inspector's identification card number (it is the
  default "Numri i dokumentit të identifikimit" in the procesverbal).
- bazat_ligjore: the legal bases of an inspection (a title + an uploaded file),
  managed by the director; the inspector picks them in the procesverbal.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql


# revision identifiers, used by Alembic.
revision: str = '0007'
down_revision: Union[str, Sequence[str], None] = '0006'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE_OPTIONS = dict(mysql_engine='InnoDB', mysql_charset='utf8mb4', mysql_collate='utf8mb4_unicode_ci')


def _fk(table, column, target, ondelete):
    return sa.ForeignKeyConstraint([column], [f'{target}.id'], name=op.f(f'fk_{table}_{column}_{target}'),
                                   ondelete=ondelete)


def upgrade() -> None:
    op.create_table(
        'kerkesa_inspektoret',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('kerkesa_id', sa.Integer(), nullable=False),
        sa.Column('inspektori_id', sa.Integer(), nullable=False),
        sa.Column('kryesor', sa.Boolean(), server_default=sa.text('FALSE'), nullable=False),
        sa.Column('caktuar_nga', sa.Integer(), nullable=True),
        sa.Column('caktuar_at', mysql.DATETIME(fsp=6), nullable=True),
        sa.Column('aktiv', sa.Boolean(), server_default=sa.text('TRUE'), nullable=False),
        _fk('kerkesa_inspektoret', 'kerkesa_id', 'kerkesat', 'CASCADE'),
        _fk('kerkesa_inspektoret', 'inspektori_id', 'perdoruesit', 'CASCADE'),
        _fk('kerkesa_inspektoret', 'caktuar_nga', 'perdoruesit', 'SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_kerkesa_inspektoret')),
        sa.UniqueConstraint('kerkesa_id', 'inspektori_id', name=op.f('uq_kerkesa_inspektoret_kerkesa_id')),
        **TABLE_OPTIONS,
    )
    op.create_index(op.f('ix_kerkesa_inspektoret_inspektori_id'), 'kerkesa_inspektoret', ['inspektori_id'])
    op.create_index(op.f('ix_kerkesa_inspektoret_caktuar_nga'), 'kerkesa_inspektoret', ['caktuar_nga'])
    op.execute(
        "INSERT INTO kerkesa_inspektoret (kerkesa_id, inspektori_id, kryesor, caktuar_nga, caktuar_at, aktiv) "
        "SELECT id, inspektori_id, TRUE, caktuar_nga, caktuar_at, TRUE FROM kerkesat WHERE inspektori_id IS NOT NULL"
    )

    op.add_column('perdoruesit', sa.Column('nr_karteles', sa.String(length=40), nullable=True))

    op.create_table(
        'bazat_ligjore',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('titulli', sa.String(length=255), nullable=False),
        sa.Column('attachment_id', sa.Integer(), nullable=True),
        sa.Column('pershkrimi', sa.Text(), nullable=True),
        sa.Column('kategori_id', sa.Integer(), nullable=True),
        sa.Column('krijuar_nga', sa.Integer(), nullable=True),
        sa.Column('aktiv', sa.Boolean(), server_default=sa.text('TRUE'), nullable=False),
        sa.Column('created_at', sa.TIMESTAMP(), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=True),
        _fk('bazat_ligjore', 'attachment_id', 'attachments', 'SET NULL'),
        _fk('bazat_ligjore', 'kategori_id', 'kategorite', 'SET NULL'),
        _fk('bazat_ligjore', 'krijuar_nga', 'perdoruesit', 'SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_bazat_ligjore')),
        **TABLE_OPTIONS,
    )
    for column in ('attachment_id', 'kategori_id', 'krijuar_nga'):
        op.create_index(op.f(f'ix_bazat_ligjore_{column}'), 'bazat_ligjore', [column])


def downgrade() -> None:
    op.drop_table('bazat_ligjore')
    op.drop_column('perdoruesit', 'nr_karteles')
    op.drop_table('kerkesa_inspektoret')
