"""The regulation catalog (backend/data/shp_catalog.json): 343 public-service
violations. Used now for few-shot examples, later for RAG."""

import json
from functools import lru_cache

from app.core.config import BACKEND_DIR

CATALOG_PATH = BACKEND_DIR / "data" / "shp_catalog.json"


@lru_cache(maxsize=1)
def load_catalog():
    """All catalog rows, keyed by their number (nr)."""
    rows = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    return {row["nr"]: row for row in rows}
