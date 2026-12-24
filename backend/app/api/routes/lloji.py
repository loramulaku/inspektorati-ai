"""The submission type and legal deadline of a request (STEP 26).

    GET /kerkesa/{id}/lloji   inspector / director: the current type + deadline (confirmed or the
                              provisional default), the AI's suggestion (type, deadline, legal
                              basis from the knowledge base, confidence / "verifikoni"), the
                              active types to choose from
    PUT /kerkesa/{id}/lloji   the officer confirms the suggestion or chooses another type; the
                              number of days stays editable (only this changes the case)
"""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.core.errors import ApiError
from app.db.models import Kerkese, Perdorues
from app.db.session import get_db
from app.schemas.lloji import KerkesaLlojiOut, LlojiKonfirmoIn
from app.services import ekipi
from app.services import lloji as service

router = APIRouter(tags=["lloji i parashtresës"])
staff = require_role("inspektor", "drejtor")


def _kerkese(db, kerkesa_id, user):
    """The case, if this user may open it (STEP 37: ekipi.check_open)."""
    kerkese = db.get(Kerkese, kerkesa_id)
    if kerkese is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "kerkesa_not_found", "Kërkesa nuk u gjet")
    ekipi.check_open(db, kerkese, user)
    return kerkese


@router.get("/kerkesa/{kerkesa_id}/lloji", response_model=KerkesaLlojiOut)
def get_lloji(kerkesa_id: int, db: Session = Depends(get_db), user: Perdorues = Depends(staff)):
    return service.view(db, _kerkese(db, kerkesa_id, user), user)


@router.put("/kerkesa/{kerkesa_id}/lloji", response_model=KerkesaLlojiOut)
def confirm_lloji(kerkesa_id: int, data: LlojiKonfirmoIn, db: Session = Depends(get_db),
                  user: Perdorues = Depends(staff)):
    kerkese = service.confirm(db, _kerkese(db, kerkesa_id, user), user, data.lloji_parashtreses_id, data.afati_dite)
    return service.view(db, kerkese, user)
