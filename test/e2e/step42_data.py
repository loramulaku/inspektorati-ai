"""Test data for STEP 42 (the Selenium tests and the screenshots): a complaint with real uploaded photos and
a PDF through the public form's API, and many inspectors away on the same days."""

import json
import uuid
from datetime import date, timedelta
from pathlib import Path
from urllib.request import Request, urlopen

from PIL import Image, ImageDraw
from sqlalchemy import select

from app.db.models import Kerkese
from app.db.session import SessionLocal
from leave_calendar import add_leave

PDF = (b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
       b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n")


def make_files(folder: Path, photos=3, pdf=True):
    """`photos` real PNG / JPG photos (each a different colour, 1200x800) and a small PDF; returns their paths."""
    folder.mkdir(parents=True, exist_ok=True)
    colours = [(13, 148, 136), (37, 99, 235), (217, 119, 6), (190, 18, 60), (79, 70, 229)]
    paths = []
    for index in range(photos):
        image = Image.new("RGB", (1200, 800), colours[index % len(colours)])
        draw = ImageDraw.Draw(image)
        draw.rectangle([80, 80, 1120, 720], outline=(255, 255, 255), width=12)
        draw.text((120, 120), f"Foto {index + 1}", fill=(255, 255, 255))
        path = folder / f"foto-{index + 1}.{'jpg' if index % 2 else 'png'}"
        image.save(path, "JPEG" if index % 2 else "PNG")
        paths.append(path)
    if pdf:
        path = folder / "dokument.pdf"
        path.write_bytes(PDF)
        paths.append(path)
    return paths


def create_kerkesa_with_files(api, paths, text=None, lokacioni="Rruga Dëshmorët"):
    """Submit a citizen complaint with files through POST /kerkesa (multipart, as the form sends it); returns its id."""
    boundary = uuid.uuid4().hex
    form = {
        "lloji": "ankese", "emri": "Arben", "mbiemri": "Krasniqi", "numri_personal": "1234567890",
        "telefoni": "+383 44 123 456", "lokacioni": lokacioni, "deklarata_pranuar": "true",
        "pershkrimi": text or f"Mbeturina të hedhura pranë shkollës, shihni fotot (rasti {uuid.uuid4().hex[:6]}).",
    }
    body = bytearray()
    for key, value in form.items():
        body += f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode()
    for path in paths:
        kind = "application/pdf" if path.suffix == ".pdf" else f"image/{'jpeg' if path.suffix == '.jpg' else 'png'}"
        body += (f'--{boundary}\r\nContent-Disposition: form-data; name="files"; filename="{path.name}"\r\n'
                 f"Content-Type: {kind}\r\n\r\n").encode()
        body += path.read_bytes() + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    request = Request(api.base + "/kerkesa", data=bytes(body), method="POST")
    request.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
    with urlopen(request, timeout=20) as response:
        numri = json.loads(response.read())["numri_gjurmimit"]
    with SessionLocal() as db:
        return db.scalar(select(Kerkese.id).where(Kerkese.numri_gjurmimit == numri))


LEAVE_TYPES = ("vjetor", "mjekesor", "tjeter", "vjetor", "mjekesor", "vjetor", "tjeter", "vjetor")


def many_on_leave(api, count=8, start=None, days=4):
    """`count` new inspectors, all away on the same days (from `start`, today by default); returns
    [(inspector, leave id)]."""
    start = start or date.today()
    found = []
    for index in range(count):
        inspector = api.create_user("inspektor", emri=f"Pushim{index + 1}")
        leave = add_leave(inspector["id"], start, start + timedelta(days=days + index % 3),
                          lloji=LEAVE_TYPES[index % len(LEAVE_TYPES)])
        found.append((inspector, leave))
    return found
