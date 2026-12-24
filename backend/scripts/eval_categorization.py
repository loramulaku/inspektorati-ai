"""Measure how well the AI categorizes complaints (for the thesis).

Runs every example of backend/data/eval_categorization.json (citizen-style
complaints with the correct subcategory, written from catalog rows that are
NOT used as few-shot examples) through the same classify() the API uses.
Nothing is written to the database. Reports:
- accuracy on the examples the AI answered (a refused / failed call is NOT
  counted as a wrong category), plus coverage (how many were answered),
- per subcategory: correct / answered,
- a confusion list (expected → predicted) for the mistakes,
- average confidence (right vs wrong answers), urgencies, average time.

The free Gemini tier allows few calls (for gemini-3.6-flash: 5 per minute,
20 per day), so a full run of 26 may need two days. --resume finishes a
saved run: it repeats only the examples without an answer and updates the
same result file. Answers are kept in the shared cache (gemini_cache.py), so
a complaint is never sent twice, also not by eval_rag.py.

Run from inside backend/ (uses GEMINI_API_KEY from backend/.env):
    venv\\Scripts\\python.exe scripts\\eval_categorization.py
    venv\\Scripts\\python.exe scripts\\eval_categorization.py --model gemini-3.5-flash
    venv\\Scripts\\python.exe scripts\\eval_categorization.py --resume data\\eval_results\\<file>.json
Results: backend/data/eval_results/<date>_<model>.md and .json
"""

import argparse
import json
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.ai import gemini  # noqa: E402
from app.ai.prompt import SUBCATEGORY_NAMES  # noqa: E402
from app.core import config  # noqa: E402
from scripts import gemini_cache  # noqa: E402

DATASET = BACKEND_DIR / "data" / "eval_categorization.json"
RESULTS_DIR = BACKEND_DIR / "data" / "eval_results"


def evaluate_one(example, model):
    started = time.time()
    from_cache = False
    try:
        result, from_cache = gemini_cache.classify(example["teksti"], model)
        predicted, error = result["kategoria_propozuar"], None
    except gemini.AIError as failure:
        result, predicted, error = None, None, str(failure)
    return {
        "nga_cache": from_cache,
        "id": example["id"],
        "nr_burimi": example["nr_burimi"],
        "e_sakte": example["kategoria_e_sakte"],
        "parashikimi": predicted,
        "sakte": predicted == example["kategoria_e_sakte"],
        "besueshmeria": result["besueshmeria"] if result else None,
        "urgjenca": result["urgjenca_propozuar"] if result else None,
        "sekonda": round(time.time() - started, 1),
        "gabimi": error,
    }


def run(examples, model, delay, previous=None):
    """Evaluate the examples; with `previous`, keep its answered rows."""
    done = {r["id"]: r for r in (previous or []) if r["parashikimi"] is not None}
    rows = []
    todo = [e for e in examples if e["id"] not in done]
    for example in examples:
        if example["id"] in done:
            rows.append(done[example["id"]])
            continue
        row = evaluate_one(example, model)
        rows.append(row)
        mark = "OK  " if row["sakte"] else ("FAIL" if row["gabimi"] else "MISS")
        position = todo.index(example) + 1
        print(f"[{mark}] {position:>2}/{len(todo)}  {row['e_sakte']:<26} -> {row['parashikimi']}  ({row['sekonda']}s)")
        if row["gabimi"]:
            print(f"        {row['gabimi'][:140]}")
        if position < len(todo) and not row["nga_cache"] and not gemini_cache.budget_reached():
            time.sleep(delay)  # only a real call counts against the per-minute limit
    return rows


def summarize(rows, model, started_at):
    answered = [r for r in rows if r["parashikimi"] is not None]
    correct = sum(r["sakte"] for r in answered)
    per_category = defaultdict(lambda: [0, 0])
    for r in answered:
        per_category[r["e_sakte"]][1] += 1
        per_category[r["e_sakte"]][0] += r["sakte"]
    confusion = Counter((r["e_sakte"], r["parashikimi"]) for r in answered if not r["sakte"])

    def mean(values):
        values = [v for v in values if v is not None]
        return round(sum(values) / len(values), 3) if values else None

    return {
        "data": started_at,
        "perditesuar": datetime.now().isoformat(timespec="seconds"),
        "modeli": model,
        "shembuj": len(rows),
        "te_pergjigjur": len(answered),
        "sakte": correct,
        "saktesia": round(correct / len(answered), 3) if answered else None,
        "mbulimi": round(len(answered) / len(rows), 3) if rows else 0,
        "pa_pergjigje": [{"id": r["id"], "gabimi": r["gabimi"]} for r in rows if r["parashikimi"] is None],
        "besueshmeria_mesatare_sakte": mean(r["besueshmeria"] for r in answered if r["sakte"]),
        "besueshmeria_mesatare_gabim": mean(r["besueshmeria"] for r in answered if not r["sakte"]),
        "kohe_mesatare_sekonda": mean(r["sekonda"] for r in answered),
        "sipas_kategorise": {name: {"sakte": per_category[name][0], "te_pergjigjur": per_category[name][1]}
                             for name in SUBCATEGORY_NAMES if per_category[name][1]},
        "ngaterrimet": [{"e_sakte": a, "parashikimi": b, "here": n} for (a, b), n in confusion.most_common()],
        "urgjencat": dict(Counter(r["urgjenca"] for r in answered)),
        "rezultatet": rows,
    }


def percent(value):
    return "—" if value is None else f"{value:.0%}"


def markdown(s):
    lines = [
        f"# Vlerësimi i kategorizimit me AI — {s['modeli']}",
        "",
        f"- Data: {s['data']} (përditësuar {s['perditesuar']})",
        f"- Shembuj: {s['shembuj']} (backend/data/eval_categorization.json)",
        f"- **Saktësia: {s['sakte']}/{s['te_pergjigjur']} = {percent(s['saktesia'])}** (mbi kërkesat që AI-ja i përgjigji)",
        f"- Mbulimi: {s['te_pergjigjur']}/{s['shembuj']} = {percent(s['mbulimi'])} "
        "(pa përgjigje = AI-ja nuk u përgjigj, p.sh. kufiri i kuotës; nuk llogaritet si gabim)",
        f"- Besueshmëria mesatare: {s['besueshmeria_mesatare_sakte']} kur ka të drejtë, "
        f"{s['besueshmeria_mesatare_gabim']} kur gabon",
        f"- Koha mesatare për kërkesë: {s['kohe_mesatare_sekonda']} s",
        f"- Urgjencat e propozuara: {s['urgjencat']}",
        "",
        "## Sipas nënkategorisë",
        "",
        "| Nënkategoria | Saktë / të përgjigjura |",
        "|---|---|",
    ]
    lines += [f"| {name} | {v['sakte']} / {v['te_pergjigjur']} |" for name, v in s["sipas_kategorise"].items()]
    lines += ["", "## Ngatërrimet (e saktë → parashikimi)", ""]
    lines += [f"- {c['e_sakte']} → {c['parashikimi']} ({c['here']}×)" for c in s["ngaterrimet"]] or ["- Asnjë"]
    if s["pa_pergjigje"]:
        lines += ["", "## Pa përgjigje (për t'u përsëritur me --resume)", ""]
        lines += [f"- #{p['id']}: {(p['gabimi'] or '')[:120]}" for p in s["pa_pergjigje"]]
    lines += ["", "## Çdo shembull", "", "| # | E saktë | Parashikimi | Besueshmëria | Urgjenca |", "|---|---|---|---|---|"]
    for r in s["rezultatet"]:
        predicted = r["parashikimi"] or "(pa përgjigje)"
        mark = "" if r["sakte"] or r["parashikimi"] is None else " ✗"
        lines.append(f"| {r['id']} | {r['e_sakte']} | {predicted}{mark} | {r['besueshmeria']} | {r['urgjenca']} |")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Evaluate the AI categorization")
    parser.add_argument("--model", default=None, help=f"Gemini model (default {config.GEMINI_MODEL})")
    parser.add_argument("--limit", type=int, default=None, help="only the first N examples")
    parser.add_argument("--ids", default=None,
                        help="only these examples, e.g. 1,4,6 (a stratified sample when the quota is short)")
    parser.add_argument("--delay", type=float, default=13.0, help="seconds between calls (free tier: 5 per minute)")
    parser.add_argument("--resume", type=Path, default=None, help="a saved .json result: repeat only the unanswered")
    parser.add_argument("--max-calls", type=int, default=None,
                        help="at most N Gemini requests per quota day (shared with the other eval script); "
                             "leaves the rest of the free quota for manual testing")
    args = parser.parse_args()
    gemini_cache.set_daily_budget(args.max_calls)

    examples = json.loads(DATASET.read_text(encoding="utf-8"))[: args.limit]
    if args.ids:
        wanted = {int(part) for part in args.ids.split(",") if part.strip()}
        examples = [e for e in examples if e["id"] in wanted]
    previous, started_at = None, datetime.now().isoformat(timespec="seconds")
    if args.resume:
        saved = json.loads(args.resume.read_text(encoding="utf-8"))
        previous, started_at = saved["rezultatet"], saved["data"]
        model = args.model or saved["modeli"]
        result_path = args.resume.with_suffix("")
    else:
        model = args.model or config.GEMINI_MODEL
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        result_path = RESULTS_DIR / f"{datetime.now():%Y-%m-%d_%H%M}_{model}"

    rows = run(examples, model, args.delay, previous)
    summary = summarize(rows, model, started_at)
    result_path.with_suffix(".json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    result_path.with_suffix(".md").write_text(markdown(summary), encoding="utf-8")
    print(f"\nSaktësia: {summary['sakte']}/{summary['te_pergjigjur']} = {percent(summary['saktesia'])}"
          f"   Mbulimi: {summary['te_pergjigjur']}/{summary['shembuj']}")
    print(f"Ruajtur: {result_path.with_suffix('.md')}")
    if args.max_calls is not None:
        day = gemini_cache.today()
        print(f"Thirrje Gemini sot: {day['thirrje']}/{args.max_calls}" + (f" — ndalur: {day['ndalur']}" if day["ndalur"] else ""))


if __name__ == "__main__":
    main()
