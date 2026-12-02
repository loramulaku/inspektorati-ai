"""The legal knowledge base (STEP 26): laws split into articles, stored in dokumentet_ligjore /
nenet_ligjore and embedded into the LOCAL RAG index (same model and Chroma as app/ai/rag.py, in
its own collection "ligjet"; the SHP catalog collection is untouched).

Sources:
- backend/data/ligjet/nenet_referenca.json — the articles transcribed from the verified
  reference referenca-ligjore-afatet.md (LPPA 98/99/127, Ligji 08/L-067, Ligji 06/L-081).
  tekst_zyrtar says whether a text is the exact official wording or a faithful summary.
- an official law (PDF or text) added later: parse_law_text() splits it at its "Neni N"
  headings (scripts/build_legal_kb.py --pdf).

Retrieval only (no training, no Gemini): search() embeds the question and returns the closest
articles. find_article() is the exact lookup of a law number + article.
"""

import json
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import rag
from app.core import config
from app.core.config import BACKEND_DIR
from app.db.models import DokumentLigjor, NenLigjor

COLLECTION = "ligjet"
DATA_DIR = BACKEND_DIR / "data" / "ligjet"
REFERENCE = DATA_DIR / "nenet_referenca.json"
SNIPPET = 320
OFFICIAL = "tekst zyrtar"

HEADING = re.compile(r"^[ \t]*Neni[ \t]+(\d+(?:\.\d+)?)[ \t]*(?:[-–—:.][ \t]*(.*?))?[ \t]*$", re.M | re.I)
LAW_NUMBER = re.compile(r"\b(\d{2}/L-\d{3})\b", re.I)
ARTICLE = re.compile(r"\bnen(?:i|it)\s+(\d+(?:\.\d+)?)", re.I)


# --- parsing --------------------------------------------------------------------------------------

def parse_law_text(text):
    """A law's text → [{"neni", "titulli", "teksti"}] at its "Neni N" headings. The title is the
    rest of the heading line, else the next short line. A number met twice (a table of contents
    before the body) keeps its longest text."""
    found = {}
    headings = list(HEADING.finditer(text))
    for index, match in enumerate(headings):
        end = headings[index + 1].start() if index + 1 < len(headings) else len(text)
        lines = [line.strip() for line in text[match.end():end].splitlines() if line.strip()]
        title = (match.group(2) or "").strip()
        if not title and lines and len(lines[0]) <= 150 and not re.match(r"^\d+[.)]", lines[0]):
            title = lines.pop(0)
        body = "\n".join(lines)
        if not body:
            continue
        number = match.group(1)
        if number not in found or len(body) > len(found[number]["teksti"]):
            found[number] = {"neni": number, "titulli": title[:200] or None, "teksti": body}
    return list(found.values())


def read_pdf(path):
    from pypdf import PdfReader

    return "\n".join(page.extract_text() or "" for page in PdfReader(str(path)).pages)


def load_reference(path=REFERENCE):
    """The laws of the reference file: [{"numri", "titulli", "nenet": [...]}]."""
    return json.loads(path.read_text(encoding="utf-8"))["ligjet"]


def parse_reference(baza_ligjore):
    """(law number, article) named in a legal-basis text, e.g. "LPPA (Ligji Nr. 05/L-031), Neni 127"
    → ("05/L-031", "127"); a missing part is None."""
    law = LAW_NUMBER.search(baza_ligjore or "")
    article = ARTICLE.search(baza_ligjore or "")
    return (law.group(1).upper() if law else None, article.group(1) if article else None)


# --- the database ---------------------------------------------------------------------------------

def vector_ref(numri, neni, index):
    return f"{numri}:{neni or f'p{index}'}"


def ingest(db: Session, laws, skedari=None):
    """Store laws and their articles (idempotent: a law is matched by its number and its
    articles are replaced)."""
    articles = 0
    for law in laws:
        doc = db.scalar(select(DokumentLigjor).where(DokumentLigjor.numri == law["numri"]))
        if doc is None:
            doc = DokumentLigjor(numri=law["numri"], titulli=law["titulli"][:200])
            db.add(doc)
            db.flush()
        doc.titulli = law["titulli"][:200]
        doc.skedari_path = law.get("skedari") or skedari
        doc.versioni = law.get("versioni") or "referencë"
        doc.statusi = "aktive"
        for old in db.scalars(select(NenLigjor).where(NenLigjor.dokument_id == doc.id)).all():
            db.delete(old)
        db.flush()
        for index, article in enumerate(law["nenet"], start=1):
            db.add(NenLigjor(dokument_id=doc.id, numri_nenit=article.get("neni"), titulli=article.get("titulli"),
                             teksti=article["teksti"], tekst_zyrtar=bool(article.get("tekst_zyrtar")),
                             vector_ref=vector_ref(law["numri"], article.get("neni"), index)))
        doc.nr_neneve = len(law["nenet"])
        articles += len(law["nenet"])
    db.commit()
    return {"ligje": len(laws), "nene": articles}


def official_numbers(db: Session):
    """The laws already stored from their official text (a reference summary never replaces them)."""
    return set(db.scalars(select(DokumentLigjor.numri).where(DokumentLigjor.versioni == OFFICIAL)).all())


def active_articles(db: Session):
    return db.execute(
        select(NenLigjor, DokumentLigjor).join(DokumentLigjor, NenLigjor.dokument_id == DokumentLigjor.id)
        .where(DokumentLigjor.statusi == "aktive").order_by(DokumentLigjor.id, NenLigjor.id)
    ).all()


def find_article(db: Session, numri, neni):
    """The exact article of a law (an "98.2" falls back to its article "98"), or None."""
    if not numri or not neni:
        return None
    for candidate in dict.fromkeys([neni, neni.split(".")[0]]):
        row = db.execute(
            select(NenLigjor, DokumentLigjor).join(DokumentLigjor, NenLigjor.dokument_id == DokumentLigjor.id)
            .where(DokumentLigjor.numri == numri, DokumentLigjor.statusi == "aktive", NenLigjor.numri_nenit == candidate)
        ).first()
        if row:
            return row
    return None


# --- the index ------------------------------------------------------------------------------------

def document_text(article, doc):
    heading = f"Neni {article.numri_nenit}" if article.numri_nenit else "Nen"
    return f"{doc.titulli} — {heading}: {article.titulli or ''}. {article.teksti}"


def build_index(db: Session, rebuild=False, path=None):
    """Embed the active articles into the "ligjet" collection; articles no longer stored are
    removed from the index. Returns {"count", "model"}."""
    client = rag.client(path)
    if rebuild:
        try:
            client.delete_collection(COLLECTION)
        except Exception:
            pass  # nothing to delete
    collection = client.get_or_create_collection(COLLECTION, metadata={"hnsw:space": "cosine"})
    rows = active_articles(db)
    ids = [article.vector_ref for article, _ in rows]
    stale = [i for i in collection.get(include=[])["ids"] if i not in set(ids)]
    if stale:
        collection.delete(ids=stale)
    for start in range(0, len(rows), 16):
        batch = rows[start:start + 16]
        texts = [document_text(article, doc) for article, doc in batch]
        collection.upsert(
            ids=[article.vector_ref for article, _ in batch],
            embeddings=rag.embed(texts),
            documents=texts,
            metadatas=[{
                "ligji_numri": doc.numri or "",
                "ligji_titulli": doc.titulli,
                "neni": article.numri_nenit or "",
                "titulli": article.titulli or "",
                "teksti": article.teksti[:2000],
                "tekst_zyrtar": bool(article.tekst_zyrtar),
            } for article, doc in batch],
        )
    return {"count": collection.count(), "model": config.EMBEDDING_MODEL}


def _collection(path=None):
    try:
        found = rag.client(path).get_collection(COLLECTION)
    except Exception as error:
        raise rag.RagUnavailable("Baza ligjore nuk është ndërtuar.") from error
    if found.count() == 0:
        raise rag.RagUnavailable("Baza ligjore është bosh.")
    return found


def article_out(numri, titulli_ligjit, neni, titulli, teksti, tekst_zyrtar, similarity=None):
    return {
        "ligji_numri": numri or None,
        "ligji_titulli": titulli_ligjit,
        "neni": neni or None,
        "titulli": titulli or None,
        "teksti": teksti if len(teksti) <= SNIPPET else teksti[:SNIPPET].rsplit(" ", 1)[0] + " …",
        "tekst_zyrtar": bool(tekst_zyrtar),
        "ngjashmeria": similarity,
        "perputhje_e_dobet": similarity is not None and similarity < config.RAG_MIN_SIMILARITY,
    }


def search(query, k=3, path=None):
    """The k articles closest in meaning to the question, best first."""
    collection = _collection(path)
    found = collection.query(query_embeddings=rag.embed([query], query=True), n_results=min(k, collection.count()),
                             include=["metadatas", "distances"])
    results = []
    for meta, distance in zip(found["metadatas"][0], found["distances"][0]):
        similarity = round(max(0.0, min(1.0, 1.0 - distance)), 4)
        results.append(article_out(meta["ligji_numri"], meta["ligji_titulli"], meta["neni"], meta["titulli"],
                                   meta["teksti"], meta["tekst_zyrtar"], similarity))
    return results
