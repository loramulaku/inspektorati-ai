"""Legal search (RAG): find the regulation article (neni) for a complaint.

Pure local vector search (app/ai/rag.py): no Gemini, no quota.
Only inspektor and drejtor may use these routes.
"""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.ai import rag
from app.ai.prompt import SUBCATEGORY_NAMES
from app.api.deps import require_role
from app.core import config
from app.core.errors import ApiError
from app.db.models import AuditLog, Kategori, Kerkese, Perdorues
from app.db.session import get_db
from app.schemas.ligji import KerkesaNenetOut, LigjiKerkoIn, LigjiKerkoOut, NenRezultat
from app.services.kategorizim import ai_row

router = APIRouter(tags=["baza ligjore"])
staff = require_role("inspektor", "drejtor")

NO_INDEX = "Baza ligjore nuk është gati: indeksi nuk është ndërtuar (scripts/build_rag_index.py)."


def _search(query, k, nenkategoria=None):
    """(results, scope): scope = the subcategory searched, None = the whole catalog."""
    if nenkategoria not in SUBCATEGORY_NAMES:
        nenkategoria = None  # only the AI's 13 have labelled catalog rows
    try:
        results, scope = rag.search(query, k, nenkategoria=nenkategoria, with_scope=True)
    except rag.RagUnavailable:
        raise ApiError(status.HTTP_503_SERVICE_UNAVAILABLE, "rag_index_missing", NO_INDEX) from None
    return [NenRezultat(**r) for r in results], scope


@router.post("/ligji/kerko", response_model=LigjiKerkoOut)
def kerko(data: LigjiKerkoIn, user: Perdorues = Depends(staff)):
    """Manual search in the regulation ("Kërko në bazën ligjore"), optionally in one subcategory."""
    results, scope = _search(data.query, data.k, data.nenkategoria)
    return LigjiKerkoOut(query=data.query, fusha=scope, rezultatet=results)


@router.get("/kerkesa/{kerkesa_id}/nenet", response_model=KerkesaNenetOut)
def nenet(
    kerkesa_id: int,
    k: int = Query(default=config.RAG_TOP_K, ge=1, le=10),
    db: Session = Depends(get_db),
    user: Perdorues = Depends(staff),
):
    """The articles closest to this complaint. Uses the AI's formal summary when it
    exists (bridges citizen wording and regulation wording), otherwise the citizen's text,
    and searches the complaint's subcategory first (the whole catalog if it has no rows)."""
    kerkese = db.get(Kerkese, kerkesa_id)
    if kerkese is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "kerkesa_not_found", "Kërkesa nuk u gjet")
    proposal = ai_row(db, kerkese)
    summary = proposal.permbledhja if proposal else None
    source, query = ("permbledhja_ai", summary) if summary else ("teksti_qytetarit", kerkese.teksti_origjinal)
    kategori = db.get(Kategori, kerkese.kategori_id) if kerkese.kategori_id else None
    nenkategoria = kategori.emri if kategori else None
    results, scope = _search(query, k, nenkategoria)

    db.add(AuditLog(
        perdoruesi_id=user.id,
        veprimi="rag_nenet",
        entiteti="kerkesa",
        entitet_id=kerkese.id,
        kerkesa_id=kerkese.id,
        vlera_re={
            "burimi_i_pyetjes": source,
            "fusha": scope,
            "modeli": config.EMBEDDING_MODEL,
            "rezultatet": [{"nr": r.nr, "neni": r.neni, "ngjashmeria": r.ngjashmeria} for r in results[:3]],
        },
        eshte_ai=True,
    ))
    db.commit()
    return KerkesaNenetOut(
        kerkesa_id=kerkese.id,
        numri_gjurmimit=kerkese.numri_gjurmimit,
        burimi_i_pyetjes=source,
        pyetja=query,
        nenkategoria=nenkategoria,
        fusha=scope,
        rezultatet=results,
    )
