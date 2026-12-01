"""Integration tests (STEP 25): "Pranimi i inspektimit u refuzua" with the refusal in words.

- "Po" + text: saved and returned; "Jo" clears it; "Jo" + text in one request is refused (422);
- the text is optional: a refused inspection without it can still be confirmed;
- the PDF row shows "Po — <text>", "Jo" without any text;
- the existing guards: the director and an outsider cannot write it, a confirmed procesverbal is locked.
"""

from io import BytesIO

import pytest
from pypdf import PdfReader
from sqlalchemy import select

from app.db.models import Procesverbal
from test_procesverbal import complete, create, patch, team  # noqa: F401 (fixture)

TEXT = "Pronari Arben K. nuk lejoi hyrjen: deklaroi se nuk ishte njoftuar paraprakisht."
ROW = "Pranimi i inspektimit u refuzua"


@pytest.fixture
def pv(client, team):  # noqa: F811
    response = create(client, team)
    assert response.status_code == 201, response.text
    return response.json()


def stored(db, pv_id):
    db.commit()
    return db.scalar(select(Procesverbal.pranimi_refuzuar_pershkrimi).where(Procesverbal.id == pv_id))


def first_page(client, team, pv_id):  # noqa: F811
    content = client.get(f"/procesverbal/{pv_id}/pdf", headers=team["headers"]["first"]).content
    return " ".join(PdfReader(BytesIO(content)).pages[0].extract_text().split())


def confirm(client, team, pv_id):  # noqa: F811
    complete(client, team, pv_id)
    response = client.post(f"/procesverbal/{pv_id}/perfundo", headers=team["headers"]["first"])
    assert response.status_code == 200, response.text
    return response.json()


def test_a_new_procesverbal_has_no_refusal(pv):
    assert pv["pranimi_refuzuar"] is False and pv["pranimi_refuzuar_pershkrimi"] is None


def test_po_with_the_refusal_in_words_is_saved(client, db, team, pv):  # noqa: F811
    body = patch(client, team, pv["id"], pranimi_refuzuar=True, pranimi_refuzuar_pershkrimi=f"  {TEXT}  ").json()
    assert body["pranimi_refuzuar"] is True and body["pranimi_refuzuar_pershkrimi"] == TEXT  # trimmed
    assert stored(db, pv["id"]) == TEXT
    # editing the text alone keeps the refusal
    body = patch(client, team, pv["id"], pranimi_refuzuar_pershkrimi="Refuzoi menaxheri.").json()
    assert body["pranimi_refuzuar"] is True and body["pranimi_refuzuar_pershkrimi"] == "Refuzoi menaxheri."


def test_jo_clears_the_refusal_in_words(client, db, team, pv):  # noqa: F811
    patch(client, team, pv["id"], pranimi_refuzuar=True, pranimi_refuzuar_pershkrimi=TEXT)
    body = patch(client, team, pv["id"], pranimi_refuzuar=False).json()
    assert body["pranimi_refuzuar"] is False and body["pranimi_refuzuar_pershkrimi"] is None
    assert stored(db, pv["id"]) is None


def test_the_refusal_in_words_needs_a_refusal(client, db, team, pv):  # noqa: F811
    for body in ({"pranimi_refuzuar_pershkrimi": TEXT},
                 {"pranimi_refuzuar": False, "pranimi_refuzuar_pershkrimi": TEXT}):
        response = patch(client, team, pv["id"], **body)
        assert response.status_code == 422 and response.json()["code"] == "refusal_text_without_refusal"
    assert stored(db, pv["id"]) is None
    # an empty text with "Jo" is just "nothing written" (what the editor sends when the toggle goes back)
    assert patch(client, team, pv["id"], pranimi_refuzuar=False, pranimi_refuzuar_pershkrimi="").status_code == 200


def test_the_refusal_text_is_optional_and_printed(client, team, pv):  # noqa: F811
    patch(client, team, pv["id"], pranimi_refuzuar=True)
    confirmed = confirm(client, team, pv["id"])  # no text: not a missing field
    assert confirmed["pranimi_refuzuar"] is True and confirmed["pranimi_refuzuar_pershkrimi"] is None
    page = first_page(client, team, pv["id"])
    assert f"{ROW} Po Ka munguar" in page


def test_the_pdf_prints_the_refusal_in_words(client, team, pv):  # noqa: F811
    patch(client, team, pv["id"], pranimi_refuzuar=True, pranimi_refuzuar_pershkrimi=TEXT)
    confirm(client, team, pv["id"])
    assert f"{ROW} Po — {TEXT}" in first_page(client, team, pv["id"])


def test_jo_prints_no_refusal_text(client, team, pv):  # noqa: F811
    patch(client, team, pv["id"], pranimi_refuzuar=True, pranimi_refuzuar_pershkrimi=TEXT)
    patch(client, team, pv["id"], pranimi_refuzuar=False)
    confirm(client, team, pv["id"])
    page = first_page(client, team, pv["id"])
    assert f"{ROW} Jo" in page and TEXT not in page


def test_the_guards_of_the_refusal_text(client, team, pv):  # noqa: F811
    for who in ("director", "outsider"):
        response = patch(client, team, pv["id"], who=who, pranimi_refuzuar=True, pranimi_refuzuar_pershkrimi=TEXT)
        assert response.status_code == 403, who
    patch(client, team, pv["id"], pranimi_refuzuar=True, pranimi_refuzuar_pershkrimi=TEXT)
    confirm(client, team, pv["id"])
    locked = patch(client, team, pv["id"], pranimi_refuzuar_pershkrimi="ndryshim")
    assert locked.status_code == 409
    # the director reads it
    view = client.get(f"/procesverbal/{pv['id']}", headers=team["headers"]["director"]).json()
    assert view["pranimi_refuzuar_pershkrimi"] == TEXT
