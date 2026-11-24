"""procesverbal refinements: admin-managed deviation reasons, sample types and inspection
types (with an optional source PDF); measures that ask for a date; voluntary team members

Revision ID: 0011
Revises: 0010
Create Date: 2026-11-23 10:00:00

- arsyet_devijimit / llojet_mostrave / llojet_inspektimit: the admin's lists behind the
  procesverbal dropdowns (seeded below). An entry in use is deactivated, never deleted.
- procesverbal_mostrat: the sample types picked for a procesverbal (multi-select).
- masat_shkallezimi: kerkon_date + emri_dates (the label of the date, e.g. "Afati për
  përmirësim") — the procesverbal then asks for that date.
- procesverbalet: lloji_inspektimit_id / devijimi_arsyeja_id replace the old enums (values
  carried over), devijimi_tjeter = the "Tjetër" text, masa_data + masa_emri_dates = the
  measure's date and its label; devijimi_shenim and the free-text mostrat are removed.
- procesverbal_inspektoret.vullnetar: an inspector who took part voluntarily (not on the
  case team).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0011'
down_revision: Union[str, Sequence[str], None] = '0010'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE_OPTIONS = dict(mysql_engine='InnoDB', mysql_charset='utf8mb4', mysql_collate='utf8mb4_unicode_ci')

# (old enum value, seeded name) — the integration tests restore these seeds
DEVIATIONS = [
    ("interesi_publik", "Mbrojtja e interesit publik"),
    ("shendeti_publik", "Mbrojtja e shëndetit publik"),
    ("siguria_publike", "Mbrojtja e sigurisë publike"),
    ("mjedisi", "Mbrojtja e mjedisit"),
]
SAMPLES = ["Mostra produktesh", "Mostra materialesh", "Mostra mallrash", "Mostra substancash", "Dokumentacion",
           "Nuk janë marrë mostra"]
COMPLAINT_TYPE = "Inspektim sipas ankesës/parashtresës"
# (old enum value or None, titulli, pershkrimi)
INSPECTION_TYPES = [
    ("e_rregullt", "Inspektim i planifikuar", "Sipas planit vjetor, bazuar në rrezik (Ligji 08/L-067, neni 22)."),
    (None, "Inspektim i paplanifikuar (ex officio)", "Sipas detyrës zyrtare, kur ka dyshim të bazuar (neni 23)."),
    ("sipas_ankeses", COMPLAINT_TYPE, "I nisur nga ankesa e qytetarit (neni 25)."),
    ("rikontroll", "Riinspektim", "Verifikim i përmbushjes së masave, pas afatit (neni 24)."),
    (None, "Inspektim i përbashkët", "Me institucione të tjera (neni 26)."),
    ("e_jashtezakonshme", "Inspektim i jashtëzakonshëm/urgjent", "Flagrancë ose incident urgjent (neni 27.4)."),
]
OLD_TYPES = ('e_rregullt', 'sipas_ankeses', 'rikontroll', 'e_jashtezakonshme')
OLD_DEVIATIONS = tuple(code for code, _ in DEVIATIONS)


def _fk(table, column, target, ondelete):
    return sa.ForeignKeyConstraint([column], [f'{target}.id'], ondelete=ondelete,
                                   name=op.f(f'fk_{table}_{column}_{target}'))


def upgrade() -> None:
    deviations = op.create_table(
        'arsyet_devijimit',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('emri', sa.String(160), nullable=False),
        sa.Column('aktiv', sa.Boolean(), server_default=sa.text('TRUE'), nullable=False),
        sa.Column('created_at', sa.TIMESTAMP(), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=True),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_arsyet_devijimit')),
        **TABLE_OPTIONS,
    )
    samples = op.create_table(
        'llojet_mostrave',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('emri', sa.String(160), nullable=False),
        sa.Column('aktiv', sa.Boolean(), server_default=sa.text('TRUE'), nullable=False),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_llojet_mostrave')),
        **TABLE_OPTIONS,
    )
    types = op.create_table(
        'llojet_inspektimit',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('titulli', sa.String(160), nullable=False),
        sa.Column('pershkrimi', sa.Text(), nullable=True),
        sa.Column('attachment_id', sa.Integer(), nullable=True),
        sa.Column('aktiv', sa.Boolean(), server_default=sa.text('TRUE'), nullable=False),
        sa.Column('created_at', sa.TIMESTAMP(), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=True),
        _fk('llojet_inspektimit', 'attachment_id', 'attachments', 'SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_llojet_inspektimit')),
        **TABLE_OPTIONS,
    )
    op.create_index(op.f('ix_llojet_inspektimit_attachment_id'), 'llojet_inspektimit', ['attachment_id'])
    op.bulk_insert(deviations, [{"emri": name} for _, name in DEVIATIONS])
    op.bulk_insert(samples, [{"emri": name} for name in SAMPLES])
    op.bulk_insert(types, [{"titulli": t, "pershkrimi": p} for _, t, p in INSPECTION_TYPES])

    op.create_table(
        'procesverbal_mostrat',
        sa.Column('procesverbal_id', sa.Integer(), nullable=False),
        sa.Column('lloji_mostres_id', sa.Integer(), nullable=False),
        _fk('procesverbal_mostrat', 'procesverbal_id', 'procesverbalet', 'CASCADE'),
        _fk('procesverbal_mostrat', 'lloji_mostres_id', 'llojet_mostrave', 'RESTRICT'),
        sa.PrimaryKeyConstraint('procesverbal_id', 'lloji_mostres_id', name=op.f('pk_procesverbal_mostrat')),
        **TABLE_OPTIONS,
    )
    op.create_index(op.f('ix_procesverbal_mostrat_lloji_mostres_id'), 'procesverbal_mostrat', ['lloji_mostres_id'])

    op.add_column('masat_shkallezimi', sa.Column('kerkon_date', sa.Boolean(), server_default=sa.text('FALSE'),
                                                 nullable=False))
    op.add_column('masat_shkallezimi', sa.Column('emri_dates', sa.String(80), nullable=True))
    op.add_column('procesverbal_inspektoret', sa.Column('vullnetar', sa.Boolean(), server_default=sa.text('FALSE'),
                                                        nullable=False))

    op.add_column('procesverbalet', sa.Column('lloji_inspektimit_id', sa.Integer(), nullable=True))
    op.add_column('procesverbalet', sa.Column('devijimi_arsyeja_id', sa.Integer(), nullable=True))
    op.add_column('procesverbalet', sa.Column('devijimi_tjeter', sa.Text(), nullable=True))
    op.add_column('procesverbalet', sa.Column('masa_data', sa.Date(), nullable=True))
    op.add_column('procesverbalet', sa.Column('masa_emri_dates', sa.String(80), nullable=True))
    for column, target in (('lloji_inspektimit_id', 'llojet_inspektimit'), ('devijimi_arsyeja_id', 'arsyet_devijimit')):
        op.create_foreign_key(op.f(f'fk_procesverbalet_{column}_{target}'), 'procesverbalet', target, [column], ['id'],
                              ondelete='RESTRICT')
        op.create_index(op.f(f'ix_procesverbalet_{column}'), 'procesverbalet', [column])

    # the old enum values → the seeded entries
    conn = op.get_bind()
    for code, title, _ in INSPECTION_TYPES:
        if code:
            conn.execute(sa.text("UPDATE procesverbalet p JOIN llojet_inspektimit l ON l.titulli = :t "
                                 "SET p.lloji_inspektimit_id = l.id WHERE p.lloji_inspektimit = :c"),
                         {"t": title, "c": code})
    for code, name in DEVIATIONS:
        conn.execute(sa.text("UPDATE procesverbalet p JOIN arsyet_devijimit a ON a.emri = :n "
                             "SET p.devijimi_arsyeja_id = a.id WHERE p.devijimi_arsyeja = :c"), {"n": name, "c": code})
    for column in ('lloji_inspektimit', 'devijimi_arsyeja', 'devijimi_shenim', 'mostrat'):
        op.drop_column('procesverbalet', column)


def downgrade() -> None:
    op.add_column('procesverbalet', sa.Column('lloji_inspektimit', sa.Enum(*OLD_TYPES), nullable=True))
    op.add_column('procesverbalet', sa.Column('devijimi_arsyeja', sa.Enum(*OLD_DEVIATIONS), nullable=True))
    op.add_column('procesverbalet', sa.Column('devijimi_shenim', sa.Text(), nullable=True))
    op.add_column('procesverbalet', sa.Column('mostrat', sa.Text(), nullable=True))
    conn = op.get_bind()
    for code, title, _ in INSPECTION_TYPES:
        if code:
            conn.execute(sa.text("UPDATE procesverbalet p JOIN llojet_inspektimit l ON l.id = p.lloji_inspektimit_id "
                                 "SET p.lloji_inspektimit = :c WHERE l.titulli = :t"), {"t": title, "c": code})
    for code, name in DEVIATIONS:
        conn.execute(sa.text("UPDATE procesverbalet p JOIN arsyet_devijimit a ON a.id = p.devijimi_arsyeja_id "
                             "SET p.devijimi_arsyeja = :c WHERE a.emri = :n"), {"n": name, "c": code})
    conn.execute(sa.text("UPDATE procesverbalet SET devijimi_shenim = devijimi_tjeter WHERE devijimi_tjeter IS NOT NULL"))
    conn.execute(sa.text(
        "UPDATE procesverbalet p JOIN (SELECT pm.procesverbal_id, GROUP_CONCAT(m.emri ORDER BY m.id SEPARATOR ', ') AS t "
        "FROM procesverbal_mostrat pm JOIN llojet_mostrave m ON m.id = pm.lloji_mostres_id "
        "GROUP BY pm.procesverbal_id) s ON s.procesverbal_id = p.id SET p.mostrat = s.t"))

    # MySQL keeps an index while a foreign key needs it: the foreign keys go first.
    for column, target in (('lloji_inspektimit_id', 'llojet_inspektimit'), ('devijimi_arsyeja_id', 'arsyet_devijimit')):
        op.drop_constraint(op.f(f'fk_procesverbalet_{column}_{target}'), 'procesverbalet', type_='foreignkey')
        op.drop_index(op.f(f'ix_procesverbalet_{column}'), table_name='procesverbalet')
    for column in ('masa_emri_dates', 'masa_data', 'devijimi_tjeter', 'devijimi_arsyeja_id', 'lloji_inspektimit_id'):
        op.drop_column('procesverbalet', column)
    op.drop_column('procesverbal_inspektoret', 'vullnetar')
    op.drop_column('masat_shkallezimi', 'emri_dates')
    op.drop_column('masat_shkallezimi', 'kerkon_date')
    op.drop_table('procesverbal_mostrat')
    op.drop_table('llojet_inspektimit')
    op.drop_table('llojet_mostrave')
    op.drop_table('arsyet_devijimit')
