"""seed kategorite: the one sector "Shërbime Publike" and its 13 subcategories

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-06 22:00:00

Data-only migration, so every database (development, tests) has the same
reference categories. The municipal regulation covers only public services,
so there is one top-level sector; its children are the fields of the
regulation, used by the AI categorization (kerkesat.kategori_id).
The texts are frozen here on purpose; the AI prompt keeps its own copy in
app/ai/prompt.py, which can be tuned without a migration.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0003'
down_revision: Union[str, Sequence[str], None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SECTOR = ('Shërbime Publike', 'Sektori i vetëm: shërbimet publike sipas rregullores komunale')

SUBCATEGORIES = [
    ('Ujë & Kanalizim', 'Furnizimi me ujë, rrjedhje, ujëmatës, puseta, kanalizim dhe ujëra të zeza'),
    ('Mbeturina & Pastërti', 'Hedhje mbeturinash, kontejnerë e shporta, deponi të paligjshme, pastërtia publike'),
    ('Rrugë & Trotuar / Gërmime', 'Dëmtime të rrugëve e trotuareve, gropa, gërmime pa leje, materiale në trotuar'),
    ('Gjelbërim & Parqe', 'Pemë, bar, lule, parqe, ulëse dhe sipërfaqe të gjelbra publike'),
    ('Kafshë & Qarkullim', 'Kafshë në hapësira publike, kullotje, kafshë të ngordhura, plehu i kafshëve'),
    ('Parkim', 'Automjete të parkuara në trotuar, në gjelbërim ose në vende të ndaluara'),
    ('Transport publik', 'Stacione dhe vendqëndrime të autobusëve, hapësirat e trafikut publik'),
    ('Reklama & Dekor', 'Reklama, tabela e mbishkrime pa leje, postera, fasada dhe vitrina'),
    ('Varreza', 'Mirëmbajtja, pastërtia dhe rendi në varreza'),
    ('Ngrohje qendrore', 'Ngrohja qendrore: sezoni, temperatura, rrjeti termik'),
    ('Ndriçim publik', 'Ndriçimi i rrugëve, llamba të djegura, shtylla e instalime të ndriçimit'),
    ('Tregje', 'Tregjet: pastërtia, rendi, tezgat, shitja jashtë hapësirës së caktuar'),
    ('Të tjera', 'Raste të tjera të shërbimeve publike që nuk hyjnë në kategoritë e mësipërme'),
]

kategorite = sa.table(
    'kategorite',
    sa.column('id', sa.Integer),
    sa.column('emri', sa.String),
    sa.column('parent_id', sa.Integer),
    sa.column('pershkrimi', sa.String),
)


def upgrade() -> None:
    """Insert the sector, then its children (in this order)."""
    conn = op.get_bind()
    conn.execute(kategorite.insert().values(emri=SECTOR[0], parent_id=None, pershkrimi=SECTOR[1]))
    sector_id = conn.execute(
        sa.select(kategorite.c.id).where(kategorite.c.emri == SECTOR[0], kategorite.c.parent_id.is_(None))
    ).scalar_one()
    for name, description in SUBCATEGORIES:
        conn.execute(kategorite.insert().values(emri=name, parent_id=sector_id, pershkrimi=description))


def downgrade() -> None:
    """Remove exactly the seeded rows (children first)."""
    conn = op.get_bind()
    sector_id = conn.execute(
        sa.select(kategorite.c.id).where(kategorite.c.emri == SECTOR[0], kategorite.c.parent_id.is_(None))
    ).scalar()
    if sector_id is None:
        return
    names = [name for name, _ in SUBCATEGORIES]
    conn.execute(kategorite.delete().where(kategorite.c.parent_id == sector_id, kategorite.c.emri.in_(names)))
    conn.execute(kategorite.delete().where(kategorite.c.id == sector_id))
