"""Build (or rebuild) the legal knowledge base (STEP 26).

1. Stores the laws and their articles in dokumentet_ligjore / nenet_ligjore:
   - always the articles of the verified reference (backend/data/ligjet/nenet_referenca.json);
   - optionally an official law PDF, split at its "Neni N" headings (--pdf --numri --titulli).
2. Embeds the active articles with the LOCAL model (EMBEDDING_MODEL) into the Chroma
   collection "ligjet" (CHROMA_DIR); the SHP catalog collection is not touched.
3. Sanity check: known articles must come back for questions asked in other words.

Run from inside backend/:
    venv\\Scripts\\python.exe scripts\\build_legal_kb.py
    venv\\Scripts\\python.exe scripts\\build_legal_kb.py --rebuild
    venv\\Scripts\\python.exe scripts\\build_legal_kb.py --pdf ligji_08L067.pdf --numri 08/L-067 \\
        --titulli "Ligji Nr. 08/L-067 për Inspektimet"
"""

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.ai import ligjet  # noqa: E402
from app.core import config  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402

# (question in other words, law number, the article that must be among the top 3)
SANITY = [
    ("Sa ditë kam kohë për ankesë kundër një vendimi administrativ?", "05/L-031", "127"),
    ("Sa kohë ka organi për të përfunduar procedurën kur ligji i veçantë nuk cakton afat?", "05/L-031", "98"),
]


def sanity_check(path=None):
    failures = []
    for question, numri, neni in SANITY:
        found = ligjet.search(question, k=3, path=path)
        hit = any(r["ligji_numri"] == numri and r["neni"] == neni for r in found)
        best = found[0]
        print(f"  {'OK ' if hit else 'GABIM'} \"{question}\" → Ligji {best['ligji_numri']}, neni {best['neni']} "
              f"({best['ngjashmeria']:.2f})")
        if not hit:
            failures.append(question)
    return failures


def main():
    parser = argparse.ArgumentParser(description="Build the legal knowledge base")
    parser.add_argument("--rebuild", action="store_true", help="drop the index and build it from scratch")
    parser.add_argument("--pdf", type=Path, help="an official law (PDF) to add")
    parser.add_argument("--numri", help="the law's number, e.g. 08/L-067 (with --pdf)")
    parser.add_argument("--titulli", help="the law's title (with --pdf)")
    args = parser.parse_args()
    if args.pdf and not (args.numri and args.titulli):
        parser.error("--pdf needs --numri and --titulli")

    laws = ligjet.load_reference()
    if args.pdf:
        articles = ligjet.parse_law_text(ligjet.read_pdf(args.pdf))
        if not articles:
            sys.exit(f"Asnjë nen ('Neni N') nuk u gjet në {args.pdf}")
        # an official text replaces the reference's summary of the same law
        laws = [law for law in laws if law["numri"] != args.numri]
        laws.append({"numri": args.numri, "titulli": args.titulli, "nenet": [{**a, "tekst_zyrtar": True} for a in articles],
                     "skedari": args.pdf.name, "versioni": ligjet.OFFICIAL})
    print(f"Modeli: {config.EMBEDDING_MODEL}")
    print(f"Indeksi: {config.CHROMA_DIR} (koleksioni \"{ligjet.COLLECTION}\")")
    started = time.time()
    with SessionLocal() as db:
        official = ligjet.official_numbers(db) - ({args.numri} if args.pdf else set())
        laws = [law for law in laws if law["numri"] not in official]  # an official text is kept
        stored = ligjet.ingest(db, laws, skedari=ligjet.REFERENCE.name)
        result = ligjet.build_index(db, rebuild=args.rebuild)
    print(f"Ruajtur: {stored['ligje']} ligje, {stored['nene']} nene · në indeks: {result['count']} "
          f"({time.time() - started:.0f} s)")
    print("Kontrolli i kërkimit sipas kuptimit:")
    if sanity_check():
        sys.exit(1)


if __name__ == "__main__":
    main()
