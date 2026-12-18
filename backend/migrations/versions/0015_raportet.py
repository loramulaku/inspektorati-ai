"""inspector work reports: weekly, six-month and annual (STEP 30)

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-18 10:00:00

- raportet: one report per inspector per period (celesi, e.g. "javor:12:2026-11-23"; the
  directorate's consolidated report has inspektori_id NULL and "…:drejtoria:…"). status:
  draft → derguar (locked) → pranuar, or kthyer (returned for correction) → derguar again.
  The six-month / annual text parts live here: permbledhja, aktivitetet (JSON [{grupi, teksti}]),
  sfidat, shenime; shifrat = the numbers from the system (a snapshot, frozen when sent);
  ndryshuar = the text parts the user edited (a refresh never overwrites them).
- raport_rreshtat: the rows of a weekly report — one per procesverbal (procesverbal_id) or a
  manual activity (manual = true); sugjeruar / ndryshuar = the cells filled by the system / AI and
  the cells the inspector edited.
- njoftimet.lloji gets 'raport' (reminders, sent / accepted / returned reports).
Downgrade: both tables are dropped; 'raport' notifications become 'mesazh'.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql


# revision identifiers, used by Alembic.
revision: str = '0015'
down_revision: Union[str, Sequence[str], None] = '0014'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE_OPTIONS = dict(mysql_engine='InnoDB', mysql_charset='utf8mb4', mysql_collate='utf8mb4_unicode_ci')
NOTE_TYPES = ('caktim', 'afat', 'ndryshim_statusi', 'aprovim', 'ankese', 'mesazh', 'anulim')
WITH_REPORTS = NOTE_TYPES + ('raport',)


def _user_fk(table, column):
    return sa.ForeignKeyConstraint([column], ['perdoruesit.id'], ondelete='SET NULL',
                                   name=op.f(f'fk_{table}_{column}_perdoruesit'))


def upgrade() -> None:
    op.create_table(
        'raportet',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('lloji', sa.Enum('javor', 'gjashtemujor', 'vjetor'), nullable=False),
        sa.Column('inspektori_id', sa.Integer(), nullable=True),
        sa.Column('periudha_nga', sa.Date(), nullable=False),
        sa.Column('periudha_deri', sa.Date(), nullable=False),
        sa.Column('celesi', sa.String(60), nullable=False),
        sa.Column('status', sa.Enum('draft', 'derguar', 'pranuar', 'kthyer'), server_default='draft', nullable=False),
        sa.Column('permbledhja', sa.Text(), nullable=True),
        sa.Column('aktivitetet', sa.JSON(), nullable=True),
        sa.Column('sfidat', sa.Text(), nullable=True),
        sa.Column('shenime', sa.Text(), nullable=True),
        sa.Column('shifrat', sa.JSON(), nullable=True),
        sa.Column('ndryshuar', sa.JSON(), nullable=True),
        sa.Column('derguar_at', mysql.DATETIME(fsp=6), nullable=True),
        sa.Column('pranuar_nga', sa.Integer(), nullable=True),
        sa.Column('pranuar_at', mysql.DATETIME(fsp=6), nullable=True),
        sa.Column('kthyer_nga', sa.Integer(), nullable=True),
        sa.Column('kthyer_at', mysql.DATETIME(fsp=6), nullable=True),
        sa.Column('koment_kthimi', sa.Text(), nullable=True),
        sa.Column('krijuar_nga', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.TIMESTAMP(), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=True),
        sa.Column('updated_at', sa.TIMESTAMP(), server_default=sa.text('CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP'),
                  nullable=True),
        sa.ForeignKeyConstraint(['inspektori_id'], ['perdoruesit.id'], ondelete='CASCADE',
                                name=op.f('fk_raportet_inspektori_id_perdoruesit')),
        _user_fk('raportet', 'pranuar_nga'),
        _user_fk('raportet', 'kthyer_nga'),
        _user_fk('raportet', 'krijuar_nga'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_raportet')),
        sa.UniqueConstraint('celesi', name=op.f('uq_raportet_celesi')),
        **TABLE_OPTIONS,
    )
    for column in ('inspektori_id', 'status', 'pranuar_nga', 'kthyer_nga', 'krijuar_nga'):
        op.create_index(op.f(f'ix_raportet_{column}'), 'raportet', [column])

    op.create_table(
        'raport_rreshtat',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('raport_id', sa.Integer(), nullable=False),
        sa.Column('procesverbal_id', sa.Integer(), nullable=True),
        sa.Column('manual', sa.Boolean(), server_default=sa.text('FALSE'), nullable=False),
        sa.Column('data', sa.Date(), nullable=False),
        sa.Column('subjekti_vendi', sa.Text(), nullable=True),
        sa.Column('aktiviteti', sa.Text(), nullable=True),
        sa.Column('aktiviteti_lloji', sa.String(40), nullable=True),
        sa.Column('nenkategoria', sa.String(100), nullable=True),
        sa.Column('veprimi', sa.Text(), nullable=True),
        sa.Column('hapi_pasues', sa.Text(), nullable=True),
        sa.Column('emri_inspektorit', sa.String(160), nullable=True),
        sa.Column('sugjeruar', sa.JSON(), nullable=True),
        sa.Column('ndryshuar', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.TIMESTAMP(), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=True),
        sa.ForeignKeyConstraint(['raport_id'], ['raportet.id'], ondelete='CASCADE',
                                name=op.f('fk_raport_rreshtat_raport_id_raportet')),
        sa.ForeignKeyConstraint(['procesverbal_id'], ['procesverbalet.id'], ondelete='SET NULL',
                                name=op.f('fk_raport_rreshtat_procesverbal_id_procesverbalet')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_raport_rreshtat')),
        **TABLE_OPTIONS,
    )
    op.create_index(op.f('ix_raport_rreshtat_raport_id'), 'raport_rreshtat', ['raport_id'])
    op.create_index(op.f('ix_raport_rreshtat_procesverbal_id'), 'raport_rreshtat', ['procesverbal_id'])

    op.alter_column('njoftimet', 'lloji', existing_type=sa.Enum(*NOTE_TYPES), type_=sa.Enum(*WITH_REPORTS),
                    existing_nullable=False)


def downgrade() -> None:
    op.execute("UPDATE njoftimet SET lloji = 'mesazh' WHERE lloji = 'raport'")
    op.alter_column('njoftimet', 'lloji', existing_type=sa.Enum(*WITH_REPORTS), type_=sa.Enum(*NOTE_TYPES),
                    existing_nullable=False)
    op.drop_table('raport_rreshtat')
    op.drop_table('raportet')
