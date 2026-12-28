"""Case assignment (director-in-the-loop), inspectors and notifications.

The round-robin only PROPOSES (app/services/assignment.py); the director assigns
with POST /kerkesa/{id}/cakto — the same call for "Konfirmo" (the proposed id)
and "Zgjidh tjetër" (another id); the server records which it was.
"""

from types import SimpleNamespace
from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.core.errors import ApiError
from app.db.models import Kategori, Kerkese, KerkeseAI, Lokacion, Njoftim, Perdorues, TitullPozite
from app.db.session import get_db
from app.schemas.caktimi import (
    CaktoIn,
    ArsyejaIn,
    CaktimiOut,
    CaktimItem,
    CaktoOut,
    EkipiOut,
    InspektorOut,
    InspektorRegister,
    InspektorShort,
    NjoftimOut,
    PushimOut,
    QueueItem,
    QueueOut,
)
from app.schemas.users import UserOut
from app.schemas.kategorizim import AnetarEkipi
from app.services import anulimi, assignment, caktimi_lista, ekipi
from app.services.kategorizim import low_confidence
from app.services.users import create_user

router = APIRouter(tags=["caktimi"])
director = require_role("drejtor")

KERKESA_NOT_FOUND = "Kërkesa nuk u gjet"
TITLE_NOT_FOUND = "Titulli i pozitës nuk ekziston"


def _short(user):
    return InspektorShort(id=user.id, emri=user.emri, mbiemri=user.mbiemri)


def _queue_item(db, kerkese, batch):
    kategori = db.get(Kategori, kerkese.kategori_id) if kerkese.kategori_id else None
    lokacion = db.get(Lokacion, kerkese.lokacion_id) if kerkese.lokacion_id else None
    ai = batch.ai.get(kerkese.id)
    return QueueItem(
        id=kerkese.id,
        numri_gjurmimit=kerkese.numri_gjurmimit,
        lloji=kerkese.lloji,
        created_at=kerkese.created_at,
        kategoria=kategori.emri if kategori else None,
        urgjenca=kerkese.urgjenca,
        lokacioni=lokacion.pershkrimi if lokacion else None,
        permbledhja=ai.permbledhja if ai else None,
        teksti=kerkese.teksti_origjinal[:280],
        ai_deshtoi=bool(ai and ai.kategoria_propozuar is None and not ai.ne_pritje),
        ai_ne_pritje=bool(ai and ai.ne_pritje),
        besueshmeri_e_ulet=low_confidence(ai),
    )


@router.get("/kerkesa/per-caktim", response_model=QueueOut)
def per_caktim(db: Session = Depends(get_db), user: Perdorues = Depends(director)):
    """The director's queue, with the proposed inspector and who may be picked."""
    sector_id = assignment.complaint_sector_id(db, None)
    proposed = assignment.propose(db, sector_id)
    queue = anulimi.CaseBatch(db, assignment.queue(db))  # STEP 37: the queue in a fixed number of queries
    return QueueOut(
        propozuar=_short(proposed) if proposed else None,
        te_lire=[_short(i) for i in assignment.available_inspectors(db, sector_id)],
        kerkesat=[_queue_item(db, k, queue) for k in queue.kerkesat],
    )


def caktim_item(db, kerkese, batch, deadlines, on_leave, viewer=None):
    """A case of the page (CaseBatch: no query per case)."""
    from app.api.routes.anulimi import rast  # anulimi's routes import this module's neighbours

    ai = batch.ai.get(kerkese.id)
    procesverbal = batch.procesverbals.get(kerkese.id)
    applicant = " ".join(p for p in (kerkese.aplikuesi_emri, kerkese.aplikuesi_mbiemri) if p) or None
    return CaktimItem(
        **rast(db, kerkese, batch, viewer).model_dump(exclude={"afati"}),
        numri_protokollit=kerkese.numri_protokollit,
        aplikuesi=applicant,
        afati=deadlines.of(kerkese) if kerkese.status not in ("e_re", "kategorizuar") else None,
        data_perfundimit=kerkese.data_perfundimit,
        ne_pushim=bool(kerkese.inspektori_id and kerkese.inspektori_id in on_leave
                       and kerkese.status not in caktimi_lista.CLOSED_STATUSES),
        gati=kerkese.status in assignment.ASSIGNABLE_STATUSES and kerkese.anulim_kerkuar_nga is None,
        mund_hiqet=kerkese.status == "caktuar" and procesverbal is None,
        ai_deshtoi=bool(ai and ai.kategoria_propozuar is None and not ai.ne_pritje),
        ai_ne_pritje=bool(ai and ai.ne_pritje),
        besueshmeri_e_ulet=low_confidence(ai),
    )


@router.get("/kerkesa/caktimi", response_model=CaktimiOut)
def caktimi(tab: Literal["waiting", "assigned", "requests", "cancelled", "closed"] = "waiting",
            q: str = Query("", max_length=200), db: Session = Depends(get_db), user: Perdorues = Depends(director)):
    """STEP 39: one tab of "Caktimi i rasteve" — every case is in exactly one tab
    (app/services/caktimi_lista.py) — with the counts of all five, filtered by the search q."""
    batch = anulimi.CaseBatch(db, caktimi_lista.rows(db, tab, q))
    deadlines = caktimi_lista.Deadlines(db)
    on_leave = caktimi_lista.on_leave_ids(db)
    sector_id = assignment.complaint_sector_id(db, None)
    proposed = assignment.propose(db, sector_id) if tab == "waiting" else None
    return CaktimiOut(
        tab=tab,
        q=" ".join(caktimi_lista.words(q)),
        numrat=caktimi_lista.counts(db, q),
        rastet=[caktim_item(db, k, batch, deadlines, on_leave, user) for k in batch.kerkesat],
        propozuar=_short(proposed) if proposed else None,
        te_lire=[_short(i) for i in assignment.available_inspectors(db, sector_id)],  # also for "Ricakto"
    )


@router.post("/kerkesa/{kerkesa_id}/hiq-caktimin", response_model=CaktimItem)
def hiq_caktimin(kerkesa_id: int, data: ArsyejaIn | None = None, db: Session = Depends(get_db),
                 user: Perdorues = Depends(director)):
    """STEP 39 "Kthe në pritje": the case goes back to the queue (assigned, no procesverbal started)."""
    kerkese = db.get(Kerkese, kerkesa_id)
    if kerkese is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "kerkesa_not_found", KERKESA_NOT_FOUND)
    assignment.unassign(db, kerkese, user, data.arsyeja if data else None)
    batch = anulimi.CaseBatch(db, [kerkese])
    return caktim_item(db, kerkese, batch, caktimi_lista.Deadlines(db), caktimi_lista.on_leave_ids(db), user)


@router.post("/kerkesa/{kerkesa_id}/cakto", response_model=CaktoOut)
def cakto(kerkesa_id: int, data: CaktoIn, db: Session = Depends(get_db), user: Perdorues = Depends(director)):
    """Assign the complaint to an inspector (both buttons)."""
    kerkese = db.get(Kerkese, kerkesa_id)
    if kerkese is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "kerkesa_not_found", KERKESA_NOT_FOUND)
    kerkese, override = assignment.assign(db, kerkese, data.inspektori_id, user)
    inspector = db.get(Perdorues, kerkese.inspektori_id)
    return CaktoOut(
        kerkesa_id=kerkese.id,
        numri_gjurmimit=kerkese.numri_gjurmimit,
        status=kerkese.status,
        inspektori=_short(inspector),
        caktuar_nga=kerkese.caktuar_nga,
        caktuar_at=kerkese.caktuar_at,
        override=override,
    )


# --- the team of a case (more than one inspector) -------------------------------------------------

team_managers = require_role("drejtor", "admin")


def _case(db, kerkesa_id):
    kerkese = db.get(Kerkese, kerkesa_id)
    if kerkese is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "kerkesa_not_found", KERKESA_NOT_FOUND)
    return kerkese


def _team_out(db, kerkese, members):
    on_team = {u.id for u, _ in members}
    free = assignment.available_inspectors(db, assignment.complaint_sector_id(db, kerkese))
    return EkipiOut(
        kerkesa_id=kerkese.id,
        ekipi=[AnetarEkipi(id=u.id, emri=u.emri, mbiemri=u.mbiemri, kryesor=k, nr_karteles=u.nr_karteles)
               for u, k in members],
        te_lire=[_short(i) for i in free if i.id not in on_team],
    )


@router.get("/kerkesa/{kerkesa_id}/ekipi", response_model=EkipiOut)
def get_team(kerkesa_id: int, db: Session = Depends(get_db), user: Perdorues = Depends(team_managers)):
    kerkese = _case(db, kerkesa_id)
    return _team_out(db, kerkese, ekipi.members(db, kerkese))


@router.post("/kerkesa/{kerkesa_id}/ekipi", response_model=EkipiOut)
def add_to_team(kerkesa_id: int, data: CaktoIn, db: Session = Depends(get_db),
                user: Perdorues = Depends(team_managers)):
    """Add an extra inspector to an assigned case (the primary stays)."""
    kerkese = _case(db, kerkesa_id)
    return _team_out(db, kerkese, ekipi.add(db, kerkese, data.inspektori_id, user))


@router.delete("/kerkesa/{kerkesa_id}/ekipi/{inspektori_id}", response_model=EkipiOut)
def remove_from_team(kerkesa_id: int, inspektori_id: int, db: Session = Depends(get_db),
                     user: Perdorues = Depends(team_managers)):
    """Remove an extra inspector (the primary is changed with "Ricakto")."""
    kerkese = _case(db, kerkesa_id)
    return _team_out(db, kerkese, ekipi.remove(db, kerkese, inspektori_id, user))


@router.post("/drejtor/inspektore", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register_inspector(data: InspektorRegister, db: Session = Depends(get_db), user: Perdorues = Depends(director)):
    """The director registers an inspector; once active they join the rotation."""
    title = db.get(TitullPozite, data.titull_id)
    if title is None:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "title_not_found", TITLE_NOT_FOUND)
    return create_user(db, SimpleNamespace(
        **data.model_dump(exclude={"titull_id"}), role="inspektor", sektori_id=title.kategori_id, titull_id=title.id,
    ))


@router.get("/inspektore", response_model=list[InspektorOut])
def inspektore(db: Session = Depends(get_db), user: Perdorues = Depends(director)):
    """All inspectors with their title, today's leave and whether they can get a case now."""
    free = {i.id for i in assignment.available_inspectors(db, assignment.complaint_sector_id(db, None))}
    titles = {t.id: t.emri for t in db.scalars(select(TitullPozite))}
    result = []
    for inspector in db.scalars(select(Perdorues).where(Perdorues.role == "inspektor").order_by(Perdorues.id)):
        leave = assignment.current_leave(db, inspector.id)
        result.append(InspektorOut(
            id=inspector.id, emri=inspector.emri, mbiemri=inspector.mbiemri, email=inspector.email,
            nr_karteles=inspector.nr_karteles,
            aktiv=inspector.aktiv, titull_id=inspector.titull_id, titulli=titles.get(inspector.titull_id),
            pushimi=PushimOut.model_validate(leave) if leave else None, i_lire=inspector.id in free,
        ))
    return result


@router.get("/njoftimet", response_model=list[NjoftimOut])
def njoftimet(db: Session = Depends(get_db), user: Perdorues = Depends(require_role("inspektor", "drejtor"))):
    """The user's latest 20 in-app notifications."""
    rows = db.scalars(select(Njoftim).where(Njoftim.perdoruesi_id == user.id)
                      .order_by(Njoftim.created_at.desc(), Njoftim.id.desc()).limit(20)).all()
    result = []
    for row in rows:
        kerkese = db.get(Kerkese, row.kerkesa_id) if row.kerkesa_id else None
        result.append(NjoftimOut(
            id=row.id, kerkesa_id=row.kerkesa_id, numri_gjurmimit=kerkese.numri_gjurmimit if kerkese else None,
            lloji=row.lloji, kodi=row.kodi, teksti=row.teksti, shenim=row.shenim, parametrat=row.parametrat,
            lexuar=row.lexuar,
            created_at=row.created_at,
        ))
    return result
