"""The procesverbal (inspection minutes): app/services/procesverbal.py.

    POST /kerkesa/{id}/procesverbal     inspector on the case team: create the draft (defaults filled)
    GET  /procesverbal/{id}             team / director / admin
    PATCH /procesverbal/{id}            team inspector: autosave (partial), drafts only
    POST /procesverbal/{id}/perfundo    team inspector: "Konfirmo përfundimin" (+ PDF)
    POST /procesverbal/{id}/rihap       director: reopen a confirmed one
    GET  /procesverbal/{id}/pdf         the generated PDF (confirmed only)
    GET  /procesverbal/{id}/opsionet    the editor's dropdowns (measures, legal bases, inspectors)
    GET  /procesverbalet?status=        the list (inspector: own team's; director / admin: all)
"""

from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.core import config
from app.core.errors import ApiError
from app.db.models import BazaLigjore, Kerkese, MaseShkallezimi, Perdorues, Procesverbal
from app.db.session import get_db
from app.schemas.kategorizim import PersonRef
from app.schemas.procesverbal import (
    BazaShort,
    InspektorOpsion,
    MasaOut,
    ProcesverbalListItem,
    ProcesverbalOpsionet,
    ProcesverbalOut,
    ProcesverbalUpdate,
    PVInspektorOut,
)
from app.services import procesverbal as service

router = APIRouter(tags=["procesverbal"])
staff = require_role("inspektor", "drejtor", "admin")
inspector = require_role("inspektor")
director = require_role("drejtor")

KERKESA_NOT_FOUND = "Kërkesa nuk u gjet"


def _person(db, user_id):
    user = db.get(Perdorues, user_id) if user_id else None
    return PersonRef(id=user.id, emri=user.emri, mbiemri=user.mbiemri) if user else None


def _out(db, pv, user):
    kerkese = db.get(Kerkese, pv.kerkesa_id)
    masa = db.get(MaseShkallezimi, pv.masa_id) if pv.masa_id else None
    pdf = service.latest_pdf(db, pv) if pv.status == "perfunduar" else None
    fields = {name: getattr(pv, name) for name in ProcesverbalOut.model_fields if hasattr(Procesverbal, name)}
    return ProcesverbalOut(**{
        **fields,
        "numri_gjurmimit": kerkese.numri_gjurmimit,
        "inspektoret": [PVInspektorOut.model_validate(r) for r in service.inspectors_of(db, pv)],
        "bazat": [BazaShort(id=b.id, titulli=b.titulli, attachment_id=b.attachment_id, aktiv=b.aktiv)
                  for b in service.bazat_of(db, pv)],
        "masa": masa.emri if masa else None,
        "pdf_attachment_id": pdf.id if pdf else None,
        "krijuar_nga": _person(db, pv.inspektori_id),
        "perfunduar_nga": _person(db, pv.perfunduar_nga),
        "mund_ta_ndryshoje": service.can_edit(db, pv, user),
        "mund_ta_rihape": service.can_reopen(db, pv, user),
    })


def _visible(db, procesverbal_id, user):
    pv = service.get(db, procesverbal_id)
    service.check_view(db, pv, user)
    return pv


@router.post("/kerkesa/{kerkesa_id}/procesverbal", response_model=ProcesverbalOut,
             status_code=status.HTTP_201_CREATED)
def create(kerkesa_id: int, db: Session = Depends(get_db), user: Perdorues = Depends(inspector)):
    kerkese = db.get(Kerkese, kerkesa_id)
    if kerkese is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "kerkesa_not_found", KERKESA_NOT_FOUND)
    return _out(db, service.create(db, kerkese, user), user)


@router.get("/procesverbalet", response_model=list[ProcesverbalListItem])
def list_all(statusi: Literal["draft", "perfunduar"] | None = Query(None, alias="status"), db: Session = Depends(get_db),
             user: Perdorues = Depends(staff)):
    query = service.visible_query(user)
    if statusi:
        query = query.where(Procesverbal.status == statusi)
    rows = db.scalars(query.order_by(Procesverbal.updated_at.desc(), Procesverbal.id.desc())).unique()
    result = []
    for pv in rows:
        kerkese = db.get(Kerkese, pv.kerkesa_id)
        result.append(ProcesverbalListItem(
            id=pv.id, kerkesa_id=pv.kerkesa_id, numri_gjurmimit=kerkese.numri_gjurmimit, numri_serik=pv.numri_serik,
            status=pv.status, subjekti=pv.subjekti, data_fillimit=pv.data_fillimit,
            inspektoret=[r.emri_plote for r in service.inspectors_of(db, pv)],
            updated_at=pv.updated_at, perfunduar_at=pv.perfunduar_at,
        ))
    return result


@router.get("/procesverbal/{procesverbal_id}", response_model=ProcesverbalOut)
def read(procesverbal_id: int, db: Session = Depends(get_db), user: Perdorues = Depends(staff)):
    return _out(db, _visible(db, procesverbal_id, user), user)


@router.patch("/procesverbal/{procesverbal_id}", response_model=ProcesverbalOut)
def autosave(procesverbal_id: int, data: ProcesverbalUpdate, db: Session = Depends(get_db),
             user: Perdorues = Depends(staff)):
    pv = service.get(db, procesverbal_id)
    return _out(db, service.update(db, pv, data.model_dump(exclude_unset=True), user), user)


@router.post("/procesverbal/{procesverbal_id}/perfundo", response_model=ProcesverbalOut)
def confirm(procesverbal_id: int, db: Session = Depends(get_db), user: Perdorues = Depends(staff)):
    pv = service.get(db, procesverbal_id)
    return _out(db, service.confirm(db, pv, user), user)


@router.post("/procesverbal/{procesverbal_id}/rihap", response_model=ProcesverbalOut)
def reopen(procesverbal_id: int, db: Session = Depends(get_db), user: Perdorues = Depends(director)):
    pv = service.get(db, procesverbal_id)
    return _out(db, service.reopen(db, pv, user), user)


@router.get("/procesverbal/{procesverbal_id}/pdf")
def pdf(procesverbal_id: int, db: Session = Depends(get_db), user: Perdorues = Depends(staff)):
    pv = _visible(db, procesverbal_id, user)
    attachment = service.latest_pdf(db, pv) if pv.status == "perfunduar" else None
    if attachment is None:
        raise ApiError(status.HTTP_409_CONFLICT, "procesverbal_not_final", service.NOT_FINAL)
    path = (config.UPLOAD_DIR / attachment.path).resolve()
    if not path.is_relative_to(config.UPLOAD_DIR) or not path.is_file():
        raise ApiError(status.HTTP_404_NOT_FOUND, "file_not_found", "Skedari nuk u gjet")
    return FileResponse(path, media_type="application/pdf", filename=f"{pv.numri_serik}.pdf")


@router.get("/procesverbal/{procesverbal_id}/opsionet", response_model=ProcesverbalOpsionet)
def options(procesverbal_id: int, db: Session = Depends(get_db), user: Perdorues = Depends(staff)):
    pv = _visible(db, procesverbal_id, user)
    picked = {b.id for b in service.bazat_of(db, pv)}
    bazat = db.scalars(select(BazaLigjore).order_by(BazaLigjore.titulli))
    inspectors = db.scalars(select(Perdorues).where(Perdorues.role == "inspektor", Perdorues.aktiv.is_(True))
                            .order_by(Perdorues.emri, Perdorues.mbiemri))
    return ProcesverbalOpsionet(
        masat=[MasaOut.model_validate(m) for m in db.scalars(select(MaseShkallezimi).order_by(MaseShkallezimi.rendi))],
        bazat=[BazaShort(id=b.id, titulli=b.titulli, attachment_id=b.attachment_id, aktiv=b.aktiv)
               for b in bazat if b.aktiv or b.id in picked],
        inspektoret=[InspektorOpsion(id=i.id, emri=i.emri, mbiemri=i.mbiemri, nr_karteles=i.nr_karteles,
                                     email=i.email, telefoni=i.telefoni) for i in inspectors],
    )
