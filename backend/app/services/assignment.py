"""Case assignment: the algorithm PROPOSES, the director DECIDES.

Flow: a categorized complaint waits in the director's queue (status 'per_caktim').
Round-robin proposes the next available inspector; the director clicks
"Konfirmo" (the proposed one) or "Zgjidh tjetër" (another available one).
Nothing is assigned without that click.

Available = active AND not on leave today AND the title's category matches the
complaint's sector. There is one sector today ("Shërbime Publike"), so the
category check passes for everyone, but it is kept so per-category routing
works as soon as titles map to other categories. An inspector with no title
(older accounts) is not restricted.

The rotation follows ACTUAL assignments (kerkesat.caktuar_at), not proposals:
after an override, the next proposal continues after the inspector the
director really chose.
"""

import logging
from datetime import date, datetime

from fastapi import status
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.core import config
from app.core.errors import ApiError
from app.db.models import AuditLog, Kategori, Kerkese, KerkeseAI, Njoftim, Perdorues, Pushim, TitullPozite
from app.services import email
from app.services.kategorizim import sector

log = logging.getLogger(__name__)

ASSIGNABLE_STATUSES = ("per_caktim", "caktuar")  # 'caktuar' = the director reassigns

NOT_ASSIGNABLE = "Kjo kërkesë nuk pret caktim"
INSPECTOR_NOT_FOUND = "Inspektori nuk u gjet"
INSPECTOR_UNAVAILABLE = "Inspektori nuk është i disponueshëm (joaktiv ose në pushim)"
ALREADY_ASSIGNED = "Kërkesa i është caktuar tashmë këtij inspektori"
NOT_UNASSIGNABLE = "Vetëm një rast i caktuar, pa procesverbal, mund të kthehet në pritje"
UNASSIGNED_TEXT = "Kërkesa {numri} u kthye në pritje për caktim: nuk është më e juaja."
NO_INSPECTOR_TEXT = "Kërkesa {numri} pret caktim, por asnjë inspektor nuk është i disponueshëm."
ASSIGNED_TEXT = "Ju është caktuar kërkesa {numri}."
LEFT_TEXT = "Kërkesa {numri} iu caktua një inspektori tjetër."


def notify(db, user_id, kerkese, lloji, kodi, teksti, shenim=None):
    """An in-app notification; kodi is what the frontend translates (teksti = Albanian fallback)."""
    db.add(Njoftim(perdoruesi_id=user_id, kerkesa_id=kerkese.id, lloji=lloji, kodi=kodi,
                   teksti=teksti.format(numri=kerkese.numri_gjurmimit)[:255], shenim=shenim))


# --- who may get a case -------------------------------------------------------------------

# Date rule (STEP 29): data_parashikuar_kthimit is the planned RETURN day, the first day back at
# work. A leave covers data_fillimit .. the day before it. A leave whose planned return has passed
# without a recorded return no longer excludes the inspector (the calendar flags it as overdue).

def leave_covers(today=None):
    """The conditions of a leave that covers `today` (the inspector is not back yet)."""
    today = today or date.today()
    return (
        Pushim.data_fillimit <= today,
        Pushim.data_parashikuar_kthimit > today,
        Pushim.data_reale_kthimit.is_(None),
        Pushim.anuluar_me.is_(None),
    )


def on_leave_today(today=None):
    """SQL: the inspectors on a leave that covers `today`."""
    return select(Pushim.inspektori_id).where(*leave_covers(today))


def complaint_sector_id(db: Session, kerkese):
    """The complaint's sector: the parent of its subcategory, else the only sector."""
    if kerkese is not None and kerkese.kategori_id:
        kategori = db.get(Kategori, kerkese.kategori_id)
        if kategori is not None:
            return kategori.parent_id or kategori.id
    parent = sector(db)
    return parent.id if parent else None


def available_inspectors(db: Session, sector_id=None, today=None):
    """Active inspectors, not on leave today, whose title fits the sector; ordered by id."""
    query = (
        select(Perdorues)
        .outerjoin(TitullPozite, Perdorues.titull_id == TitullPozite.id)
        .where(Perdorues.role == "inspektor", Perdorues.aktiv.is_(True),
               Perdorues.id.not_in(on_leave_today(today)))
        .order_by(Perdorues.id)
    )
    if sector_id is not None:
        query = query.where(or_(Perdorues.titull_id.is_(None), TitullPozite.kategori_id == sector_id))
    return db.scalars(query).all()


def last_assigned_inspector_id(db: Session):
    """The inspector of the most recent ACTUAL assignment (the rotation pointer)."""
    return db.scalar(
        select(Kerkese.inspektori_id)
        .where(Kerkese.inspektori_id.is_not(None), Kerkese.caktuar_at.is_not(None))
        .order_by(Kerkese.caktuar_at.desc(), Kerkese.id.desc())
        .limit(1)
    )


def propose(db: Session, sector_id=None, today=None):
    """Round-robin: the next available inspector after the last assigned one (wraps)."""
    candidates = available_inspectors(db, sector_id, today)
    if not candidates:
        return None
    last = last_assigned_inspector_id(db)
    if last is None:
        return candidates[0]
    # the next id after the last one; if that inspector left the pool this still works
    return next((c for c in candidates if c.id > last), candidates[0])


# --- the queue ---------------------------------------------------------------------------------

def _audit(db, kerkese, veprimi, user, old=None, new=None):
    db.add(AuditLog(perdoruesi_id=user.id if user else None, veprimi=veprimi, entiteti="kerkesa",
                    entitet_id=kerkese.id, kerkesa_id=kerkese.id, vlera_vjeter=old, vlera_re=new, eshte_ai=False))


def enter_queue(db: Session, kerkese):
    """Move a complaint to the director's queue. If nobody can take it now, every
    active director gets an in-app notification. The caller commits."""
    kerkese.status = "per_caktim"
    if not available_inspectors(db, complaint_sector_id(db, kerkese)):
        directors = db.scalars(select(Perdorues).where(Perdorues.role == "drejtor", Perdorues.aktiv.is_(True)))
        for director in directors:
            notify(db, director.id, kerkese, "mesazh", "pa_inspektor", NO_INSPECTOR_TEXT)


def queue(db: Session):
    """Complaints waiting for the director, newest first (STEP 42: as every list of the director)."""
    return db.scalars(select(Kerkese).where(Kerkese.status == "per_caktim")
                      .order_by(Kerkese.created_at.desc(), Kerkese.id.desc())).all()


# --- the director's decision ----------------------------------------------------------------------

def assign(db: Session, kerkese, inspector_id, director):
    """Assign the complaint (both buttons end here). Records whether the director
    took the proposal or overrode it, notifies the inspector and emails them.
    A reassignment notifies the previous inspector too and clears a pending
    cancellation request (its requester no longer has the case).
    Returns (kerkese, override)."""
    if kerkese.status not in ASSIGNABLE_STATUSES:
        raise ApiError(status.HTTP_409_CONFLICT, "not_awaiting_assignment", NOT_ASSIGNABLE)
    inspector = db.get(Perdorues, inspector_id)
    if inspector is None or inspector.role != "inspektor":
        raise ApiError(status.HTTP_404_NOT_FOUND, "inspector_not_found", INSPECTOR_NOT_FOUND)
    sector_id = complaint_sector_id(db, kerkese)
    if inspector.id not in {c.id for c in available_inspectors(db, sector_id)}:
        raise ApiError(status.HTTP_409_CONFLICT, "inspector_unavailable", INSPECTOR_UNAVAILABLE)

    reassign = kerkese.status == "caktuar"
    if reassign and kerkese.inspektori_id == inspector.id:
        raise ApiError(status.HTTP_409_CONFLICT, "already_assigned_to_inspector", ALREADY_ASSIGNED)

    proposed = propose(db, sector_id)
    override = proposed is None or proposed.id != inspector.id
    veprimi = "rikaktim" if reassign else ("caktim_ndryshuar" if override else "caktim_propozuar")
    old = {"status": kerkese.status, "inspektori_id": kerkese.inspektori_id}
    previous_id = kerkese.inspektori_id if reassign else None
    request_cleared = reassign and kerkese.anulim_kerkuar_nga is not None
    if request_cleared:
        kerkese.anulim_kerkuar_nga = kerkese.anulim_kerkuar_arsyeja = kerkese.anulim_kerkuar_at = None

    kerkese.inspektori_id = inspector.id
    kerkese.caktuar_nga = director.id
    kerkese.caktuar_at = datetime.now()
    kerkese.status = "caktuar"
    from app.services import ekipi  # ekipi imports this module

    ekipi.sync_primary(db, kerkese, inspector.id, director, kerkese.caktuar_at)
    _audit(db, kerkese, veprimi, director, old=old, new={
        "inspektori_id": inspector.id,
        "propozuar_id": proposed.id if proposed else None,
        "override": override,
        "status": "caktuar",
        **({"kerkesa_anulimi_u_hoq": True} if request_cleared else {}),
    })
    notify(db, inspector.id, kerkese, "caktim", "kerkesa_caktuar", ASSIGNED_TEXT)
    if previous_id:
        notify(db, previous_id, kerkese, "ndryshim_statusi", "kerkesa_larguar", LEFT_TEXT)
    db.commit()
    db.refresh(kerkese)
    _email_inspector(db, kerkese, inspector)
    return kerkese, override


def unassign(db: Session, kerkese, director, arsyeja=None):
    """STEP 39 "Kthe në pritje": an assigned case on which no procesverbal was started goes back to the
    director's queue. Its team leaves it (each member notified), a pending cancellation request is
    cleared; the rotation pointer forgets it (caktuar_at). Audited."""
    from app.db.models import KerkesaInspektor, Procesverbal

    db.refresh(kerkese, with_for_update=True)  # two clicks at once: the second sees the first's result
    started = db.scalar(select(Procesverbal.id).where(Procesverbal.kerkesa_id == kerkese.id).limit(1))
    if kerkese.status != "caktuar" or started is not None:
        raise ApiError(status.HTTP_409_CONFLICT, "cannot_unassign", NOT_UNASSIGNABLE)
    note = " ".join(str(arsyeja or "").split())[:500] or None
    rows = db.scalars(select(KerkesaInspektor).where(KerkesaInspektor.kerkesa_id == kerkese.id,
                                                     KerkesaInspektor.aktiv.is_(True))).all()
    members = {row.inspektori_id for row in rows} | ({kerkese.inspektori_id} if kerkese.inspektori_id else set())
    old = {"status": kerkese.status, "inspektori_id": kerkese.inspektori_id, "ekipi": sorted(members)}
    for row in rows:
        row.aktiv = False
        row.kryesor = False
    kerkese.inspektori_id = kerkese.caktuar_nga = kerkese.caktuar_at = None
    kerkese.anulim_kerkuar_nga = kerkese.anulim_kerkuar_arsyeja = kerkese.anulim_kerkuar_at = None
    enter_queue(db, kerkese)
    _audit(db, kerkese, "caktim_hequr", director, old=old, new={"status": "per_caktim", "arsyeja": note})
    for member in sorted(members):
        notify(db, member, kerkese, "ndryshim_statusi", "kerkesa_kthyer_ne_pritje", UNASSIGNED_TEXT, shenim=note)
    db.commit()
    db.refresh(kerkese)
    return kerkese


def _email_inspector(db, kerkese, inspector):
    """After the commit: an email problem must never undo the assignment."""
    kategori = db.get(Kategori, kerkese.kategori_id) if kerkese.kategori_id else None
    ai = db.scalar(select(KerkeseAI).where(KerkeseAI.kerkesa_id == kerkese.id))
    summary = (ai.permbledhja if ai and ai.permbledhja else kerkese.teksti_origjinal[:300])
    link = f"{config.FRONTEND_ORIGINS[0]}/kerkesat/{kerkese.id}/kategorizim"
    body = "\n".join([
        f"Përshëndetje {inspector.emri},",
        "",
        f"Drejtori ju ka caktuar kërkesën {kerkese.numri_gjurmimit}.",
        f"Nënkategoria: {kategori.emri if kategori else '—'}",
        f"Urgjenca: {kerkese.urgjenca or '—'}",
        f"Përmbledhja: {summary}",
        "",
        f"Hapeni kërkesën: {link}",
        "",
        "Inspektorati — Komuna e Vushtrrisë",
    ])
    email.send(inspector.email, f"Kërkesë e re e caktuar: {kerkese.numri_gjurmimit}", body)


# --- leave state of inspectors (for the director's pages) -------------------------------------------

def current_leave(db: Session, inspector_id, today=None):
    today = today or date.today()
    return db.scalar(select(Pushim).where(
        Pushim.inspektori_id == inspector_id,
        Pushim.data_fillimit <= today,
        Pushim.data_parashikuar_kthimit > today,
        Pushim.data_reale_kthimit.is_(None),
        Pushim.anuluar_me.is_(None),
    ))


def overlapping_open_leave(db: Session, inspector_id, start, end):
    """A leave of this inspector, not closed by a return, that overlaps a new leave from `start`
    with its return on `end`: both cover their start .. the day before their return."""
    return db.scalar(select(Pushim).where(
        Pushim.inspektori_id == inspector_id,
        Pushim.data_reale_kthimit.is_(None),
        Pushim.anuluar_me.is_(None),
        and_(Pushim.data_fillimit < end, Pushim.data_parashikuar_kthimit > start),
    ))
