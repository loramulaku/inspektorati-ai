"""Integration test (STEP 36): backend/scripts/seed_demo.py on the test database.

The script runs as its own process (as the user runs it), with the uploads in a temporary folder. It fills
every part of the app, never calls Gemini, does nothing when run again, and `--remove` deletes only what
it made: the real rows (and a real row that came to depend on a demo row) stay exactly as they were.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import date

import pytest
from sqlalchemy import select, text

from app.core import config
from app.db.models import AuditLog, BazaLigjore, DemoRresht, Kerkese, Procesverbal, ProcesverbalBaza
from app.db.session import engine
from helpers import BACKEND_DIR

SUBCATEGORIES = 13


def run(tmp_path, *args):
    env = {**os.environ, "UPLOAD_DIR": str(tmp_path / "uploads"), "PYTHONIOENCODING": "utf-8"}
    result = subprocess.run([sys.executable, "scripts/seed_demo.py", *args], cwd=BACKEND_DIR, env=env,
                            capture_output=True, text=True, encoding="utf-8", timeout=900)
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout


def snapshot():
    """Every row of every table (but the demo register), as a fingerprint per table."""
    result = {}
    with engine.connect() as conn:
        for (table,) in conn.execute(text("SHOW TABLES")):
            if table in ("demo_te_dhena", "alembic_version"):
                continue
            rows = sorted(repr(tuple(r)) for r in conn.execute(text(f"SELECT * FROM `{table}`")))
            result[table] = hashlib.sha256("\n".join(rows).encode()).hexdigest()
    return result


def scalar(sql, **params):
    with engine.connect() as conn:
        return conn.execute(text(sql), params).scalar()


def rows(sql, **params):
    with engine.connect() as conn:
        return conn.execute(text(sql), params).fetchall()


@pytest.fixture
def real_data(db, make_user):
    """What the user already has: the director, the admin, an inspector and one complaint of theirs."""
    director, admin, inspector = make_user("drejtor"), make_user("admin"), make_user("inspektor")
    case = Kerkese(numri_gjurmimit=f"VU-{date.today().year}-0001", teksti_origjinal="Një kërkesë e vërtetë.",
                   lloji="kerkese", aplikuesi_emri="Real", aplikuesi_mbiemri="Qytetar",
                   aplikuesi_numri_personal="1234567890", aplikuesi_telefoni="044 000 000", deklarata_emri="Real Qytetar",
                   status="per_caktim")
    db.add(case)
    db.commit()
    return {"director": director, "admin": admin, "inspector": inspector, "case": case}


def test_the_demo_data_fills_every_part_and_is_removed_exactly(tmp_path, client, real_data):
    before = snapshot()
    output = run(tmp_path)
    assert "Seeded" in output
    total = scalar("SELECT COUNT(*) FROM demo_te_dhena")
    assert total > 3000

    # complaints: all 13 subcategories, every stage, located exactly / roughly / not at all, over 12 months
    demo = "SELECT rresht_id FROM demo_te_dhena WHERE tabela = '{}'"
    assert scalar(f"SELECT COUNT(DISTINCT kategori_id) FROM kerkesat WHERE id IN ({demo.format('kerkesat')}) "
                  "AND kategori_id IS NOT NULL") == SUBCATEGORIES
    statuses = {r[0] for r in rows(f"SELECT DISTINCT status FROM kerkesat WHERE id IN ({demo.format('kerkesat')})")}
    assert {"e_re", "per_caktim", "caktuar", "procesverbal", "riinspektim", "mbyllur", "anuluar"} <= statuses
    assert {r[0] for r in rows("SELECT DISTINCT saktesia FROM lokacionet")} == {"e_sakte", "e_perafert", "pa_vendndodhje"}
    assert scalar("SELECT COUNT(DISTINCT DATE_FORMAT(created_at, '%Y-%m')) FROM kerkesat") >= 12
    assert scalar("SELECT COUNT(*) FROM kerkesat WHERE anulim_kerkuar_nga IS NOT NULL") > 0
    assert scalar("SELECT COUNT(*) FROM kerkesa_ai WHERE ne_pritje") > 0  # waiting for the AI
    assert scalar("SELECT COUNT(*) FROM kerkesa_inspektoret GROUP BY kerkesa_id ORDER BY COUNT(*) DESC LIMIT 1") >= 2
    assert {r[0] for r in rows("SELECT DISTINCT status FROM procesverbalet")} == {"draft", "perfunduar"}
    # every confirmed procesverbal has its PDF ("Shiko PDF"), the app's own, printing its renumbered serial
    pdfs = rows("SELECT p.numri_serik, a.path FROM procesverbalet p LEFT JOIN attachments a ON a.procesverbal_id = p.id "
                "WHERE p.status = 'perfunduar'")
    assert pdfs and all(path for _, path in pdfs)
    from pypdf import PdfReader
    for serial, path in pdfs[:3]:
        file = tmp_path / "uploads" / path
        assert file.read_bytes().startswith(b"%PDF")
        assert serial in "".join(page.extract_text() for page in PdfReader(file).pages)
    # the chat is read in id order: its dates never go back (else a day shows twice), the pinned one included
    chat = rows("SELECT id, created_at, ngulur_at IS NOT NULL, attachment_id IS NOT NULL FROM biseda_mesazhet ORDER BY id")
    assert len(chat) == 48 and sum(r[2] for r in chat) == 1 and sum(r[3] for r in chat) == 1
    assert all(a[1] <= b[1] for a, b in zip(chat, chat[1:]))
    # the AI's results are written, no Gemini call was made (no quota used, nothing cached)
    assert scalar("SELECT COUNT(*) FROM ai_kuota_ditore") == 0 and scalar("SELECT COUNT(*) FROM ai_cache") == 0
    assert scalar("SELECT COUNT(*) FROM kerkesa_ai WHERE permbledhja IS NOT NULL AND lloji_propozuar_id IS NOT NULL") > 150

    # fine decisions: the four scenarios, issued / delivered / paid with and without the 50 % rule / appealed /
    # unpaid past the deadline / annulled / a draft / the manual number
    decisions = rows("SELECT skenari, statusi, numri, paguar_50, dorezuar_data, paguar_data FROM vendimet_gjobe")
    assert {d[0] for d in decisions} == {"A", "B", "C", "D"}
    assert {d[1] for d in decisions} == {"draft", "leshuar", "anuluar"}
    assert any(d[3] == 1 for d in decisions) and any(d[3] == 0 for d in decisions)
    assert any(d[2] == "13 Nr. ___" for d in decisions)
    # STEP 42: an annulled decision was annulled by an inspector of its case's team, never by the director
    annulled = rows("SELECT p.role, (SELECT COUNT(*) FROM kerkesa_inspektoret t WHERE t.kerkesa_id = v.kerkesa_id"
                    " AND t.inspektori_id = v.anuluar_nga AND t.aktiv) FROM vendimet_gjobe v"
                    " JOIN perdoruesit p ON p.id = v.anuluar_nga WHERE v.statusi = 'anuluar'")
    assert annulled and all(role == "inspektor" and on_team == 1 for role, on_team in annulled)
    assert scalar("SELECT COUNT(*) FROM ankesat") > 0
    from app.db.session import SessionLocal
    from app.services import vendim_gjobe
    with SessionLocal() as session:
        assert vendim_gjobe.unpaid_overdue(session)
    # well-formed but invented numbers: personal numbers of 10 digits, business numbers of 9
    for (party,) in rows("SELECT pala FROM vendimet_gjobe"):
        party = json.loads(party) if isinstance(party, str) else party or {}
        assert re.fullmatch(r"(\d{10})?", party.get("nr_personal", ""))
        assert re.fullmatch(r"(\d{9})?", party.get("nrb", ""))
    for (number,) in rows("SELECT aplikuesi_numri_personal FROM kerkesat WHERE aplikuesi_numri_personal IS NOT NULL"):
        assert re.fullmatch(r"\d{10}", number)

    # leaves: past on time / late, current, overdue without a return, planned, cancelled
    leaves = rows("SELECT data_fillimit, data_parashikuar_kthimit, data_reale_kthimit, ne_kohe, anuluar_me FROM pushimet")
    today = date.today()
    assert any(r[3] == 1 for r in leaves) and any(r[3] == 0 for r in leaves)
    assert any(r[0] <= today < r[1] and r[2] is None for r in leaves)
    assert any(r[1] < today and r[2] is None for r in leaves)
    assert any(r[0] > today and r[4] is None for r in leaves) and any(r[4] is not None for r in leaves)

    # reports: every state of the weekly ones, six-month, annual, the directorate's
    weekly = {r[0] for r in rows("SELECT DISTINCT status FROM raportet WHERE lloji = 'javor'")}
    assert weekly == {"draft", "derguar", "pranuar", "kthyer"}
    assert scalar("SELECT COUNT(*) FROM raportet WHERE lloji = 'gjashtemujor' AND status = 'pranuar'") > 0
    assert scalar("SELECT COUNT(*) FROM raportet WHERE inspektori_id IS NULL") >= 1
    assert scalar("SELECT COUNT(*) FROM raport_rreshtat") > 0

    # the chat: mentions, case links, the pinned announcement, a file; notifications; the audit trail
    assert scalar("SELECT COUNT(*) FROM biseda_mesazhet WHERE ngulur_at IS NOT NULL") == 1
    assert scalar("SELECT COUNT(*) FROM biseda_mesazhet WHERE teksti LIKE '%#VU-%'") > 0
    assert scalar("SELECT COUNT(*) FROM biseda_mesazhet WHERE JSON_LENGTH(permendjet) > 0") > 0
    assert scalar("SELECT COUNT(*) FROM biseda_mesazhet WHERE attachment_id IS NOT NULL") == 1
    assert scalar("SELECT COUNT(*) FROM njoftimet WHERE NOT lexuar") > 0
    assert scalar("SELECT COUNT(*) FROM audit_log") > 1000
    assert scalar("SELECT COUNT(*) FROM vendet_e_mesuara") > 0
    assert (tmp_path / "uploads" / "demo" / config.DB_NAME / "foto").is_dir()  # its own folder per database

    # a demo inspector logs in; the demo people are fictional and marked by their address
    emails = [r[0] for r in rows("SELECT email FROM perdoruesit WHERE id IN ("
                                 f"{demo.format('perdoruesit')})")]
    assert len(emails) == 8 and all(e.endswith("@demo.vushtrri.rks-gov.net") for e in emails)
    assert client.post("/auth/login", json={"email": emails[0], "password": "Demo-Vushtrri-2026"}).status_code == 200

    # run again: nothing changes
    assert "nothing changed" in run(tmp_path)
    assert scalar("SELECT COUNT(*) FROM demo_te_dhena") == total

    # --remove: exactly back to the real data
    assert f"Removed {total} demo rows." in run(tmp_path, "--remove")
    assert scalar("SELECT COUNT(*) FROM demo_te_dhena") == 0
    after = snapshot()
    changed = [t for t in before if before[t] != after.get(t)]
    # refresh_tokens: the demo inspector's login above (a session of a user that no longer exists is gone too)
    assert changed == [], changed
    assert not (tmp_path / "uploads" / "demo").exists()


def test_remove_keeps_a_demo_row_that_real_data_depends_on(tmp_path, db, real_data):
    run(tmp_path)
    basis = db.scalar(select(BazaLigjore).where(BazaLigjore.id.in_(
        select(DemoRresht.rresht_id).where(DemoRresht.tabela == "bazat_ligjore"))))
    pv = Procesverbal(kerkesa_id=real_data["case"].id, inspektori_id=real_data["inspector"].id,
                      numri_serik="PV-REAL-0001", status="draft")
    db.add(pv)
    db.flush()
    db.add(ProcesverbalBaza(procesverbal_id=pv.id, baza_id=basis.id))  # a real procesverbal picked a demo basis
    # the running app wrote audit rows afterwards: its AI analysed a demo complaint (not registered as demo),
    # and the director worked on the real case
    demo_case = db.scalar(select(Kerkese.id).where(Kerkese.id.in_(
        select(DemoRresht.rresht_id).where(DemoRresht.tabela == "kerkesat"))))
    about_demo = AuditLog(veprimi="ai_kategorizim", entiteti="kerkesa", entitet_id=demo_case, kerkesa_id=demo_case)
    about_real = AuditLog(veprimi="caktim_konfirmuar", entiteti="kerkesa", entitet_id=real_data["case"].id,
                          kerkesa_id=real_data["case"].id, perdoruesi_id=real_data["director"].id)
    db.add_all([about_demo, about_real])
    db.commit()

    output = run(tmp_path, "--remove")
    assert "and 1 audit rows the app wrote later about the demo data" in output
    real_id, demo_id = about_real.id, about_demo.id
    db.expire_all()
    assert db.get(AuditLog, real_id) is not None and db.get(AuditLog, demo_id) is None
    assert f"kept bazat_ligjore #{basis.id}" in output
    db.expire_all()
    assert db.get(Procesverbal, pv.id) is not None and db.get(BazaLigjore, basis.id) is not None
    assert db.get(Kerkese, real_data["case"].id).teksti_origjinal == "Një kërkesë e vërtetë."
    assert scalar("SELECT COUNT(*) FROM kerkesat") == 1
    assert scalar("SELECT COUNT(*) FROM demo_te_dhena") >= 1  # the kept row stays registered
