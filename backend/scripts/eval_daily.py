"""The daily evaluation run (Windows scheduled task, every morning at 09:00).

Continues the two evaluations with --resume on the free Gemini tier, capped at
--max-calls requests per quota day (default 16 of the 20 free ones, so ~4 stay
free for testing the app by hand), then appends the day's numbers to docs/19.
It stops cleanly: at the cap or at the first quota refusal (429) the rest is
skipped without requests and continues the next morning. When nothing is left,
it writes "Evaluation complete" once and then does nothing.

Run from inside backend/ (the scheduled task does exactly this):
    venv\\Scripts\\python.exe scripts\\eval_daily.py
Log: backend/data/eval_results/daily.log
"""

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from scripts import gemini_cache  # noqa: E402

RESULTS_DIR = BACKEND_DIR / "data" / "eval_results"
CATEGORIZATION_RESULT = RESULTS_DIR / "2026-11-14_2330_gemini-3.json"
RAG_RESULT = RESULTS_DIR / "rag_2026-11-16_1933.json"
DOCS_PATH = BACKEND_DIR.parent / "docs" / "19"
GEMINI_MODES = ("rag_permbledhja", "rag_permbledhja_e_fokusuar", "gemini_pa_rag")
RAG_EXAMPLES = 26
HEADER = "AUTOMATIC DAILY RUNS (scheduled task, 09:00)"
COMPLETE = "Evaluation complete"


def _read(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def pending_categorization(result):
    return sum(r["parashikimi"] is None for r in result["rezultatet"]) if result else None


def pending_rag(result):
    """Unanswered Gemini rows (the no-RAG baseline counts in full until it has started)."""
    if result is None:
        return None
    modes = result["menyrat"]
    left = sum(r["gabimi"] is not None for m in GEMINI_MODES if m in modes for r in modes[m]["rezultatet"])
    return left + (0 if "gemini_pa_rag" in modes else RAG_EXAMPLES)


def _rate(x):
    return f"{x['sakte']}/{x['nga']} = {round(100 * x['perqindja'])} %" if x else "—"


def report_lines(when, day, cap, categorization, rag):
    """The block appended to docs/19 for one run (pure: tested)."""
    stop = day["ndalur"] or ("cap reached" if day["thirrje"] >= cap else "nothing left to ask today")
    lines = [f"- {when:%d %b %Y %H:%M} · Gemini requests today {day['thirrje']}/{cap} · stopped: {stop}"]
    if categorization:
        c = categorization
        lines.append(f"  categorization: {c['sakte']}/{c['te_pergjigjur']} correct "
                     f"(answered {c['te_pergjigjur']}/{c['shembuj']})")
    if rag:
        names = {"rag_teksti": "RAG raw text", "rag_permbledhja": "RAG on the AI summary",
                 "rag_permbledhja_e_fokusuar": "summary inside the AI's subcategory",
                 "gemini_pa_rag": "Gemini without RAG"}
        for mode, data in rag["menyrat"].items():
            s = data["permbledhje"]
            metrics = f"neni-1 {_rate(s['neni1'])}" if mode == "gemini_pa_rag" else \
                f"top-1 {_rate(s['top1'])} · top-3 {_rate(s['top3'])} · neni-1 {_rate(s['neni1'])}"
            lines.append(f"  {names.get(mode, mode)} ({s['te_pergjigjur']}/{s['shembuj']} answered): {metrics}")
    return lines


def append_to_docs(lines, path=DOCS_PATH):
    """Append under the daily-runs heading (created once), never rewriting the rest of the file."""
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    block = ""
    if HEADER not in text:
        rule = "=" * 73
        block += f"\n{rule}\n{HEADER}\nCap: --max-calls per Google quota day, so a few of the 20 free requests stay\n" \
                 f"free for testing the app by hand. One entry per run.\n{rule}\n"
    block += "\n".join(lines) + "\n"
    with path.open("a", encoding="utf-8", newline="") as out:
        out.write(block if text.endswith("\n") or not text else "\n" + block)


def run(script, *args):
    command = [sys.executable, str(BACKEND_DIR / "scripts" / script), *map(str, args)]
    print(f"$ {' '.join(command)}", flush=True)
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    return subprocess.run(command, cwd=BACKEND_DIR, env=env).returncode


def main():
    parser = argparse.ArgumentParser(description="Daily evaluation run (free tier, capped)")
    parser.add_argument("--max-calls", type=int, default=16, help="Gemini requests per quota day (default 16 of 20)")
    parser.add_argument("--delay", type=float, default=20.0, help="seconds between requests (5 per minute allowed)")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")  # the log may be written by the scheduler (no console)
    gemini_cache.set_daily_budget(args.max_calls)
    now = datetime.now()
    print(f"\n=== {now:%Y-%m-%d %H:%M} · quota day {gemini_cache.quota_day()} · cap {args.max_calls} ===", flush=True)

    if gemini_cache.budget_reached():
        # an earlier start today (09:00 or a log-on catch-up) already used this quota day
        print(f"Already run this quota day ({gemini_cache.today()}): nothing to do.", flush=True)
        return

    categorization, rag = _read(CATEGORIZATION_RESULT), _read(RAG_RESULT)
    if not pending_categorization(categorization) and not pending_rag(rag):
        docs = DOCS_PATH.read_text(encoding="utf-8") if DOCS_PATH.exists() else ""
        if COMPLETE not in docs:
            append_to_docs([f"- {now:%d %b %Y %H:%M} · {COMPLETE}: every complaint answered in every mode."])
        print(COMPLETE, flush=True)
        return

    if pending_categorization(categorization) and not gemini_cache.budget_reached():
        run("eval_categorization.py", "--resume", CATEGORIZATION_RESULT, "--max-calls", args.max_calls,
            "--delay", args.delay)
    if pending_rag(rag) and not gemini_cache.budget_reached():
        run("eval_rag.py", "--resume", RAG_RESULT, "--no-rag-gemini", "--max-calls", args.max_calls,
            "--delay", args.delay)

    lines = report_lines(datetime.now(), gemini_cache.today(), args.max_calls,
                         _read(CATEGORIZATION_RESULT), _read(RAG_RESULT))
    append_to_docs(lines)
    print("\n".join(lines), flush=True)


if __name__ == "__main__":
    main()
