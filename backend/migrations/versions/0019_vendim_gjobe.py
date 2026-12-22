"""The fine decision "Vendim për ndëshkim me gjobë" and its template (STEP 35)

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-22 09:00:00

- shabllonet_vendimit: the versions of the template "Shablloni i vendimit për gjobë" (the account, the
  archive prefix, the payment / appeal days, the fixed texts); version 1 = the official defaults.
- vendimet_gjobe: the decisions — one per procesverbal while not annulled (procesverbal_aktiv UNIQUE),
  the number unique per year (numri_viti + numri_rendor).
- njoftimet.lloji: + 'vendim' (the directors are notified when a decision is issued).
Downgrade: the two tables are dropped; notifications of the kind 'vendim' are deleted first.
"""
import json
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0019'
down_revision: Union[str, Sequence[str], None] = '0018'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE_OPTIONS = dict(mysql_engine='InnoDB', mysql_charset='utf8mb4', mysql_collate='utf8mb4_unicode_ci')
UPDATED = sa.text('CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP')
CREATED = sa.text('CURRENT_TIMESTAMP')
KINDS = ('caktim', 'afat', 'ndryshim_statusi', 'aprovim', 'ankese', 'mesazh', 'anulim', 'raport', 'biseda')

# version 1 of the template: the texts of the official decisions (kept here, not imported, so the
# migration never changes when the application code does)
DEFAULTS = {
    "prefiksi": "13",
    "llogaria": "1000650310000041",
    "dite_pagese": 15,
    "dite_ankese": 8,
    "baza_ligjore": (
        "Bazuar në nenet 44 dhe 83 të Ligjit për Procedurën e Përgjithshme Administrative Nr. 05/L-031, nenet 56 "
        "dhe 58 të Ligjit për Kundërvajtje Nr. 05/L-087, si dhe në Rregulloren për Shërbimet Publike Komunale "
        "Nr. 155/13, datë 27.06.2013, Inspektorati Komunal nxjerr këtë:"),
    "keshilla_juridike": (
        "Kundër këtij vendimi, pala e pakënaqur mund të ushtrojë ankesë brenda {dite_ankese} ditëve pranë "
        "Komisionit për shqyrtimin e ankesave, përmes organit kompetent, Drejtorisë për Inspektime në Komunën e "
        "Vushtrrisë."),
    "verejtja": (
        "Nëse gjoba paguhet në afat prej {dite_pagese} ditësh nga dita e shqiptimit, personi juridik apo fizik "
        "paguan vetëm 50% të shumës së shqiptuar, në harmoni me Ligjin Nr. 05/L-087 për Kundërvajtje."),
    "shperndarja": ["1x1 Palës", "1x1 Arkivës"],
}


def _fk(column, target, ondelete, table):
    return sa.ForeignKeyConstraint([column], [target], ondelete=ondelete,
                                   name=f"fk_{table}_{column}_{target.split('.')[0]}")


def upgrade() -> None:
    op.create_table(
        'shabllonet_vendimit',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('versioni', sa.Integer(), nullable=False),
        sa.Column('vlerat', sa.JSON(), nullable=False),
        sa.Column('krijuar_nga', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.TIMESTAMP(), server_default=CREATED, nullable=True),
        _fk('krijuar_nga', 'perdoruesit.id', 'SET NULL', 'shabllonet_vendimit'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_shabllonet_vendimit')),
        sa.UniqueConstraint('versioni', name=op.f('uq_shabllonet_vendimit_versioni')),
        **TABLE_OPTIONS,
    )
    op.create_index(op.f('ix_shabllonet_vendimit_krijuar_nga'), 'shabllonet_vendimit', ['krijuar_nga'])
    op.get_bind().execute(sa.text("INSERT INTO shabllonet_vendimit (versioni, vlerat) VALUES (1, :v)"),
                          {"v": json.dumps(DEFAULTS, ensure_ascii=False)})

    op.create_table(
        'vendimet_gjobe',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('procesverbal_id', sa.Integer(), nullable=False),
        sa.Column('procesverbal_aktiv', sa.Integer(), nullable=True),
        sa.Column('kerkesa_id', sa.Integer(), nullable=False),
        sa.Column('vendim_id', sa.Integer(), nullable=True),
        sa.Column('statusi', sa.Enum('draft', 'leshuar', 'anuluar'), server_default='draft', nullable=False),
        sa.Column('skenari', sa.Enum('A', 'B', 'C', 'D'), nullable=False),
        sa.Column('fillimi', sa.Enum('detyre_zyrtare', 'informacion_foto', 'urdhrese'), nullable=False),
        sa.Column('nr_katalogut', sa.Integer(), nullable=False),
        sa.Column('neni_shkelur', sa.String(length=255), nullable=False),
        sa.Column('neni_ndeshkues', sa.String(length=40), nullable=True),
        sa.Column('shuma', sa.Integer(), nullable=True),
        sa.Column('pala', sa.JSON(), nullable=True),
        sa.Column('automjeti', sa.JSON(), nullable=True),
        sa.Column('mpb_data', sa.Date(), nullable=True),
        sa.Column('d_veprimi', sa.Enum('nuk_ka_vepruar', 'pjeserisht'), nullable=True),
        sa.Column('d_pershkrimi', sa.Text(), nullable=True),
        sa.Column('pv_meparshem_nr', sa.String(length=40), nullable=True),
        sa.Column('pv_meparshem_data', sa.Date(), nullable=True),
        sa.Column('foto_bashkangjitur', sa.Boolean(), server_default=sa.text('FALSE'), nullable=False),
        sa.Column('nr_fatures', sa.String(length=40), nullable=True),
        sa.Column('data_vendimit', sa.Date(), nullable=True),
        sa.Column('arsyetimi', sa.JSON(), nullable=True),
        sa.Column('arsyetimi_burimi', sa.Enum('ai', 'shabllon'), server_default='shabllon', nullable=False),
        sa.Column('sugjeruar', sa.JSON(), nullable=True),
        sa.Column('numri_manual', sa.Boolean(), server_default=sa.text('FALSE'), nullable=False),
        sa.Column('numri_viti', sa.Integer(), nullable=True),
        sa.Column('numri_rendor', sa.Integer(), nullable=True),
        sa.Column('numri', sa.String(length=40), nullable=True),
        sa.Column('shablloni_versioni', sa.Integer(), nullable=True),
        sa.Column('shablloni', sa.JSON(), nullable=True),
        sa.Column('nr_karteles', sa.String(length=40), nullable=True),
        sa.Column('inspektori_id', sa.Integer(), nullable=True),
        sa.Column('leshuar_nga', sa.Integer(), nullable=True),
        sa.Column('leshuar_at', sa.dialects.mysql.DATETIME(fsp=6), nullable=True),
        sa.Column('dorezuar_data', sa.Date(), nullable=True),
        sa.Column('paguar_data', sa.Date(), nullable=True),
        sa.Column('paguar_shuma', sa.Numeric(10, 2), nullable=True),
        sa.Column('paguar_50', sa.Boolean(), nullable=True),
        sa.Column('anuluar_nga', sa.Integer(), nullable=True),
        sa.Column('anuluar_at', sa.dialects.mysql.DATETIME(fsp=6), nullable=True),
        sa.Column('arsyeja_anulimit', sa.Text(), nullable=True),
        sa.Column('created_at', sa.TIMESTAMP(), server_default=CREATED, nullable=True),
        sa.Column('updated_at', sa.TIMESTAMP(), server_default=UPDATED, nullable=True),
        _fk('procesverbal_id', 'procesverbalet.id', 'CASCADE', 'vendimet_gjobe'),
        _fk('kerkesa_id', 'kerkesat.id', 'CASCADE', 'vendimet_gjobe'),
        _fk('vendim_id', 'vendimet.id', 'SET NULL', 'vendimet_gjobe'),
        _fk('inspektori_id', 'perdoruesit.id', 'SET NULL', 'vendimet_gjobe'),
        _fk('leshuar_nga', 'perdoruesit.id', 'SET NULL', 'vendimet_gjobe'),
        _fk('anuluar_nga', 'perdoruesit.id', 'SET NULL', 'vendimet_gjobe'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_vendimet_gjobe')),
        sa.UniqueConstraint('procesverbal_aktiv', name=op.f('uq_vendimet_gjobe_procesverbal_aktiv')),
        sa.UniqueConstraint('numri_viti', 'numri_rendor', name=op.f('uq_vendimet_gjobe_numri_viti')),
        **TABLE_OPTIONS,
    )
    for column in ('procesverbal_id', 'kerkesa_id', 'vendim_id', 'statusi', 'inspektori_id', 'leshuar_nga',
                   'anuluar_nga'):
        op.create_index(op.f(f'ix_vendimet_gjobe_{column}'), 'vendimet_gjobe', [column])

    op.alter_column('njoftimet', 'lloji', existing_type=sa.Enum(*KINDS), type_=sa.Enum(*KINDS, 'vendim'),
                    existing_nullable=False, nullable=False)


def downgrade() -> None:
    op.execute("DELETE FROM njoftimet WHERE lloji = 'vendim'")
    op.alter_column('njoftimet', 'lloji', existing_type=sa.Enum(*KINDS, 'vendim'), type_=sa.Enum(*KINDS),
                    existing_nullable=False, nullable=False)
    op.drop_table('vendimet_gjobe')
    op.drop_table('shabllonet_vendimit')
