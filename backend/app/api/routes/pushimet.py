"""Leave management (director): set a leave, record the actual return. An inspector sees their own.

data_parashikuar_kthimit is the planned RETURN day (the first day back): a leave covers its start
.. the day before. While a leave covers today the inspector is not proposed and not pickable.
Recording the return: on or before the expected date -> ne_kohe = true (tick);
later -> ne_kohe = false (warning) with a note. Either way the inspector is
available again at once.

STEP 36: a new leave starts today or later and its return is after its start. A planned leave (not
started yet) can be cancelled with an optional reason: it is kept but counts nowhere (calendar,
availability, overlap, reports), the cancellation is audited and the inspector is notified.
"""

from datetime import date, datetime

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.core.errors import ApiError
from app.db.models import AuditLog, Njoftim, Perdorues, Pushim
from app.db.session import get_db
from app.schemas.caktimi import AnulimPushimiIn, KthimIn, PushimIn, PushimOut
from app.services import assignment

router = APIRouter(tags=["pushimet"])
director = require_role("drejtor")
inspector_only = require_role("inspektor")

INSPECTOR_NOT_FOUND = "Inspektori nuk u gjet"
LEAVE_NOT_FOUND = "Pushimi nuk u gjet"
LEAVE_OVERLAP = "Inspektori ka tashmë një pushim të hapur në këto data"
ALREADY_RETURNED = "Kthimi nga ky pushim është regjistruar tashmë"
RETURN_BEFORE_START = "Data e kthimit nuk mund të jetë para fillimit të pushimit"
RETURN_IN_FUTURE = "Kthimi mund të regjistrohet vetëm pasi të ketë ndodhur (sot ose më herët)"
LATE_NOTE = "Kthim me vonesë: {days} ditë"
START_IN_PAST = "Pushimi nuk mund të fillojë në një datë që ka kaluar"
LEAVE_STARTED = "Vetëm një pushim që nuk ka filluar ende mund të anulohet"
ALREADY_CANCELLED = "Ky pushim është anuluar tashmë"
CANCELLED_TEXT = "Pushimi juaj {fillimi} – {kthimi} u anulua"


def evaluate_return(expected: date, actual: date, note=None):
    """(ne_kohe, verejtje) for a recorded return: on time = tick, late = warning + note."""
    if actual <= expected:
        return True, note
    return False, note or LATE_NOTE.format(days=(actual - expected).days)


def _name(person):
    return f"{person.emri} {person.mbiemri}" if person else None


def _out(db, leave):
    out = PushimOut.model_validate(leave)
    out.inspektori = _name(db.get(Perdorues, leave.inspektori_id))
    out.regjistruar_nga = _name(db.get(Perdorues, leave.krijuar_nga)) if leave.krijuar_nga else None
    return out


def _listed(db, query):
    query = query.where(Pushim.anuluar_me.is_(None))  # a cancelled leave never happened
    rows = db.scalars(query.order_by(Pushim.data_fillimit.desc(), Pushim.id.desc())).all()
    return [_out(db, row) for row in rows]


def _audit(db, user, veprimi, leave, new):
    db.add(AuditLog(perdoruesi_id=user.id, veprimi=veprimi, entiteti="pushim", entitet_id=leave.id,
                    vlera_re=new, eshte_ai=False))


@router.get("/pushimet", response_model=list[PushimOut])
def list_leaves(db: Session = Depends(get_db), user: Perdorues = Depends(director)):
    return _listed(db, select(Pushim))


@router.get("/pushimet/te-mia", response_model=list[PushimOut])
def my_leaves(db: Session = Depends(get_db), user: Perdorues = Depends(inspector_only)):
    """The logged-in inspector's own leaves (read-only), never anyone else's."""
    return _listed(db, select(Pushim).where(Pushim.inspektori_id == user.id))


@router.post("/inspektore/{inspektori_id}/pushim", response_model=PushimOut, status_code=status.HTTP_201_CREATED)
def set_leave(inspektori_id: int, data: PushimIn, db: Session = Depends(get_db), user: Perdorues = Depends(director)):
    inspector = db.get(Perdorues, inspektori_id)
    if inspector is None or inspector.role != "inspektor":
        raise ApiError(status.HTTP_404_NOT_FOUND, "inspector_not_found", INSPECTOR_NOT_FOUND)
    if data.data_fillimit < date.today():
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "leave_start_past", START_IN_PAST)
    if assignment.overlapping_open_leave(db, inspector.id, data.data_fillimit, data.data_parashikuar_kthimit):
        raise ApiError(status.HTTP_409_CONFLICT, "leave_overlap", LEAVE_OVERLAP)
    leave = Pushim(inspektori_id=inspector.id, lloji=data.lloji, data_fillimit=data.data_fillimit,
                   data_parashikuar_kthimit=data.data_parashikuar_kthimit, verejtje=data.verejtje,
                   krijuar_nga=user.id)
    db.add(leave)
    db.flush()
    _audit(db, user, "pushim_caktuar", leave, {
        "inspektori_id": inspector.id,
        "lloji": data.lloji,
        "data_fillimit": data.data_fillimit.isoformat(),
        "data_parashikuar_kthimit": data.data_parashikuar_kthimit.isoformat(),
    })
    db.commit()
    db.refresh(leave)
    return _out(db, leave)


@router.post("/pushim/{pushim_id}/anulo", response_model=PushimOut)
def cancel_leave(pushim_id: int, data: AnulimPushimiIn, db: Session = Depends(get_db),
                 user: Perdorues = Depends(director)):
    """Cancels a leave that has not started yet (its start is after today)."""
    leave = db.get(Pushim, pushim_id, with_for_update=True)
    if leave is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "leave_not_found", LEAVE_NOT_FOUND)
    if leave.anuluar_me is not None:
        raise ApiError(status.HTTP_409_CONFLICT, "leave_already_cancelled", ALREADY_CANCELLED)
    if leave.data_fillimit <= date.today():
        raise ApiError(status.HTTP_409_CONFLICT, "leave_started", LEAVE_STARTED)
    reason = data.arsyeja or None
    leave.anuluar_me, leave.anuluar_nga, leave.arsyeja_anulimit = datetime.now(), user.id, reason
    _audit(db, user, "pushim_anuluar", leave, {
        "inspektori_id": leave.inspektori_id,
        "data_fillimit": leave.data_fillimit.isoformat(),
        "data_parashikuar_kthimit": leave.data_parashikuar_kthimit.isoformat(),
        "arsyeja": reason,
    })
    dates = {"fillimi": leave.data_fillimit.strftime("%d.%m.%Y"),
             "kthimi": leave.data_parashikuar_kthimit.strftime("%d.%m.%Y")}
    db.add(Njoftim(perdoruesi_id=leave.inspektori_id, kerkesa_id=None, lloji="pushim", kodi="pushim_anuluar",
                   teksti=CANCELLED_TEXT.format(**dates), shenim=reason, parametrat=dates))
    db.commit()
    db.refresh(leave)
    return _out(db, leave)


@router.patch("/pushim/{pushim_id}/kthim", response_model=PushimOut)
def record_return(pushim_id: int, data: KthimIn, db: Session = Depends(get_db), user: Perdorues = Depends(director)):
    leave = db.get(Pushim, pushim_id)
    if leave is None or leave.anuluar_me is not None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "leave_not_found", LEAVE_NOT_FOUND)
    if leave.data_reale_kthimit is not None:
        raise ApiError(status.HTTP_409_CONFLICT, "leave_already_returned", ALREADY_RETURNED)
    if data.data_reale_kthimit < leave.data_fillimit:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "return_before_start", RETURN_BEFORE_START)
    if data.data_reale_kthimit > date.today():
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "return_in_future", RETURN_IN_FUTURE)
    leave.data_reale_kthimit = data.data_reale_kthimit
    leave.ne_kohe, leave.verejtje = evaluate_return(
        leave.data_parashikuar_kthimit, data.data_reale_kthimit, data.verejtje or None
    )
    _audit(db, user, "pushim_kthim", leave, {
        "data_reale_kthimit": data.data_reale_kthimit.isoformat(), "ne_kohe": leave.ne_kohe,
    })
    db.commit()
    db.refresh(leave)
    return _out(db, leave)
