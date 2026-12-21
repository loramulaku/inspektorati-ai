"""The system finds the complaint's location by itself (STEP 33)

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-21 09:00:00

- lokacionet.burimi: where the point came from: 'qytetari' (the citizen's pin), 'ai' (the place the
  categorization call extracted, resolved offline), 'mesuar' (a learned alias), 'drejtori' /
  'inspektori' (placed or corrected by staff), 'tekst' (the STEP 32 offline text match). Existing rows:
  an exact point placed by the director (an audit row 'vendndodhja_vendosur') → drejtori, any other
  exact point → qytetari, an approximate one → tekst.
- kerkesa_ai.vendi_fshati / vendi_rruga / vendi_numri / vendi_pika: the AI's extraction, cleaned.
- vendet_e_mesuara: the learned aliases (a phrase from a complaint → the place staff chose).
Downgrade: the table and the columns are dropped.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0018'
down_revision: Union[str, Sequence[str], None] = '0017'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE_OPTIONS = dict(mysql_engine='InnoDB', mysql_charset='utf8mb4', mysql_collate='utf8mb4_unicode_ci')
SOURCES = ('qytetari', 'ai', 'mesuar', 'drejtori', 'inspektori', 'tekst')
UPDATED = sa.text('CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP')


def upgrade() -> None:
    op.add_column('lokacionet', sa.Column('burimi', sa.Enum(*SOURCES), nullable=True))
    op.create_index(op.f('ix_lokacionet_burimi'), 'lokacionet', ['burimi'], unique=False)
    op.execute("""
        UPDATE lokacionet l SET l.burimi = 'drejtori'
        WHERE l.saktesia = 'e_sakte' AND EXISTS (
            SELECT 1 FROM kerkesat k JOIN audit_log a ON a.kerkesa_id = k.id
            WHERE k.lokacion_id = l.id AND a.veprimi = 'vendndodhja_vendosur')
    """)
    op.execute("UPDATE lokacionet SET burimi = 'qytetari' WHERE saktesia = 'e_sakte' AND burimi IS NULL")
    op.execute("UPDATE lokacionet SET burimi = 'tekst' WHERE saktesia = 'e_perafert'")

    for column, length in (('vendi_fshati', 120), ('vendi_rruga', 160), ('vendi_numri', 20), ('vendi_pika', 160)):
        op.add_column('kerkesa_ai', sa.Column(column, sa.String(length=length), nullable=True))

    op.create_table(
        'vendet_e_mesuara',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('fraza', sa.String(length=300), nullable=False),
        sa.Column('fraza_norm', sa.String(length=300), nullable=False),
        sa.Column('latitude', sa.Numeric(9, 6), nullable=False),
        sa.Column('longitude', sa.Numeric(9, 6), nullable=False),
        sa.Column('vendbanimi', sa.String(length=120), nullable=True),
        sa.Column('kerkesa_id', sa.Integer(), nullable=True),
        sa.Column('krijuar_nga_id', sa.Integer(), nullable=True),
        sa.Column('ndryshuar_nga_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.TIMESTAMP(), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=True),
        sa.Column('updated_at', sa.TIMESTAMP(), server_default=UPDATED, nullable=True),
        sa.ForeignKeyConstraint(['kerkesa_id'], ['kerkesat.id'], ondelete='SET NULL',
                                name=op.f('fk_vendet_e_mesuara_kerkesa_id_kerkesat')),
        sa.ForeignKeyConstraint(['krijuar_nga_id'], ['perdoruesit.id'], ondelete='SET NULL',
                                name=op.f('fk_vendet_e_mesuara_krijuar_nga_id_perdoruesit')),
        sa.ForeignKeyConstraint(['ndryshuar_nga_id'], ['perdoruesit.id'], ondelete='SET NULL',
                                name=op.f('fk_vendet_e_mesuara_ndryshuar_nga_id_perdoruesit')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_vendet_e_mesuara')),
        sa.UniqueConstraint('fraza_norm', name=op.f('uq_vendet_e_mesuara_fraza_norm')),
        **TABLE_OPTIONS,
    )
    for column in ('kerkesa_id', 'krijuar_nga_id', 'ndryshuar_nga_id'):
        op.create_index(op.f(f'ix_vendet_e_mesuara_{column}'), 'vendet_e_mesuara', [column])


def downgrade() -> None:
    op.drop_table('vendet_e_mesuara')
    for column in ('vendi_pika', 'vendi_numri', 'vendi_rruga', 'vendi_fshati'):
        op.drop_column('kerkesa_ai', column)
    op.drop_index(op.f('ix_lokacionet_burimi'), table_name='lokacionet')
    op.drop_column('lokacionet', 'burimi')
