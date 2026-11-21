"""Unit tests: scripts/eval_daily.py, the scheduled daily evaluation (no Gemini, no subprocess)."""

import sys
from datetime import datetime

from scripts import eval_daily

CATEGORIZATION = {"shembuj": 26, "te_pergjigjur": 25, "sakte": 25,
                  "rezultatet": [{"parashikimi": "Parkim"}] * 25 + [{"parashikimi": None}]}


def mode(answered, top1=None, top3=None, neni1=None, errors=0):
    rate = lambda x: {"sakte": x[0], "nga": x[1], "perqindja": x[0] / x[1]} if x else None  # noqa: E731
    return {"permbledhje": {"te_pergjigjur": answered, "shembuj": 26, "top1": rate(top1), "top3": rate(top3),
                            "neni1": rate(neni1)},
            "rezultatet": [{"gabimi": None}] * (26 - errors) + [{"gabimi": "x"}] * errors}


RAG = {"menyrat": {
    "rag_teksti": mode(26, (13, 26), (22, 26), (16, 26)),
    "rag_permbledhja": mode(22, (4, 22), (15, 22), (6, 22), errors=4),
    "rag_permbledhja_e_fokusuar": mode(22, (4, 22), (14, 22), (6, 22), errors=4),
    "gemini_pa_rag": mode(0, errors=26),
}}


def test_pending_counts():
    assert eval_daily.pending_categorization(CATEGORIZATION) == 1
    assert eval_daily.pending_rag(RAG) == 4 + 4 + 26
    without_baseline = {"menyrat": {k: v for k, v in RAG["menyrat"].items() if k != "gemini_pa_rag"}}
    assert eval_daily.pending_rag(without_baseline) == 8 + 26  # the baseline counts in full until it starts
    assert eval_daily.pending_categorization(None) is None


def test_report_lines():
    lines = eval_daily.report_lines(datetime(2026, 11, 18, 9, 0), {"thirrje": 16, "ndalur": None}, 16,
                                    CATEGORIZATION, RAG)
    assert lines[0] == "- 18 Nov 2026 09:00 · Gemini requests today 16/16 · stopped: cap reached"
    assert lines[1] == "  categorization: 25/25 correct (answered 25/26)"
    assert "  RAG raw text (26/26 answered): top-1 13/26 = 50 % · top-3 22/26 = 85 % · neni-1 16/26 = 62 %" in lines
    assert "  Gemini without RAG (0/26 answered): neni-1 —" in lines
    stopped = eval_daily.report_lines(datetime(2026, 11, 18, 9, 0), {"thirrje": 3, "ndalur": "kuota (429)"}, 16,
                                      None, None)
    assert stopped == ["- 18 Nov 2026 09:00 · Gemini requests today 3/16 · stopped: kuota (429)"]


def test_append_adds_the_heading_once_and_keeps_the_file(tmp_path):
    docs = tmp_path / "19"
    docs.write_text("STEP 19\nexisting text\n", encoding="utf-8")
    eval_daily.append_to_docs(["- day 1"], docs)
    eval_daily.append_to_docs(["- day 2"], docs)
    text = docs.read_text(encoding="utf-8")
    assert text.startswith("STEP 19\nexisting text\n")
    assert text.count(eval_daily.HEADER) == 1
    assert text.rstrip().endswith("- day 1\n- day 2")


def test_a_second_start_on_the_same_quota_day_does_nothing(tmp_path, monkeypatch):
    """The task also starts at log-on (to catch up a missed 09:00): a day already done is skipped."""
    docs = tmp_path / "19"
    docs.write_text("STEP 19\n", encoding="utf-8")
    calls = []
    monkeypatch.setattr(eval_daily, "DOCS_PATH", docs)
    monkeypatch.setattr(eval_daily, "_read", lambda path: CATEGORIZATION if "gemini-3" in str(path) else RAG)
    monkeypatch.setattr(eval_daily, "run", lambda *args: calls.append(args))
    monkeypatch.setattr(eval_daily.gemini_cache, "set_daily_budget", lambda n: None)
    monkeypatch.setattr(eval_daily.gemini_cache, "budget_reached", lambda: True)
    monkeypatch.setattr(eval_daily.gemini_cache, "today", lambda: {"thirrje": 16, "ndalur": None})
    monkeypatch.setattr(sys, "argv", ["eval_daily.py"])
    eval_daily.main()
    assert calls == []
    assert docs.read_text(encoding="utf-8") == "STEP 19\n"
