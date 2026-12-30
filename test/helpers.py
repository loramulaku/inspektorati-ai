"""Values shared by several test files."""

import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
# E2E_FRONTEND_DIR: another copy of the frontend (e.g. a worktree of an older commit, for "before" screenshots)
FRONTEND_DIR = Path(os.getenv("E2E_FRONTEND_DIR") or ROOT_DIR / "frontend")

# The tests' own database; the real `inspektorati` is never used by tests. TEST_DB_NAME (e.g. inspektorati_test_b)
# gives a second run its own database, so the backend suite and the browser tests can run at the same time.
TEST_DB_NAME = os.getenv("TEST_DB_NAME") or "inspektorati_test"
assert TEST_DB_NAME.startswith("inspektorati_test"), "the tests only ever use an inspektorati_test* database"

# Password given to every user the tests create.
PASSWORD = "Fjalekalim!1"

# Catalog rows in the small RAG index the tests build (see rag_index in conftest.py):
# the rows the tests expect to find, plus every 9th row as distractors.
RAG_TARGETS = {
    "ndricimi": 120,   # street lighting (uncertain penalty)
    "lumi": 241,       # waste thrown into a river
    "gropimi": 196,    # digging a public surface without a permit
    "ngrohja": 337,    # central heating not started (uncertain penalty)
}
RAG_TEST_ROWS = sorted(set(RAG_TARGETS.values()) | set(range(3, 344, 9)))

# Subcategory labels of some test-index rows (as scripts/enrich_catalog.py would write
# them), so the subcategory-scoped search is tested on the real model.
RAG_TEST_LABELS = {
    120: "Ndriçim publik",
    337: "Ngrohje qendrore",
    338: "Ngrohje qendrore",
    340: "Ngrohje qendrore",
    196: "Rrugë & Trotuar / Gërmime",
    241: "Mbeturina & Pastërti",
}
