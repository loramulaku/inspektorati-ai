"""procesverbal (inspection minutes): all fields of the official template, its acting
inspectors and legal bases; the 4 standard measures

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-13 11:00:00

- procesverbalet: the old placeholder columns (never used by any code) are replaced
  by the fields of the Vushtrri two-page template. One procesverbal per kërkesë
  (UNIQUE kerkesa_id). status: draft (open, autosaved, may span days) ->
  perfunduar (confirmed, read-only, PDF generated). inspektori_id = the inspector
  who created the draft.
- procesverbal_inspektoret: the inspectors who actually carried out the inspection
  (a snapshot: defaulted from the case team, editable), with the card number and
  contact printed on the form.
- procesverbal_bazat: the legal bases picked for the procesverbal (many-to-many).
- masat_shkallezimi: the 4 standard measures of "Shërbime Publike" (the same
  escalation steps the inspector chooses when categorizing).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql


# revision identifiers, used by Alembic.
revision: str = '0008'
down_revision: Union[str, Sequence[str], None] = '0007'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE_OPTIONS = dict(mysql_engine='InnoDB', mysql_charset='utf8mb4', mysql_collate='utf8mb4_unicode_ci')
SECTOR = 'Shërbime Publike'
MEASURES = [
    (1, 'Vërejtje', 'Vërejtje me shkrim për mënjanimin e parregullsisë'),
    (2, 'Afat', 'Urdhër për mënjanimin e parregullsisë brenda afatit të caktuar'),
    (3, 'Riinspektim', 'Riinspektim pas skadimit të afatit'),
    (4, 'Gjobë', 'Gjobë sipas dispozitës ndëshkuese të rregullores'),
]


def _old_columns():
    return [
        sa.Column('subjekt_emri_sakte', sa.String(length=160), nullable=True),
        sa.Column('nui_sakte', sa.String(length=20), nullable=True),
        sa.Column('adresa_sakte', sa.String(length=255), nullable=True),
        sa.Column('gjendja_konstatuar', sa.Text(), nullable=True),
        sa.Column('permasat', sa.String(length=120), nullable=True),
        sa.Column('konstatimi', sa.Enum('shkelje', 'pa_shkelje'), nullable=True),
        sa.Column('data_inspektimit', sa.DateTime(), nullable=True),
        sa.Column('konfirmuar', sa.Boolean(), server_default=sa.text('FALSE'), nullable=False),
    ]


def _new_columns():
    return [
        sa.Column('numri_serik', sa.String(length=20), nullable=False),
        sa.Column('numri_references', sa.String(length=60), nullable=True),
        sa.Column('status', sa.Enum('draft', 'perfunduar'), server_default='draft', nullable=False),
        sa.Column('data_fillimit', sa.Date(), nullable=True),
        sa.Column('ora_fillimit', sa.Time(), nullable=True),
        sa.Column('subjekti', sa.String(length=160), nullable=True),
        sa.Column('udhehequr_nga', sa.String(length=160), nullable=True),
        sa.Column('adresa', sa.String(length=255), nullable=True),
        sa.Column('lloji_inspektimit',
                  sa.Enum('e_rregullt', 'sipas_ankeses', 'rikontroll', 'e_jashtezakonshme'), nullable=True),
        sa.Column('me_miratim', sa.Boolean(), server_default=sa.text('TRUE'), nullable=False),
        sa.Column('arsyeja_pa_miratim', sa.Text(), nullable=True),
        sa.Column('pranimi_refuzuar', sa.Boolean(), server_default=sa.text('FALSE'), nullable=False),
        sa.Column('munguar_perfaqesuesi', sa.Boolean(), server_default=sa.text('FALSE'), nullable=False),
        sa.Column('miratimi_fizikisht', sa.Boolean(), server_default=sa.text('FALSE'), nullable=False),
        sa.Column('devijimi_arsyeja',
                  sa.Enum('interesi_publik', 'shendeti_publik', 'siguria_publike', 'mjedisi'), nullable=True),
        sa.Column('devijimi_shenim', sa.Text(), nullable=True),
        sa.Column('objekti_inspektuar', sa.Text(), nullable=True),
        sa.Column('mostrat', sa.Text(), nullable=True),
        sa.Column('gjetjet', sa.Text(), nullable=True),
        sa.Column('pretendimet_subjektit', sa.Text(), nullable=True),
        sa.Column('verejtjet_subjektit', sa.Text(), nullable=True),
        sa.Column('masa_id', sa.Integer(), nullable=True),
        sa.Column('vendimi_detaje', sa.Text(), nullable=True),
        sa.Column('vendimi_nr_katalogut', sa.Integer(), nullable=True),
        sa.Column('vendimi_neni', sa.String(length=255), nullable=True),
        sa.Column('vendimi_gjoba', sa.String(length=255), nullable=True),
        sa.Column('vendimi_duhet_verifikuar', sa.Boolean(), server_default=sa.text('FALSE'), nullable=False),
        sa.Column('data_perfundimit', sa.Date(), nullable=True),
        sa.Column('ora_perfundimit', sa.Time(), nullable=True),
        sa.Column('ai_sugjerime', sa.JSON(), nullable=True),
        sa.Column('perfunduar_nga', sa.Integer(), nullable=True),
        sa.Column('perfunduar_at', mysql.DATETIME(fsp=6), nullable=True),
        sa.Column('updated_at', sa.TIMESTAMP(),
                  server_default=sa.text('CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP'), nullable=True),
    ]


def _fk(table, column, target, ondelete):
    return sa.ForeignKeyConstraint([column], [f'{target}.id'], name=op.f(f'fk_{table}_{column}_{target}'),
                                   ondelete=ondelete)


def upgrade() -> None:
    for column in _old_columns():
        op.drop_column('procesverbalet', column.name)
    for column in _new_columns():
        op.add_column('procesverbalet', column)
    op.create_unique_constraint(op.f('uq_procesverbalet_numri_serik'), 'procesverbalet', ['numri_serik'])
    op.create_unique_constraint(op.f('uq_procesverbalet_kerkesa_id'), 'procesverbalet', ['kerkesa_id'])
    for column, target, ondelete in (('masa_id', 'masat_shkallezimi', 'SET NULL'),
                                     ('perfunduar_nga', 'perdoruesit', 'SET NULL')):
        op.create_foreign_key(op.f(f'fk_procesverbalet_{column}_{target}'), 'procesverbalet', target,
                              [column], ['id'], ondelete=ondelete)
        op.create_index(op.f(f'ix_procesverbalet_{column}'), 'procesverbalet', [column])

    op.create_table(
        'procesverbal_inspektoret',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('procesverbal_id', sa.Integer(), nullable=False),
        sa.Column('inspektori_id', sa.Integer(), nullable=True),
        sa.Column('emri_plote', sa.String(length=160), nullable=False),
        sa.Column('nr_karteles', sa.String(length=40), nullable=True),
        sa.Column('email', sa.String(length=120), nullable=True),
        sa.Column('telefoni', sa.String(length=30), nullable=True),
        sa.Column('renditja', sa.Integer(), server_default=sa.text('0'), nullable=False),
        _fk('procesverbal_inspektoret', 'procesverbal_id', 'procesverbalet', 'CASCADE'),
        _fk('procesverbal_inspektoret', 'inspektori_id', 'perdoruesit', 'SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_procesverbal_inspektoret')),
        **TABLE_OPTIONS,
    )
    op.create_index(op.f('ix_procesverbal_inspektoret_procesverbal_id'), 'procesverbal_inspektoret',
                    ['procesverbal_id'])
    op.create_index(op.f('ix_procesverbal_inspektoret_inspektori_id'), 'procesverbal_inspektoret',
                    ['inspektori_id'])

    op.create_table(
        'procesverbal_bazat',
        sa.Column('procesverbal_id', sa.Integer(), nullable=False),
        sa.Column('baza_id', sa.Integer(), nullable=False),
        _fk('procesverbal_bazat', 'procesverbal_id', 'procesverbalet', 'CASCADE'),
        _fk('procesverbal_bazat', 'baza_id', 'bazat_ligjore', 'RESTRICT'),
        sa.PrimaryKeyConstraint('procesverbal_id', 'baza_id', name=op.f('pk_procesverbal_bazat')),
        **TABLE_OPTIONS,
    )
    op.create_index(op.f('ix_procesverbal_bazat_baza_id'), 'procesverbal_bazat', ['baza_id'])

    conn = op.get_bind()
    sector_id = conn.execute(sa.text("SELECT id FROM kategorite WHERE emri = :e AND parent_id IS NULL"),
                             {"e": SECTOR}).scalar()
    if sector_id is not None:
        for rendi, emri, pershkrimi in MEASURES:
            conn.execute(sa.text("INSERT INTO masat_shkallezimi (kategori_id, rendi, emri, pershkrimi) "
                                 "VALUES (:k, :r, :e, :p)"), {"k": sector_id, "r": rendi, "e": emri, "p": pershkrimi})


def downgrade() -> None:
    conn = op.get_bind()
    for rendi, emri, _ in MEASURES:
        conn.execute(sa.text("DELETE FROM masat_shkallezimi WHERE rendi = :r AND emri = :e"), {"r": rendi, "e": emri})
    op.drop_table('procesverbal_bazat')
    op.drop_table('procesverbal_inspektoret')
    # MySQL keeps an index while a foreign key needs it: the foreign key goes first.
    for column, target in (('masa_id', 'masat_shkallezimi'), ('perfunduar_nga', 'perdoruesit')):
        op.drop_constraint(op.f(f'fk_procesverbalet_{column}_{target}'), 'procesverbalet', type_='foreignkey')
        op.drop_index(op.f(f'ix_procesverbalet_{column}'), table_name='procesverbalet')
    op.drop_constraint(op.f('uq_procesverbalet_kerkesa_id'), 'procesverbalet', type_='unique')
    op.drop_constraint(op.f('uq_procesverbalet_numri_serik'), 'procesverbalet', type_='unique')
    for column in reversed(_new_columns()):
        op.drop_column('procesverbalet', column.name)
    for column in _old_columns():
        op.add_column('procesverbalet', column)
