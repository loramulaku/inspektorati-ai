"""Staff side of a complaint: list, details, AI analysis, confirmation.

Only inspektor and drejtor may use these routes; citizens never call them.
"""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import lokal
from app.api.deps import require_role
from app.api.routes.ligji import confirmed_out
from app.core.errors import ApiError
from app.db.models import Kategori, Kerkese, Lokacion, Perdorues
from app.db.session import get_db
from app.schemas.kategorizim import (
    AIRezultat,
    Bashkangjitje,
    KategoriteOut,
    KategorizimIn,
    KerkesaDetail,
    KompetencaIn,
    KerkesaListItem,
    Nenkategori,
)
from app.services import ekipi, harta, kompetenca, nenet, skedaret
from app.services import kategorizim as service
from app.services.anulimi import CaseBatch, case_fields

router = APIRouter(tags=["kategorizimi"])
staff = require_role("inspektor", "drejtor")

NOT_FOUND = "Kërkesa nuk u gjet"
KNOWN_STATUSES = {
    "e_re", "kategorizuar", "per_caktim", "caktuar", "ne_terren", "procesverbal", "vendim_propozuar",
    "vendim_miratuar", "mase_aktive", "riinspektim", "mbyllur", "ankese", "anuluar",
}


def _get(db, kerkesa_id, user):
    """The case, if this user may open it (STEP 37: ekipi.can_open)."""
    kerkese = db.get(Kerkese, kerkesa_id)
    if kerkese is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "kerkesa_not_found", NOT_FOUND)
    ekipi.check_open(db, kerkese, user)
    return kerkese


def _location(db, kerkese, row=None):
    """The mini-map's point; a location never tried is located first (harta.locate_case)."""
    lokacion = db.get(Lokacion, kerkese.lokacion_id) if kerkese.lokacion_id else None
    if lokacion is not None and lokacion.saktesia is None:
        harta.locate_case(db, lokacion, row)
        db.commit()
    return harta.case_location(lokacion)


def _list_item(db, kerkese):
    kategori = db.get(Kategori, kerkese.kategori_id) if kerkese.kategori_id else None
    lokacion = db.get(Lokacion, kerkese.lokacion_id) if kerkese.lokacion_id else None
    return dict(
        id=kerkese.id,
        numri_gjurmimit=kerkese.numri_gjurmimit,
        lloji=kerkese.lloji,
        status=kerkese.status,
        created_at=kerkese.created_at,
        kategoria=kategori.emri if kategori else None,
        urgjenca=kerkese.urgjenca,
        lokacioni=lokacion.pershkrimi if lokacion else None,
    )


def _detail(db, kerkese, user):
    row = service.ai_row(db, kerkese)
    ai = None
    if row is not None:
        ai = AIRezultat(
            kategoria_propozuar=row.kategoria_propozuar,
            kategori_id_propozuar=service.subcategory_id(db, row.kategoria_propozuar) if row.kategoria_propozuar else None,
            lokacioni_nxjerre=row.lokacioni_nxjerre,
            subjekti_nxjerre=row.subjekti_nxjerre,
            kohezgjatja=row.kohezgjatja,
            urgjenca_propozuar=row.urgjenca_propozuar,
            info_mungon=row.info_mungon or [],
            besueshmeria=row.besueshmeria,
            permbledhja=row.permbledhja,
            model_perdorur=row.model_perdorur,
            deshtoi=row.kategoria_propozuar is None,
            ne_pritje=row.ne_pritje,
            lokal=row.model_perdorur == lokal.MODEL_NAME,
            besueshmeri_e_ulet=service.low_confidence(row),
        )
    files = skedaret.citizen_files(db, kerkese.id)
    return KerkesaDetail(
        **_list_item(db, kerkese),
        **case_fields(db, kerkese, viewer=user),
        teksti_origjinal=kerkese.teksti_origjinal,
        kategori_id=kerkese.kategori_id,
        aplikuesi=f"{kerkese.aplikuesi_emri} {kerkese.aplikuesi_mbiemri}",
        aplikuesi_telefoni=kerkese.aplikuesi_telefoni,
        aplikuesi_email=kerkese.aplikuesi_email,
        bashkangjitjet=[Bashkangjitje(**skedaret.describe(f, files)) for f in files],
        ai=ai,
        nenet_konfirmuara=confirmed_out(db, kerkese.id),
        vendndodhja=_location(db, kerkese, row),
        # STEP 33: the director and the case's primary inspector may correct the point
        mund_korrigjoj_vendin=harta.can_place(user, kerkese),
        kompetenca=kompetenca.out(db, kerkese, user),
        mund_te_zgjedhe_nenet=nenet.may_decide(db, kerkese, user),
    )


@router.get("/kategorite", response_model=KategoriteOut)
def kategorite(db: Session = Depends(get_db), user: Perdorues = Depends(staff)):
    """The sector and its 13 subcategories (for the categorization screen)."""
    parent = service.sector(db)
    if parent is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "categories_missing", "Kategoritë nuk janë krijuar")
    return KategoriteOut(
        sektori=Nenkategori(id=parent.id, emri=parent.emri, pershkrimi=parent.pershkrimi),
        nenkategorite=[Nenkategori(id=k.id, emri=k.emri, pershkrimi=k.pershkrimi) for k in service.subcategories(db)],
    )


@router.get("/kerkesa", response_model=list[KerkesaListItem])
def list_kerkesat(
    status_filter: str = Query("e_re,per_caktim", alias="status"),
    db: Session = Depends(get_db),
    user: Perdorues = Depends(staff),
):
    """Newest complaints with the given statuses (comma-separated), at most 50."""
    statuses = [s.strip() for s in status_filter.split(",") if s.strip() in KNOWN_STATUSES]
    rows = db.scalars(
        select(Kerkese).where(Kerkese.status.in_(statuses)).order_by(Kerkese.created_at.desc(), Kerkese.id.desc()).limit(50)
    ).all()
    loaded = CaseBatch(db, rows)  # keeps the places and categories in the session: no query per row
    return [KerkesaListItem(**_list_item(db, k)) for k in loaded.kerkesat]


@router.get("/kerkesa/{kerkesa_id}", response_model=KerkesaDetail)
def detail(kerkesa_id: int, db: Session = Depends(get_db), user: Perdorues = Depends(staff)):
    """The complaint (incl. the applicant's contact data) and the AI's proposal."""
    return _detail(db, _get(db, kerkesa_id, user), user)


@router.post("/kerkesa/{kerkesa_id}/analyze", response_model=KerkesaDetail)
def analyze(kerkesa_id: int, db: Session = Depends(get_db), user: Perdorues = Depends(staff)):
    """Run (or re-run) the AI. If the AI fails the answer is still 200, with ai.deshtoi = true."""
    kerkese = service.analyze(db, _get(db, kerkesa_id, user), user, manual=True)  # a person asked: may use the reserve
    return _detail(db, kerkese, user)


@router.patch("/kerkesa/{kerkesa_id}/kategorizim", response_model=KerkesaDetail)
def confirm(
    kerkesa_id: int,
    data: KategorizimIn,
    db: Session = Depends(get_db),
    user: Perdorues = Depends(staff),
):
    """Staff confirm or correct the AI: final values; the complaint stays in the assignment queue."""
    kerkese = service.confirm(db, _get(db, kerkesa_id, user), user, data)
    return _detail(db, kerkese, user)


@router.patch("/kerkesa/{kerkesa_id}/kompetenca", response_model=KerkesaDetail)
def choose_kompetenca(
    kerkesa_id: int,
    data: KompetencaIn,
    db: Session = Depends(get_db),
    user: Perdorues = Depends(staff),
):
    """STEP 41: the team inspector of the assigned request chooses its urgency + escalation step (saved, audited,
    prefilled into the procesverbal). The director sees it read-only: 403 kompetenca_vetem_inspektori."""
    kerkese = kompetenca.choose(db, _get(db, kerkesa_id, user), user, data)
    return _detail(db, kerkese, user)
