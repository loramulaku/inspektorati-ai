"""Integration tests (STEP 26): the legal knowledge base — laws stored as articles in
dokumentet_ligjore / nenet_ligjore, embedded with the REAL local model, retrieved by meaning.

legal_kb (session fixture) ingests the reference's laws and builds the "ligjet" collection in the
test CHROMA_DIR; the SHP catalog collection is a separate collection.
"""

import pytest
from sqlalchemy import select

from app.ai import ligjet, rag
from app.db.models import DokumentLigjor, NenLigjor


def test_the_laws_are_stored_as_articles(db, legal_kb):
    docs = {d.numri: d for d in db.scalars(select(DokumentLigjor))}
    assert set(docs) >= {"05/L-031", "08/L-067", "06/L-081"}
    lppa = docs["05/L-031"]
    assert lppa.titulli.startswith("Ligji Nr. 05/L-031") and lppa.statusi == "aktive" and lppa.nr_neneve == 3
    articles = db.scalars(select(NenLigjor).where(NenLigjor.dokument_id == lppa.id).order_by(NenLigjor.id)).all()
    assert [a.numri_nenit for a in articles] == ["98", "99", "127"]
    assert [a.vector_ref for a in articles] == ["05/L-031:98", "05/L-031:99", "05/L-031:127"]
    assert articles[0].tekst_zyrtar is True and articles[1].tekst_zyrtar is False
    assert legal_kb["count"] == db.query(NenLigjor).count()


@pytest.mark.parametrize(("question", "numri", "neni"), [
    ("Sa ditë kam kohë për ankesë kundër një vendimi administrativ?", "05/L-031", "127"),
    ("Sa kohë ka organi për të përfunduar procedurën kur ligji i veçantë nuk cakton afat?", "05/L-031", "98"),
    ("A mund të zgjatet afati i procedurës për shkak se çështja është e ndërlikuar?", "05/L-031", "99"),
    ("Si mbahet procesverbali i inspektimit?", "08/L-067", "44"),
])
def test_a_known_article_is_found_by_meaning(legal_kb, question, numri, neni):
    found = ligjet.search(question, k=3)
    assert any((r["ligji_numri"], r["neni"]) == (numri, neni) for r in found), found
    assert all(0 <= r["ngjashmeria"] <= 1 for r in found)
    assert found == sorted(found, key=lambda r: -r["ngjashmeria"])


def test_the_exact_lookup_falls_back_to_the_article(db, legal_kb):
    article, doc = ligjet.find_article(db, "05/L-031", "98.2")
    assert (doc.numri, article.numri_nenit) == ("05/L-031", "98")
    assert ligjet.find_article(db, "05/L-031", "500") is None and ligjet.find_article(db, None, "98") is None


def test_rebuilding_is_idempotent(db, legal_kb):
    again = ligjet.ingest(db, ligjet.load_reference(), skedari=ligjet.REFERENCE.name)
    assert again == {"ligje": 3, "nene": legal_kb["nene"]}
    assert db.query(DokumentLigjor).filter(DokumentLigjor.numri == "05/L-031").count() == 1
    assert ligjet.build_index(db)["count"] == legal_kb["count"]
    assert ligjet.build_index(db, rebuild=True)["count"] == legal_kb["count"]
    assert ligjet.search("afati për ankesë", k=1)[0]["ligji_numri"] == "05/L-031"


def test_an_official_text_is_not_replaced_by_the_summary(db, legal_kb):
    law = {"numri": "99/L-999", "titulli": "Ligji Nr. 99/L-999 për Testimin", "versioni": ligjet.OFFICIAL,
           "nenet": [{**a, "tekst_zyrtar": True} for a in ligjet.parse_law_text("Neni 1\nQëllimi\nTeksti i nenit.")]}
    ligjet.ingest(db, [law])
    try:
        assert "99/L-999" in ligjet.official_numbers(db)
    finally:
        db.delete(db.scalar(select(DokumentLigjor).where(DokumentLigjor.numri == "99/L-999")))
        db.commit()


def test_a_missing_knowledge_base_is_reported(tmp_path):
    with pytest.raises(rag.RagUnavailable):
        ligjet.search("afati", path=tmp_path / "bosh")
