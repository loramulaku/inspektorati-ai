"""Integration tests (STEP 20, part 3): the legal-basis library, a title + an uploaded file,
managed by the director / admin; inspectors read the active entries."""

import pytest
from sqlalchemy import select

from app.core import config
from app.db.models import Attachment, BazaLigjore, ProcesverbalBaza

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


@pytest.fixture
def headers(make_user, login, auth_header):
    return {role: auth_header(login(make_user(role).email)["access_token"]) for role in ("drejtor", "admin", "inspektor")}


def create(client, headers, titulli="Ligji Nr. 06/L-001 për Inspektimet", role="drejtor", content=PDF, name="ligji.pdf",
           **form):
    files = {"file": (name, content, "application/pdf")} if content is not None else None
    return client.post("/baza-ligjore", headers=headers[role], data={"titulli": titulli, **form}, files=files)


def test_director_creates_an_entry_with_a_file(client, db, headers, sector):
    response = create(client, headers, pershkrimi="Ligji bazë", kategori_id=str(sector.id))
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["titulli"] == "Ligji Nr. 06/L-001 për Inspektimet" and body["aktiv"] is True
    assert body["pershkrimi"] == "Ligji bazë" and body["kategoria"] == "Shërbime Publike"
    assert body["krijuar_nga"]["id"] and body["ne_perdorim"] == 0
    db.commit()
    attachment = db.get(Attachment, body["attachment_id"])
    assert attachment.lloji == "dokument" and attachment.path.startswith("bazat/")
    assert (config.UPLOAD_DIR / attachment.path).read_bytes() == PDF
    # anyone on the staff may open the file
    download = client.get(f"/attachments/{attachment.id}/download", headers=headers["inspektor"])
    assert download.status_code == 200 and download.content == PDF


def test_admin_may_manage_entries(client, headers):
    assert create(client, headers, role="admin").status_code == 201


def test_inspector_reads_only_active_entries(client, headers):
    first = create(client, headers, titulli="Rregullorja A").json()
    create(client, headers, titulli="Rregullorja B")
    client.patch(f"/baza-ligjore/{first['id']}", headers=headers["drejtor"], data={"aktiv": "false"})
    assert [b["titulli"] for b in client.get("/baza-ligjore", headers=headers["inspektor"]).json()] == ["Rregullorja B"]
    # the inspector cannot ask for the inactive ones
    assert [b["titulli"] for b in client.get("/baza-ligjore?te_gjitha=true", headers=headers["inspektor"]).json()] == [
        "Rregullorja B"]
    everything = client.get("/baza-ligjore?te_gjitha=true", headers=headers["drejtor"]).json()
    assert [(b["titulli"], b["aktiv"]) for b in everything] == [("Rregullorja A", False), ("Rregullorja B", True)]


def test_inspector_cannot_manage_entries(client, headers):
    assert create(client, headers, role="inspektor").status_code == 403
    baza = create(client, headers).json()
    assert client.patch(f"/baza-ligjore/{baza['id']}", headers=headers["inspektor"], data={"aktiv": "false"}).status_code == 403
    assert client.delete(f"/baza-ligjore/{baza['id']}", headers=headers["inspektor"]).status_code == 403
    assert client.get("/baza-ligjore").status_code == 401


@pytest.mark.parametrize("titulli, content, name, code", [
    ("", PDF, "a.pdf", "baza_title_invalid"),
    ("X", PDF, "a.pdf", "baza_title_invalid"),
    ("Ligji", None, None, "baza_file_required"),
    ("Ligji", b"MZ not a document", "virus.exe", "file_type_invalid"),
    ("Ligji", b"", "bosh.pdf", "file_empty"),
])
def test_invalid_entries_are_refused(client, db, headers, titulli, content, name, code):
    response = create(client, headers, titulli=titulli, content=content, name=name)
    assert response.status_code == 422 and response.json()["code"] == code
    db.commit()
    assert db.scalars(select(BazaLigjore)).all() == []


def test_unknown_category_is_refused(client, headers):
    response = create(client, headers, kategori_id="999999")
    assert response.status_code == 422 and response.json()["code"] == "category_not_found"


def test_edit_title_description_category_and_replace_the_file(client, db, headers, sector):
    baza = create(client, headers).json()
    old_path = config.UPLOAD_DIR / db.get(Attachment, baza["attachment_id"]).path
    response = client.patch(f"/baza-ligjore/{baza['id']}", headers=headers["drejtor"],
                            data={"titulli": "Rregullorja e re", "pershkrimi": "", "kategori_id": str(sector.id)},
                            files={"file": ("foto.png", PNG, "image/png")})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["titulli"] == "Rregullorja e re" and body["pershkrimi"] is None and body["kategori_id"] == sector.id
    assert body["attachment_id"] != baza["attachment_id"]
    db.commit()
    assert db.get(Attachment, baza["attachment_id"]) is None and not old_path.exists()  # the old file is gone
    assert db.get(Attachment, body["attachment_id"]).lloji == "foto"
    cleared = client.patch(f"/baza-ligjore/{baza['id']}", headers=headers["drejtor"], data={"kategori_id": "0"}).json()
    assert cleared["kategori_id"] is None


def test_an_unused_entry_is_deleted_with_its_file(client, db, headers):
    baza = create(client, headers).json()
    path = config.UPLOAD_DIR / db.get(Attachment, baza["attachment_id"]).path
    assert client.delete(f"/baza-ligjore/{baza['id']}", headers=headers["drejtor"]).status_code == 204
    db.commit()
    db.expire_all()
    assert db.get(BazaLigjore, baza["id"]) is None and db.get(Attachment, baza["attachment_id"]) is None
    assert not path.exists()
    assert client.delete(f"/baza-ligjore/{baza['id']}", headers=headers["drejtor"]).status_code == 404


def test_a_used_entry_is_deactivated_not_deleted(client, db, headers, make_user):
    """Simulates a procesverbal that picked it (the full flow is in test_procesverbal.py)."""
    from test_procesverbal import make_draft

    baza = create(client, headers).json()
    pv_id = make_draft(client, db, make_user, headers["drejtor"])
    db.add(ProcesverbalBaza(procesverbal_id=pv_id, baza_id=baza["id"]))
    db.commit()
    response = client.delete(f"/baza-ligjore/{baza['id']}", headers=headers["drejtor"])
    assert response.status_code == 409 and response.json()["code"] == "baza_in_use"
    listed = client.get("/baza-ligjore", headers=headers["drejtor"]).json()
    assert listed[0]["ne_perdorim"] == 1
    assert client.patch(f"/baza-ligjore/{baza['id']}", headers=headers["drejtor"],
                        data={"aktiv": "false"}).json()["aktiv"] is False
