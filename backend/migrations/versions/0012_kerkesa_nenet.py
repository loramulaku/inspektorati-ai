"""the legal articles confirmed on the request (human-in-the-loop); the procesverbal's penalty
and AI-article fields removed

Revision ID: 0012
Revises: 0011
Create Date: 2026-11-23 18:00:00

- kerkesa_nenet: the catalog articles (backend/data/shp_catalog.json, by nr) the inspector
  confirmed for a request, with who confirmed and when; neni + shkelja are a snapshot of the
  catalog row. One or more per request.
- procesverbalet: vendimi_gjoba, vendimi_duhet_verifikuar (the penalty), vendimi_neni and
  vendimi_nr_katalogut (the AI-suggested article) are dropped: the procesverbal shows the
  articles confirmed on the request. An article an existing procesverbal already had is copied
  to kerkesa_nenet first (confirmed by the procesverbal's author).
"""
import json
from datetime import datetime
from pathlib import Path
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0012'
down_revision: Union[str, Sequence[str], None] = '0011'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE_OPTIONS = dict(mysql_engine='InnoDB', mysql_charset='utf8mb4', mysql_collate='utf8mb4_unicode_ci')
CATALOG = Path(__file__).resolve().parents[2] / 'data' / 'shp_catalog.json'


def _catalog():
    return {row['nr']: row for row in json.loads(CATALOG.read_text(encoding='utf-8'))}


def upgrade() -> None:
    op.create_table(
        'kerkesa_nenet',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('kerkesa_id', sa.Integer(), nullable=False),
        sa.Column('nr_katalogut', sa.Integer(), nullable=False),
        sa.Column('neni', sa.String(255), nullable=False),
        sa.Column('shkelja', sa.Text(), nullable=True),
        sa.Column('konfirmuar_nga', sa.Integer(), nullable=True),
        sa.Column('konfirmuar_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['kerkesa_id'], ['kerkesat.id'], ondelete='CASCADE',
                                name=op.f('fk_kerkesa_nenet_kerkesa_id_kerkesat')),
        sa.ForeignKeyConstraint(['konfirmuar_nga'], ['perdoruesit.id'], ondelete='SET NULL',
                                name=op.f('fk_kerkesa_nenet_konfirmuar_nga_perdoruesit')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_kerkesa_nenet')),
        sa.UniqueConstraint('kerkesa_id', 'nr_katalogut', name=op.f('uq_kerkesa_nenet_kerkesa_id')),
        **TABLE_OPTIONS,
    )
    op.create_index(op.f('ix_kerkesa_nenet_konfirmuar_nga'), 'kerkesa_nenet', ['konfirmuar_nga'])

    # an article an existing procesverbal already had: kept, as confirmed by the procesverbal's author
    conn = op.get_bind()
    rows = conn.execute(sa.text(
        "SELECT kerkesa_id, vendimi_nr_katalogut, vendimi_neni, inspektori_id, COALESCE(updated_at, created_at) "
        "FROM procesverbalet WHERE vendimi_nr_katalogut IS NOT NULL")).all()
    if rows:
        catalog = _catalog()
        for kerkesa_id, nr, neni, author, when in rows:
            row = catalog.get(nr, {})
            conn.execute(sa.text(
                "INSERT INTO kerkesa_nenet (kerkesa_id, nr_katalogut, neni, shkelja, konfirmuar_nga, konfirmuar_at) "
                "VALUES (:k, :nr, :neni, :shkelja, :by, :at)"),
                {"k": kerkesa_id, "nr": nr, "neni": (row.get('neni') or neni or f"Nr. {nr}")[:255],
                 "shkelja": row.get('shkelja'), "by": author, "at": when or datetime.now()})
    for column in ('vendimi_gjoba', 'vendimi_duhet_verifikuar', 'vendimi_neni', 'vendimi_nr_katalogut'):
        op.drop_column('procesverbalet', column)


def downgrade() -> None:
    op.add_column('procesverbalet', sa.Column('vendimi_nr_katalogut', sa.Integer(), nullable=True))
    op.add_column('procesverbalet', sa.Column('vendimi_neni', sa.String(255), nullable=True))
    op.add_column('procesverbalet', sa.Column('vendimi_gjoba', sa.String(255), nullable=True))
    op.add_column('procesverbalet', sa.Column('vendimi_duhet_verifikuar', sa.Boolean(),
                                              server_default=sa.text('FALSE'), nullable=False))
    # the request's first confirmed article goes back into the procesverbal
    op.execute(
        "UPDATE procesverbalet p JOIN (SELECT n.kerkesa_id, n.nr_katalogut, n.neni FROM kerkesa_nenet n "
        "JOIN (SELECT kerkesa_id, MIN(id) AS first_id FROM kerkesa_nenet GROUP BY kerkesa_id) f "
        "ON f.first_id = n.id) a ON a.kerkesa_id = p.kerkesa_id "
        "SET p.vendimi_nr_katalogut = a.nr_katalogut, p.vendimi_neni = a.neni"
    )
    op.drop_table('kerkesa_nenet')
