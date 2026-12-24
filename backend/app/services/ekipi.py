"""The team of a case: more than one inspector may work on it.

Round-robin still proposes ONE primary inspector and the director confirms it
(app/services/assignment.py). The director may then ADD extra inspectors and
REMOVE the extra ones; "Ricakto" changes the primary. kerkesat.inspektori_id
stays the primary pointer (kept in sync here), so all older code keeps working.

A removed / replaced inspector's row stays with aktiv = false (history).
"""

from datetime import datetime

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.db.models import AuditLog, KerkesaInspektor, Perdorues, Procesverbal, ProcesverbalInspektor
from app.services import assignment

NOT_ASSIGNED = "Ekipi mund të ndryshohet vetëm për një kërkesë të caktuar"
ALREADY_IN_TEAM = "Ky inspektor është tashmë në ekipin e kërkesës"
NOT_IN_TEAM = "Ky inspektor nuk është në ekipin e kërkesës"
CANNOT_REMOVE_PRIMARY = "Inspektori kryesor nuk mund të hiqet; përdorni «Ricakto»"
ADDED_TEXT = "U shtuat në ekipin e kërkesës {numri}."
REMOVED_TEXT = "U hoqët nga ekipi i kërkesës {numri}."


def _rows(db, kerkese):
    return db.scalars(select(KerkesaInspektor).where(KerkesaInspektor.kerkesa_id == kerkese.id)).all()


def members(db: Session, kerkese, rows=None):
    """[(user, kryesor)] of the active team, the primary first. A case assigned before
    teams existed (no row yet) still has its primary from kerkesat.inspektori_id.
    rows: the case's team rows when already loaded (a list of cases, anulimi.CaseBatch)."""
    result, seen = [], set()
    if kerkese.inspektori_id:
        primary = db.get(Perdorues, kerkese.inspektori_id)
        if primary is not None:
            result.append((primary, True))
            seen.add(primary.id)
    rows = [r for r in (_rows(db, kerkese) if rows is None else rows) if r.aktiv and r.inspektori_id not in seen]
    for row in sorted(rows, key=lambda r: (r.caktuar_at or datetime.min, r.id)):
        user = db.get(Perdorues, row.inspektori_id)
        if user is not None:
            result.append((user, False))
    return result


def is_member(db: Session, kerkese, user_id):
    if kerkese.inspektori_id == user_id:
        return True
    return db.scalar(select(KerkesaInspektor.id).where(
        KerkesaInspektor.kerkesa_id == kerkese.id, KerkesaInspektor.inspektori_id == user_id,
        KerkesaInspektor.aktiv.is_(True))) is not None


# STEP 37: who may open a case — its detail with the complainant's contact data, its files, its
# articles and its type. While it waits for assignment any inspector may (STEP 19: whoever takes it
# categorizes it); once assigned only the director and the inspectors who work on it.
UNASSIGNED_STATUSES = ("e_re", "per_caktim")
CASE_FORBIDDEN = "Ky rast nuk është i juaji: e hapin vetëm drejtori dhe inspektorët që punojnë në të."


def can_open(db: Session, kerkese, user):
    """The director; any inspector while the case is unassigned; then its inspectors: the team (also a
    member removed later: the work they did stays theirs) and the inspectors of its procesverbale."""
    if user.role == "drejtor":
        return True
    if user.role != "inspektor":
        return False
    if kerkese.status in UNASSIGNED_STATUSES or kerkese.inspektori_id == user.id:
        return True
    if db.scalar(select(KerkesaInspektor.id).where(KerkesaInspektor.kerkesa_id == kerkese.id,
                                                   KerkesaInspektor.inspektori_id == user.id)) is not None:
        return True
    own_pv = select(Procesverbal.id).where(Procesverbal.kerkesa_id == kerkese.id, Procesverbal.inspektori_id == user.id)
    acting = (select(ProcesverbalInspektor.id).join(Procesverbal, Procesverbal.id == ProcesverbalInspektor.procesverbal_id)
              .where(Procesverbal.kerkesa_id == kerkese.id, ProcesverbalInspektor.inspektori_id == user.id))
    return db.scalar(own_pv.limit(1)) is not None or db.scalar(acting.limit(1)) is not None


def check_open(db: Session, kerkese, user):
    if not can_open(db, kerkese, user):
        raise ApiError(status.HTTP_403_FORBIDDEN, "case_forbidden", CASE_FORBIDDEN)


def member_case_ids(user_id):
    """SQL: the ids of the cases where this inspector is an active team member."""
    return select(KerkesaInspektor.kerkesa_id).where(
        KerkesaInspektor.inspektori_id == user_id, KerkesaInspektor.aktiv.is_(True))


def sync_primary(db: Session, kerkese, inspector_id, director, when):
    """Called by assignment.assign(): the chosen inspector becomes the primary member;
    the previous primary leaves the team. The caller commits."""
    rows = {r.inspektori_id: r for r in _rows(db, kerkese)}
    for row in rows.values():
        if row.kryesor and row.inspektori_id != inspector_id:
            row.kryesor = False
            row.aktiv = False
    # a previous primary from before teams existed has no row: nothing to deactivate
    row = rows.get(inspector_id)
    if row is None:
        row = KerkesaInspektor(kerkesa_id=kerkese.id, inspektori_id=inspector_id)
        db.add(row)
    row.kryesor = True
    row.aktiv = True
    row.caktuar_nga = director.id if director else None
    row.caktuar_at = when


def _audit(db, kerkese, veprimi, user, inspector_id):
    db.add(AuditLog(perdoruesi_id=user.id, veprimi=veprimi, entiteti="kerkesa", entitet_id=kerkese.id,
                    kerkesa_id=kerkese.id, vlera_re={"inspektori_id": inspector_id}, eshte_ai=False))


def _check_assigned(kerkese):
    if kerkese.status != "caktuar" or not kerkese.inspektori_id:
        raise ApiError(status.HTTP_409_CONFLICT, "team_case_not_assigned", NOT_ASSIGNED)


def add(db: Session, kerkese, inspector_id, director):
    """Add an extra inspector (active, not on leave, title fits the sector)."""
    _check_assigned(kerkese)
    inspector = db.get(Perdorues, inspector_id)
    if inspector is None or inspector.role != "inspektor":
        raise ApiError(status.HTTP_404_NOT_FOUND, "inspector_not_found", assignment.INSPECTOR_NOT_FOUND)
    if is_member(db, kerkese, inspector.id):
        raise ApiError(status.HTTP_409_CONFLICT, "already_in_team", ALREADY_IN_TEAM)
    free = assignment.available_inspectors(db, assignment.complaint_sector_id(db, kerkese))
    if inspector.id not in {i.id for i in free}:
        raise ApiError(status.HTTP_409_CONFLICT, "inspector_unavailable", assignment.INSPECTOR_UNAVAILABLE)

    row = db.scalar(select(KerkesaInspektor).where(
        KerkesaInspektor.kerkesa_id == kerkese.id, KerkesaInspektor.inspektori_id == inspector.id))
    if row is None:
        row = KerkesaInspektor(kerkesa_id=kerkese.id, inspektori_id=inspector.id)
        db.add(row)
    row.kryesor = False
    row.aktiv = True
    row.caktuar_nga = director.id
    row.caktuar_at = datetime.now()
    _audit(db, kerkese, "inspektor_shtuar", director, inspector.id)
    assignment.notify(db, inspector.id, kerkese, "caktim", "ekip_shtuar", ADDED_TEXT)
    db.commit()
    return members(db, kerkese)


def remove(db: Session, kerkese, inspector_id, director):
    """Remove an extra inspector (the primary is changed with "Ricakto")."""
    _check_assigned(kerkese)
    if inspector_id == kerkese.inspektori_id:
        raise ApiError(status.HTTP_409_CONFLICT, "cannot_remove_primary", CANNOT_REMOVE_PRIMARY)
    row = db.scalar(select(KerkesaInspektor).where(
        KerkesaInspektor.kerkesa_id == kerkese.id, KerkesaInspektor.inspektori_id == inspector_id,
        KerkesaInspektor.aktiv.is_(True)))
    if row is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "not_in_team", NOT_IN_TEAM)
    row.aktiv = False
    _audit(db, kerkese, "inspektor_hequr", director, inspector_id)
    assignment.notify(db, inspector_id, kerkese, "ndryshim_statusi", "ekip_hequr", REMOVED_TEXT)
    db.commit()
    return members(db, kerkese)
