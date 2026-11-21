"""Integration test: scripts/seed_step20.py (card numbers + one legal basis), on the test database."""

from io import BytesIO

from pypdf import PdfReader
from sqlalchemy import select

from app.core import config
from app.db.models import Attachment, BazaLigjore, Perdorues
from scripts import seed_step20


def test_seed_is_idempotent_and_keeps_existing_card_numbers(db, make_user, sector, capsys):
    director = make_user("drejtor")
    without, with_card = make_user("inspektor"), make_user("inspektor")
    with_card.nr_karteles = "K-REAL-1"
    db.commit()

    seed_step20.main()
    seed_step20.main()  # a second run changes nothing
    db.expire_all()

    assert db.get(Perdorues, without.id).nr_karteles == f"VU-INS-{without.id:04d}"
    assert db.get(Perdorues, with_card.id).nr_karteles == "K-REAL-1"
    assert db.get(Perdorues, director.id).nr_karteles is None  # only inspectors
    bases = db.scalars(select(BazaLigjore).where(BazaLigjore.titulli == seed_step20.BASIS_TITLE)).all()
    assert len(bases) == 1
    baza = bases[0]
    assert baza.aktiv and baza.krijuar_nga == director.id and baza.kategori_id == sector.id
    attachment = db.get(Attachment, baza.attachment_id)
    pdf = (config.UPLOAD_DIR / attachment.path).read_bytes()
    text = " ".join(PdfReader(BytesIO(pdf)).pages[0].extract_text().split())
    assert "Rregullorja komunale për shërbimet publike" in text and "Shkelja" in text and "Gjoba" in text
    assert "ekziston" in capsys.readouterr().out
