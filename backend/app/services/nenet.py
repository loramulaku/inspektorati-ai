"""The legal articles of a request (STEP 24): the AI / local RAG search only SUGGESTS
(GET /kerkesa/{id}/nenet); a person confirms the ones that fit, one by one (STEP 28). STEP 41: only
the inspectors of the assigned request's team ("Gjej nenin" is the inspector's step); the director and
an inspector outside the team only see the chosen articles.
The confirmed ones (kerkesa_nenet, with who confirmed and when) are the case's legal articles:
the procesverbal shows them and its PDF prints them.

They are locked while the case's procesverbal is confirmed (the PDF records them); the
director's reopening unlocks them.
"""

from datetime import datetime

from fastapi import status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.catalog import load_catalog
from app.core.errors import ApiError
from app.db.models import AuditLog, KerkeseNen, Procesverbal
from app.services import ekipi

CLOSED_STATUSES = ("anuluar", "mbyllur")
UNASSIGNED_STATUSES = ("e_re", "per_caktim")  # no team yet: nobody chooses articles
NOT_IN_TEAM = "Vetëm inspektorët e ekipit të kërkesës së caktuar mund t'i zgjedhin nenet"
CASE_CLOSED = "Kërkesa është mbyllur ose anuluar: nenet nuk ndryshohen"
LOCKED = "Procesverbali është konfirmuar: nenet e kërkesës nuk ndryshohen (inspektori i ekipit mund ta rihapë)"
UNKNOWN = "Neni i zgjedhur nuk ekziston në katalog"
ALREADY_CONFIRMED = "Ky nen është konfirmuar tashmë për këtë rast"
NOT_CONFIRMED = "Ky nen nuk është i konfirmuar për këtë rast"


def confirmed_of(db: Session, kerkesa_id):
    """The request's confirmed articles, in the order they were confirmed."""
    return db.scalars(select(KerkeseNen).where(KerkeseNen.kerkesa_id == kerkesa_id)
                      .order_by(KerkeseNen.konfirmuar_at, KerkeseNen.id)).all()


def locked(db: Session, kerkese):
    """True while the case's procesverbal is confirmed."""
    return db.scalar(select(Procesverbal.status).where(Procesverbal.kerkesa_id == kerkese.id)) == "perfunduar"


def may_decide(db: Session, kerkese, user):
    """STEP 41: an inspector of the assigned request's team (never the director; nobody before assignment)."""
    return (user.role == "inspektor" and kerkese.status not in UNASSIGNED_STATUSES
            and ekipi.is_member(db, kerkese, user.id))


def can_confirm(db: Session, kerkese, user):
    return kerkese.status not in CLOSED_STATUSES and not locked(db, kerkese) and may_decide(db, kerkese, user)


def _check(db, kerkese, user):
    """Raise unless this user may change the request's articles now."""
    if not may_decide(db, kerkese, user):
        raise ApiError(status.HTTP_403_FORBIDDEN, "nenet_not_in_team", NOT_IN_TEAM)
    if kerkese.status in CLOSED_STATUSES:
        raise ApiError(status.HTTP_409_CONFLICT, "nenet_case_closed", CASE_CLOSED)
    if locked(db, kerkese):
        raise ApiError(status.HTTP_409_CONFLICT, "nenet_locked", LOCKED)


def _audit(db, kerkese, user, veprimi, before, after):
    db.add(AuditLog(perdoruesi_id=user.id, veprimi=veprimi, entiteti="kerkesa", entitet_id=kerkese.id,
                    kerkesa_id=kerkese.id, vlera_vjeter={"nenet": sorted(before)}, vlera_re={"nenet": sorted(after)},
                    eshte_ai=False))


def confirm(db: Session, kerkese, nr, user):
    """Confirm one catalog article on the request: who and when are recorded. Audited.
    An article is confirmed once (UNIQUE kerkesa_id + nr_katalogut)."""
    _check(db, kerkese, user)
    article = load_catalog().get(nr)
    if article is None:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "nen_not_found", UNKNOWN)
    already = ApiError(status.HTTP_409_CONFLICT, "nen_already_confirmed", ALREADY_CONFIRMED)
    before = [row.nr_katalogut for row in confirmed_of(db, kerkese.id)]
    if nr in before:
        raise already
    db.add(KerkeseNen(kerkesa_id=kerkese.id, nr_katalogut=nr, neni=(article.get("neni") or f"Nr. {nr}")[:255],
                      shkelja=article.get("shkelja"), konfirmuar_nga=user.id,
                      konfirmuar_at=datetime.now().replace(microsecond=0)))
    _audit(db, kerkese, user, "nenet_konfirmuar", before, [*before, nr])
    try:
        db.commit()
    except IntegrityError:  # a colleague confirmed the same article at the same moment
        db.rollback()
        raise already from None


def remove(db: Session, kerkese, nr, user):
    """Undo a confirmation ("Hiq"). Audited: the log keeps who removed it and when."""
    _check(db, kerkese, user)
    rows = {row.nr_katalogut: row for row in confirmed_of(db, kerkese.id)}
    if nr not in rows:
        raise ApiError(status.HTTP_404_NOT_FOUND, "nen_not_confirmed", NOT_CONFIRMED)
    db.delete(rows[nr])
    _audit(db, kerkese, user, "nenet_hequr", rows, [n for n in rows if n != nr])
    db.commit()
