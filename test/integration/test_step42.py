"""Integration tests (STEP 42).

- The director's request lists are newest first (by the submission's date and time) in every tab of
  "Caktimi i kërkesave", with a search too, and in the older lists (te-caktuara, anuluara, per-caktim).
- The photos of a request: the request lists only the citizen's own files (before: the procesverbal's PDF was
  counted among them), each with a readable name and its size; a photo has a thumbnail (a small JPEG), with the
  same access rule as the file (the director, the case team; not an inspector outside it, not anonymous).
- The decisions are the inspector's: every change to a decision or a procesverbal is refused to the director
  (and the admin), who still read, print and download; the case team annuls, corrects, records delivery and
  payment, and reopens a procesverbal.
- "Lloji dhe miratimi": the procesverbal names the type it suggests and why.
"""

import io
import pathlib
from datetime import datetime, timedelta

import pytest
from PIL import Image
from sqlalchemy import select

from app.core import config
from app.db.models import Attachment, Kerkese
from app.services import skedaret
from test_vendim_gjobe import FORM, case, generate, issued, procesverbal  # noqa: F401  (case is a fixture)

TABS = ("waiting", "assigned", "requests", "cancelled", "closed")


def png(width=1200, height=800, colour=(13, 148, 136)):
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), colour).save(buffer, "PNG")
    return buffer.getvalue()


def jpg(width=900, height=1200):
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), (37, 99, 235)).save(buffer, "JPEG")
    return buffer.getvalue()


PDF = b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n"


def submit(client, db, files=(), **form):
    response = client.post("/kerkesa", data={**FORM, **form}, files=[("files", f) for f in files])
    assert response.status_code == 201, response.text
    db.commit()
    return db.scalar(select(Kerkese.id).where(Kerkese.numri_gjurmimit == response.json()["numri_gjurmimit"]))


# --- newest first --------------------------------------------------------------------------------------------

def test_every_tab_of_the_director_lists_the_newest_request_first(client, db, case):
    h, first = case["headers"]["director"], case["people"]["first"]
    ids = [submit(client, db, pershkrimi=f"Mbeturina pranë shkollës, rasti i {n}-të, çdo mëngjes.") for n in range(3)]
    # submitted a day apart; the OLDEST one is assigned last (the old order — by assignment — would put it first)
    for days, kerkesa_id in zip((3, 2, 1), ids):
        db.get(Kerkese, kerkesa_id).created_at = datetime.now() - timedelta(days=days)
    db.commit()
    for kerkesa_id in reversed(ids):
        assert client.post(f"/kerkesa/{kerkesa_id}/cakto", headers=h, json={"inspektori_id": first.id}).status_code == 200

    def order(tab, q=""):
        rows = client.get("/kerkesa/caktimi", headers=h, params={"tab": tab, "q": q}).json()["rastet"]
        return [row["id"] for row in rows if row["id"] in ids]

    assert order("assigned") == ids[::-1]
    assert order("assigned", q="Krasniqi") == ids[::-1]  # the search (the applicant) keeps the order
    created = [row["created_at"] for row in client.get("/kerkesa/caktimi", headers=h, params={"tab": "assigned"}).json()["rastet"]]
    assert created == sorted(created, reverse=True)  # every row of the tab, not only these
    te_caktuara = [row["id"] for row in client.get("/kerkesa/te-caktuara", headers=h).json() if row["id"] in ids]
    assert te_caktuara == ids[::-1]

    # back to the queue: "Për caktim" newest first too (before: the oldest first)
    for kerkesa_id in ids:
        assert client.post(f"/kerkesa/{kerkesa_id}/hiq-caktimin", headers=h, json={"arsyeja": "Prova"}).status_code == 200
    assert order("waiting") == ids[::-1]
    queue = [row["id"] for row in client.get("/kerkesa/per-caktim", headers=h).json()["kerkesat"] if row["id"] in ids]
    assert queue == ids[::-1]

    # cancelled: by submission, not by when they were cancelled
    for kerkesa_id in ids:  # the oldest cancelled first, so the cancellation time runs the other way
        assert client.post(f"/kerkesa/{kerkesa_id}/anulo", headers=h, json={"arsyeja": "Dublikatë"}).status_code == 200
    assert order("cancelled") == ids[::-1]
    anuluara = [row["id"] for row in client.get("/kerkesa/anuluara", headers=h).json() if row["id"] in ids]
    assert anuluara == ids[::-1]


# --- the photos of a request ---------------------------------------------------------------------------------

def test_the_request_lists_only_the_citizens_files_with_names_and_sizes(client, db, case):
    h = case["headers"]["first"]
    kerkesa_id = submit(client, db, files=[("a.png", png(), "image/png"), ("b.jpg", jpg(), "image/jpeg"),
                                           ("leje.pdf", PDF, "application/pdf")])
    files = client.get(f"/kerkesa/{kerkesa_id}", headers=case["headers"]["director"]).json()["bashkangjitjet"]
    assert [(f["lloji"], f["emri"]) for f in files] == [("foto", "Foto 1.png"), ("foto", "Foto 2.jpg"), ("dokument", "Dokument 1.pdf")]
    assert all(f["madhesia"] > 0 and f["created_at"] for f in files)

    # a confirmed procesverbal's PDF carries the request's id as well (before STEP 42 the page counted it as one
    # of the citizen's files): it is never listed with them
    before = client.get(f"/kerkesa/{case['kerkesa_id']}", headers=h).json()["bashkangjitjet"]
    pv_id = procesverbal(client, db, case)
    db.commit()
    pv_pdf = db.scalar(select(Attachment).where(Attachment.procesverbal_id == pv_id))
    assert pv_pdf is not None and pv_pdf.kerkesa_id == case["kerkesa_id"]
    listed = client.get(f"/kerkesa/{case['kerkesa_id']}", headers=h).json()["bashkangjitjet"]
    assert listed == before and pv_pdf.id not in [f["id"] for f in listed]


def test_a_photo_has_a_thumbnail_for_the_director_and_the_team_only(client, db, case):
    h = case["headers"]
    kerkesa_id = case["kerkesa_id"]
    db.add_all([Attachment(lloji="foto", path=f"kerkesat/{kerkesa_id}/foto.png", kerkesa_id=kerkesa_id)])
    folder = config.UPLOAD_DIR / "kerkesat" / str(kerkesa_id)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "foto.png").write_bytes(png(1600, 1000))
    db.commit()
    photo = db.scalar(select(Attachment).where(Attachment.kerkesa_id == kerkesa_id, Attachment.lloji == "foto"))

    for who in ("director", "first", "second"):  # the director and both team members
        response = client.get(f"/attachments/{photo.id}/miniatura", headers=h[who])
        assert response.status_code == 200, who
        assert response.headers["content-type"] == "image/jpeg"
        assert "private" in response.headers["cache-control"]
        with Image.open(io.BytesIO(response.content)) as small:
            assert small.format == "JPEG" and max(small.size) == skedaret.THUMB_PX and small.size == (480, 300)
        full = client.get(f"/attachments/{photo.id}/download", headers=h[who])
        assert full.status_code == 200 and full.content == (folder / "foto.png").read_bytes()
    # made once, then served from the disk
    assert (config.UPLOAD_DIR / skedaret.THUMB_DIR / f"{photo.id}.jpg").is_file()
    # an inspector outside the assigned case's team, and nobody logged in: no
    assert client.get(f"/attachments/{photo.id}/miniatura", headers=h["outsider"]).status_code == 403
    assert client.get(f"/attachments/{photo.id}/download", headers=h["outsider"]).status_code == 403
    assert client.get(f"/attachments/{photo.id}/miniatura").status_code == 401


def test_a_document_has_no_thumbnail_and_a_broken_photo_is_answered_cleanly(client, db, case):
    h = case["headers"]["director"]
    kerkesa_id = submit(client, db, files=[("leje.pdf", PDF, "application/pdf")])
    document = db.scalar(select(Attachment).where(Attachment.kerkesa_id == kerkesa_id))
    response = client.get(f"/attachments/{document.id}/miniatura", headers=h)
    assert response.status_code == 404 and response.json()["code"] == "thumbnail_not_found"
    # a "photo" whose bytes are not an image (a PNG signature, nothing after it): 404, never a 500
    broken = submit(client, db, files=[("x.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 64, "image/png")])
    photo = db.scalar(select(Attachment).where(Attachment.kerkesa_id == broken))
    assert client.get(f"/attachments/{photo.id}/miniatura", headers=h).status_code == 404
    assert client.get(f"/attachments/{photo.id}/download", headers=h).status_code == 200  # the file itself still opens


def test_a_thumbnail_that_fails_half_way_leaves_no_file_behind(client, db, case, monkeypatch):
    kerkesa_id = submit(client, db, files=[("a.png", png(900, 600), "image/png")])
    photo = db.scalar(select(Attachment).where(Attachment.kerkesa_id == kerkesa_id))

    def full_disk(self, path, *args, **kwargs):
        pathlib.Path(path).write_bytes(b"\xff\xd8 half")  # some bytes written, then the disk is full
        raise OSError(28, "No space left on device")

    folder = config.UPLOAD_DIR / skedaret.THUMB_DIR
    for old in folder.glob(f"{photo.id}.*"):  # an earlier test's photo with the same id (a fresh test database)
        old.unlink()
    monkeypatch.setattr(Image.Image, "save", full_disk)
    h = case["headers"]["director"]
    assert client.get(f"/attachments/{photo.id}/miniatura", headers=h).status_code == 404
    assert not list(folder.glob(f"{photo.id}.*"))  # neither the thumbnail nor a half-written temporary file


# --- the decisions are the inspector's ------------------------------------------------------------------------

@pytest.mark.parametrize("who", ["director", "admin"])
def test_the_director_and_the_admin_change_nothing_of_a_decision_or_a_procesverbal(client, db, case, who):
    h = case["headers"][who]
    pv_id = procesverbal(client, db, case)
    v = issued(client, case, pv_id)
    draft_pv = procesverbal(client, db, {**case, "kerkesa_id": submit_assigned(client, db, case)}, confirm=False)
    writes = [
        ("POST", f"/procesverbal/{pv_id}/vendim-gjobe", {"skenari": "A"}),
        ("PATCH", f"/vendim-gjobe/{v['id']}", {"shuma": 100}),
        ("POST", f"/vendim-gjobe/{v['id']}/arsyetimi", None),
        ("POST", f"/vendim-gjobe/{v['id']}/lesho", None),
        ("POST", f"/vendim-gjobe/{v['id']}/numri", {"numri": 9}),
        ("POST", f"/vendim-gjobe/{v['id']}/dorezimi", {"data": datetime.now().date().isoformat()}),
        ("POST", f"/vendim-gjobe/{v['id']}/pagesa", {"data": datetime.now().date().isoformat(), "shuma": 50}),
        ("POST", f"/vendim-gjobe/{v['id']}/korrigjo", {"arsyeja": "Gabim", "ndryshimet": {"shuma": 100}}),
        ("POST", f"/vendim-gjobe/{v['id']}/anulo", {"arsyeja": "Gabim"}),
        ("PATCH", f"/procesverbal/{draft_pv}", {"subjekti": "Tjetër"}),
        ("POST", f"/procesverbal/{draft_pv}/perfundo", None),
        ("POST", f"/procesverbal/{pv_id}/rihap", None),
    ]
    for method, path, body in writes:
        response = client.request(method, path, headers=h, json=body)
        assert response.status_code == 403, (method, path, response.status_code)
    # what they may: read, print, download — and the screen offers no action
    decision = client.get(f"/vendim-gjobe/{v['id']}", headers=h).json()
    assert not any(decision[flag] for flag in ("mund_ta_ndryshoje", "mund_ta_ndjeke", "mund_ta_korrigjoje", "mund_ta_anuloje"))
    assert client.get(f"/vendim-gjobe/{v['id']}/pdf", headers=h).status_code == 200
    minutes = client.get(f"/procesverbal/{pv_id}", headers=h).json()
    assert minutes["mund_ta_ndryshoje"] is False and minutes["mund_ta_rihape"] is False
    assert client.get(f"/procesverbal/{pv_id}/pdf", headers=h).status_code == 200


def submit_assigned(client, db, case):
    kerkesa_id = submit(client, db, pershkrimi="Kontejnerët pranë tregut nuk janë zbrazur prej një jave.")
    from app.db.models import Kategori

    db.get(Kerkese, kerkesa_id).kategori_id = db.scalar(select(Kategori.id).where(Kategori.emri == "Tregje"))
    db.commit()
    assert client.post(f"/kerkesa/{kerkesa_id}/cakto", headers=case["headers"]["director"],
                       json={"inspektori_id": case["people"]["first"].id}).status_code == 200
    return kerkesa_id


def test_the_case_team_does_what_the_director_did(client, db, case):
    """The same logic, another hand: the team records delivery and payment, corrects, annuls, then reopens the
    procesverbal and generates a new decision."""
    first, second = case["headers"]["first"], case["headers"]["second"]
    pv_id = procesverbal(client, db, case)
    v = issued(client, case, pv_id)
    view = client.get(f"/vendim-gjobe/{v['id']}", headers=second).json()
    assert view["mund_ta_ndjeke"] and view["mund_ta_korrigjoje"] and view["mund_ta_anuloje"]
    today = datetime.now().date().isoformat()
    assert client.post(f"/vendim-gjobe/{v['id']}/dorezimi", headers=second, json={"data": today}).status_code == 200
    corrected = client.post(f"/vendim-gjobe/{v['id']}/korrigjo", headers=second,
                            json={"arsyeja": "Shuma e gabuar", "ndryshimet": {"shuma": 100}})
    assert corrected.status_code == 200 and corrected.json()["versioni"] == 2
    reopen = client.post(f"/procesverbal/{pv_id}/rihap", headers=first)
    assert reopen.status_code == 409 and reopen.json()["code"] == "procesverbal_has_fine"
    assert client.post(f"/vendim-gjobe/{v['id']}/anulo", headers=first, json={"arsyeja": "Pala e gabuar"}).status_code == 200
    reopened = client.post(f"/procesverbal/{pv_id}/rihap", headers=first)
    assert reopened.status_code == 200 and reopened.json()["status"] == "draft"
    assert client.post(f"/procesverbal/{pv_id}/perfundo", headers=first).status_code == 200
    again = generate(client, case, pv_id)
    assert again.status_code == 201 and again.json()["id"] != v["id"]


# --- "Lloji dhe miratimi" -------------------------------------------------------------------------------------

def test_the_procesverbal_preselects_the_type_of_a_complaint(client, db, case):
    # STEP 43 put the "Lloji dhe miratimi" box back as before STEP 42: no "suggested type" field any more
    pv_id = procesverbal(client, db, case, confirm=False)
    body = client.get(f"/procesverbal/{pv_id}", headers=case["headers"]["first"]).json()
    assert "lloji_sugjeruar" not in body
    assert body["lloji_inspektimit"]["titulli"] == "Inspektim sipas ankesës/parashtresës"
    # a request for a service (not a complaint): no suggestion
    kerkesa_id = submit(client, db, lloji="kerkese", pershkrimi="Kërkoj leje për përdorimin e hapësirës publike.")
    other = {**case, "kerkesa_id": kerkesa_id}
    from app.db.models import Kategori

    db.get(Kerkese, kerkesa_id).kategori_id = db.scalar(select(Kategori.id).where(Kategori.emri == "Tregje"))
    db.commit()
    assert client.post(f"/kerkesa/{kerkesa_id}/cakto", headers=case["headers"]["director"],
                       json={"inspektori_id": case["people"]["first"].id}).status_code == 200
    created = client.post(f"/kerkesa/{other['kerkesa_id']}/procesverbal", headers=case["headers"]["first"]).json()
    assert "lloji_sugjeruar" not in created and created["lloji_inspektimit_id"] is None
