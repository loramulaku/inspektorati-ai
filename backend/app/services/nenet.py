"""The legal articles of a request (STEP 24): the AI / local RAG search only SUGGESTS
(GET /kerkesa/{id}/nenet); an inspector selects and confirms the ones that fit — any inspector
while the request is not assigned yet (as with its categorization), then only the case team.
The confirmed ones (kerkesa_nenet, with who confirmed and when) are the case's legal articles:
the procesverbal shows them and its PDF prints them.

They are locked while the case's procesverbal is confirmed (the PDF records them); the
director's reopening unlocks them.
"""

from datetime import datetime

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.catalog import load_catalog
from app.core.errors import ApiError
from app.db.models import AuditLog, KerkeseNen, Procesverbal
from app.services import ekipi

CLOSED_STATUSES = ("anuluar", "mbyllur")
UNASSIGNED_STATUSES = ("e_re", "per_caktim")  # no team yet: any inspector (as for the categorization)
NOT_IN_TEAM = "Vetëm inspektorët e ekipit të kërkesës mund t'i konfirmojnë nenet"
CASE_CLOSED = "Kërkesa është mbyllur ose anuluar: nenet nuk ndryshohen"
LOCKED = "Procesverbali është konfirmuar: nenet e kërkesës nuk ndryshohen (drejtori mund ta rihapë)"
UNKNOWN = "Neni i zgjedhur nuk ekziston në katalog"


def confirmed_of(db: Session, kerkesa_id):
    """The request's confirmed articles, in the order they were confirmed."""
    return db.scalars(select(KerkeseNen).where(KerkeseNen.kerkesa_id == kerkesa_id)
                      .order_by(KerkeseNen.konfirmuar_at, KerkeseNen.id)).all()


def locked(db: Session, kerkese):
    """True while the case's procesverbal is confirmed."""
    return db.scalar(select(Procesverbal.status).where(Procesverbal.kerkesa_id == kerkese.id)) == "perfunduar"


def may_decide(db: Session, kerkese, user):
    """An inspector: any one before the request is assigned, then only the case team."""
    return user.role == "inspektor" and (kerkese.status in UNASSIGNED_STATUSES or ekipi.is_member(db, kerkese, user.id))


def can_confirm(db: Session, kerkese, user):
    return kerkese.status not in CLOSED_STATUSES and not locked(db, kerkese) and may_decide(db, kerkese, user)


def set_confirmed(db: Session, kerkese, numbers, user):
    """The inspector's selection: new articles are recorded with who / when; the ones already
    confirmed keep their record; the ones left out are removed. Audited."""
    if not may_decide(db, kerkese, user):
        raise ApiError(status.HTTP_403_FORBIDDEN, "nenet_not_in_team", NOT_IN_TEAM)
    if kerkese.status in CLOSED_STATUSES:
        raise ApiError(status.HTTP_409_CONFLICT, "nenet_case_closed", CASE_CLOSED)
    if locked(db, kerkese):
        raise ApiError(status.HTTP_409_CONFLICT, "nenet_locked", LOCKED)
    numbers = list(dict.fromkeys(numbers))
    catalog = load_catalog()
    if any(nr not in catalog for nr in numbers):
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "nen_not_found", UNKNOWN)

    current = {row.nr_katalogut: row for row in confirmed_of(db, kerkese.id)}
    before = sorted(current)
    now = datetime.now().replace(microsecond=0)
    for nr, row in current.items():
        if nr not in numbers:
            db.delete(row)
    for nr in numbers:
        if nr not in current:
            article = catalog[nr]
            db.add(KerkeseNen(kerkesa_id=kerkese.id, nr_katalogut=nr, neni=(article.get("neni") or f"Nr. {nr}")[:255],
                              shkelja=article.get("shkelja"), konfirmuar_nga=user.id, konfirmuar_at=now))
    if before != sorted(numbers):
        db.add(AuditLog(perdoruesi_id=user.id, veprimi="nenet_konfirmuar", entiteti="kerkesa", entitet_id=kerkese.id,
                        kerkesa_id=kerkese.id, vlera_vjeter={"nenet": before}, vlera_re={"nenet": sorted(numbers)},
                        eshte_ai=False))
    db.commit()
    return confirmed_of(db, kerkese.id)
