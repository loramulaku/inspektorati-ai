"""Uploaded library files (the legal-basis library, the inspection types' source PDFs):
checked by content (PDF / JPG / PNG, max 10 MB), written under UPLOAD_DIR/<folder>,
recorded as an Attachment and served by GET /attachments/{id}/download."""

import uuid

from fastapi import HTTPException, status

from app.core import config
from app.core.errors import ApiError
from app.db.models import Attachment
from app.services import kerkesa as uploads

FILE_CODES = {uploads.FILE_TYPE_INVALID: "file_type_invalid", uploads.FILE_TOO_BIG: "file_too_big",
              uploads.FILE_EMPTY: "file_empty"}


def has_file(upload):
    return upload is not None and bool(upload.filename or upload.size)


def save_file(db, upload, user, folder, missing_code, missing_message, pdf_only=False,
              max_bytes=uploads.MAX_FILE_BYTES):
    """Check the file, write it, return its (flushed) Attachment."""
    try:
        [(checked, extension, kind)] = uploads.check_uploads([upload], max_bytes)
    except HTTPException as error:
        message = error.detail[0]["msg"]
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, FILE_CODES.get(message, "file_invalid"), message) from None
    except ValueError:  # no file at all
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, missing_code, missing_message) from None
    if pdf_only and extension != "pdf":
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "file_not_pdf", "Lejohet vetëm një skedar PDF")
    target = config.UPLOAD_DIR / folder
    target.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}.{extension}"
    uploads._write_file(checked, target / name)
    attachment = Attachment(lloji=kind, path=f"{folder}/{name}", uploaded_by=user.id)
    db.add(attachment)
    db.flush()
    return attachment


def remove_file(db, attachment_id):
    attachment = db.get(Attachment, attachment_id) if attachment_id else None
    if attachment is not None:
        (config.UPLOAD_DIR / attachment.path).unlink(missing_ok=True)
        db.delete(attachment)
