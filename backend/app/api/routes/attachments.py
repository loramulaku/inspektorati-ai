"""Download a file attached to a kërkesë. Staff only (citizens' personal data).

    GET /attachments/{id}/download    the file itself
    GET /attachments/{id}/miniatura   STEP 42: a photo's thumbnail (JPEG, 480 px), for the request's gallery;
                                      the same access rule as the download
"""

from fastapi import APIRouter, Depends, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core import config
from app.core.errors import ApiError
from app.db.models import Attachment, Perdorues
from app.db.session import get_db
from app.services import skedaret

router = APIRouter(prefix="/attachments", tags=["attachments"])

NOT_FOUND = "Skedari nuk u gjet"
MEDIA_TYPES = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".png": "image/png"}


def _checked(db, attachment_id, user):
    """(the attachment, its path on the disk) if this user may open it; 403 / 404 otherwise."""
    attachment = db.get(Attachment, attachment_id)
    if attachment is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "file_not_found", NOT_FOUND)
    if attachment.procesverbal_id is not None:
        # a procesverbal's file follows the procesverbal's own access rule (team, listed inspectors,
        # director, admin) — the attachment id must not be a way around it
        from app.services import procesverbal as minutes

        minutes.check_view(db, minutes.get(db, attachment.procesverbal_id), user)
    from app.services import biseda as chat

    in_chat = chat.in_chat(db, attachment)
    if in_chat and not chat.is_member(user):
        # a team-chat file is for the chat's members only (STEP 31): not the admin
        raise ApiError(status.HTTP_403_FORBIDDEN, "forbidden", "Nuk keni leje për këtë veprim")
    if attachment.procesverbal_id is None and not in_chat and attachment.kerkesa_id is not None:
        # the complainant's own files follow the case's rule (STEP 37): the director, any inspector while
        # it is unassigned, then only the inspectors who work on it
        from app.db.models import Kerkese
        from app.services import ekipi

        ekipi.check_open(db, db.get(Kerkese, attachment.kerkesa_id), user)

    # Serve only files inside UPLOAD_DIR, even if a stored path were tampered with.
    path = (config.UPLOAD_DIR / attachment.path).resolve()
    if not path.is_relative_to(config.UPLOAD_DIR) or not path.is_file():
        raise ApiError(status.HTTP_404_NOT_FOUND, "file_not_found", NOT_FOUND)
    return attachment, path


@router.get("/{attachment_id}/download")
def download(
    attachment_id: int,
    db: Session = Depends(get_db),
    user: Perdorues = Depends(get_current_user),
):
    _, path = _checked(db, attachment_id, user)
    return FileResponse(
        path,
        media_type=MEDIA_TYPES.get(path.suffix.lower(), "application/octet-stream"),
        filename=path.name,
    )


@router.get("/{attachment_id}/miniatura")
def thumbnail(attachment_id: int, db: Session = Depends(get_db), user: Perdorues = Depends(get_current_user)):
    attachment, path = _checked(db, attachment_id, user)
    small = skedaret.thumbnail(attachment, path)
    if small is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "thumbnail_not_found", "Ky skedar nuk ka miniaturë")
    # private: a citizen's photo is never kept by a shared cache; the browser may keep it for a while
    return FileResponse(small, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})
