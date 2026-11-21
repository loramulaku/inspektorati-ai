"""Seed what STEP 20 (the procesverbal) needs to be tried end to end.

- Every inspector WITHOUT a card number gets a placeholder one: VU-INS-<id>
  (replace it with the real number in "Përdoruesit" or "Inspektorët").
  Existing card numbers are never changed.
- One legal-basis entry in "Baza ligjore": the municipal regulation on public
  services, with a PDF generated from the regulation catalog the app already
  uses (data/shp_catalog.json: article, violation, fine). Created only once.

Safe to run many times. Run from inside backend/ (after `alembic upgrade head`):
    venv\\Scripts\\python.exe scripts\\seed_step20.py
"""

import sys
import uuid
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from reportlab.lib import colors  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.styles import ParagraphStyle  # noqa: E402
from reportlab.lib.units import mm  # noqa: E402
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.ai.catalog import load_catalog  # noqa: E402
from app.core import config  # noqa: E402
from app.db.models import Attachment, BazaLigjore, Perdorues  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.services.kategorizim import sector  # noqa: E402
from app.services.procesverbal_pdf import _fonts  # noqa: E402

BASIS_TITLE = "Rregullorja komunale për shërbimet publike — Komuna e Vushtrrisë"
BASIS_DESCRIPTION = ("Nenet e rregullores me shkeljen dhe gjobën përkatëse "
                     "(i njëjti katalog që përdor kërkimi ligjor i aplikacionit).")


def card_number(user):
    return f"VU-INS-{user.id:04d}"


def regulation_pdf():
    """A readable PDF of the regulation catalog: article, violation, fine."""
    regular, bold = _fonts()
    base = ParagraphStyle("b", fontName=regular, fontSize=8, leading=10)
    head = ParagraphStyle("h", parent=base, fontName=bold, fontSize=13, leading=17)
    rows = [[Paragraph(f"<b>{x}</b>", base) for x in ("Nr", "Neni", "Shkelja", "Gjoba")]]
    for nr, row in sorted(load_catalog().items()):
        rows.append([Paragraph(str(nr), base), Paragraph(escape(row["neni"]), base),
                     Paragraph(escape(row["shkelja"]), base), Paragraph(escape(row["gjoba"]), base)])
    table = Table(rows, colWidths=[10 * mm, 32 * mm, 88 * mm, 40 * mm], repeatRows=1)
    table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.3, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eeeeee"))]))
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm,
                            topMargin=15 * mm, bottomMargin=15 * mm, title=BASIS_TITLE)
    doc.build([Paragraph(escape(BASIS_TITLE), head), Paragraph(escape(BASIS_DESCRIPTION), base),
               Spacer(1, 4 * mm), table])
    return buffer.getvalue()


def main():
    with SessionLocal() as db:
        print("Numrat e kartelave:")
        for user in db.scalars(select(Perdorues).where(Perdorues.role == "inspektor").order_by(Perdorues.id)):
            if user.nr_karteles:
                print(f"  {user.emri} {user.mbiemri}: {user.nr_karteles} (e kishte, nuk u ndryshua)")
                continue
            user.nr_karteles = card_number(user)
            print(f"  {user.emri} {user.mbiemri}: {user.nr_karteles} (u vendos)")

        existing = db.scalar(select(BazaLigjore).where(BazaLigjore.titulli == BASIS_TITLE))
        if existing is not None:
            print(f"Baza ligjore: «{BASIS_TITLE}» ekziston (id {existing.id}), nuk u krijua sërish")
        else:
            author = db.scalar(select(Perdorues).where(Perdorues.role == "drejtor", Perdorues.aktiv.is_(True))
                               .order_by(Perdorues.id)) or db.scalar(
                select(Perdorues).where(Perdorues.role == "admin").order_by(Perdorues.id))
            folder = config.UPLOAD_DIR / "bazat"
            folder.mkdir(parents=True, exist_ok=True)
            name = f"{uuid.uuid4().hex}.pdf"
            (folder / name).write_bytes(regulation_pdf())
            attachment = Attachment(lloji="dokument", path=f"bazat/{name}", uploaded_by=author.id if author else None)
            db.add(attachment)
            db.flush()
            parent = sector(db)
            baza = BazaLigjore(titulli=BASIS_TITLE, pershkrimi=BASIS_DESCRIPTION, attachment_id=attachment.id,
                               kategori_id=parent.id if parent else None, krijuar_nga=author.id if author else None,
                               aktiv=True)
            db.add(baza)
            db.flush()
            print(f"Baza ligjore: «{BASIS_TITLE}» u krijua (id {baza.id}, skedari {folder / name})")
        db.commit()


if __name__ == "__main__":
    main()
