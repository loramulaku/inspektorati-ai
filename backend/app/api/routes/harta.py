"""The map of complaints "Harta e ankesave" (STEP 32): the director sees every case, an inspector
only their own (primary or team member); citizens and the admin never. All map data is local
(app/services/harta.py): nothing here calls an outside service.

STEP 33: the director and the case's primary inspector correct a case's point (and so teach a
learned alias); the director sees, edits and deletes the learned aliases ("Vendet e mësuara")."""

from datetime import date

from fastapi import APIRouter, Depends, Query, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.core.errors import ApiError
from app.db.models import Kerkese, Perdorues, VendMesuar
from app.db.session import get_db
from app.services import harta as geo

router = APIRouter(prefix="/harta", tags=["harta"])

staff = require_role("drejtor", "inspektor")
director = require_role("drejtor")

OUTSIDE = "Vendi i zgjedhur është jashtë Komunës së Vushtrrisë"
INVALID = "Koordinatat e vendit nuk janë të vlefshme"
NOT_FOUND = "Kërkesa nuk u gjet"
NOT_YOURS = "Vetëm drejtori ose inspektori kryesor i rastit mund ta korrigjojë vendin"
ALIAS_NOT_FOUND = "Vendi i mësuar nuk u gjet"
ALIAS_EXISTS = "Kjo frazë është mësuar tashmë për një vend tjetër"
PHRASE_INVALID = "Fraza duhet të përmbajë të paktën një fjalë"
POINT_INCOMPLETE = "Jepni të dyja koordinatat e vendit"


class PointIn(BaseModel):
    lat: float
    lng: float


class AliasIn(BaseModel):
    """The director's edit of a learned alias: its phrase and / or its point."""

    fraza: str | None = Field(default=None, max_length=300)
    lat: float | None = None
    lng: float | None = None


def check_point(lat, lng):
    """422 unless the point is a real coordinate inside the municipality."""
    if not geo.valid_coordinates(lat, lng):
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "location_invalid", INVALID)
    if not geo.inside_municipality(lat, lng):
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "location_outside", OUTSIDE)


@router.get("/vendet")
def places(request: Request):
    """Public (the citizen form's map picker uses it): the municipality boundary, the villages and
    the named streets, © OpenStreetMap contributors. Gzipped once and cached by the browser."""
    zipped, plain, etag = geo.public_payload()
    headers = {"ETag": etag, "Cache-Control": "public, max-age=86400", "Vary": "Accept-Encoding"}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    if "gzip" in request.headers.get("accept-encoding", ""):
        return Response(zipped, media_type="application/json", headers={**headers, "Content-Encoding": "gzip"})
    return Response(plain, media_type="application/json", headers=headers)


@router.get("/rastet")
def cases(
    nenkategoria: list[str] = Query(default=[]),
    statusi: list[str] = Query(default=[]),
    periudha: str = "",
    nga: date | None = None,
    deri: date | None = None,
    inspektori_id: int | None = None,
    vendbanimi: str | None = None,
    q: str = Query("", max_length=200),
    db: Session = Depends(get_db),
    user: Perdorues = Depends(staff),
):
    """The located cases for the map with the filters; the director also gets the inspectors (for
    the filter) and how many cases have no location yet."""
    geo.locate_missing(db)
    result = {"rastet": geo.map_cases(db, user, subcategories=nenkategoria, groups=statusi, period=periudha,
                                      start=nga, end=deri, inspector_id=inspektori_id, village=vendbanimi or None,
                                      q=q or None)}
    if user.role == "drejtor":
        inspectors = db.scalars(select(Perdorues).where(Perdorues.role == "inspektor", Perdorues.aktiv.is_(True))
                                .order_by(Perdorues.emri, Perdorues.mbiemri)).all()
        result["inspektoret"] = [{"id": p.id, "emri": f"{p.emri} {p.mbiemri}"} for p in inspectors]
        result["pa_vendndodhje"] = len(geo.unlocated(db))
    return result


@router.get("/pa-vendndodhje")
def without_location(db: Session = Depends(get_db), user: Perdorues = Depends(director)):
    """The cases the text matching could not place: the director puts them on the map by hand."""
    geo.locate_missing(db)
    return geo.unlocated(db)


@router.put("/rastet/{kerkesa_id}/vendndodhja")
def set_location(kerkesa_id: int, point: PointIn, db: Session = Depends(get_db), user: Perdorues = Depends(staff)):
    """The director (any case) or the case's primary inspector places / corrects the point; the
    case's location phrase is learned for the next complaints (STEP 33)."""
    kerkese = db.get(Kerkese, kerkesa_id)
    if kerkese is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "kerkesa_not_found", NOT_FOUND)
    if not geo.can_place(user, kerkese):
        raise ApiError(status.HTTP_403_FORBIDDEN, "forbidden", NOT_YOURS)
    check_point(point.lat, point.lng)
    return geo.case_location(geo.place(db, kerkese, point.lat, point.lng, user))


def _alias(db, alias_id):
    row = db.get(VendMesuar, alias_id)
    if row is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "alias_not_found", ALIAS_NOT_FOUND)
    return row


@router.get("/vendet-e-mesuara")
def learned(db: Session = Depends(get_db), user: Perdorues = Depends(director)):
    """The learned aliases: phrase, place, who learned / changed it and when, the source case."""
    return geo.aliases(db)


@router.patch("/vendet-e-mesuara/{alias_id}")
def edit_learned(alias_id: int, data: AliasIn, db: Session = Depends(get_db), user: Perdorues = Depends(director)):
    row = _alias(db, alias_id)
    if data.fraza is not None and not geo.phrase_key(data.fraza):
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "phrase_invalid", PHRASE_INVALID)
    if (data.lat is None) != (data.lng is None):
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "location_invalid", POINT_INCOMPLETE)
    if data.lat is not None:
        check_point(data.lat, data.lng)
    if not geo.update_alias(db, row, user, fraza=data.fraza, lat=data.lat, lng=data.lng):
        raise ApiError(status.HTTP_409_CONFLICT, "alias_exists", ALIAS_EXISTS)
    return next(item for item in geo.aliases(db) if item["id"] == row.id)


@router.delete("/vendet-e-mesuara/{alias_id}", status_code=204)
def delete_learned(alias_id: int, db: Session = Depends(get_db), user: Perdorues = Depends(director)):
    geo.delete_alias(db, _alias(db, alias_id), user)
    return Response(status_code=204)

