"""Unit tests (STEP 26): the legal knowledge base's parsing and the type-suggestion prompt.

- parse_law_text splits a law at its "Neni N" headings (for the official PDFs added later);
- the reference articles are transcribed faithfully (LPPA Art. 98 word for word);
- the legal-basis text of a type names its law + article (exact grounding);
- the type few-shot examples are not texts of any evaluation set (leakage guard);
- the prompt carries the active types and only the examples of active types.
"""

import json
import re

from app.ai import gemini, ligjet
from app.ai.prompt import RESPONSE_SCHEMA, TYPE_FEW_SHOT, build_instructions, build_request
from helpers import BACKEND_DIR

LAW = """LIGJI NR. 99/L-001
PËR TESTIMIN

Neni 1
Qëllimi
Ky ligj rregullon testimin.

Neni 2 – Afatet
1. Afati është 10 ditë.
2. Afati mund të shtyhet një herë.

Neni 2
Afatet

Neni 3
1. Pa titull: neni fillon me paragraf.
"""


def test_parse_law_text_splits_at_the_article_headings():
    articles = {a["neni"]: a for a in ligjet.parse_law_text(LAW)}
    assert set(articles) == {"1", "2", "3"}
    assert articles["1"] == {"neni": "1", "titulli": "Qëllimi", "teksti": "Ky ligj rregullon testimin."}
    # the title on the heading line; a repeated number (e.g. a table of contents) keeps the longer text
    assert articles["2"]["titulli"] == "Afatet" and "shtyhet një herë" in articles["2"]["teksti"]
    # a first line that is a numbered paragraph is text, not a title
    assert articles["3"]["titulli"] is None and articles["3"]["teksti"].startswith("1. Pa titull")


def _plain(text):
    return " ".join(re.sub(r"\*\*", "", text).split())


def test_the_reference_articles_are_transcribed_from_the_reference():
    laws = {law["numri"]: law for law in ligjet.load_reference()}
    assert set(laws) == {"05/L-031", "08/L-067", "06/L-081"}
    lppa = {a["neni"]: a for a in laws["05/L-031"]["nenet"]}
    assert set(lppa) == {"98", "99", "127"}
    reference = _plain((BACKEND_DIR / "data" / "ligjet" / "referenca-ligjore-afatet.md").read_text(encoding="utf-8"))
    # Art. 98 is the exact official text: each of its points is word for word in the reference
    assert lppa["98"]["tekst_zyrtar"] is True
    for point in lppa["98"]["teksti"].split("\n"):
        assert _plain(point) in reference, point
    assert "dyzetepesë (45) ditë" in lppa["98"]["teksti"] and "tridhjetë (30) ditëve" in lppa["127"]["teksti"]
    # the others are summaries; no article number is invented for 06/L-081
    assert lppa["99"]["tekst_zyrtar"] is False and lppa["127"]["tekst_zyrtar"] is False
    assert [a["neni"] for a in laws["06/L-081"]["nenet"]] == [None]
    assert {a["neni"] for a in laws["08/L-067"]["nenet"]} >= {"22", "23", "24", "25", "26", "27.4", "44", "47", "49"}


def test_parse_reference_names_the_law_and_the_article():
    assert ligjet.parse_reference("LPPA (Ligji Nr. 05/L-031), Neni 127 — ankesa") == ("05/L-031", "127")
    assert ligjet.parse_reference("LPPA (Ligji Nr. 05/L-031), Neni 98.2 — afati") == ("05/L-031", "98.2")
    assert ligjet.parse_reference("Ligji Nr. 06/L-081 për Qasje në Dokumente Publike") == ("06/L-081", None)
    assert ligjet.parse_reference(None) == (None, None)


def _normalized(text):
    return " ".join(re.sub(r"[^\w\s]", " ", text.lower()).split())


def test_the_type_examples_are_not_evaluation_texts():
    examples = [_normalized(text) for text, _ in TYPE_FEW_SHOT]
    for name in ("eval_categorization.json", "eval_rag.json"):
        for item in json.loads((BACKEND_DIR / "data" / name).read_text(encoding="utf-8")):
            evaluated = _normalized(item["teksti"])
            for example in examples:
                assert example not in evaluated and evaluated not in example, (name, item["id"])
    # the three kinds of the reference are all shown (appeal, general request, information request)
    assert {target for _, target in TYPE_FEW_SHOT} == {
        "Ankesë (30 ditë)", "Afat i përgjithshëm (45 ditë)", "Kërkesë për qasje në dokumente publike / informatë"}


TYPES = [
    {"emri": "Ankesë (30 ditë)", "pershkrimi": "Kundërshtim i një vendimi.", "afati_dite": 30,
     "baza_ligjore": "LPPA, Neni 127"},
    {"emri": "Afat i përgjithshëm (45 ditë)", "pershkrimi": "Kërkesë për të vepruar.", "afati_dite": 45,
     "baza_ligjore": "LPPA, Neni 98.2"},
]


def test_the_request_carries_the_active_types_and_their_examples():
    request = build_request("Teksti i qytetarit", "Rruga A", TYPES)
    assert '- "Ankesë (30 ditë)": Kundërshtim i një vendimi. (afati 30 ditë; baza: LPPA, Neni 127)' in request
    assert "Afat i përgjithshëm (45 ditë)" in request
    # only the examples of the active types (the information type is not offered here)
    shown = [text for text, target in TYPE_FEW_SHOT if text in request]
    assert shown and all(target != "Kërkesë për qasje në dokumente publike / informatë"
                         for text, target in TYPE_FEW_SHOT if text in shown)
    # without types the request is exactly as before STEP 26 (the evaluation cache stays valid)
    assert build_request("Teksti", "Rruga A") == 'Kërkesa e qytetarit:\n"""Teksti"""\n\nLokacioni i shënuar nga qytetari në formular: Rruga A'


def test_the_instructions_and_the_schema_ask_for_the_type():
    instructions = build_instructions()
    assert "9. lloji_parashtreses_propozuar" in instructions and "10. besueshmeria_llojit" in instructions
    assert {"lloji_parashtreses_propozuar", "besueshmeria_llojit"} <= set(RESPONSE_SCHEMA["required"])


def test_clean_result_keeps_the_type_suggestion():
    cleaned = gemini.clean_result({"lloji_parashtreses_propozuar": " Ankesë (30 ditë) ", "besueshmeria_llojit": 1.7})
    assert cleaned["lloji_parashtreses_propozuar"] == "Ankesë (30 ditë)" and cleaned["besueshmeria_llojit"] == 1.0
    cleaned = gemini.clean_result({"lloji_parashtreses_propozuar": "", "besueshmeria_llojit": "x"})
    assert cleaned["lloji_parashtreses_propozuar"] is None and cleaned["besueshmeria_llojit"] is None
