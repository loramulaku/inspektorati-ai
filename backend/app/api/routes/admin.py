"""Admin dashboard (role admin only): users of every role, categories and
subcategories, statistics and the read-only audit log. Job titles are in
routes/tituj.py. The older /admin/users routes stay as they were.

Hierarchy: the admin manages the structure and all users (incl. directors);
the director manages inspectors and the daily cases.
"""

from datetime import date
from types import SimpleNamespace

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.api.routes.admin_users import CANNOT_DEMOTE_SELF, _deactivate
from app.core.errors import ApiError
from app.db.models import Kategori, Perdorues, TitullPozite
from app.db.session import get_db
from app.schemas.admin import (
    AdminUserCreate,
    AdminUserOut,
    AdminUserUpdate,
    AuditOut,
    KategoriIn,
    KategoriOut,
    KategoriUpdate,
    NenkategoriIn,
    NenkategoriOut,
    NenkategoriUpdate,
    StatistikaOut,
)
from app.services import admin as service
from app.services.users import commit_or_conflict, create_user, ensure_email_free

router = APIRouter(prefix="/admin", tags=["admin"])
admin = require_role("admin")

USER_NOT_FOUND = "Përdoruesi nuk u gjet"
TITLE_REQUIRED = "Inspektori duhet të ketë një titull pozite"
TITLE_NOT_FOUND = "Titulli i pozitës nuk ekziston"
CANNOT_DELETE_SELF = "Nuk mund ta fshini llogarinë tuaj"
USER_HAS_HISTORY = "Përdoruesi ka raste, pushime ose veprime të regjistruara: çaktivizojeni në vend që ta fshini"
CATEGORY_NOT_FOUND = "Kategoria nuk u gjet"
CATEGORY_PROTECTED = "Kjo kategori përdoret nga sistemi dhe AI-ja: mund t'i ndryshohet vetëm përshkrimi"
CATEGORY_IN_USE = "Kategoria përdoret (kërkesa, nënkategori, tituj ose përdorues) dhe nuk mund të fshihet"
CATEGORY_EXISTS = "Një kategori me këtë emër ekziston tashmë"


# --- users --------------------------------------------------------------------------------------

def _user(db, user_id):
    user = db.get(Perdorues, user_id)
    if user is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "user_not_found", USER_NOT_FOUND)
    return user


def _title(db, title_id):
    title = db.get(TitullPozite, title_id) if title_id else None
    if title_id and title is None:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "title_not_found", TITLE_NOT_FOUND)
    return title


def _user_out(db, user):
    title = db.get(TitullPozite, user.titull_id) if user.titull_id else None
    return AdminUserOut.model_validate(user).model_copy(update={"titulli": title.emri if title else None})


@router.get("/ai-perdorimi")
def ai_usage(db: Session = Depends(get_db), user: Perdorues = Depends(admin)):
    """Gemini today (STEP 31): calls used / remaining / reserve / per feature, cache hits, whether the
    day's quota is exhausted, when it resets, and how many complaints wait for the AI."""
    from app.ai import gateway
    from app.services.kategorizim import pending_count

    return {**gateway.status(), "ne_pritje": pending_count(db)}


@router.get("/perdorues", response_model=list[AdminUserOut])
def list_users(db: Session = Depends(get_db), user: Perdorues = Depends(admin)):
    return [_user_out(db, u) for u in db.scalars(select(Perdorues).order_by(Perdorues.id))]


@router.post("/perdorues", response_model=AdminUserOut, status_code=status.HTTP_201_CREATED)
def create(data: AdminUserCreate, db: Session = Depends(get_db), user: Perdorues = Depends(admin)):
    """Any role, incl. drejtor. An inspector needs a title (it decides their category)."""
    title = _title(db, data.titull_id)
    if data.role == "inspektor" and title is None:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "title_required", TITLE_REQUIRED)
    created = create_user(db, SimpleNamespace(
        **data.model_dump(exclude={"titull_id"}),
        titull_id=title.id if title else None,
        sektori_id=title.kategori_id if title else None,
    ))
    return _user_out(db, created)


@router.patch("/perdorues/{user_id}", response_model=AdminUserOut)
def edit(user_id: int, data: AdminUserUpdate, db: Session = Depends(get_db), me: Perdorues = Depends(admin)):
    target = _user(db, user_id)
    changes = data.model_dump(exclude_unset=True)
    if "email" in changes and changes["email"]:
        ensure_email_free(db, changes["email"], exclude_id=target.id)
    if target.id == me.id and changes.get("role", "admin") != "admin":
        raise ApiError(status.HTTP_400_BAD_REQUEST, "cannot_demote_self", CANNOT_DEMOTE_SELF)
    if "titull_id" in changes:
        title = _title(db, changes["titull_id"])
        changes["sektori_id"] = title.kategori_id if title else None
    role = changes.get("role") or target.role
    titull_id = changes["titull_id"] if "titull_id" in changes else target.titull_id
    # becoming an inspector, or losing an inspector's title, needs a title; an older
    # inspector account without one can still be edited (e.g. a name fix)
    becomes_inspector = role == "inspektor" and target.role != "inspektor"
    loses_title = target.titull_id is not None
    if role == "inspektor" and titull_id is None and (becomes_inspector or loses_title):
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "title_required", TITLE_REQUIRED)

    aktiv = changes.pop("aktiv", None)
    for field, value in changes.items():
        if value is None and field not in ("titull_id", "sektori_id", "telefoni", "nr_karteles"):
            continue  # required columns cannot be cleared
        setattr(target, field, value)
    if aktiv is False and target.aktiv:
        _deactivate(db, target, me)  # also logs them out everywhere
    elif aktiv is True:
        target.aktiv = True
    commit_or_conflict(db)
    db.refresh(target)
    return _user_out(db, target)


@router.delete("/perdorues/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete(user_id: int, db: Session = Depends(get_db), me: Perdorues = Depends(admin)):
    """Only a user nothing points to (no cases, leave, audit rows, …); otherwise deactivate.
    Their own session tokens and notifications go with them."""
    target = _user(db, user_id)
    if target.id == me.id:
        raise ApiError(status.HTTP_400_BAD_REQUEST, "cannot_delete_self", CANNOT_DELETE_SELF)
    if service.references(db, "perdoruesit", target.id, exclude={"refresh_tokens", "njoftimet"}):
        raise ApiError(status.HTTP_409_CONFLICT, "user_has_history", USER_HAS_HISTORY)
    db.delete(target)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- categories (sectors) and subcategories ------------------------------------------------------------

def _usage(db, kategori, usage=None):
    if usage is not None:  # a list: every category's count at once (service.reference_totals)
        return usage.get(kategori.id, 0)
    return sum(service.references(db, "kategorite", kategori.id).values())


def _sub_out(db, kategori, usage=None):
    return NenkategoriOut(id=kategori.id, emri=kategori.emri, pershkrimi=kategori.pershkrimi,
                          parent_id=kategori.parent_id, mbrojtur=kategori.emri in service.PROTECTED_CATEGORIES,
                          ne_perdorim=_usage(db, kategori, usage))


def _sector_out(db, kategori, usage=None, children=None):
    if children is None:
        children = db.scalars(select(Kategori).where(Kategori.parent_id == kategori.id).order_by(Kategori.id)).all()
    return KategoriOut(**_sub_out(db, kategori, usage).model_dump(), nenkategorite=[_sub_out(db, c, usage) for c in children])


def _get_category(db, kategori_id, sector):
    kategori = db.get(Kategori, kategori_id)
    if kategori is None or (kategori.parent_id is None) != sector:
        raise ApiError(status.HTTP_404_NOT_FOUND, "category_not_found", CATEGORY_NOT_FOUND)
    return kategori


def _parent(db, parent_id):
    parent = db.get(Kategori, parent_id)
    if parent is None or parent.parent_id is not None:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "category_not_found", CATEGORY_NOT_FOUND)
    return parent


def _ensure_unique(db, emri, parent_id, exclude_id=None):
    query = select(func.count()).select_from(Kategori).where(
        Kategori.emri == emri,
        Kategori.parent_id.is_(None) if parent_id is None else Kategori.parent_id == parent_id,
    )
    if exclude_id:
        query = query.where(Kategori.id != exclude_id)
    if db.scalar(query):
        raise ApiError(status.HTTP_409_CONFLICT, "category_exists", CATEGORY_EXISTS)


def _apply(db, kategori, changes):
    protected = kategori.emri in service.PROTECTED_CATEGORIES
    renaming = "emri" in changes and changes["emri"] and changes["emri"] != kategori.emri
    moving = "parent_id" in changes and changes["parent_id"] and changes["parent_id"] != kategori.parent_id
    if protected and (renaming or moving):
        raise ApiError(status.HTTP_409_CONFLICT, "category_protected", CATEGORY_PROTECTED)
    if moving:
        _parent(db, changes["parent_id"])
        kategori.parent_id = changes["parent_id"]
    if renaming:
        _ensure_unique(db, changes["emri"], kategori.parent_id, exclude_id=kategori.id)
        kategori.emri = changes["emri"]
    if "pershkrimi" in changes:
        kategori.pershkrimi = changes["pershkrimi"]
    db.commit()
    db.refresh(kategori)


def _delete(db, kategori):
    if kategori.emri in service.PROTECTED_CATEGORIES:
        raise ApiError(status.HTTP_409_CONFLICT, "category_protected", CATEGORY_PROTECTED)
    if _usage(db, kategori):
        raise ApiError(status.HTTP_409_CONFLICT, "category_in_use", CATEGORY_IN_USE)
    db.delete(kategori)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/kategorite", response_model=list[KategoriOut])
def list_categories(db: Session = Depends(get_db), user: Perdorues = Depends(admin)):
    every = db.scalars(select(Kategori).order_by(Kategori.id)).all()
    usage = service.reference_totals(db, "kategorite")
    children = {}
    for kategori in every:
        if kategori.parent_id is not None:
            children.setdefault(kategori.parent_id, []).append(kategori)
    return [_sector_out(db, s, usage, children.get(s.id, [])) for s in every if s.parent_id is None]


@router.post("/kategorite", response_model=KategoriOut, status_code=status.HTTP_201_CREATED)
def create_category(data: KategoriIn, db: Session = Depends(get_db), user: Perdorues = Depends(admin)):
    _ensure_unique(db, data.emri, None)
    kategori = Kategori(emri=data.emri, pershkrimi=data.pershkrimi, parent_id=None)
    db.add(kategori)
    db.commit()
    db.refresh(kategori)
    return _sector_out(db, kategori)


@router.patch("/kategorite/{kategori_id}", response_model=KategoriOut)
def edit_category(kategori_id: int, data: KategoriUpdate, db: Session = Depends(get_db),
                  user: Perdorues = Depends(admin)):
    kategori = _get_category(db, kategori_id, sector=True)
    _apply(db, kategori, data.model_dump(exclude_unset=True))
    return _sector_out(db, kategori)


@router.delete("/kategorite/{kategori_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_category(kategori_id: int, db: Session = Depends(get_db), user: Perdorues = Depends(admin)):
    return _delete(db, _get_category(db, kategori_id, sector=True))


@router.get("/nenkategorite", response_model=list[NenkategoriOut])
def list_subcategories(kategori_id: int | None = None, db: Session = Depends(get_db),
                       user: Perdorues = Depends(admin)):
    query = select(Kategori).where(Kategori.parent_id.is_not(None))
    if kategori_id:
        query = query.where(Kategori.parent_id == kategori_id)
    usage = service.reference_totals(db, "kategorite")
    return [_sub_out(db, k, usage) for k in db.scalars(query.order_by(Kategori.parent_id, Kategori.id))]


@router.post("/nenkategorite", response_model=NenkategoriOut, status_code=status.HTTP_201_CREATED)
def create_subcategory(data: NenkategoriIn, db: Session = Depends(get_db), user: Perdorues = Depends(admin)):
    parent = _parent(db, data.parent_id)
    _ensure_unique(db, data.emri, parent.id)
    kategori = Kategori(emri=data.emri, pershkrimi=data.pershkrimi, parent_id=parent.id)
    db.add(kategori)
    db.commit()
    db.refresh(kategori)
    return _sub_out(db, kategori)


@router.patch("/nenkategorite/{kategori_id}", response_model=NenkategoriOut)
def edit_subcategory(kategori_id: int, data: NenkategoriUpdate, db: Session = Depends(get_db),
                     user: Perdorues = Depends(admin)):
    kategori = _get_category(db, kategori_id, sector=False)
    _apply(db, kategori, data.model_dump(exclude_unset=True))
    return _sub_out(db, kategori)


@router.delete("/nenkategorite/{kategori_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_subcategory(kategori_id: int, db: Session = Depends(get_db), user: Perdorues = Depends(admin)):
    return _delete(db, _get_category(db, kategori_id, sector=False))


# --- statistics & audit ----------------------------------------------------------------------------------

@router.get("/statistika", response_model=StatistikaOut)
def statistika(db: Session = Depends(get_db), user: Perdorues = Depends(admin)):
    return service.statistics(db)


@router.get("/audit", response_model=AuditOut)
def audit(
    entiteti: str | None = None,
    veprimi: str | None = None,
    perdoruesi_id: int | None = None,
    nga: date | None = None,
    deri: date | None = None,
    page: int = Query(1, ge=1),
    per_page: int = Query(25, ge=1, le=100),
    db: Session = Depends(get_db),
    user: Perdorues = Depends(admin),
):
    return service.audit(db, entiteti, veprimi, perdoruesi_id, nga, deri, page, per_page)
