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


# --- the citizen's files of a request (STEP 42) -----------------------------------------------------------------

THUMB_PX = 480  # the longest side of a thumbnail
THUMB_DIR = "_miniaturat"  # under UPLOAD_DIR: made once per photo, then served from the disk


def citizen_files(db, kerkesa_id):
    """The files the citizen sent with the request, in the order sent: not a procesverbal's PDF (it has the
    request's id too: before STEP 42 the request page counted those as the citizen's) and not a chat file."""
    from sqlalchemy import select

    from app.db.models import BisedaMesazh

    in_chat = select(BisedaMesazh.attachment_id).where(BisedaMesazh.attachment_id.is_not(None))
    return db.scalars(select(Attachment).where(
        Attachment.kerkesa_id == kerkesa_id, Attachment.procesverbal_id.is_(None), Attachment.id.not_in(in_chat))
        .order_by(Attachment.id)).all()


def describe(attachment, files):
    """id, lloji, a readable name ("Foto 2.jpg": the n-th of its kind), the size and when it came."""
    same = [f.id for f in files if f.lloji == attachment.lloji]
    number = same.index(attachment.id) + 1 if attachment.id in same else 1
    extension = attachment.path.rsplit(".", 1)[-1].lower() if "." in attachment.path else ""
    label = "Foto" if attachment.lloji == "foto" else "Dokument"
    path = config.UPLOAD_DIR / attachment.path
    return {"id": attachment.id, "lloji": attachment.lloji, "emri": f"{label} {number}.{extension}".rstrip("."),
            "madhesia": path.stat().st_size if path.is_file() else None, "created_at": attachment.created_at}


def thumbnail(attachment, source):
    """The photo's thumbnail (JPEG, at most THUMB_PX on its longest side), made on the first request and kept
    under UPLOAD_DIR/_miniaturat; None for a file that is not a photo or cannot be read."""
    from PIL import Image, ImageOps, UnidentifiedImageError

    if attachment.lloji != "foto":
        return None
    target = config.UPLOAD_DIR / THUMB_DIR / f"{attachment.id}.jpg"
    if target.is_file() and target.stat().st_mtime >= source.stat().st_mtime:
        return target
    partial = target.with_suffix(f".{uuid.uuid4().hex}.tmp")  # two viewers at once: each writes its own file
    try:
        with Image.open(source) as image:
            image = ImageOps.exif_transpose(image)  # a phone's photo stands the way it was taken
            image.thumbnail((THUMB_PX, THUMB_PX))
            target.parent.mkdir(parents=True, exist_ok=True)
            image.convert("RGB").save(partial, "JPEG", quality=82, optimize=True)
        partial.replace(target)  # the last one stays
    except (OSError, UnidentifiedImageError, Image.DecompressionBombError):
        partial.unlink(missing_ok=True)  # nothing half-written is left behind
        return None
    return target
