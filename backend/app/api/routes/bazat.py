"""The legal-basis library ("Baza ligjore e inspektimit"): a title + an uploaded file.

    GET    /baza-ligjore            staff: the active entries (?te_gjitha=true: director / admin also see inactive)
    POST   /baza-ligjore            director / admin (multipart: titulli, pershkrimi, kategori_id, file)
    PATCH  /baza-ligjore/{id}       director / admin (multipart; any field, aktiv, a new file; kategori_id=0 clears)
    DELETE /baza-ligjore/{id}       director / admin; an entry used by a procesverbal is deactivated instead

The inspector picks entries in the procesverbal (multi-select). The file is
served by GET /attachments/{attachment_id}/download.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.core.errors import ApiError
from app.db.models import BazaLigjore, Kategori, Perdorues, ProcesverbalBaza
from app.db.session import get_db
from app.schemas.kategorizim import PersonRef
from app.schemas.procesverbal import BazaOut
from app.services import skedaret

router = APIRouter(prefix="/baza-ligjore", tags=["baza ligjore e inspektimit"])
managers = require_role("drejtor", "admin")
staff = require_role("inspektor", "drejtor", "admin")

NOT_FOUND = "Baza ligjore nuk u gjet"
TITLE_INVALID = "Titulli duhet të ketë 2 deri në 255 karaktere"
FILE_REQUIRED = "Bashkangjitni skedarin e bazës ligjore"
CATEGORY_NOT_FOUND = "Kategoria nuk ekziston"
IN_USE = "Kjo bazë ligjore përdoret në procesverbale: çaktivizojeni në vend që ta fshini"


def _get(db, baza_id):
    baza = db.get(BazaLigjore, baza_id)
    if baza is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "baza_not_found", NOT_FOUND)
    return baza


def _usage(db, baza_id):
    return db.scalar(select(func.count()).select_from(ProcesverbalBaza).where(ProcesverbalBaza.baza_id == baza_id))


def _out(db, baza):
    kategori = db.get(Kategori, baza.kategori_id) if baza.kategori_id else None
    author = db.get(Perdorues, baza.krijuar_nga) if baza.krijuar_nga else None
    return BazaOut(
        id=baza.id, titulli=baza.titulli, attachment_id=baza.attachment_id, aktiv=baza.aktiv,
        pershkrimi=baza.pershkrimi, kategori_id=baza.kategori_id, kategoria=kategori.emri if kategori else None,
        krijuar_nga=PersonRef(id=author.id, emri=author.emri, mbiemri=author.mbiemri) if author else None,
        created_at=baza.created_at, ne_perdorim=_usage(db, baza.id),
    )


def _title(value):
    title = (value or "").strip()
    if not 2 <= len(title) <= 255:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "baza_title_invalid", TITLE_INVALID)
    return title


def _category(db, kategori_id):
    if kategori_id is None:
        return None
    if db.get(Kategori, kategori_id) is None:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "category_not_found", CATEGORY_NOT_FOUND)
    return kategori_id


def _save_file(db, upload, user):
    """Check the file by its content (PDF / JPG / PNG, max 10 MB), write it, return its Attachment."""
    return skedaret.save_file(db, upload, user, "bazat", "baza_file_required", FILE_REQUIRED)


_remove_file = skedaret.remove_file


@router.get("", response_model=list[BazaOut])
def list_bazat(te_gjitha: bool = False, db: Session = Depends(get_db), user: Perdorues = Depends(staff)):
    query = select(BazaLigjore).order_by(BazaLigjore.titulli, BazaLigjore.id)
    if not (te_gjitha and user.role in ("drejtor", "admin")):
        query = query.where(BazaLigjore.aktiv.is_(True))
    return [_out(db, b) for b in db.scalars(query)]


@router.post("", response_model=BazaOut, status_code=status.HTTP_201_CREATED)
def create(
    titulli: Annotated[str, Form()] = "",
    pershkrimi: Annotated[str, Form()] = "",
    kategori_id: Annotated[int | None, Form()] = None,
    file: Annotated[UploadFile | None, File()] = None,
    db: Session = Depends(get_db),
    user: Perdorues = Depends(managers),
):
    title = _title(titulli)
    if file is None or not (file.filename or file.size):
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "baza_file_required", FILE_REQUIRED)
    baza = BazaLigjore(titulli=title, pershkrimi=pershkrimi.strip() or None,
                       kategori_id=_category(db, kategori_id), krijuar_nga=user.id, aktiv=True)
    try:
        baza.attachment_id = _save_file(db, file, user).id
        db.add(baza)
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(baza)
    return _out(db, baza)


@router.patch("/{baza_id}", response_model=BazaOut)
def edit(
    baza_id: int,
    titulli: Annotated[str | None, Form()] = None,
    pershkrimi: Annotated[str | None, Form()] = None,
    kategori_id: Annotated[int | None, Form()] = None,  # 0 clears it (an empty form field arrives as None)
    aktiv: Annotated[bool | None, Form()] = None,
    file: Annotated[UploadFile | None, File()] = None,
    db: Session = Depends(get_db),
    user: Perdorues = Depends(managers),
):
    baza = _get(db, baza_id)
    if titulli is not None:
        baza.titulli = _title(titulli)
    if pershkrimi is not None:
        baza.pershkrimi = pershkrimi.strip() or None
    if kategori_id is not None:
        baza.kategori_id = _category(db, kategori_id) if kategori_id else None
    if aktiv is not None:
        baza.aktiv = aktiv
    if file is not None and (file.filename or file.size):
        old = baza.attachment_id
        baza.attachment_id = _save_file(db, file, user).id
        db.flush()
        _remove_file(db, old)
    db.commit()
    db.refresh(baza)
    return _out(db, baza)


@router.delete("/{baza_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete(baza_id: int, db: Session = Depends(get_db), user: Perdorues = Depends(managers)):
    baza = _get(db, baza_id)
    if _usage(db, baza.id):
        raise ApiError(status.HTTP_409_CONFLICT, "baza_in_use", IN_USE)
    attachment_id = baza.attachment_id
    db.delete(baza)
    db.flush()
    _remove_file(db, attachment_id)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
