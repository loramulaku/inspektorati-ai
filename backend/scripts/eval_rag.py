"""Measure how well RAG finds the article (neni) of a complaint (for the thesis).

backend/data/eval_rag.json holds citizen-style complaints, each with the catalog
row (nr) and article (neni) it really belongs to. They were written before the
catalog enrichment, so the enrichment cannot have "seen" them.

Modes (each complaint is run through every chosen mode):
- rag_teksti       (always)          RAG on the citizen's raw text. Local, zero quota.
- rag_permbledhja  (--ai-summary)    Gemini writes the formal summary (the same call
                                     the app makes), then RAG searches with it.
- rag_permbledhja_e_fokusuar         (with --ai-summary, no extra call) the same summary,
                                     searched only inside the subcategory the AI chose
                                     (the app's real flow). Also reports whether that
                                     subcategory was right (kategoria_e_sakte).
- gemini_pa_rag    (--no-rag-gemini) Gemini is asked for the article directly,
                                     WITHOUT the catalog: the baseline.

Metrics:
- top-1 / top-3: the correct catalog row (nr) is first / among the first three
  (almost every row has its own article, so this is "the correct article").
- neni-1: the article NUMBER of the first answer matches (e.g. "Neni 107.1" → 107).
  This is the only metric the no-RAG baseline can have, so it is the fair comparison.

The Gemini modes use the free quota (5 calls per minute, 20 per day). A failed
call is not counted as wrong; --resume repeats only those. Every answer is
kept in the shared cache (gemini_cache.py): a complaint is sent only once, also
across eval_categorization.py.

Run from inside backend/ (the index must be built: scripts/build_rag_index.py):
    venv\\Scripts\\python.exe scripts\\eval_rag.py
    venv\\Scripts\\python.exe scripts\\eval_rag.py --ai-summary --no-rag-gemini
    venv\\Scripts\\python.exe scripts\\eval_rag.py --resume data\\eval_results\\<file>.json
Results: backend/data/eval_results/rag_<date>.md and .json
"""

import argparse
import json
import re
import sys
import time
import warnings
from datetime import datetime
from functools import lru_cache
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.ai import gemini, rag  # noqa: E402
from app.core import config  # noqa: E402
from scripts import gemini_cache  # noqa: E402

DATASET = BACKEND_DIR / "data" / "eval_rag.json"
RESULTS_DIR = BACKEND_DIR / "data" / "eval_results"
MODES = {
    "rag_teksti": "RAG mbi tekstin e qytetarit",
    "rag_permbledhja": "RAG mbi përmbledhjen e AI-së",
    "rag_permbledhja_e_fokusuar": "RAG mbi përmbledhjen, brenda nënkategorisë së AI-së",
    "gemini_pa_rag": "Gemini pa RAG (pa katalog)",
}
GEMINI_MODES = {"rag_permbledhja", "rag_permbledhja_e_fokusuar", "gemini_pa_rag"}
SUMMARY_MODES = {"rag_permbledhja", "rag_permbledhja_e_fokusuar"}

NO_RAG_INSTRUCTIONS = """Je inspektor i Komunës së Vushtrrisë (Kosovë).
Lexo ankesën e qytetarit dhe trego cilin nen të "Rregullores për shërbime publike"
të Komunës së Vushtrrisë e shkel ky rast. Ktheje vetëm JSON: {"neni": "Neni X.Y"}."""
NO_RAG_SCHEMA = {"type": "object", "properties": {"neni": {"type": "string"}}, "required": ["neni"]}


def article_number(neni):
    """'Neni 107.1' -> 107 (None when there is no number)."""
    match = re.search(r"\d+", neni or "")
    return int(match.group()) if match else None


@lru_cache(maxsize=1)
def _no_rag_model(name):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", FutureWarning)
        import google.generativeai as genai
    genai.configure(api_key=config.GEMINI_API_KEY)
    return genai.GenerativeModel(
        name,
        system_instruction=NO_RAG_INSTRUCTIONS,
        generation_config=genai.GenerationConfig(
            response_mime_type="application/json", response_schema=NO_RAG_SCHEMA, temperature=0
        ),
    )


def rag_row(example, query, nenkategoria=None):
    found, scope = rag.search(query, k=5, nenkategoria=nenkategoria, with_scope=True)
    nrs = [r["nr"] for r in found]
    return {
        "pyetja": query,
        "fusha": scope,
        "parashikimi": [{"nr": r["nr"], "neni": r["neni"], "ngjashmeria": r["ngjashmeria"]} for r in found],
        "top1": nrs[:1] == [example["nr_e_sakte"]],
        "top3": example["nr_e_sakte"] in nrs[:3],
        "neni1": article_number(found[0]["neni"]) == article_number(example["neni_e_sakte"]),
    }


def evaluate_one(example, mode, gemini_model):
    started = time.time()
    from_cache = False
    try:
        if mode == "rag_teksti":
            row = rag_row(example, example["teksti"])
        elif mode in SUMMARY_MODES:
            answer, from_cache = gemini_cache.classify(example["teksti"], gemini_model)
            summary, predicted = answer["permbledhja"], answer["kategoria_propozuar"]
            if not summary:
                raise gemini.AIError("AI-ja nuk ktheu përmbledhje")
            row = rag_row(example, summary, predicted if mode == "rag_permbledhja_e_fokusuar" else None)
            row["nenkategoria_ai"] = predicted
            row["nenkategoria_sakte"] = predicted == example.get("kategoria_e_sakte")
        else:
            def ask():
                answer = _no_rag_model(gemini_model).generate_content(
                    example["teksti"], request_options={"timeout": config.AI_TIMEOUT_SECONDS}
                )
                return json.loads(answer.text)["neni"]

            neni, from_cache = gemini_cache.cached("no_rag", gemini_model, gemini_cache._sha(NO_RAG_INSTRUCTIONS),
                                                   example["teksti"], ask)
            row = {
                "pyetja": example["teksti"],
                "parashikimi": [{"nr": None, "neni": neni, "ngjashmeria": None}],
                "top1": None,  # without the catalog there is no row to compare
                "top3": None,
                "neni1": article_number(neni) == article_number(example["neni_e_sakte"]),
            }
        row["gabimi"] = None
    except Exception as error:  # a refused / failed call is "no answer", not "wrong"
        row = {"pyetja": None, "parashikimi": None, "top1": None, "top3": None, "neni1": None,
               "gabimi": f"{type(error).__name__}: {str(error).splitlines()[0][:200] if str(error) else ''}"}
    row.update(id=example["id"], nr_e_sakte=example["nr_e_sakte"], neni_e_sakte=example["neni_e_sakte"],
               sekonda=round(time.time() - started, 2), nga_cache=from_cache)
    return row


def run_mode(examples, mode, gemini_model, delay, previous):
    done = {r["id"]: r for r in previous if r["gabimi"] is None}
    todo = [e for e in examples if e["id"] not in done]
    rows = []
    for example in examples:
        if example["id"] in done:
            rows.append(done[example["id"]])
            continue
        row = evaluate_one(example, mode, gemini_model)
        rows.append(row)
        first = (row["parashikimi"] or [{}])[0]
        mark = "FAIL" if row["gabimi"] else ("OK  " if row["neni1"] else "MISS")
        print(f"[{mark}] {mode:<16} #{example['id']:>2}  {example['neni_e_sakte']:<14} -> {first.get('neni')}")
        if row["gabimi"]:
            print(f"        {row['gabimi'][:140]}")
        if mode in GEMINI_MODES and example is not todo[-1] and not row.get("nga_cache")                 and not gemini_cache.budget_reached():
            time.sleep(delay)
    return rows


def summarize_mode(rows):
    answered = [r for r in rows if r["gabimi"] is None]

    def rate(key):
        values = [r.get(key) for r in answered if r.get(key) is not None]
        return {"sakte": sum(values), "nga": len(values), "perqindja": round(sum(values) / len(values), 3)} \
            if values else None

    similarities = [r["parashikimi"][0]["ngjashmeria"] for r in answered if r["parashikimi"][0]["ngjashmeria"]]
    return {
        "te_pergjigjur": len(answered),
        "shembuj": len(rows),
        "top1": rate("top1"),
        "top3": rate("top3"),
        "neni1": rate("neni1"),
        "nenkategoria": rate("nenkategoria_sakte"),  # was the AI's subcategory right (summary modes)
        "ngjashmeria_mesatare_top1": round(sum(similarities) / len(similarities), 3) if similarities else None,
        "kohe_mesatare_sekonda": round(sum(r["sekonda"] for r in answered) / len(answered), 2) if answered else None,
    }


def percent(rate):
    return "—" if rate is None else f"{rate['sakte']}/{rate['nga']} = {rate['perqindja']:.0%}"


def markdown(s):
    lines = [
        "# Vlerësimi i RAG-ut për gjetjen e nenit",
        "",
        f"- Data: {s['data']} (përditësuar {s['perditesuar']})",
        f"- Shembuj: {s['shembuj']} (backend/data/eval_rag.json)",
        f"- Modeli i embedding-ut: {s['modeli_embedding']}; rreshta të pasuruar në indeks: {s['te_pasuruar']}",
        f"- Modeli Gemini (vetëm për mënyrat me Gemini): {s['modeli_gemini']}",
        "- top-1 / top-3 = rreshti i saktë i katalogut është i pari / ndër tre të parët; "
        "neni-1 = numri i nenit të përgjigjes së parë përputhet (krahasimi i drejtë me Gemini pa RAG)",
        "",
        "| Mënyra | Të përgjigjura | top-1 | top-3 | neni-1 | Nënkategoria e AI-së | Ngjashmëria mes. (top-1) | Koha mes. |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for mode, m in s["menyrat"].items():
        x = m["permbledhje"]
        lines.append(f"| {MODES[mode]} | {x['te_pergjigjur']}/{x['shembuj']} | {percent(x['top1'])} | "
                     f"{percent(x['top3'])} | {percent(x['neni1'])} | {percent(x.get('nenkategoria'))} | "
                     f"{x['ngjashmeria_mesatare_top1'] or '—'} | "
                     f"{x['kohe_mesatare_sekonda']} s |")
    for mode, m in s["menyrat"].items():
        lines += ["", f"## {MODES[mode]}", "", "| # | E saktë | Parashikimi i parë | top-1 | top-3 | neni-1 |",
                  "|---|---|---|---|---|---|"]
        for r in m["rezultatet"]:
            if r["gabimi"]:
                lines.append(f"| {r['id']} | {r['neni_e_sakte']} (nr {r['nr_e_sakte']}) | (pa përgjigje) | | | |")
                continue
            first = r["parashikimi"][0]
            shown = first["neni"] + (f" (nr {first['nr']}, {first['ngjashmeria']:.2f})" if first["nr"] else "")

            def tick(value):
                return "" if value is None else ("✓" if value else "✗")

            lines.append(f"| {r['id']} | {r['neni_e_sakte']} (nr {r['nr_e_sakte']}) | {shown} | "
                         f"{tick(r['top1'])} | {tick(r['top3'])} | {tick(r['neni1'])} |")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Evaluate RAG for finding the article (neni)")
    parser.add_argument("--ai-summary", action="store_true", help="also RAG on Gemini's formal summary")
    parser.add_argument("--no-rag-gemini", action="store_true", help="also Gemini without RAG (baseline)")
    parser.add_argument("--model", default=None, help=f"Gemini model (default {config.GEMINI_MODEL})")
    parser.add_argument("--limit", type=int, default=None, help="only the first N examples")
    parser.add_argument("--delay", type=float, default=13.0, help="seconds between Gemini calls (5 per minute)")
    parser.add_argument("--resume", type=Path, default=None, help="a saved .json result: repeat only the unanswered")
    parser.add_argument("--max-calls", type=int, default=None,
                        help="at most N Gemini requests per quota day (shared with the other eval script); "
                             "leaves the rest of the free quota for manual testing")
    args = parser.parse_args()
    gemini_cache.set_daily_budget(args.max_calls)

    examples = json.loads(DATASET.read_text(encoding="utf-8"))[: args.limit]
    saved = json.loads(args.resume.read_text(encoding="utf-8")) if args.resume else None
    modes = ["rag_teksti"]
    if args.ai_summary or (saved and "rag_permbledhja" in saved["menyrat"]):
        modes += ["rag_permbledhja", "rag_permbledhja_e_fokusuar"]  # the same cached call
    if args.no_rag_gemini or (saved and "gemini_pa_rag" in saved["menyrat"]):
        modes.append("gemini_pa_rag")
    gemini_model = args.model or (saved and saved["modeli_gemini"]) or config.GEMINI_MODEL
    if set(modes) & GEMINI_MODES and not config.GEMINI_API_KEY:
        sys.exit("GEMINI_API_KEY mungon në backend/.env")

    if saved:
        result_path, started_at = args.resume.with_suffix(""), saved["data"]
    else:
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        result_path = RESULTS_DIR / f"rag_{datetime.now():%Y-%m-%d_%H%M}"
        started_at = datetime.now().isoformat(timespec="seconds")

    summary = {
        "data": started_at,
        "perditesuar": datetime.now().isoformat(timespec="seconds"),
        "shembuj": len(examples),
        "modeli_embedding": config.EMBEDDING_MODEL,
        "te_pasuruar": rag.enriched_in_index(),
        "modeli_gemini": gemini_model,
        "menyrat": {},
    }
    for mode in modes:
        previous = saved["menyrat"].get(mode, {}).get("rezultatet", []) if saved else []
        if mode == "rag_teksti":
            previous = []  # local and cheap: always run again (the index may have changed)
        rows = run_mode(examples, mode, gemini_model, args.delay, previous)
        summary["menyrat"][mode] = {"permbledhje": summarize_mode(rows), "rezultatet": rows}

    result_path.with_suffix(".json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    result_path.with_suffix(".md").write_text(markdown(summary), encoding="utf-8")
    print()
    for mode, m in summary["menyrat"].items():
        x = m["permbledhje"]
        print(f"{MODES[mode]:<32} top-1 {percent(x['top1']):<14} top-3 {percent(x['top3']):<14} "
              f"neni-1 {percent(x['neni1'])}")
    print(f"Ruajtur: {result_path.with_suffix('.md')}")
    if args.max_calls is not None:
        day = gemini_cache.today()
        print(f"Thirrje Gemini sot: {day['thirrje']}/{args.max_calls}" + (f" — ndalur: {day['ndalur']}" if day["ndalur"] else ""))


if __name__ == "__main__":
    main()
