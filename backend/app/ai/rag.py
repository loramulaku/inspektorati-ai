"""RAG: find the article (neni) of the regulation that fits a complaint.

Retrieval, not training: every catalog row (backend/data/shp_catalog.json) is
turned into a vector by a LOCAL embedding model (sentence-transformers,
EMBEDDING_MODEL) and stored in a LOCAL Chroma database (CHROMA_DIR). A search
embeds the question the same way and returns the closest rows. No Gemini, no
quota, works offline, and citizen text never leaves the server.

Indexing enrichment: if backend/data/shp_catalog_enriched.json has plain-
language keywords and an example citizen sentence for a row (written once by
scripts/enrich_catalog.py), they are added to that row's text, to bridge
informal citizen wording and the formal regulation wording. The same file gives
each row its subcategory (one of the 13), stored as metadata: a search can be
scoped to the complaint's subcategory, and falls back to the whole catalog
when that subcategory has no rows in the index.
"""

import json
import logging
import re
import threading
import time
from functools import lru_cache

from app.ai.catalog import load_catalog
from app.core import config
from app.core.config import BACKEND_DIR

COLLECTION = "shp_catalog"
ENRICHED_PATH = BACKEND_DIR / "data" / "shp_catalog_enriched.json"
SOURCE = "shp_catalog.json"

# Penalty text that is NOT final: the inspector must verify it.
UNCERTAIN_PENALTY = re.compile(r"verifik|nuk\s+përcakt|nuk\s+identifik|qartë|nuk\s+parashik", re.IGNORECASE)

_lock = threading.Lock()
_client_lock = threading.Lock()
# under "uvicorn", so the timings show in the backend's window without any logging setup
log = logging.getLogger("uvicorn.rag")


class RagUnavailable(Exception):
    """The index is missing or empty (run scripts/build_rag_index.py)."""


# --- texts --------------------------------------------------------------------------

def is_penalty_uncertain(neni_ndeshkues, gjoba):
    """True when the penalty article or the fine is not clearly defined."""
    return bool(UNCERTAIN_PENALTY.search(neni_ndeshkues or "") or UNCERTAIN_PENALTY.search(gjoba or ""))


def load_enrichment(path=ENRICHED_PATH):
    """{nr: {"fjale_kyce": [...], "shembull": "...", "nenkategoria": "..."}} or {} when not created yet."""
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {int(nr): value for nr, value in data.get("rreshta", {}).items()}


def has_text(enrichment):
    """True when the enrichment adds keywords / an example (not just a subcategory label)."""
    return bool(enrichment and (enrichment.get("fjale_kyce") or enrichment.get("shembull")))


def document_text(row, enrichment=None):
    """What gets embedded for one catalog row."""
    text = f"{row['shkelja']} {row['pershkrimi']}"
    # only keywords / example change the text (a subcategory label alone does not)
    if has_text(enrichment):
        keywords = ", ".join(enrichment.get("fjale_kyce", []))
        example = enrichment.get("shembull", "")
        text += f" Fjalë kyçe: {keywords}. Shembull: {example}"
    return text


# --- model & database (loaded once: by warm_up() at startup, else on first use) ----------------

@lru_cache(maxsize=2)
def _model(name):
    from sentence_transformers import SentenceTransformer

    try:  # the downloaded copy, without asking huggingface.co for updates (slow, fails offline)
        return SentenceTransformer(name, device="cpu", local_files_only=True)
    except OSError:  # not downloaded yet
        return SentenceTransformer(name, device="cpu")


def model():
    with _lock:  # two first requests at once must not load the model twice
        return _model(config.EMBEDDING_MODEL)


def embed(texts, query=False):
    """Normalized vectors (cosine). e5 models need their query/passage prefixes."""
    if "e5" in config.EMBEDDING_MODEL.lower():
        texts = [("query: " if query else "passage: ") + t for t in texts]
    vectors = model().encode(texts, normalize_embeddings=True, batch_size=8, show_progress_bar=False)
    return vectors.tolist()


@lru_cache(maxsize=4)
def _client(path):
    import chromadb
    from chromadb.config import Settings

    return chromadb.PersistentClient(path=path, settings=Settings(anonymized_telemetry=False))


def client(path=None):
    with _client_lock:  # the warm-up and a first request may open the same folder at once
        return _client(str(path or config.CHROMA_DIR))


def _collection(path=None):
    try:
        found = client(path).get_collection(COLLECTION)
    except Exception as error:  # chromadb raises NotFoundError / ValueError depending on version
        raise RagUnavailable("Indeksi ligjor nuk është ndërtuar.") from error
    if found.count() == 0:
        raise RagUnavailable("Indeksi ligjor është bosh.")
    return found


def warm_up():
    """Load the model and open the index with one real search, so no user waits for it (about
    10 s: importing torch, then reading the weights). Never raises: a search tries again."""
    start = time.perf_counter()
    try:
        model()
        loaded = time.perf_counter()
        search("ngrohja", k=1)
    except RagUnavailable as error:
        log.warning("RAG: modeli u ngarkua, por %s", error)
    except Exception:  # noqa: BLE001 — the rest of the backend works without the legal search
        log.exception("RAG: ngarkimi i modelit dështoi")
    else:
        log.info("RAG: gati për kërkim pas %.1f s (modeli %s: %.1f s)", time.perf_counter() - start,
                 config.EMBEDDING_MODEL, loaded - start)


def start_warm_up():
    """warm_up() in a daemon thread: the backend answers at once and can stop at any time.
    A search that arrives meanwhile waits for the same load (_lock), never starts a second one."""
    global _warm_up_thread
    thread = threading.Thread(target=warm_up, name="rag-warm-up", daemon=True)
    _warm_up_thread = thread
    thread.start()
    return thread


_warm_up_thread = None


def wait_for_warm_up(timeout=300):
    """Block until the start-up warm-up is over (at once when there is none). STEP 46: a categorization
    running while the warm-up still imports torch could hang for good (two threads importing at once)."""
    thread = _warm_up_thread
    if thread is not None and thread is not threading.current_thread():
        thread.join(timeout)


# --- building the index ----------------------------------------------------------------------

def build_index(rows=None, rebuild=False, path=None, enrichment=None, log=print):
    """Embed catalog rows into Chroma. Idempotent: rows are upserted by their nr.
    rebuild=True starts from an empty collection."""
    rows = list(rows if rows is not None else load_catalog().values())
    enrichment = load_enrichment() if enrichment is None else enrichment
    db = client(path)
    if rebuild:
        try:
            db.delete_collection(COLLECTION)
        except Exception:
            pass  # nothing to delete
    collection = db.get_or_create_collection(COLLECTION, metadata={"hnsw:space": "cosine"})

    enriched = 0
    batch_size = 16
    for start in range(0, len(rows), batch_size):
        batch = rows[start:start + batch_size]
        texts = []
        for row in batch:
            extra = enrichment.get(row["nr"])
            enriched += has_text(extra)
            texts.append(document_text(row, extra))
        collection.upsert(
            ids=[str(row["nr"]) for row in batch],
            embeddings=embed(texts),
            documents=texts,
            metadatas=[{
                "nr": row["nr"],
                "neni": row["neni"] or "",
                "kategoria": row["kategoria"] or "",
                "subjekti": row["subjekti"] or "",
                "neni_ndeshkues": row["neni_ndeshkues"] or "",
                "gjoba": row["gjoba"] or "",
                "enriched": has_text(enrichment.get(row["nr"])),
                "nenkategoria": (enrichment.get(row["nr"]) or {}).get("nenkategoria") or "",
            } for row in batch],
        )
        log(f"  {min(start + batch_size, len(rows))}/{len(rows)} rreshta")
    return {"count": collection.count(), "enriched": enriched, "model": config.EMBEDDING_MODEL}


def enriched_in_index(path=None):
    """How many indexed rows include the enrichment (the file may be ahead of the index)."""
    metadatas = _collection(path).get(include=["metadatas"])["metadatas"]
    return sum(bool(m.get("enriched")) for m in metadatas)


# --- searching -----------------------------------------------------------------------------------

def scope_size(nenkategoria, path=None):
    """How many indexed rows belong to this subcategory."""
    if not nenkategoria:
        return 0
    return len(_collection(path).get(where={"nenkategoria": nenkategoria}, include=[])["ids"])


def search(query, k=None, path=None, nenkategoria=None, with_scope=False):
    """The k catalog rows closest to the question, best first. With `nenkategoria`
    only that subcategory's rows are searched; if it has none, the whole catalog is.
    with_scope=True returns (results, scope) where scope is the subcategory searched
    or None for the whole catalog."""
    start = time.perf_counter()
    collection = _collection(path)
    size = scope_size(nenkategoria, path)
    scope = nenkategoria if size else None
    k = max(1, min(k or config.RAG_TOP_K, size or collection.count()))
    opened = time.perf_counter()
    model()  # timed apart: instant, unless the warm-up is still loading it
    ready = time.perf_counter()
    vectors = embed([query], query=True)
    embedded = time.perf_counter()
    found = collection.query(query_embeddings=vectors, n_results=k,
                             include=["metadatas", "distances"],
                             **({"where": {"nenkategoria": scope}} if scope else {}))
    done = time.perf_counter()
    log.info("RAG: kërkimi %.0f ms (indeksi %.0f, modeli %.0f, embedding %.0f, Chroma %.0f)",
             *(1000 * seconds for seconds in (done - start, opened - start, ready - opened,
                                              embedded - ready, done - embedded)))
    catalog = load_catalog()
    results = []
    for meta, distance in zip(found["metadatas"][0], found["distances"][0]):
        row = catalog.get(int(meta["nr"]), {})
        similarity = round(max(0.0, min(1.0, 1.0 - distance)), 4)
        results.append({
            "nr": int(meta["nr"]),
            "neni": meta["neni"],
            "shkelja": row.get("shkelja", ""),
            "pershkrimi": row.get("pershkrimi", ""),
            "kategoria": meta["kategoria"],
            "subjekti": meta["subjekti"],
            "neni_ndeshkues": meta["neni_ndeshkues"],
            "gjoba": meta["gjoba"],
            "denimi_i_pasigurt": is_penalty_uncertain(meta["neni_ndeshkues"], meta["gjoba"]),
            # cosine distance 0..2 -> similarity 1..0 (negative similarities are shown as 0)
            "ngjashmeria": similarity,
            # a weak match: the inspector must check the article
            "perputhje_e_dobet": similarity < config.RAG_MIN_SIMILARITY,
            "nenkategoria": meta.get("nenkategoria") or None,
            "burimi": f"{SOURCE} · nr {int(meta['nr'])}",
        })
    return (results, scope) if with_scope else results
