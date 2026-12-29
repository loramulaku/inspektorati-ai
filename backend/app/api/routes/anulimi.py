"""Case cancellation (app/services/anulimi.py) and the staff case lists.

    POST /kerkesa/{id}/anulo           director: cancel (or confirm a request)
    POST /kerkesa/{id}/kerko-anulim    inspector: request a cancellation (own case)
    POST /kerkesa/{id}/refuzo-anulim   director: refuse a request
    GET  /kerkesa/anuluara             director + admin: all; inspector: own
    GET  /kerkesa/te-caktuara          director: assigned cases (+ pending requests)
    GET  /kerkesa/te-miat              inspector: own active cases
"""

from fastapi import APIRouter, Depends, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.core.errors import ApiError
from app.db.models import Kategori, Kerkese, KerkeseAI, Lokacion, Perdorues
from app.db.session import get_db
from app.schemas.caktimi import ArsyejaIn
from app.schemas.kategorizim import RastItem
from app.services import anulimi, ekipi

router = APIRouter(tags=["anulimi"])
director = require_role("drejtor")
inspector = require_role("inspektor")

NOT_FOUND = "Kërkesa nuk u gjet"
CLOSED = ("anuluar", "mbyllur")


def _get(db, kerkesa_id):
    kerkese = db.get(Kerkese, kerkesa_id)
    if kerkese is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "kerkesa_not_found", NOT_FOUND)
    return kerkese


def rast(db, kerkese, batch=None, viewer=None, deadlines=None):
    kategori = db.get(Kategori, kerkese.kategori_id) if kerkese.kategori_id else None
    lokacion = db.get(Lokacion, kerkese.lokacion_id) if kerkese.lokacion_id else None
    ai = batch.ai.get(kerkese.id) if batch is not None else db.scalar(select(KerkeseAI).where(KerkeseAI.kerkesa_id == kerkese.id))
    return RastItem(
        id=kerkese.id,
        numri_gjurmimit=kerkese.numri_gjurmimit,
        lloji=kerkese.lloji,
        status=kerkese.status,
        created_at=kerkese.created_at,
        kategoria=kategori.emri if kategori else None,
        urgjenca=kerkese.urgjenca,
        lokacioni=lokacion.pershkrimi if lokacion else None,
        teksti=kerkese.teksti_origjinal[:280],
        permbledhja=ai.permbledhja if ai else None,
        afati=deadlines.of(kerkese) if deadlines is not None else None,
        **anulimi.case_fields(db, kerkese, batch, viewer),
    )


def rasts(db, rows, viewer=None, deadlines=False):
    """A list of cases: everything loaded in a fixed number of queries (anulimi.CaseBatch)."""
    from app.services.caktimi_lista import Deadlines

    batch = anulimi.CaseBatch(db, rows)
    days = Deadlines(db) if deadlines else None
    return [rast(db, k, batch, viewer, days) for k in batch.kerkesat]


@router.post("/kerkesa/{kerkesa_id}/anulo", response_model=RastItem)
def anulo(kerkesa_id: int, data: ArsyejaIn, db: Session = Depends(get_db), user: Perdorues = Depends(director)):
    return rast(db, anulimi.cancel(db, _get(db, kerkesa_id), user, data.arsyeja))


@router.post("/kerkesa/{kerkesa_id}/kerko-anulim", response_model=RastItem)
def kerko_anulim(kerkesa_id: int, data: ArsyejaIn, db: Session = Depends(get_db), user: Perdorues = Depends(inspector)):
    return rast(db, anulimi.request(db, _get(db, kerkesa_id), user, data.arsyeja))


@router.post("/kerkesa/{kerkesa_id}/refuzo-anulim", response_model=RastItem)
def refuzo_anulim(kerkesa_id: int, data: ArsyejaIn, db: Session = Depends(get_db), user: Perdorues = Depends(director)):
    return rast(db, anulimi.refuse(db, _get(db, kerkesa_id), user, data.arsyeja))


@router.get("/kerkesa/anuluara", response_model=list[RastItem])
def anuluara(db: Session = Depends(get_db), user: Perdorues = Depends(require_role("drejtor", "admin", "inspektor"))):
    """Cancelled cases, newest first (STEP 42: by submission, as every list of the director). An inspector sees
    only their own."""
    query = select(Kerkese).where(Kerkese.status == "anuluar")
    if user.role == "inspektor":
        query = query.where(Kerkese.inspektori_id == user.id)
    return rasts(db, db.scalars(query.order_by(Kerkese.created_at.desc(), Kerkese.id.desc())))


@router.get("/kerkesa/te-caktuara", response_model=list[RastItem])
def te_caktuara(db: Session = Depends(get_db), user: Perdorues = Depends(director)):
    """Assigned, still open cases, newest first (STEP 42: by submission): the tabs "assigned" and "requests" of
    GET /kerkesa/caktimi together (STEP 39: before, only status "caktuar")."""
    from app.services import caktimi_lista

    rows = db.scalars(select(Kerkese).where(or_(caktimi_lista.tab_condition("assigned"),
                                                caktimi_lista.tab_condition("requests")))
                      .order_by(Kerkese.created_at.desc(), Kerkese.id.desc()))
    return rasts(db, rows, viewer=user)


@router.get("/kerkesa/te-miat", response_model=list[RastItem])
def te_miat(db: Session = Depends(get_db), user: Perdorues = Depends(inspector)):
    """The inspector's active cases: primary or team member (cancelled and closed ones are not active work)."""
    mine = or_(Kerkese.inspektori_id == user.id, Kerkese.id.in_(ekipi.member_case_ids(user.id)))
    rows = db.scalars(select(Kerkese).where(mine, Kerkese.status.not_in(CLOSED))
                      .order_by(Kerkese.caktuar_at.desc(), Kerkese.id.desc()))
    return rasts(db, rows, viewer=user, deadlines=True)
