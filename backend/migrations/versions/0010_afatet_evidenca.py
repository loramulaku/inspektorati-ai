"""legal deadlines: submission types, deadline + decision fields on kerkesat and ankesat

Revision ID: 0010
Revises: 0009
Create Date: 2026-11-22 10:00:00

- llojet_parashtreses: the submission types and their legal deadline in days
  (LPPA, Law 05/L-031: Art. 98 special law / 45 days general; Art. 127 appeal
  30 days). parazgjedhur_per = the type new kërkesa / ankesa get by default.
- kerkesat AND ankesat: protocol number, type, deadline days (editable per case),
  start date, decision (end date, result, document reference, deciding officer)
  and the one-time extension (Art. 99).
- njoftimet.parametrat: values for a translated notification text (the
  director's daily deadline summary).
Existing kerkesat get the default type of their lloji, its days and
data_fillimit = the day they were created.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0010'
down_revision: Union[str, Sequence[str], None] = '0009'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE_OPTIONS = dict(mysql_engine='InnoDB', mysql_charset='utf8mb4', mysql_collate='utf8mb4_unicode_ci')
RESULTS = ('ne_proces', 'miratuar', 'refuzuar', 'hedhur_poshte', 'pezulluar')
SPECIAL_LAW = ("Afat i caktuar me ligj të veçantë (LPPA, Ligji Nr. 05/L-031, Neni 98.1) — "
               "shënoni ligjin e veçantë.")
# (emri, afati_dite, baza_ligjore, parazgjedhur_per); the integration tests restore this seed
SEED = [
    ("Afat 7 ditë", 7, SPECIAL_LAW, None),
    ("Afat 10 ditë", 10, SPECIAL_LAW, None),
    ("Afat 15 ditë", 15, SPECIAL_LAW, None),
    ("Afat 30 ditë", 30, SPECIAL_LAW, None),
    ("Afat i përgjithshëm (45 ditë)", 45,
     "LPPA (Ligji Nr. 05/L-031), Neni 98.2 — afati i përgjithshëm kur ligji i veçantë nuk cakton afat tjetër.",
     "kerkese"),
    ("Afat 60 ditë", 60, SPECIAL_LAW, None),
    ("Ankesë (30 ditë)", 30, "LPPA (Ligji Nr. 05/L-031), Neni 127 — ankesa paraqitet brenda 30 ditëve.", "ankese"),
]
CASE_TABLES = ('kerkesat', 'ankesat')


def upgrade() -> None:
    types = op.create_table(
        'llojet_parashtreses',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('emri', sa.String(120), nullable=False),
        sa.Column('afati_dite', sa.Integer(), nullable=False),
        sa.Column('baza_ligjore', sa.Text(), nullable=True),
        sa.Column('aktiv', sa.Boolean(), server_default=sa.text('TRUE'), nullable=False),
        sa.Column('parazgjedhur_per', sa.Enum('kerkese', 'ankese'), nullable=True),
        sa.Column('created_at', sa.TIMESTAMP(), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=True),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_llojet_parashtreses')),
        sa.UniqueConstraint('parazgjedhur_per', name=op.f('uq_llojet_parashtreses_parazgjedhur_per')),
        **TABLE_OPTIONS,
    )
    op.bulk_insert(types, [dict(emri=e, afati_dite=d, baza_ligjore=b, parazgjedhur_per=p) for e, d, b, p in SEED])

    for table in CASE_TABLES:
        op.add_column(table, sa.Column('numri_protokollit', sa.String(40), nullable=True))
        op.add_column(table, sa.Column('lloji_parashtreses_id', sa.Integer(), nullable=True))
        op.add_column(table, sa.Column('afati_dite', sa.Integer(), nullable=True))
        op.add_column(table, sa.Column('data_fillimit', sa.Date(), nullable=True))
        op.add_column(table, sa.Column('data_perfundimit', sa.Date(), nullable=True))
        op.add_column(table, sa.Column('rezultati', sa.Enum(*RESULTS), server_default='ne_proces', nullable=False))
        op.add_column(table, sa.Column('afat_shtyrje_data', sa.Date(), nullable=True))
        op.add_column(table, sa.Column('afat_shtyrje_arsye', sa.Text(), nullable=True))
        op.add_column(table, sa.Column('numri_references_dokumentit', sa.String(60), nullable=True))
        op.add_column(table, sa.Column('zyrtari_vendosi_id', sa.Integer(), nullable=True))
        op.create_unique_constraint(op.f(f'uq_{table}_numri_protokollit'), table, ['numri_protokollit'])
        op.create_foreign_key(op.f(f'fk_{table}_lloji_parashtreses_id_llojet_parashtreses'), table,
                              'llojet_parashtreses', ['lloji_parashtreses_id'], ['id'], ondelete='SET NULL')
        op.create_foreign_key(op.f(f'fk_{table}_zyrtari_vendosi_id_perdoruesit'), table, 'perdoruesit',
                              ['zyrtari_vendosi_id'], ['id'], ondelete='SET NULL')
        op.create_index(op.f(f'ix_{table}_lloji_parashtreses_id'), table, ['lloji_parashtreses_id'])
        op.create_index(op.f(f'ix_{table}_zyrtari_vendosi_id'), table, ['zyrtari_vendosi_id'])

    op.add_column('njoftimet', sa.Column('parametrat', sa.JSON(), nullable=True))

    # existing cases: the default type of their lloji, its days, the day they were created
    op.execute(
        "UPDATE kerkesat k JOIN llojet_parashtreses l ON l.parazgjedhur_per = k.lloji "
        "SET k.lloji_parashtreses_id = l.id, k.afati_dite = l.afati_dite, k.data_fillimit = DATE(k.created_at)"
    )
    op.execute(
        "UPDATE ankesat a JOIN llojet_parashtreses l ON l.parazgjedhur_per = 'ankese' "
        "SET a.lloji_parashtreses_id = l.id, a.afati_dite = l.afati_dite, a.data_fillimit = DATE(a.created_at)"
    )


def downgrade() -> None:
    op.drop_column('njoftimet', 'parametrat')
    for table in CASE_TABLES:
        # MySQL keeps an index while a foreign key needs it: the foreign keys go first.
        op.drop_constraint(op.f(f'fk_{table}_lloji_parashtreses_id_llojet_parashtreses'), table, type_='foreignkey')
        op.drop_constraint(op.f(f'fk_{table}_zyrtari_vendosi_id_perdoruesit'), table, type_='foreignkey')
        op.drop_index(op.f(f'ix_{table}_lloji_parashtreses_id'), table_name=table)
        op.drop_index(op.f(f'ix_{table}_zyrtari_vendosi_id'), table_name=table)
        op.drop_constraint(op.f(f'uq_{table}_numri_protokollit'), table, type_='unique')
        for column in ('zyrtari_vendosi_id', 'numri_references_dokumentit', 'afat_shtyrje_arsye', 'afat_shtyrje_data',
                       'rezultati', 'data_perfundimit', 'data_fillimit', 'afati_dite', 'lloji_parashtreses_id',
                       'numri_protokollit'):
            op.drop_column(table, column)
    op.drop_table('llojet_parashtreses')
