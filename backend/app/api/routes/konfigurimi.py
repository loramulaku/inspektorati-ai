"""The admin's procesverbal lists (STEP 23): what the procesverbal dropdowns offer.

    /admin/arsyet-devijimit           GET / POST / PATCH {id} / DELETE {id}   reasons for deviating from the checklist
    /admin/llojet-mostrave            GET / POST / PATCH {id} / DELETE {id}   kinds of samples taken
    /admin/llojet-inspektimit         GET / POST / PATCH {id} / DELETE {id}   inspection types: title, description,
                                      optional source PDF (multipart; the file via GET /attachments/{id}/download)
    /admin/masat                      GET / POST / PATCH {id} / DELETE {id}   the measures: name, description and
                                      whether the procesverbal asks for a date (kerkon_date + its label emri_dates);
                                      STEP 44: added ones too, deactivated / deleted when unused (audited). The 4
                                      escalation steps (rendi 1–4) are edited only.

Admin only. An entry a procesverbal uses cannot be deleted (409 *_in_use): it is deactivated
instead, and stays on the procesverbals that already picked it.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.core.errors import ApiError
from app.db.models import AuditLog, ArsyeDevijimi, LlojInspektimi, LlojMostre, MaseShkallezimi, Perdorues, Procesverbal, \
    ProcesverbalMoster
from app.db.session import get_db
from app.schemas.procesverbal import EmerIn, EmerOut, EmerPatch, LlojInspektimiOut, MasaIn, MasaOut, MasaPatch
from app.services import skedaret

router = APIRouter(prefix="/admin", tags=["konfigurimi i procesverbalit"])
admin = require_role("admin")


# --- the two name-only lists ---------------------------------------------------------------------------

def _name_list(path, model, usage_column, code, not_found, in_use):
    """GET / POST / PATCH / DELETE for a list of {emri, aktiv} entries."""

    def usage(db, entry_id):
        return db.scalar(select(func.count()).where(usage_column == entry_id))

    def out(db, entry):
        return EmerOut(id=entry.id, emri=entry.emri, aktiv=entry.aktiv, ne_perdorim=usage(db, entry.id))

    def get(db, entry_id):
        entry = db.get(model, entry_id)
        if entry is None:
            raise ApiError(status.HTTP_404_NOT_FOUND, f"{code}_not_found", not_found)
        return entry

    @router.get(path, response_model=list[EmerOut], name=f"{code}_list")
    def list_entries(db: Session = Depends(get_db), user: Perdorues = Depends(admin)):
        return [out(db, e) for e in db.scalars(select(model).order_by(model.id))]

    @router.post(path, response_model=EmerOut, status_code=status.HTTP_201_CREATED, name=f"{code}_create")
    def create(data: EmerIn, db: Session = Depends(get_db), user: Perdorues = Depends(admin)):
        entry = model(emri=data.emri, aktiv=True)
        db.add(entry)
        db.commit()
        db.refresh(entry)
        return out(db, entry)

    @router.patch(path + "/{entry_id}", response_model=EmerOut, name=f"{code}_edit")
    def edit(entry_id: int, data: EmerPatch, db: Session = Depends(get_db), user: Perdorues = Depends(admin)):
        entry = get(db, entry_id)
        for field, value in data.model_dump(exclude_unset=True).items():
            if value is not None:  # neither the name nor the flag can be emptied
                setattr(entry, field, value)
        db.commit()
        db.refresh(entry)
        return out(db, entry)

    @router.delete(path + "/{entry_id}", status_code=status.HTTP_204_NO_CONTENT, name=f"{code}_delete")
    def delete(entry_id: int, db: Session = Depends(get_db), user: Perdorues = Depends(admin)):
        entry = get(db, entry_id)
        if usage(db, entry.id):
            raise ApiError(status.HTTP_409_CONFLICT, f"{code}_in_use", in_use)
        db.delete(entry)
        db.commit()
        return Response(status_code=status.HTTP_204_NO_CONTENT)


_name_list("/arsyet-devijimit", ArsyeDevijimi, Procesverbal.devijimi_arsyeja_id, "arsye",
           "Arsyeja nuk u gjet",
           "Kjo arsye përdoret në procesverbale: çaktivizojeni në vend që ta fshini")
_name_list("/llojet-mostrave", LlojMostre, ProcesverbalMoster.lloji_mostres_id, "moster",
           "Lloji i mostrës nuk u gjet",
           "Ky lloj mostre përdoret në procesverbale: çaktivizojeni në vend që ta fshini")


# --- inspection types (title + description + optional source PDF) ------------------------------------

TYPE_NOT_FOUND = "Lloji i inspektimit nuk u gjet"
TYPE_IN_USE = "Ky lloj inspektimi përdoret në procesverbale: çaktivizojeni në vend që ta fshini"
TYPE_TITLE_INVALID = "Titulli duhet të ketë 2 deri në 160 karaktere"
FILE_REQUIRED = "Bashkangjitni dokumentin PDF"
TYPES_FOLDER = "llojet_inspektimit"


def _type_usage(db, type_id):
    return db.scalar(select(func.count()).select_from(Procesverbal).where(Procesverbal.lloji_inspektimit_id == type_id))


def _type_out(db, kind):
    return LlojInspektimiOut(id=kind.id, titulli=kind.titulli, pershkrimi=kind.pershkrimi,
                             attachment_id=kind.attachment_id, aktiv=kind.aktiv, created_at=kind.created_at,
                             ne_perdorim=_type_usage(db, kind.id))


def _type(db, type_id):
    kind = db.get(LlojInspektimi, type_id)
    if kind is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "lloj_inspektimi_not_found", TYPE_NOT_FOUND)
    return kind


def _type_title(value):
    title = (value or "").strip()
    if not 2 <= len(title) <= 160:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "lloj_inspektimi_title_invalid", TYPE_TITLE_INVALID)
    return title


def _save_pdf(db, upload, user):
    return skedaret.save_file(db, upload, user, TYPES_FOLDER, "lloj_inspektimi_file_required", FILE_REQUIRED,
                              pdf_only=True)


@router.get("/llojet-inspektimit", response_model=list[LlojInspektimiOut])
def list_types(db: Session = Depends(get_db), user: Perdorues = Depends(admin)):
    return [_type_out(db, k) for k in db.scalars(select(LlojInspektimi).order_by(LlojInspektimi.id))]


@router.post("/llojet-inspektimit", response_model=LlojInspektimiOut, status_code=status.HTTP_201_CREATED)
def create_type(
    titulli: Annotated[str, Form()] = "",
    pershkrimi: Annotated[str, Form()] = "",
    file: Annotated[UploadFile | None, File()] = None,
    db: Session = Depends(get_db),
    user: Perdorues = Depends(admin),
):
    kind = LlojInspektimi(titulli=_type_title(titulli), pershkrimi=pershkrimi.strip() or None, aktiv=True)
    try:
        if skedaret.has_file(file):
            kind.attachment_id = _save_pdf(db, file, user).id
        db.add(kind)
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(kind)
    return _type_out(db, kind)


@router.patch("/llojet-inspektimit/{type_id}", response_model=LlojInspektimiOut)
def edit_type(
    type_id: int,
    titulli: Annotated[str | None, Form()] = None,
    pershkrimi: Annotated[str | None, Form()] = None,
    aktiv: Annotated[bool | None, Form()] = None,
    hiq_skedarin: Annotated[bool, Form()] = False,  # remove the PDF
    file: Annotated[UploadFile | None, File()] = None,
    db: Session = Depends(get_db),
    user: Perdorues = Depends(admin),
):
    kind = _type(db, type_id)
    if titulli is not None:
        kind.titulli = _type_title(titulli)
    if pershkrimi is not None:
        kind.pershkrimi = pershkrimi.strip() or None
    if aktiv is not None:
        kind.aktiv = aktiv
    old = kind.attachment_id
    if skedaret.has_file(file):
        kind.attachment_id = _save_pdf(db, file, user).id
    elif hiq_skedarin:
        kind.attachment_id = None
    if kind.attachment_id != old:
        db.flush()
        skedaret.remove_file(db, old)
    db.commit()
    db.refresh(kind)
    return _type_out(db, kind)


@router.delete("/llojet-inspektimit/{type_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_type(type_id: int, db: Session = Depends(get_db), user: Perdorues = Depends(admin)):
    kind = _type(db, type_id)
    if _type_usage(db, kind.id):
        raise ApiError(status.HTTP_409_CONFLICT, "lloj_inspektimi_in_use", TYPE_IN_USE)
    attachment_id = kind.attachment_id
    db.delete(kind)
    db.flush()
    skedaret.remove_file(db, attachment_id)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- measures (edit only: the 4 escalation steps stay) --------------------------------------------------

MEASURE_NOT_FOUND = "Masa nuk u gjet"
DATE_LABEL_REQUIRED = "Shkruani emërtimin e datës (p.sh. \"Afati për përmirësim\")"


BASE_STEPS = 4  # rendi 1–4: the escalation steps "Kompetenca & shkallëzimi" relies on
MEASURE_EXISTS = "Kjo masë ekziston"
MEASURE_PROTECTED = "Katër hapat e shkallëzimit nuk fshihen e as nuk çaktivizohen; mund të ndryshohen"
MEASURE_IN_USE = "Masa përdoret në procesverbale: çaktivizojeni në vend që ta fshini"


def _measure_out(db, masa):
    used = db.scalar(select(func.count()).select_from(Procesverbal).where(Procesverbal.masa_id == masa.id)) > 0
    return MasaOut.model_validate(masa).model_copy(update={"baze": masa.rendi <= BASE_STEPS, "ne_perdorim": used})


def _measure_values(masa):
    return {"emri": masa.emri, "pershkrimi": masa.pershkrimi, "kerkon_date": masa.kerkon_date,
            "emri_dates": masa.emri_dates, "aktiv": masa.aktiv}


def _audit_measure(db, user, veprimi, masa_id, old=None, new=None):
    db.add(AuditLog(perdoruesi_id=user.id, veprimi=veprimi, entiteti="masa", entitet_id=masa_id,
                    vlera_vjeter=old, vlera_re=new))


def _check_unique(db, name, own_id=None):
    clash = db.scalar(select(MaseShkallezimi.id).where(func.lower(MaseShkallezimi.emri) == name.lower(),
                                                       MaseShkallezimi.id != (own_id or 0)))
    if clash is not None:
        raise ApiError(status.HTTP_409_CONFLICT, "masa_exists", MEASURE_EXISTS)


@router.get("/masat", response_model=list[MasaOut])
def list_measures(db: Session = Depends(get_db), user: Perdorues = Depends(admin)):
    return [_measure_out(db, m) for m in db.scalars(select(MaseShkallezimi).order_by(MaseShkallezimi.rendi,
                                                                                      MaseShkallezimi.id))]


@router.post("/masat", response_model=MasaOut, status_code=status.HTTP_201_CREATED)
def add_measure(data: MasaIn, db: Session = Depends(get_db), user: Perdorues = Depends(admin)):
    """STEP 44: a new measure, after the last one (the same category as the escalation steps)."""
    _check_unique(db, data.emri)
    if data.kerkon_date and not data.emri_dates:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "masa_date_label_required", DATE_LABEL_REQUIRED)
    first = db.scalar(select(MaseShkallezimi).order_by(MaseShkallezimi.rendi).limit(1))
    last = db.scalar(select(func.max(MaseShkallezimi.rendi))) or 0
    masa = MaseShkallezimi(kategori_id=first.kategori_id, rendi=last + 1, emri=data.emri, pershkrimi=data.pershkrimi or None,
                           kerkon_date=data.kerkon_date, emri_dates=data.emri_dates or None if data.kerkon_date else None)
    db.add(masa)
    db.flush()
    _audit_measure(db, user, "masa_krijuar", masa.id, new=_measure_values(masa))
    db.commit()
    db.refresh(masa)
    return _measure_out(db, masa)


@router.delete("/masat/{masa_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_measure(masa_id: int, db: Session = Depends(get_db), user: Perdorues = Depends(admin)):
    """STEP 44: only an added measure no procesverbal uses (otherwise it is deactivated)."""
    masa = db.get(MaseShkallezimi, masa_id)
    if masa is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "masa_not_found", MEASURE_NOT_FOUND)
    if masa.rendi <= BASE_STEPS:
        raise ApiError(status.HTTP_409_CONFLICT, "masa_protected", MEASURE_PROTECTED)
    if db.scalar(select(func.count()).select_from(Procesverbal).where(Procesverbal.masa_id == masa.id)):
        raise ApiError(status.HTTP_409_CONFLICT, "masa_in_use", MEASURE_IN_USE)
    _audit_measure(db, user, "masa_fshire", masa.id, old=_measure_values(masa))
    db.delete(masa)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/masat/{masa_id}", response_model=MasaOut)
def edit_measure(masa_id: int, data: MasaPatch, db: Session = Depends(get_db), user: Perdorues = Depends(admin)):
    masa = db.get(MaseShkallezimi, masa_id)
    if masa is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "masa_not_found", MEASURE_NOT_FOUND)
    changes = data.model_dump(exclude_unset=True)
    changes = {k: v for k, v in changes.items() if not (k in ("emri", "kerkon_date", "aktiv") and v is None)}
    if "emri_dates" in changes:
        changes["emri_dates"] = changes["emri_dates"] or None
    if changes.get("aktiv") is False and masa.rendi <= BASE_STEPS:
        raise ApiError(status.HTTP_409_CONFLICT, "masa_protected", MEASURE_PROTECTED)
    if "emri" in changes:
        _check_unique(db, changes["emri"], masa.id)
    old = _measure_values(masa)
    for field, value in changes.items():
        setattr(masa, field, value)
    if masa.kerkon_date and not masa.emri_dates:
        db.rollback()
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "masa_date_label_required", DATE_LABEL_REQUIRED)
    new = _measure_values(masa)
    if new != old:
        _audit_measure(db, user, "masa_ndryshuar", masa.id, old=old, new=new)
    db.commit()
    db.refresh(masa)
    return _measure_out(db, masa)
