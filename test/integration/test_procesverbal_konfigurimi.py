"""Integration tests (STEP 23): the admin's procesverbal lists and how the procesverbal uses them.

- config CRUD (admin only): deviation reasons, sample types, inspection types (with an optional
  source PDF), the measures' date settings; an entry in use is deactivated, never deleted;
- the procesverbal: the type / deviation dropdowns (+ "Tjetër" free text), the samples
  multi-select, a measure that asks for a date (stored with its label, required to confirm),
  voluntary team members, the removed "Shënim për devijimin", and the PDF with all of it.
"""

from datetime import date
from io import BytesIO

import pytest
from pypdf import PdfReader
from sqlalchemy import select

from app.core import config
from app.db.models import Attachment, LlojInspektimi, MaseShkallezimi, ProcesverbalInspektor
from test_procesverbal import complete, create, patch, team  # noqa: F401 (fixtures)

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32
SEEDED_REASONS = ["Mbrojtja e interesit publik", "Mbrojtja e shëndetit publik", "Mbrojtja e sigurisë publike",
                  "Mbrojtja e mjedisit"]
SEEDED_SAMPLES = ["Mostra produktesh", "Mostra materialesh", "Mostra mallrash", "Mostra substancash",
                  "Dokumentacion", "Nuk janë marrë mostra"]
SEEDED_TYPES = ["Inspektim i planifikuar", "Inspektim i paplanifikuar (ex officio)",
                "Inspektim sipas ankesës/parashtresës", "Riinspektim", "Inspektim i përbashkët",
                "Inspektim i jashtëzakonshëm/urgjent"]


@pytest.fixture
def admin(client, make_user, login, auth_header):
    return auth_header(login(make_user("admin").email)["access_token"])


@pytest.fixture
def pv(client, team):  # noqa: F811
    response = create(client, team)
    assert response.status_code == 201, response.text
    return response.json()


def options(client, team, pv):  # noqa: F811
    return client.get(f"/procesverbal/{pv['id']}/opsionet", headers=team["headers"]["first"]).json()


def by_name(items, name, key="emri"):
    return next(i for i in items if i[key] == name)


# --- the seeds -------------------------------------------------------------------------------------------

def test_the_seeds(client, admin):
    assert [r["emri"] for r in client.get("/admin/arsyet-devijimit", headers=admin).json()] == SEEDED_REASONS
    assert [r["emri"] for r in client.get("/admin/llojet-mostrave", headers=admin).json()] == SEEDED_SAMPLES
    types = client.get("/admin/llojet-inspektimit", headers=admin).json()
    assert [t["titulli"] for t in types] == SEEDED_TYPES
    assert by_name(types, "Inspektim i planifikuar", "titulli")["pershkrimi"] == (
        "Sipas planit vjetor, bazuar në rrezik (Ligji 08/L-067, neni 22).")
    assert by_name(types, "Inspektim i jashtëzakonshëm/urgjent", "titulli")["pershkrimi"] == (
        "Flagrancë ose incident urgjent (neni 27.4).")
    assert all(t["attachment_id"] is None and t["aktiv"] for t in types)
    measures = client.get("/admin/masat", headers=admin).json()
    assert [(m["emri"], m["kerkon_date"], m["emri_dates"]) for m in measures] == [
        ("Vërejtje", False, None), ("Afat", False, None), ("Riinspektim", False, None), ("Gjobë", False, None)]


# --- the name-only lists ---------------------------------------------------------------------------------

@pytest.mark.parametrize("path, code", [("/admin/arsyet-devijimit", "arsye"), ("/admin/llojet-mostrave", "moster")])
def test_name_list_crud(client, admin, path, code):
    created = client.post(path, headers=admin, json={"emri": "  Mbrojtja e konsumatorit  "})
    assert created.status_code == 201, created.text
    entry = created.json()
    assert (entry["emri"], entry["aktiv"], entry["ne_perdorim"]) == ("Mbrojtja e konsumatorit", True, 0)
    edited = client.patch(f"{path}/{entry['id']}", headers=admin, json={"emri": "Mbrojtja e konsumatorëve"}).json()
    assert edited["emri"] == "Mbrojtja e konsumatorëve"
    assert client.patch(f"{path}/{entry['id']}", headers=admin, json={"aktiv": False}).json()["aktiv"] is False
    assert client.patch(f"{path}/{entry['id']}", headers=admin, json={"emri": None}).json()["emri"] == (
        "Mbrojtja e konsumatorëve")  # the name cannot be emptied
    for bad in ({"emri": "x"}, {"emri": ""}, {}, {"emri": "y" * 161}):
        assert client.post(path, headers=admin, json=bad).status_code == 422, bad
    assert client.delete(f"{path}/{entry['id']}", headers=admin).status_code == 204
    missing = client.delete(f"{path}/{entry['id']}", headers=admin)
    assert missing.status_code == 404 and missing.json()["code"] == f"{code}_not_found"


def test_config_is_admin_only(client, team, admin):  # noqa: F811
    paths = ["/admin/arsyet-devijimit", "/admin/llojet-mostrave", "/admin/llojet-inspektimit", "/admin/masat"]
    for who in ("first", "director"):
        for path in paths:
            assert client.get(path, headers=team["headers"][who]).status_code == 403, (who, path)
        assert client.post("/admin/arsyet-devijimit", headers=team["headers"][who], json={"emri": "Arsye"}).status_code == 403
        assert client.post("/admin/llojet-inspektimit", headers=team["headers"][who],
                           data={"titulli": "Lloj"}).status_code == 403
        assert client.patch("/admin/masat/1", headers=team["headers"][who], json={"kerkon_date": True}).status_code == 403
    for path in paths:
        assert client.get(path).status_code == 401


# --- inspection types (with the optional source PDF) -------------------------------------------------------

def test_inspection_type_with_and_without_pdf(client, db, admin):
    plain = client.post("/admin/llojet-inspektimit", headers=admin,
                        data={"titulli": "Inspektim tematik", "pershkrimi": "Sipas temës vjetore."})
    assert plain.status_code == 201, plain.text
    assert plain.json()["attachment_id"] is None and plain.json()["pershkrimi"] == "Sipas temës vjetore."

    with_pdf = client.post("/admin/llojet-inspektimit", headers=admin, data={"titulli": "Inspektim i kombinuar"},
                           files={"file": ("manuali.pdf", PDF, "application/pdf")})
    assert with_pdf.status_code == 201, with_pdf.text
    kind = with_pdf.json()
    assert kind["attachment_id"]
    download = client.get(f"/attachments/{kind['attachment_id']}/download", headers=admin)
    assert download.status_code == 200 and download.content == PDF
    db.commit()
    old_path = config.UPLOAD_DIR / db.get(Attachment, kind["attachment_id"]).path
    assert old_path.is_file() and old_path.parent.name == "llojet_inspektimit"

    # replace the PDF: the old file is removed
    replaced = client.patch(f"/admin/llojet-inspektimit/{kind['id']}", headers=admin,
                            files={"file": ("v2.pdf", PDF + b"%v2", "application/pdf")}).json()
    assert replaced["attachment_id"] != kind["attachment_id"] and not old_path.exists()
    # remove the PDF
    removed = client.patch(f"/admin/llojet-inspektimit/{kind['id']}", headers=admin, data={"hiq_skedarin": "true"}).json()
    assert removed["attachment_id"] is None
    db.expire_all()
    assert db.get(Attachment, replaced["attachment_id"]) is None


def test_inspection_type_validation(client, admin):
    for data, files, code in (
        ({"titulli": "x"}, None, "lloj_inspektimi_title_invalid"),
        ({"titulli": "Lloj me foto"}, {"file": ("foto.png", PNG, "image/png")}, "file_not_pdf"),
        ({"titulli": "Lloj me tekst"}, {"file": ("t.pdf", b"jo pdf", "application/pdf")}, "file_type_invalid"),
    ):
        response = client.post("/admin/llojet-inspektimit", headers=admin, data=data, files=files)
        assert response.status_code == 422 and response.json()["code"] == code, (data, response.text)
    assert client.patch("/admin/llojet-inspektimit/999999", headers=admin, data={"titulli": "Lloj"}).status_code == 404


def test_an_inspection_type_in_use_is_deactivated_not_deleted(client, db, admin, team, pv):  # noqa: F811
    used = pv["lloji_inspektimit_id"]  # the complaint type (default for an ankesë)
    response = client.delete(f"/admin/llojet-inspektimit/{used}", headers=admin)
    assert response.status_code == 409 and response.json()["code"] == "lloj_inspektimi_in_use"
    listed = by_name(client.get("/admin/llojet-inspektimit", headers=admin).json(),
                     "Inspektim sipas ankesës/parashtresës", "titulli")
    assert listed["ne_perdorim"] == 1
    assert client.patch(f"/admin/llojet-inspektimit/{used}", headers=admin, data={"aktiv": "false"}).json()["aktiv"] is False
    # it stays on the procesverbal that already uses it (and in its dropdown), but cannot be newly picked
    assert used in [t["id"] for t in options(client, team, pv)["llojet_inspektimit"]]
    other = by_name(options(client, team, pv)["llojet_inspektimit"], "Riinspektim", "titulli")["id"]
    assert patch(client, team, pv["id"], lloji_inspektimit_id=other).status_code == 200
    assert used not in [t["id"] for t in options(client, team, pv)["llojet_inspektimit"]]
    back = patch(client, team, pv["id"], lloji_inspektimit_id=used)
    assert back.status_code == 422 and back.json()["code"] == "inspection_type_invalid"
    unused = by_name(client.get("/admin/llojet-inspektimit", headers=admin).json(), "Inspektim i përbashkët",
                     "titulli")["id"]
    assert client.delete(f"/admin/llojet-inspektimit/{unused}", headers=admin).status_code == 204


# --- measures: the date the procesverbal asks for ---------------------------------------------------------

def test_the_admin_sets_a_measure_date(client, admin):
    afat = by_name(client.get("/admin/masat", headers=admin).json(), "Afat")
    missing = client.patch(f"/admin/masat/{afat['id']}", headers=admin, json={"kerkon_date": True})
    assert missing.status_code == 422 and missing.json()["code"] == "masa_date_label_required"
    body = client.patch(f"/admin/masat/{afat['id']}", headers=admin,
                        json={"kerkon_date": True, "emri_dates": " Afati për përmirësim "}).json()
    assert (body["kerkon_date"], body["emri_dates"]) == (True, "Afati për përmirësim")
    assert client.patch(f"/admin/masat/{afat['id']}", headers=admin, json={"emri_dates": ""}).status_code == 422
    renamed = client.patch(f"/admin/masat/{afat['id']}", headers=admin, json={"emri": "Afat përmirësimi"}).json()
    assert renamed["emri"] == "Afat përmirësimi" and renamed["rendi"] == 2  # the escalation step stays
    off = client.patch(f"/admin/masat/{afat['id']}", headers=admin, json={"kerkon_date": False}).json()
    assert off["kerkon_date"] is False
    assert client.patch("/admin/masat/999999", headers=admin, json={"emri": "X Y"}).status_code == 404
    assert client.post("/admin/masat", headers=admin, json={"emri": "E re"}).status_code == 405  # no new measures


def test_a_measure_with_a_date_stores_the_date_and_its_label(client, db, admin, team, pv):  # noqa: F811
    riinspektim = by_name(client.get("/admin/masat", headers=admin).json(), "Riinspektim")
    client.patch(f"/admin/masat/{riinspektim['id']}", headers=admin,
                 json={"kerkon_date": True, "emri_dates": "Data e riinspektimit"})
    masat = options(client, team, pv)["masat"]
    assert by_name(masat, "Riinspektim")["kerkon_date"] is True
    assert by_name(masat, "Riinspektim")["emri_dates"] == "Data e riinspektimit"

    body = patch(client, team, pv["id"], masa_id=riinspektim["id"], masa_data="2026-12-15").json()
    assert (body["masa"], body["masa_data"], body["masa_emri_dates"]) == (
        "Riinspektim", "2026-12-15", "Data e riinspektimit")
    # the date is required to confirm
    complete(client, team, pv["id"])
    patch(client, team, pv["id"], masa_data=None)
    response = client.post(f"/procesverbal/{pv['id']}/perfundo", headers=team["headers"]["first"])
    assert response.status_code == 422 and response.json()["mungojne"] == ["masa_data"]
    # a measure without a date clears the date and its label; it refuses a date
    patch(client, team, pv["id"], masa_data="2026-12-15")
    afat = by_name(masat, "Afat")["id"]
    body = patch(client, team, pv["id"], masa_id=afat).json()
    assert (body["masa_data"], body["masa_emri_dates"]) == (None, None)
    refused = patch(client, team, pv["id"], masa_data="2026-12-20")
    assert refused.status_code == 422 and refused.json()["code"] == "measure_no_date"


# --- deviation reason: the dropdown + "Tjetër" ----------------------------------------------------------

def test_the_deviation_dropdown_and_the_other_reason(client, db, admin, team, pv):  # noqa: F811
    reasons = options(client, team, pv)["arsyet"]
    assert [r["emri"] for r in reasons] == SEEDED_REASONS
    health = by_name(reasons, "Mbrojtja e shëndetit publik")["id"]
    body = patch(client, team, pv["id"], devijimi_arsyeja_id=health).json()
    assert body["devijimi_arsyeja"]["emri"] == "Mbrojtja e shëndetit publik" and body["devijimi_tjeter"] is None
    # "Tjetër": free text outside the menu clears the reason
    body = patch(client, team, pv["id"], devijimi_arsyeja_id=None, devijimi_tjeter="Mbrojtja e trashëgimisë kulturore").json()
    assert (body["devijimi_arsyeja_id"], body["devijimi_tjeter"]) == (None, "Mbrojtja e trashëgimisë kulturore")
    # choosing a reason again clears the text; both at once is refused
    body = patch(client, team, pv["id"], devijimi_arsyeja_id=health).json()
    assert (body["devijimi_arsyeja_id"], body["devijimi_tjeter"]) == (health, None)
    both = patch(client, team, pv["id"], devijimi_arsyeja_id=health, devijimi_tjeter="Tjetër")
    assert both.status_code == 422 and both.json()["code"] == "deviation_both"
    # an inactive reason cannot be newly picked; one already picked stays; a used one cannot be deleted
    environment = by_name(reasons, "Mbrojtja e mjedisit")["id"]
    client.patch(f"/admin/arsyet-devijimit/{environment}", headers=admin, json={"aktiv": False})
    client.patch(f"/admin/arsyet-devijimit/{health}", headers=admin, json={"aktiv": False})
    refused = patch(client, team, pv["id"], devijimi_arsyeja_id=environment)
    assert refused.status_code == 422 and refused.json()["code"] == "deviation_invalid"
    assert patch(client, team, pv["id"], ora_fillimit="09:00").status_code == 200  # the picked one stays
    assert [r["id"] for r in options(client, team, pv)["arsyet"]] == [
        r["id"] for r in reasons if r["emri"] not in ("Mbrojtja e mjedisit",)]
    in_use = client.delete(f"/admin/arsyet-devijimit/{health}", headers=admin)
    assert in_use.status_code == 409 and in_use.json()["code"] == "arsye_in_use"
    assert client.delete(f"/admin/arsyet-devijimit/{environment}", headers=admin).status_code == 204


def test_the_removed_deviation_note_is_gone(client, team, pv):  # noqa: F811
    assert "devijimi_shenim" not in pv
    response = patch(client, team, pv["id"], devijimi_shenim="Shënim")
    assert response.status_code == 422  # an unknown field


# --- samples: a multi-select ---------------------------------------------------------------------------------

def test_samples_are_a_multi_select(client, admin, team, pv):  # noqa: F811
    samples = options(client, team, pv)["mostrat"]
    assert [s["emri"] for s in samples] == SEEDED_SAMPLES
    products, docs, none = (by_name(samples, n)["id"] for n in ("Mostra produktesh", "Dokumentacion",
                                                                "Nuk janë marrë mostra"))
    body = patch(client, team, pv["id"], mostrat=[docs, products, docs]).json()
    assert [s["emri"] for s in body["mostrat"]] == ["Mostra produktesh", "Dokumentacion"]
    body = patch(client, team, pv["id"], mostrat=[none]).json()
    assert [s["emri"] for s in body["mostrat"]] == ["Nuk janë marrë mostra"]
    client.patch(f"/admin/llojet-mostrave/{products}", headers=admin, json={"aktiv": False})
    refused = patch(client, team, pv["id"], mostrat=[none, products])
    assert refused.status_code == 422 and refused.json()["code"] == "sample_invalid"
    assert patch(client, team, pv["id"], mostrat=[999999]).status_code == 422
    in_use = client.delete(f"/admin/llojet-mostrave/{none}", headers=admin)
    assert in_use.status_code == 409 and in_use.json()["code"] == "moster_in_use"
    assert patch(client, team, pv["id"], mostrat=[]).json()["mostrat"] == []


# --- voluntary team members -------------------------------------------------------------------------------

def test_the_inspector_adds_and_removes_a_voluntary_member(client, db, team, pv):  # noqa: F811
    outsider = team["people"]["outsider"]
    body = options(client, team, pv)
    assert set(body["ekipi_ids"]) == {team["people"]["first"].id, team["people"]["second"].id}
    assert outsider.id in {i["id"] for i in body["inspektoret"]}  # offered although not on the case team

    rows = [{k: v for k, v in r.items() if k != "vullnetar"} for r in pv["inspektoret"]]
    added = [*rows, {"inspektori_id": outsider.id, "emri_plote": "Fatos Inspektor", "nr_karteles": "K-3003"}]
    body = patch(client, team, pv["id"], inspektoret=added).json()
    assert [(r["inspektori_id"], r["vullnetar"]) for r in body["inspektoret"]] == [
        (team["people"]["first"].id, False), (team["people"]["second"].id, False), (outsider.id, True)]
    assert body["inspektoret"][2]["nr_karteles"] == "K-3003"  # editable card number
    # the client cannot decide the flag
    spoofed = [{**rows[0], "vullnetar": True}, rows[1]]
    body = patch(client, team, pv["id"], inspektoret=spoofed).json()
    assert [r["vullnetar"] for r in body["inspektoret"]] == [False, False]  # and the voluntary member is removed
    db.commit()
    assert db.scalar(select(ProcesverbalInspektor).where(ProcesverbalInspektor.inspektori_id == outsider.id)) is None
    # the voluntary member may view the procesverbal while listed, but not edit it
    patch(client, team, pv["id"], inspektoret=added)
    assert client.get(f"/procesverbal/{pv['id']}", headers=team["headers"]["outsider"]).status_code == 200
    assert patch(client, team, pv["id"], who="outsider", gjetjet="x").status_code == 403


# --- the PDF renders the new values ----------------------------------------------------------------------------

def test_the_pdf_renders_the_new_values(client, db, admin, team, pv):  # noqa: F811
    riinspektim = by_name(client.get("/admin/masat", headers=admin).json(), "Riinspektim")
    client.patch(f"/admin/masat/{riinspektim['id']}", headers=admin,
                 json={"kerkon_date": True, "emri_dates": "Data e riinspektimit"})
    opts = options(client, team, pv)
    outsider = team["people"]["outsider"]
    rows = [{k: v for k, v in r.items() if k != "vullnetar"} for r in pv["inspektoret"]]
    patch(client, team, pv["id"],
          lloji_inspektimit_id=by_name(opts["llojet_inspektimit"], "Inspektim i përbashkët", "titulli")["id"],
          devijimi_tjeter="Mbrojtja e trashëgimisë kulturore",
          mostrat=[by_name(opts["mostrat"], "Mostra materialesh")["id"], by_name(opts["mostrat"], "Dokumentacion")["id"]],
          masa_id=riinspektim["id"], masa_data="2026-12-15",
          inspektoret=[*rows, {"inspektori_id": outsider.id, "emri_plote": "Fatos Vullnetari", "nr_karteles": "K-3003"}])
    complete(client, team, pv["id"])
    confirmed = client.post(f"/procesverbal/{pv['id']}/perfundo", headers=team["headers"]["first"])
    assert confirmed.status_code == 200, confirmed.text
    content = client.get(f"/procesverbal/{pv['id']}/pdf", headers=team["headers"]["first"]).content
    first_page, second_page = (" ".join(p.extract_text().split()) for p in PdfReader(BytesIO(content)).pages)
    assert "Lloji i inspektimit Inspektim i përbashkët" in first_page
    assert "Arsyeja për devijim nga lista e kontrollit Tjetër: Mbrojtja e trashëgimisë kulturore" in first_page
    assert "Me rastin e inspektimit janë marrë Mostra materialesh Dokumentacion" in first_page
    assert "Fatos Vullnetari (vullnetar)" in first_page and "Fatos Vullnetari (vullnetar): K-3003" in first_page
    assert "Masa: Riinspektim Data e riinspektimit: 15.12.2026" in second_page
    assert "Shënim për devijimin" not in first_page


def test_the_complaint_type_default_follows_the_admin_list(client, db, team):  # noqa: F811
    kind = db.scalar(select(LlojInspektimi).where(LlojInspektimi.titulli == "Inspektim sipas ankesës/parashtresës"))
    body = create(client, team).json()
    assert body["lloji_inspektimit_id"] == kind.id
    assert db.scalar(select(MaseShkallezimi.kerkon_date).where(MaseShkallezimi.id == body["masa_id"])) is False
    assert body["data_fillimit"] == date.today().isoformat()
