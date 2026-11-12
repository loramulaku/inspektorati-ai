"""case cancellation: status 'anuluar', who/why/when, an inspector's pending request;
notification codes

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-11 10:00:00

- kerkesat: status 'anuluar' + arsyeja_anulimit, anuluar_nga, anuluar_at (the
  director's cancellation) and anulim_kerkuar_nga / _arsyeja / _at (an
  inspector's request, waiting for the director).
- njoftimet: lloji 'anulim'; kodi = a stable code the frontend translates
  (existing rows are filled from their type / text); shenim = a free-text note
  shown as written (e.g. why a cancellation request was refused).
The downgrade maps 'anuluar' to 'mbyllur' (the closest old status) and
'anulim' notifications to 'mesazh'.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql


# revision identifiers, used by Alembic.
revision: str = '0006'
down_revision: Union[str, Sequence[str], None] = '0005'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

STATUSES = [
    'e_re', 'kategorizuar', 'per_caktim', 'caktuar', 'ne_terren', 'procesverbal', 'vendim_propozuar',
    'vendim_miratuar', 'mase_aktive', 'riinspektim', 'mbyllur', 'ankese',
]
WITH_CANCELLED = STATUSES + ['anuluar']
NOTE_TYPES = ['caktim', 'afat', 'ndryshim_statusi', 'aprovim', 'ankese', 'mesazh']
WITH_CANCELLATION = NOTE_TYPES + ['anulim']
USER_FKS = ['anuluar_nga', 'anulim_kerkuar_nga']


def upgrade() -> None:
    op.alter_column('kerkesat', 'status', existing_type=sa.Enum(*STATUSES), type_=sa.Enum(*WITH_CANCELLED),
                    existing_nullable=False, existing_server_default='e_re')
    op.add_column('kerkesat', sa.Column('arsyeja_anulimit', sa.Text(), nullable=True))
    op.add_column('kerkesat', sa.Column('anuluar_nga', sa.Integer(), nullable=True))
    op.add_column('kerkesat', sa.Column('anuluar_at', mysql.DATETIME(fsp=6), nullable=True))
    op.add_column('kerkesat', sa.Column('anulim_kerkuar_nga', sa.Integer(), nullable=True))
    op.add_column('kerkesat', sa.Column('anulim_kerkuar_arsyeja', sa.Text(), nullable=True))
    op.add_column('kerkesat', sa.Column('anulim_kerkuar_at', mysql.DATETIME(fsp=6), nullable=True))
    for column in USER_FKS:
        op.create_foreign_key(op.f(f'fk_kerkesat_{column}_perdoruesit'), 'kerkesat', 'perdoruesit',
                              [column], ['id'], ondelete='SET NULL')
        op.create_index(op.f(f'ix_kerkesat_{column}'), 'kerkesat', [column], unique=False)

    op.alter_column('njoftimet', 'lloji', existing_type=sa.Enum(*NOTE_TYPES), type_=sa.Enum(*WITH_CANCELLATION),
                    existing_nullable=False)
    op.add_column('njoftimet', sa.Column('kodi', sa.String(length=40), nullable=True))
    op.add_column('njoftimet', sa.Column('shenim', sa.Text(), nullable=True))
    op.execute("UPDATE njoftimet SET kodi = 'kerkesa_caktuar' WHERE lloji = 'caktim'")
    op.execute("UPDATE njoftimet SET kodi = 'pa_inspektor' WHERE lloji = 'mesazh' "
               "AND teksti LIKE '%pret caktim, por asnjë inspektor%'")


def downgrade() -> None:
    op.execute("UPDATE njoftimet SET lloji = 'mesazh' WHERE lloji = 'anulim'")
    op.drop_column('njoftimet', 'shenim')
    op.drop_column('njoftimet', 'kodi')
    op.alter_column('njoftimet', 'lloji', existing_type=sa.Enum(*WITH_CANCELLATION), type_=sa.Enum(*NOTE_TYPES),
                    existing_nullable=False)

    op.execute("UPDATE kerkesat SET status = 'mbyllur' WHERE status = 'anuluar'")
    # MySQL keeps an index while a foreign key needs it: the foreign key goes first.
    for column in USER_FKS:
        op.drop_constraint(op.f(f'fk_kerkesat_{column}_perdoruesit'), 'kerkesat', type_='foreignkey')
        op.drop_index(op.f(f'ix_kerkesat_{column}'), table_name='kerkesat')
    for column in ('anulim_kerkuar_at', 'anulim_kerkuar_arsyeja', 'anulim_kerkuar_nga',
                   'anuluar_at', 'anuluar_nga', 'arsyeja_anulimit'):
        op.drop_column('kerkesat', column)
    op.alter_column('kerkesat', 'status', existing_type=sa.Enum(*WITH_CANCELLED), type_=sa.Enum(*STATUSES),
                    existing_nullable=False, existing_server_default='e_re')
