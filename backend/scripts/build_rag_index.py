"""Build (or rebuild) the local RAG index of the regulation catalog.

Reads backend/data/shp_catalog.json (+ the enrichment file if it exists),
embeds every row with the LOCAL model (EMBEDDING_MODEL) and stores it in
Chroma (CHROMA_DIR, default backend/data/chroma). Safe to run again: rows are
updated by their nr. Use --rebuild after changing the model or the enrichment.
The first run downloads the embedding model once (BAAI/bge-m3 ≈ 2.3 GB).

Run from inside backend/:
    venv\\Scripts\\python.exe scripts\\build_rag_index.py
    venv\\Scripts\\python.exe scripts\\build_rag_index.py --rebuild
"""

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.ai import rag  # noqa: E402
from app.core import config  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description="Build the RAG index of the regulation catalog")
    parser.add_argument("--rebuild", action="store_true", help="drop the index and build it from scratch")
    args = parser.parse_args()

    print(f"Modeli: {config.EMBEDDING_MODEL}")
    print(f"Indeksi: {config.CHROMA_DIR}")
    started = time.time()
    result = rag.build_index(rebuild=args.rebuild)
    print(f"\nGati në {time.time() - started:.0f} s: {result['count']} rreshta në indeks, "
          f"{result['enriched']} me fjalë kyçe / shembull (pasurim).")


if __name__ == "__main__":
    main()
