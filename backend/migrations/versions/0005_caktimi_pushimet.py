"""case assignment: job titles, leave, kerkesat.caktuar_at and status 'per_caktim'

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-10 10:00:00

- titujt_pozites: job titles, each mapped to a category (kategori_id). Kept so
  per-category routing can be switched on later; for now the one seeded title
  maps to "Shërbime Publike". perdoruesit.titull_id points to it; existing
  inspectors get the seeded title.
- pushimet: an inspector's leave (start, expected return, actual return,
  on time or not). An inspector on leave is not proposed for assignment.
- kerkesat.caktuar_at (caktuar_nga already exists) and the new status
  'per_caktim': the complaint waits for the director to assign it.
  Existing complaints that were categorized but not assigned to anyone
  ('kategorizuar', or 'caktuar' with no inspector) become 'per_caktim'.
  The downgrade maps 'per_caktim' back to 'kategorizuar'.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql


# revision identifiers, used by Alembic.
revision: str = '0005'
down_revision: Union[str, Sequence[str], None] = '0004'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE_OPTIONS = dict(mysql_engine='InnoDB', mysql_charset='utf8mb4', mysql_collate='utf8mb4_unicode_ci')

SECTOR = 'Shërbime Publike'
TITLE = ('Inspektor i Shërbimeve Publike', 'Inspektor komunal për shërbimet publike sipas rregullores')

STATUSES = [
    'e_re', 'kategorizuar', 'caktuar', 'ne_terren', 'procesverbal', 'vendim_propozuar',
    'vendim_miratuar', 'mase_aktive', 'riinspektim', 'mbyllur', 'ankese',
]
WITH_QUEUE = STATUSES[:2] + ['per_caktim'] + STATUSES[2:]


def _status_enum(values):
    return sa.Enum(*values)


def upgrade() -> None:
    op.create_table(
        'titujt_pozites',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('emri', sa.String(length=120), nullable=False),
        sa.Column('kategori_id', sa.Integer(), nullable=True),
        sa.Column('pershkrimi', sa.String(length=255), nullable=True),
        sa.Column('created_at', sa.TIMESTAMP(), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=True),
        sa.ForeignKeyConstraint(['kategori_id'], ['kategorite.id'],
                                name=op.f('fk_titujt_pozites_kategori_id_kategorite'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_titujt_pozites')),
        **TABLE_OPTIONS,
    )
    op.create_index(op.f('ix_titujt_pozites_kategori_id'), 'titujt_pozites', ['kategori_id'], unique=False)

    op.add_column('perdoruesit', sa.Column('titull_id', sa.Integer(), nullable=True))
    op.create_foreign_key(op.f('fk_perdoruesit_titull_id_titujt_pozites'), 'perdoruesit', 'titujt_pozites',
                          ['titull_id'], ['id'], ondelete='SET NULL')
    op.create_index(op.f('ix_perdoruesit_titull_id'), 'perdoruesit', ['titull_id'], unique=False)

    op.create_table(
        'pushimet',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('inspektori_id', sa.Integer(), nullable=False),
        sa.Column('lloji', sa.Enum('vjetor', 'mjekesor', 'tjeter'), nullable=False),
        sa.Column('data_fillimit', sa.Date(), nullable=False),
        sa.Column('data_parashikuar_kthimit', sa.Date(), nullable=False),
        sa.Column('data_reale_kthimit', sa.Date(), nullable=True),
        sa.Column('ne_kohe', sa.Boolean(), nullable=True),
        sa.Column('verejtje', sa.Text(), nullable=True),
        sa.Column('krijuar_nga', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.TIMESTAMP(), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=True),
        sa.ForeignKeyConstraint(['inspektori_id'], ['perdoruesit.id'],
                                name=op.f('fk_pushimet_inspektori_id_perdoruesit'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['krijuar_nga'], ['perdoruesit.id'],
                                name=op.f('fk_pushimet_krijuar_nga_perdoruesit'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_pushimet')),
        **TABLE_OPTIONS,
    )
    op.create_index(op.f('ix_pushimet_inspektori_id'), 'pushimet', ['inspektori_id'], unique=False)
    op.create_index(op.f('ix_pushimet_krijuar_nga'), 'pushimet', ['krijuar_nga'], unique=False)

    # microseconds: the rotation orders assignments by this time
    op.add_column('kerkesat', sa.Column('caktuar_at', mysql.DATETIME(fsp=6), nullable=True))
    op.alter_column('kerkesat', 'status', existing_type=_status_enum(STATUSES), type_=_status_enum(WITH_QUEUE),
                    existing_nullable=False, existing_server_default='e_re')

    conn = op.get_bind()
    conn.execute(sa.text("UPDATE kerkesat SET status = 'per_caktim' "
                         "WHERE status = 'kategorizuar' OR (status = 'caktuar' AND inspektori_id IS NULL)"))
    sector_id = conn.execute(sa.text("SELECT id FROM kategorite WHERE emri = :emri AND parent_id IS NULL"),
                             {"emri": SECTOR}).scalar()
    conn.execute(sa.text("INSERT INTO titujt_pozites (emri, kategori_id, pershkrimi) VALUES (:e, :k, :p)"),
                 {"e": TITLE[0], "k": sector_id, "p": TITLE[1]})
    title_id = conn.execute(sa.text("SELECT id FROM titujt_pozites WHERE emri = :e"), {"e": TITLE[0]}).scalar()
    conn.execute(sa.text("UPDATE perdoruesit SET titull_id = :t WHERE role = 'inspektor'"), {"t": title_id})


def downgrade() -> None:
    op.execute("UPDATE kerkesat SET status = 'kategorizuar' WHERE status = 'per_caktim'")
    op.alter_column('kerkesat', 'status', existing_type=_status_enum(WITH_QUEUE), type_=_status_enum(STATUSES),
                    existing_nullable=False, existing_server_default='e_re')
    op.drop_column('kerkesat', 'caktuar_at')

    # MySQL keeps an index while a foreign key needs it: drop the tables (with their
    # indexes) and the foreign key before its index.
    op.drop_table('pushimet')
    op.drop_constraint(op.f('fk_perdoruesit_titull_id_titujt_pozites'), 'perdoruesit', type_='foreignkey')
    op.drop_index(op.f('ix_perdoruesit_titull_id'), table_name='perdoruesit')
    op.drop_column('perdoruesit', 'titull_id')
    op.drop_table('titujt_pozites')
