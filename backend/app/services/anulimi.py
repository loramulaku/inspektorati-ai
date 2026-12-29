"""Case cancellation. Two paths:

1. The director cancels directly (with a reason).
2. The inspector of an assigned case REQUESTS a cancellation (with a reason);
   the case stays 'caktuar', flagged, until the director confirms (-> path 1,
   the inspector's reason is kept if the director gives none) or refuses.

A cancelled case keeps its inspector (the original one is still known) but
leaves every active list. The citizen sees it as closed; the reason is internal.
Every step is audited (eshte_ai=false) and the other side is notified.
"""

from collections import defaultdict
from datetime import datetime

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.db.models import (
    AuditLog, Kategori, KerkesaInspektor, KerkeseAI, KerkeseNen, Lokacion, MaseShkallezimi, Perdorues, Procesverbal,
    VendimGjobe,
)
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


def _fine_state(db, procesverbal, batch=None, viewer=None):
    from app.services import vendim_gjobe  # STEP 35

    return vendim_gjobe.button_state(db, procesverbal, batch, viewer=viewer) if procesverbal else None


class CaseBatch:
    """Everything the case lists show about many cases, in a fixed number of queries (STEP 37: the lists made
    five or six queries per case — 333 for the director's 55 assigned cases). The rows looked up with db.get
    (people, places, categories, measures) are loaded into the session and kept referenced here, so those
    lookups no longer reach the database."""

    def __init__(self, db, kerkesat):
        self.kerkesat = list(kerkesat)
        ids = [k.id for k in self.kerkesat]
        self.procesverbals, self.team, self.ai, self.decisions, self.articles, self._keep = {}, defaultdict(list), {}, {}, {}, []
        if not ids:
            return
        self.procesverbals = {pv.kerkesa_id: pv for pv in db.scalars(select(Procesverbal).where(Procesverbal.kerkesa_id.in_(ids)))}
        for row in db.scalars(select(KerkesaInspektor).where(KerkesaInspektor.kerkesa_id.in_(ids))):
            self.team[row.kerkesa_id].append(row)
        self.ai = {row.kerkesa_id: row for row in db.scalars(select(KerkeseAI).where(KerkeseAI.kerkesa_id.in_(ids)))}
        # STEP 40: how many articles each case has confirmed ("Gjej nenin" on the inspector's list)
        self.articles = dict(db.execute(select(KerkeseNen.kerkesa_id, func.count()).where(KerkeseNen.kerkesa_id.in_(ids))
                                        .group_by(KerkeseNen.kerkesa_id)).all())
        pv_ids = [pv.id for pv in self.procesverbals.values()]
        if pv_ids:
            self.decisions = {d.procesverbal_aktiv: d for d in
                              db.scalars(select(VendimGjobe).where(VendimGjobe.procesverbal_aktiv.in_(pv_ids)))}
        people = {k.inspektori_id for k in self.kerkesat} | {k.anulim_kerkuar_nga for k in self.kerkesat}
        people |= {k.anuluar_nga for k in self.kerkesat} | {r.inspektori_id for rows in self.team.values() for r in rows}
        for model, wanted in ((Perdorues, people), (Lokacion, {k.lokacion_id for k in self.kerkesat}),
                              (Kategori, {k.kategori_id for k in self.kerkesat}),
                              (MaseShkallezimi, {pv.masa_id for pv in self.procesverbals.values()})):
            wanted.discard(None)
            if wanted:
                self._keep += db.scalars(select(model).where(model.id.in_(wanted))).all()

    def has_articles(self, kerkesa_id):
        return kerkesa_id in self.articles

    def article_count(self, kerkesa_id):
        return self.articles.get(kerkesa_id, 0)


def case_fields(db, kerkese, batch=None, viewer=None):
    """Who has the case, and its cancellation request / cancellation (for the staff screens). With a CaseBatch
    (a list of cases) nothing is asked case by case. viewer: the director gets no draft decision to open (STEP 40)."""
    if batch is not None:
        procesverbal = batch.procesverbals.get(kerkese.id)
    else:
        procesverbal = db.scalar(select(Procesverbal).where(Procesverbal.kerkesa_id == kerkese.id))
    team = ekipi.members(db, kerkese, rows=batch.team.get(kerkese.id, []) if batch is not None else None)
    return dict(
        inspektori=_person(db, kerkese.inspektori_id),
        ekipi=[AnetarEkipi(id=u.id, emri=u.emri, mbiemri=u.mbiemri, kryesor=kryesor, nr_karteles=u.nr_karteles)
               for u, kryesor in team],
        procesverbal_id=procesverbal.id if procesverbal else None,
        procesverbal_status=procesverbal.status if procesverbal else None,
        vendim_gjobe=_fine_state(db, procesverbal, batch, viewer),
        nenet_numri=batch.article_count(kerkese.id) if batch is not None else db.scalar(
            select(func.count()).select_from(KerkeseNen).where(KerkeseNen.kerkesa_id == kerkese.id)),
        caktuar_at=kerkese.caktuar_at,
        shkallezim_nivel=kerkese.shkallezim_nivel,
        kompetenca_zgjedhur=kerkese.kompetenca_zgjedhur_at is not None,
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
