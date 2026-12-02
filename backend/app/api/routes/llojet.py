"""Submission types and their legal deadlines ("Llojet e parashtresës").

    GET    /llojet-parashtreses          director / admin (?te_gjitha=true also lists inactive ones)
    POST   /llojet-parashtreses          admin
    PATCH  /llojet-parashtreses/{id}     admin (any field; aktiv=false deactivates)
    DELETE /llojet-parashtreses/{id}     admin; a type in use is deactivated instead (409)

parazgjedhur_per = the type new kërkesa / ankesa get; setting it on one type moves it
from the other. The default type cannot be deactivated or deleted.
"""

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.core.errors import ApiError
from app.db.models import Ankese, Kerkese, LlojParashtrese
from app.db.session import get_db
from app.schemas.evidenca import LlojIn, LlojOut, LlojPatch

router = APIRouter(prefix="/llojet-parashtreses", tags=["afatet ligjore"])
readers = require_role("drejtor", "admin")
admin = require_role("admin")

NOT_FOUND = "Lloji i parashtresës nuk u gjet"
IN_USE = "Ky lloj përdoret në lëndë: çaktivizojeni në vend që ta fshini"
IS_DEFAULT = "Ky është lloji i parazgjedhur: caktoni së pari një lloj tjetër si të parazgjedhur"


def usage(db: Session, lloji_id):
    return sum(db.scalar(select(func.count()).select_from(model).where(model.lloji_parashtreses_id == lloji_id))
               for model in (Kerkese, Ankese))


def default_type(db: Session, lloji):
    """The type new kërkesa (lloji='kerkese') or ankesa (lloji='ankese') get, or None."""
    return db.scalar(select(LlojParashtrese).where(LlojParashtrese.parazgjedhur_per == lloji))


def _get(db, lloji_id):
    lloji = db.get(LlojParashtrese, lloji_id)
    if lloji is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "lloji_not_found", NOT_FOUND)
    return lloji


def _out(db, lloji):
    return LlojOut(id=lloji.id, emri=lloji.emri, afati_dite=lloji.afati_dite, baza_ligjore=lloji.baza_ligjore,
                   pershkrimi=lloji.pershkrimi, aktiv=lloji.aktiv, parazgjedhur_per=lloji.parazgjedhur_per, ne_perdorim=usage(db, lloji.id))


def _make_default(db, lloji, kind):
    db.execute(update(LlojParashtrese).where(LlojParashtrese.parazgjedhur_per == kind,
                                             LlojParashtrese.id != (lloji.id or 0)).values(parazgjedhur_per=None))
    db.flush()
    lloji.parazgjedhur_per = kind


@router.get("", response_model=list[LlojOut])
def list_types(te_gjitha: bool = False, db: Session = Depends(get_db), user=Depends(readers)):
    query = select(LlojParashtrese).order_by(LlojParashtrese.afati_dite, LlojParashtrese.emri)
    if not te_gjitha:
        query = query.where(LlojParashtrese.aktiv.is_(True))
    return [_out(db, lloji) for lloji in db.scalars(query)]


@router.post("", response_model=LlojOut, status_code=status.HTTP_201_CREATED)
def create(data: LlojIn, db: Session = Depends(get_db), user=Depends(admin)):
    lloji = LlojParashtrese(emri=data.emri.strip(), afati_dite=data.afati_dite,
                            baza_ligjore=(data.baza_ligjore or "").strip() or None,
                            pershkrimi=(data.pershkrimi or "").strip() or None)
    db.add(lloji)
    db.flush()
    if data.parazgjedhur_per:
        _make_default(db, lloji, data.parazgjedhur_per)
    db.commit()
    return _out(db, lloji)


@router.patch("/{lloji_id}", response_model=LlojOut)
def edit(lloji_id: int, data: LlojPatch, db: Session = Depends(get_db), user=Depends(admin)):
    lloji = _get(db, lloji_id)
    changes = data.model_dump(exclude_unset=True)
    if changes.get("aktiv") is False and lloji.parazgjedhur_per and "parazgjedhur_per" not in changes:
        raise ApiError(status.HTTP_409_CONFLICT, "lloji_default", IS_DEFAULT)
    if "emri" in changes and changes["emri"] is not None:
        lloji.emri = changes["emri"].strip()
    if changes.get("afati_dite") is not None:
        lloji.afati_dite = changes["afati_dite"]
    if "baza_ligjore" in changes:
        lloji.baza_ligjore = (changes["baza_ligjore"] or "").strip() or None
    if "pershkrimi" in changes:
        lloji.pershkrimi = (changes["pershkrimi"] or "").strip() or None
    if "parazgjedhur_per" in changes:
        if changes["parazgjedhur_per"]:
            _make_default(db, lloji, changes["parazgjedhur_per"])
        elif lloji.parazgjedhur_per:
            raise ApiError(status.HTTP_409_CONFLICT, "lloji_default", IS_DEFAULT)
    if changes.get("aktiv") is not None:
        if not changes["aktiv"] and lloji.parazgjedhur_per:
            raise ApiError(status.HTTP_409_CONFLICT, "lloji_default", IS_DEFAULT)
        lloji.aktiv = changes["aktiv"]
    db.commit()
    return _out(db, lloji)


@router.delete("/{lloji_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete(lloji_id: int, db: Session = Depends(get_db), user=Depends(admin)):
    lloji = _get(db, lloji_id)
    if lloji.parazgjedhur_per:
        raise ApiError(status.HTTP_409_CONFLICT, "lloji_default", IS_DEFAULT)
    if usage(db, lloji.id):
        raise ApiError(status.HTTP_409_CONFLICT, "lloji_in_use", IN_USE)
    db.delete(lloji)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
