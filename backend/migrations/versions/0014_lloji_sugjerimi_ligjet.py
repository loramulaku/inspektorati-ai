"""the AI's submission-type suggestion confirmed by an officer; the legal knowledge base

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-02 10:00:00

- llojet_parashtreses.pershkrimi: what each type is (the AI reads it to classify; the admin
  edits it). The seeded types get a description; the information-request type is added
  (Ligji 06/L-081, 7 days — to verify from the official text; the admin may edit it).
- kerkesa_ai.lloji_propozuar_id + besueshmeria_llojit: the type the AI suggests and how sure
  it is. Only a suggestion: the case's type / deadline change only when an officer confirms.
- kerkesat.lloji_konfirmuar_nga + lloji_konfirmuar_at: who confirmed the type / deadline and
  when (NULL = still the provisional default from the citizen's own choice).
- dokumentet_ligjore.numri (e.g. "05/L-031") and nenet_ligjore.tekst_zyrtar (true = the exact
  official wording, false = a faithful summary): the legal knowledge base.
Downgrade: the columns are dropped and the added type is deleted (a case using it loses its
type: the foreign key sets it to NULL).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0014'
down_revision: Union[str, Sequence[str], None] = '0013'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _special(days):
    return (f"Lëndë me afat {days} ditë të caktuar nga një ligj i veçantë. Zgjidhet vetëm kur ligji i "
            "veçantë përkatës e cakton këtë afat; afatin dhe ligjin konfirmojini me zyrtaren ligjore.")


# the seeded types of migration 0010, by name → their description
DESCRIPTIONS = {
    "Afat 7 ditë": _special(7),
    "Afat 10 ditë": _special(10),
    "Afat 15 ditë": _special(15),
    "Afat 30 ditë": _special(30),
    "Afat i përgjithshëm (45 ditë)": (
        "Kërkesë e përgjithshme e qytetarit drejtuar inspektoratit për të vepruar (p.sh. të inspektojë një "
        "shkelje ose të ndërhyjë për një problem në hapësirën publike), kur asnjë ligj i veçantë nuk cakton "
        "afat tjetër."),
    "Afat 60 ditë": _special(60),
    "Ankesë (30 ditë)": (
        "Ankesë kundër një vendimi, akti administrativ ose mase të marrë nga organi: pala e kundërshton "
        "vendimin dhe kërkon rishqyrtimin e tij."),
}
INFO_TYPE = (
    "Kërkesë për qasje në dokumente publike / informatë", 7,
    "Ligji Nr. 06/L-081 për Qasje në Dokumente Publike — afati zakonisht 7 ditë (me zgjatje deri në 15); "
    "verifikoni afatin nga teksti zyrtar i ligjit.",
    None,
    "Kërkesë për informata ose për qasje / kopje të dokumenteve publike të institucionit (p.sh. një vendim, "
    "leje, procesverbal ose statistika), jo kërkesë për të vepruar.",
)


def _fk(table, column, target, ondelete):
    return dict(constraint_name=op.f(f'fk_{table}_{column}_{target}'), source_table=table, referent_table=target,
                local_cols=[column], remote_cols=['id'], ondelete=ondelete)


def upgrade() -> None:
    op.add_column('llojet_parashtreses', sa.Column('pershkrimi', sa.Text(), nullable=True))
    types = sa.table('llojet_parashtreses', sa.column('emri', sa.String), sa.column('afati_dite', sa.Integer),
                     sa.column('baza_ligjore', sa.Text), sa.column('parazgjedhur_per', sa.String),
                     sa.column('pershkrimi', sa.Text))
    conn = op.get_bind()
    for name, text in DESCRIPTIONS.items():
        conn.execute(types.update().where(types.c.emri == name, types.c.pershkrimi.is_(None)).values(pershkrimi=text))
    name, days, basis, default_for, text = INFO_TYPE
    if not conn.execute(sa.select(sa.func.count()).select_from(types).where(types.c.emri == name)).scalar():
        conn.execute(types.insert().values(emri=name, afati_dite=days, baza_ligjore=basis,
                                           parazgjedhur_per=default_for, pershkrimi=text))

    op.add_column('kerkesa_ai', sa.Column('lloji_propozuar_id', sa.Integer(), nullable=True))
    op.add_column('kerkesa_ai', sa.Column('besueshmeria_llojit', sa.Float(), nullable=True))
    op.create_foreign_key(**_fk('kerkesa_ai', 'lloji_propozuar_id', 'llojet_parashtreses', 'SET NULL'))
    op.add_column('kerkesat', sa.Column('lloji_konfirmuar_nga', sa.Integer(), nullable=True))
    op.add_column('kerkesat', sa.Column('lloji_konfirmuar_at', sa.DateTime(), nullable=True))
    op.create_foreign_key(**_fk('kerkesat', 'lloji_konfirmuar_nga', 'perdoruesit', 'SET NULL'))

    op.add_column('dokumentet_ligjore', sa.Column('numri', sa.String(30), nullable=True))
    op.add_column('nenet_ligjore', sa.Column('tekst_zyrtar', sa.Boolean(), server_default=sa.text('FALSE'),
                                             nullable=False))


def downgrade() -> None:
    op.drop_column('nenet_ligjore', 'tekst_zyrtar')
    op.drop_column('dokumentet_ligjore', 'numri')
    op.drop_constraint(op.f('fk_kerkesat_lloji_konfirmuar_nga_perdoruesit'), 'kerkesat', type_='foreignkey')
    op.drop_column('kerkesat', 'lloji_konfirmuar_at')
    op.drop_column('kerkesat', 'lloji_konfirmuar_nga')
    op.drop_constraint(op.f('fk_kerkesa_ai_lloji_propozuar_id_llojet_parashtreses'), 'kerkesa_ai', type_='foreignkey')
    op.drop_column('kerkesa_ai', 'besueshmeria_llojit')
    op.drop_column('kerkesa_ai', 'lloji_propozuar_id')
    op.execute(sa.text("DELETE FROM llojet_parashtreses WHERE emri = :name").bindparams(name=INFO_TYPE[0]))
    op.drop_column('llojet_parashtreses', 'pershkrimi')
