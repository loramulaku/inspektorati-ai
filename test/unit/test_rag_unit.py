"""Unit tests for the RAG module (app/ai/rag.py).

They use the REAL local embedding model (EMBEDDING_MODEL) on a small index
built once per test run (fixture rag_index), never Gemini. The first run
downloads the model once.
"""

import json

import pytest

from app.ai import rag
from app.ai.catalog import load_catalog
from helpers import RAG_TARGETS, RAG_TEST_LABELS, RAG_TEST_ROWS

CATALOG = load_catalog()

# As a citizen writes it.
COMPLAINTS = {
    "ndricimi": "Gjysma e llambave në rrugën tonë janë të djegura prej një muaji dhe natën është errësirë e plotë.",
    "ngrohja": "Është mesi i nëntorit, bën ftohtë, por ngrohja qendrore në pallatin tonë ende nuk ka filluar.",
}
# As the AI's formal summary (permbledhja) puts it.
SUMMARIES = {
    "gropimi": "Gropimi i sipërfaqes publike pa lejen e organit kompetent.",
    "lumi": "Hedhja e mbeturinave në lumë, jashtë deponisë.",
}


def test_document_text_is_the_violation_and_its_description():
    row = CATALOG[120]
    assert rag.document_text(row) == f"{row['shkelja']} {row['pershkrimi']}"


def test_document_text_adds_the_enrichment():
    row = CATALOG[120]
    text = rag.document_text(row, {"fjale_kyce": ["llamba", "errësirë"], "shembull": "Rruga është në terr."})
    assert text.startswith(f"{row['shkelja']} {row['pershkrimi']}")
    assert text.endswith(" Fjalë kyçe: llamba, errësirë. Shembull: Rruga është në terr.")


def test_load_enrichment_reads_numbers_as_keys(tmp_path):
    path = tmp_path / "enriched.json"
    path.write_text(json.dumps({"rreshta": {"7": {"fjale_kyce": ["a"], "shembull": "b"}}}), encoding="utf-8")
    assert rag.load_enrichment(path) == {7: {"fjale_kyce": ["a"], "shembull": "b"}}


def test_load_enrichment_without_the_file_is_empty(tmp_path):
    assert rag.load_enrichment(tmp_path / "missing.json") == {}


@pytest.mark.parametrize("nr, uncertain", [(120, True), (337, True), (15, True), (241, False), (196, False), (104, False)])
def test_uncertain_penalty_on_real_catalog_rows(nr, uncertain):
    row = CATALOG[nr]
    assert rag.is_penalty_uncertain(row["neni_ndeshkues"], row["gjoba"]) is uncertain


def test_about_half_of_the_catalog_has_an_uncertain_penalty():
    flagged = sum(rag.is_penalty_uncertain(r["neni_ndeshkues"], r["gjoba"]) for r in CATALOG.values())
    assert 0.4 < flagged / len(CATALOG) < 0.55


@pytest.mark.parametrize("name", list(COMPLAINTS))
def test_a_distinctive_complaint_finds_its_article_first(rag_index, name):
    results = rag.search(COMPLAINTS[name], k=3)
    assert results[0]["nr"] == RAG_TARGETS[name]
    assert results[0]["neni"] == CATALOG[RAG_TARGETS[name]]["neni"]


def test_a_formal_summary_finds_its_article_first(rag_index):
    assert rag.search(SUMMARIES["gropimi"], k=3)[0]["nr"] == RAG_TARGETS["gropimi"]


def test_in_a_group_of_near_identical_articles_the_right_one_is_in_the_top_3(rag_index):
    # several rows are about dumping into rivers (e.g. 241 waste, 318 septic waste)
    assert RAG_TARGETS["lumi"] in [r["nr"] for r in rag.search(SUMMARIES["lumi"], k=3)]


def test_search_result_shape_and_order(rag_index):
    results = rag.search(SUMMARIES["lumi"], k=5)
    assert len(results) == 5
    similarities = [r["ngjashmeria"] for r in results]
    assert similarities == sorted(similarities, reverse=True)
    assert all(0 <= s <= 1 for s in similarities)
    first = results[0]
    assert set(first) == {"nr", "neni", "shkelja", "pershkrimi", "kategoria", "subjekti", "neni_ndeshkues",
                          "gjoba", "denimi_i_pasigurt", "ngjashmeria", "perputhje_e_dobet", "nenkategoria", "burimi"}
    assert first["burimi"] == f"shp_catalog.json · nr {first['nr']}"
    assert first["shkelja"] == CATALOG[first["nr"]]["shkelja"]


def test_search_flags_an_uncertain_penalty(rag_index):
    first = rag.search(COMPLAINTS["ndricimi"], k=1)[0]
    assert first["nr"] == 120 and first["denimi_i_pasigurt"] is True
    assert rag.search(SUMMARIES["gropimi"], k=1)[0]["denimi_i_pasigurt"] is False


def test_k_is_limited_to_the_index_size(rag_index):
    assert len(rag.search("mbeturina", k=1000)) == len(RAG_TEST_ROWS)


def test_building_twice_keeps_one_entry_per_row_and_rebuild_starts_over(tmp_path):
    rows = [CATALOG[nr] for nr in (5, 9, 104)]
    assert rag.build_index(rows, path=tmp_path, enrichment={}, log=lambda _: None)["count"] == 3
    assert rag.build_index(rows, path=tmp_path, enrichment={}, log=lambda _: None)["count"] == 3
    assert rag.build_index(rows[:2], path=tmp_path, enrichment={}, log=lambda _: None)["count"] == 3
    assert rag.build_index(rows[:2], rebuild=True, path=tmp_path, enrichment={}, log=lambda _: None)["count"] == 2


def test_build_counts_the_enriched_rows(tmp_path):
    enrichment = {5: {"fjale_kyce": ["puseta"], "shembull": "Puseta është e bllokuar."}}
    result = rag.build_index([CATALOG[5], CATALOG[9]], path=tmp_path, enrichment=enrichment, log=lambda _: None)
    assert result["enriched"] == 1
    assert rag.enriched_in_index(tmp_path) == 1


def test_search_without_an_index_raises(tmp_path):
    with pytest.raises(rag.RagUnavailable):
        rag.search("ujë", path=tmp_path)


def test_search_on_an_empty_index_raises(tmp_path):
    rag.build_index([], path=tmp_path, enrichment={}, log=lambda _: None)
    with pytest.raises(rag.RagUnavailable):
        rag.search("ujë", path=tmp_path)


# --- STEP 19: subcategory scope and the human-in-the-loop flags ------------------------------------

def test_search_inside_the_complaints_subcategory(rag_index):
    results, scope = rag.search("ngrohja nuk punon dhe në banesë bën ftohtë", k=5,
                                nenkategoria="Ngrohje qendrore", with_scope=True)
    assert scope == "Ngrohje qendrore"
    heating = {nr for nr, name in RAG_TEST_LABELS.items() if name == "Ngrohje qendrore" and nr in RAG_TEST_ROWS}
    assert heating and {r["nr"] for r in results} == heating  # only that subcategory's rows
    assert all(r["nenkategoria"] == "Ngrohje qendrore" for r in results)


def test_a_subcategory_without_labelled_rows_searches_the_whole_catalog(rag_index):
    results, scope = rag.search(COMPLAINTS["ndricimi"], k=3, nenkategoria="Parkim", with_scope=True)
    assert scope is None and len(results) == 3
    assert results[0]["nr"] == RAG_TARGETS["ndricimi"]  # same as an unscoped search


def test_weak_matches_are_flagged_for_the_inspector(rag_index, monkeypatch):
    from app.core import config

    monkeypatch.setattr(config, "RAG_MIN_SIMILARITY", 0.99)
    assert all(r["perputhje_e_dobet"] for r in rag.search(COMPLAINTS["ndricimi"], k=3))
    monkeypatch.setattr(config, "RAG_MIN_SIMILARITY", 0.0)
    assert not any(r["perputhje_e_dobet"] for r in rag.search(COMPLAINTS["ndricimi"], k=3))


def test_a_subcategory_label_alone_does_not_change_the_embedded_text():
    row = CATALOG[120]
    assert rag.document_text(row, {"nenkategoria": "Ndriçim publik"}) == f"{row['shkelja']} {row['pershkrimi']}"
    assert not rag.has_text({"nenkategoria": "Ndriçim publik"})
    assert rag.has_text({"fjale_kyce": ["llamba"]})
