"""Case cancellation. Two paths:

1. The director cancels directly (with a reason).
2. The inspector of an assigned case REQUESTS a cancellation (with a reason);
   the case stays 'caktuar', flagged, until the director confirms (-> path 1,
   the inspector's reason is kept if the director gives none) or refuses.

A cancelled case keeps its inspector (the original one is still known) but
leaves every active list. The citizen sees it as closed; the reason is internal.
Every step is audited (eshte_ai=false) and the other side is notified.
"""

from datetime import datetime

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.db.models import AuditLog, Perdorues, Procesverbal
from app.schemas.kategorizim import AnetarEkipi, Anulimi, AnulimKerkuar, PersonRef
from app.services import ekipi
from app.services.assignment import notify

NOT_CANCELLABLE_STATUSES = ("anuluar", "mbyllur")

ALREADY_CLOSED = "Kjo kërkesë është tashmë e anuluar ose e mbyllur"
REASON_REQUIRED = "Shkruani arsyen e anulimit"
NOT_YOUR_CASE = "Mund të kërkoni anulim vetëm për rastet që ju janë caktuar"
NOT_ASSIGNED = "Anulimi mund të kërkohet vetëm për një rast të caktuar"
ALREADY_REQUESTED = "Për këtë rast është kërkuar tashmë anulimi"
NO_REQUEST = "Për këtë rast nuk ka kërkesë për anulim"

CANCELLED_TEXT = "Kërkesa {numri} u anulua nga drejtori."
REQUESTED_TEXT = "Inspektori kërkon anulimin e kërkesës {numri}."
REFUSED_TEXT = "Kërkesa juaj për anulimin e {numri} u refuzua."


def _audit(db, kerkese, veprimi, user, old, new):
    db.add(AuditLog(perdoruesi_id=user.id, veprimi=veprimi, entiteti="kerkesa", entitet_id=kerkese.id,
                    kerkesa_id=kerkese.id, vlera_vjeter=old, vlera_re=new, eshte_ai=False))


def _clean(text):
    return (text or "").strip() or None


def _person(db, user_id):
    user = db.get(Perdorues, user_id) if user_id else None
    return PersonRef(id=user.id, emri=user.emri, mbiemri=user.mbiemri) if user else None


def _fine_state(db, procesverbal):
    from app.services import vendim_gjobe  # STEP 35

    return vendim_gjobe.button_state(db, procesverbal) if procesverbal else None


def case_fields(db, kerkese):
    """Who has the case, and its cancellation request / cancellation (for the staff screens)."""
    procesverbal = db.scalar(select(Procesverbal).where(Procesverbal.kerkesa_id == kerkese.id))
    return dict(
        inspektori=_person(db, kerkese.inspektori_id),
        ekipi=[AnetarEkipi(id=u.id, emri=u.emri, mbiemri=u.mbiemri, kryesor=kryesor, nr_karteles=u.nr_karteles)
               for u, kryesor in ekipi.members(db, kerkese)],
        procesverbal_id=procesverbal.id if procesverbal else None,
        procesverbal_status=procesverbal.status if procesverbal else None,
        vendim_gjobe=_fine_state(db, procesverbal),
        caktuar_at=kerkese.caktuar_at,
        anulim_kerkuar=AnulimKerkuar(
            nga=_person(db, kerkese.anulim_kerkuar_nga), arsyeja=kerkese.anulim_kerkuar_arsyeja,
            at=kerkese.anulim_kerkuar_at,
        ) if kerkese.anulim_kerkuar_nga else None,
        anulimi=Anulimi(
            nga=_person(db, kerkese.anuluar_nga), arsyeja=kerkese.arsyeja_anulimit, at=kerkese.anuluar_at,
        ) if kerkese.status == "anuluar" else None,
    )


def _clear_request(kerkese):
    kerkese.anulim_kerkuar_nga = kerkese.anulim_kerkuar_arsyeja = kerkese.anulim_kerkuar_at = None


def cancel(db: Session, kerkese, director, arsyeja=None):
    """Path 1 (also the director's confirmation of a request)."""
    if kerkese.status in NOT_CANCELLABLE_STATUSES:
        raise ApiError(status.HTTP_409_CONFLICT, "kerkesa_already_closed", ALREADY_CLOSED)
    requested = kerkese.anulim_kerkuar_nga is not None
    reason = _clean(arsyeja) or (kerkese.anulim_kerkuar_arsyeja if requested else None)
    if not reason:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "reason_required", REASON_REQUIRED)

    old = {"status": kerkese.status, "inspektori_id": kerkese.inspektori_id,
           "anulim_kerkuar_nga": kerkese.anulim_kerkuar_nga}
    kerkese.status = "anuluar"
    kerkese.arsyeja_anulimit = reason
    kerkese.anuluar_nga = director.id
    kerkese.anuluar_at = datetime.now()
    _clear_request(kerkese)
    _audit(db, kerkese, "anulim", director, old, {
        "status": "anuluar", "arsyeja": reason, "pas_kerkeses": requested,
    })
    if kerkese.inspektori_id:
        notify(db, kerkese.inspektori_id, kerkese, "anulim", "kerkesa_anuluar", CANCELLED_TEXT, shenim=reason)
    db.commit()
    db.refresh(kerkese)
    return kerkese


def request(db: Session, kerkese, inspector, arsyeja):
    """Path 2: the case's own inspector asks for a cancellation."""
    if kerkese.inspektori_id != inspector.id:
        raise ApiError(status.HTTP_403_FORBIDDEN, "not_your_case", NOT_YOUR_CASE)
    if kerkese.status != "caktuar":
        raise ApiError(status.HTTP_409_CONFLICT, "not_assigned", NOT_ASSIGNED)
    if kerkese.anulim_kerkuar_nga is not None:
        raise ApiError(status.HTTP_409_CONFLICT, "cancellation_already_requested", ALREADY_REQUESTED)
    reason = _clean(arsyeja)
    if not reason:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "reason_required", REASON_REQUIRED)

    kerkese.anulim_kerkuar_nga = inspector.id
    kerkese.anulim_kerkuar_arsyeja = reason
    kerkese.anulim_kerkuar_at = datetime.now()
    _audit(db, kerkese, "anulim_kerkese", inspector, {"status": kerkese.status}, {"arsyeja": reason})
    directors = db.scalars(select(Perdorues).where(Perdorues.role == "drejtor", Perdorues.aktiv.is_(True)))
    for director in directors:
        notify(db, director.id, kerkese, "anulim", "anulim_kerkuar", REQUESTED_TEXT, shenim=reason)
    db.commit()
    db.refresh(kerkese)
    return kerkese


def refuse(db: Session, kerkese, director, arsyeja=None):
    """The director keeps the case going: the request is cleared, the status stays."""
    if kerkese.anulim_kerkuar_nga is None:
        raise ApiError(status.HTTP_409_CONFLICT, "no_cancellation_request", NO_REQUEST)
    inspector_id = kerkese.anulim_kerkuar_nga
    note = _clean(arsyeja)
    old = {"anulim_kerkuar_nga": inspector_id, "arsyeja": kerkese.anulim_kerkuar_arsyeja}
    _clear_request(kerkese)
    _audit(db, kerkese, "anulim_refuzuar", director, old, {"shenim": note, "status": kerkese.status})
    notify(db, inspector_id, kerkese, "anulim", "anulim_refuzuar", REFUSED_TEXT, shenim=note)
    db.commit()
    db.refresh(kerkese)
    return kerkese
