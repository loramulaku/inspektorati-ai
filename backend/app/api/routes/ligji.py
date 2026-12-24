"""Legal search (RAG): find the regulation article (neni) for a complaint.

Pure local vector search (app/ai/rag.py): no Gemini, no quota.
Only inspektor and drejtor may use these routes.
"""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import rag
from app.ai.prompt import SUBCATEGORY_NAMES
from app.api.deps import require_role
from app.core import config
from app.core.errors import ApiError
from app.db.models import AuditLog, Kategori, Kerkese, Perdorues, Procesverbal
from app.db.session import get_db
from app.schemas.kategorizim import PersonRef
from app.schemas.ligji import (
    KerkesaNenetOut,
    LigjiKerkoIn,
    LigjiKerkoOut,
    NenetKonfirmuaraOut,
    NenKonfirmuar,
    NenRezultat,
)
from app.services import ekipi
from app.services import nenet as confirmed
from app.services.kategorizim import ai_row

router = APIRouter(tags=["baza ligjore"])
staff = require_role("inspektor", "drejtor")

NO_INDEX = "Baza ligjore nuk është gati: indeksi nuk është ndërtuar (scripts/build_rag_index.py)."


def _kerkese(db, kerkesa_id, user):
    """The case, if this user may open it (STEP 37: ekipi.check_open)."""
    kerkese = db.get(Kerkese, kerkesa_id)
    if kerkese is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "kerkesa_not_found", "Kërkesa nuk u gjet")
    ekipi.check_open(db, kerkese, user)
    return kerkese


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
    kerkese = _kerkese(db, kerkesa_id, user)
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
        status=kerkese.status,
        procesverbal_id=db.scalar(select(Procesverbal.id).where(Procesverbal.kerkesa_id == kerkese.id)),
        burimi_i_pyetjes=source,
        pyetja=query,
        nenkategoria=nenkategoria,
        fusha=scope,
        rezultatet=results,
        konfirmuara=confirmed_out(db, kerkese.id),
        mund_te_konfirmoje=confirmed.can_confirm(db, kerkese, user),
        bllokuar=confirmed.locked(db, kerkese),
    )


def confirmed_out(db, kerkesa_id):
    """The request's confirmed articles with who confirmed them (also used by the request detail
    and the procesverbal)."""
    result = []
    for row in confirmed.confirmed_of(db, kerkesa_id):
        person = db.get(Perdorues, row.konfirmuar_nga) if row.konfirmuar_nga else None
        result.append(NenKonfirmuar(
            nr_katalogut=row.nr_katalogut, neni=row.neni, shkelja=row.shkelja, konfirmuar_at=row.konfirmuar_at,
            konfirmuar_nga=PersonRef(id=person.id, emri=person.emri, mbiemri=person.mbiemri) if person else None,
        ))
    return result


@router.post("/kerkesa/{kerkesa_id}/nenet/{nr}", response_model=NenetKonfirmuaraOut, status_code=status.HTTP_201_CREATED)
def confirm(kerkesa_id: int, nr: int, db: Session = Depends(get_db), user: Perdorues = Depends(staff)):
    """Confirm one article (nr in the catalog) for the request (human-in-the-loop)."""
    confirmed.confirm(db, _kerkese(db, kerkesa_id, user), nr, user)
    return NenetKonfirmuaraOut(kerkesa_id=kerkesa_id, konfirmuara=confirmed_out(db, kerkesa_id))


@router.delete("/kerkesa/{kerkesa_id}/nenet/{nr}", response_model=NenetKonfirmuaraOut)
def remove(kerkesa_id: int, nr: int, db: Session = Depends(get_db), user: Perdorues = Depends(staff)):
    """Undo the confirmation of one article ("Hiq")."""
    confirmed.remove(db, _kerkese(db, kerkesa_id, user), nr, user)
    return NenetKonfirmuaraOut(kerkesa_id=kerkesa_id, konfirmuara=confirmed_out(db, kerkesa_id))
