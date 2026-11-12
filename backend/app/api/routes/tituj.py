"""Job titles (titujt_pozites). Each title maps to a category: the basis for
per-category routing later. The admin manages them; the director reads them
to register an inspector."""

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.core.errors import ApiError
from app.db.models import Kategori, Perdorues, TitullPozite
from app.db.session import get_db
from app.schemas.caktimi import TitullIn, TitullOut, TitullUpdate

router = APIRouter(tags=["titujt"])
admin = require_role("admin")

TITLE_NOT_FOUND = "Titulli i pozitës nuk ekziston"
TITLE_IN_USE = "Ky titull u është caktuar përdoruesve dhe nuk mund të fshihet"
CATEGORY_NOT_FOUND = "Kategoria e zgjedhur nuk ekziston"


def _get(db, title_id):
    title = db.get(TitullPozite, title_id)
    if title is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "title_not_found", TITLE_NOT_FOUND)
    return title


def _check_category(db, kategori_id):
    if kategori_id is not None and db.get(Kategori, kategori_id) is None:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "category_not_found", CATEGORY_NOT_FOUND)


def _all(db):
    return db.scalars(select(TitullPozite).order_by(TitullPozite.id)).all()


@router.get("/tituj", response_model=list[TitullOut])
def list_for_staff(db: Session = Depends(get_db), user: Perdorues = Depends(require_role("drejtor", "admin"))):
    return _all(db)


@router.get("/admin/tituj", response_model=list[TitullOut])
def list_titles(db: Session = Depends(get_db), user: Perdorues = Depends(admin)):
    return _all(db)


@router.post("/admin/tituj", response_model=TitullOut, status_code=status.HTTP_201_CREATED)
def create_title(data: TitullIn, db: Session = Depends(get_db), user: Perdorues = Depends(admin)):
    _check_category(db, data.kategori_id)
    title = TitullPozite(emri=data.emri, kategori_id=data.kategori_id, pershkrimi=data.pershkrimi)
    db.add(title)
    db.commit()
    db.refresh(title)
    return title


@router.patch("/admin/tituj/{title_id}", response_model=TitullOut)
def edit_title(title_id: int, data: TitullUpdate, db: Session = Depends(get_db), user: Perdorues = Depends(admin)):
    title = _get(db, title_id)
    changes = data.model_dump(exclude_unset=True)
    if changes.get("emri", "") is None:
        changes.pop("emri")  # the name cannot be emptied
    if "kategori_id" in changes:
        _check_category(db, changes["kategori_id"])
    for field, value in changes.items():
        setattr(title, field, value)
    db.commit()
    db.refresh(title)
    return title


@router.delete("/admin/tituj/{title_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_title(title_id: int, db: Session = Depends(get_db), user: Perdorues = Depends(admin)):
    title = _get(db, title_id)
    if db.scalar(select(func.count()).select_from(Perdorues).where(Perdorues.titull_id == title.id)):
        raise ApiError(status.HTTP_409_CONFLICT, "title_in_use", TITLE_IN_USE)
    db.delete(title)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
