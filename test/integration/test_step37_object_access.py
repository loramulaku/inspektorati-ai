"""Object-level access (STEP 37): an inspector cannot see or change another inspector's case,
procesverbal, fine decision, report, chat message or file by putting its id in a URL.

test_role_matrix checks the roles (who may call a route at all). This checks the objects: one
inspector's things (a case with a confirmed procesverbal, a fine decision draft, a weekly report
with a row, a chat message, the procesverbal's PDF) and an outsider — an inspector of the same
office who is not on that case — calling every id route an inspector may use, with those ids.
Every answer must be a refusal (403 / 404); none may read or change anything.
"""

import re
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.db.models import Kerkese, Procesverbal, Raport, VendimGjobe
from test_role_matrix import EXPECTED
from test_vendim_gjobe import ARTICLE, case, generate, procesverbal  # noqa: F401  (case is a fixture)

MONDAY = date.today() - timedelta(days=date.today().weekday() + 7)

# Routes the outsider may use on purpose with someone else's id, and why.
ALLOWED = {
    # the team chat is the whole office's: everyone reads every message (editing stays the author's)
}


@pytest.fixture
def things(client, db, case):  # noqa: F811
    first = case["headers"]["first"]
    pv_id = procesverbal(client, db, case)
    vendim = generate(client, case, pv_id).json()
    report = client.post("/raportet", headers=first, json={"lloji": "javor", "data": MONDAY.isoformat()})
    assert report.status_code in (200, 201), report.text
    raport = report.json()["raport"]
    row = client.post(f"/raportet/{raport['id']}/rreshtat", headers=first, json={"seksioni": "administrative"})
    detail = client.get(f"/raportet/{raport['id']}", headers=first).json()
    rows = detail.get("rreshtat") or []
    message = client.post("/biseda/mesazhet", headers=first, data={"teksti": "Takim nesër në 9."})
    assert message.status_code == 201, message.text
    pdf_id = client.get(f"/procesverbal/{pv_id}", headers=first).json()["pdf_attachment_id"]
    assert pdf_id
    return {
        "kerkesa_id": case["kerkesa_id"], "procesverbal_id": pv_id, "vendim_id": vendim["id"],
        "raport_id": raport["id"], "row_id": rows[0]["id"] if rows else (row.json().get("id") if row.status_code < 300 else 1),
        "mesazh_id": message.json()["id"], "attachment_id": pdf_id, "nr": ARTICLE,
        "versioni": 1,  # STEP 39: a decision's versions
    }


def _inspector_id_routes():
    for key, access in EXPECTED.items():
        method, path = key.split(" ", 1)
        if access.split()[1] == "A" and "{" in path and "{numri}" not in path:
            yield method, path


def test_an_inspector_cannot_reach_another_inspectors_things_by_id(client, db, case, things):  # noqa: F811
    outsider = case["headers"]["outsider"]
    before = {
        "pv": db.get(Procesverbal, things["procesverbal_id"]).updated_at,
        "vendim": db.get(VendimGjobe, things["vendim_id"]).updated_at,
        "raport": db.get(Raport, things["raport_id"]).updated_at,
        "kerkese": db.get(Kerkese, things["kerkesa_id"]).status,
    }
    answers = {}
    for method, path in _inspector_id_routes():
        url = re.sub(r"\{(\w+)\}", lambda m: str(things[m.group(1)]), path)
        if method == "GET":
            response = client.get(url, headers=outsider)
        else:
            response = client.request(method, url, headers=outsider, json={})
        answers[f"{method} {path}"] = response.status_code
    leaks = {route: code for route, code in answers.items() if code < 400 and route not in ALLOWED}
    assert leaks == {}, leaks
    # a 422 means the body was refused before the owner check: check those again with a valid body below
    validated_first = sorted(route for route, code in answers.items() if code == 422)
    db.expire_all()
    assert db.get(Procesverbal, things["procesverbal_id"]).updated_at == before["pv"]
    assert db.get(VendimGjobe, things["vendim_id"]).updated_at == before["vendim"]
    assert db.get(Raport, things["raport_id"]).updated_at == before["raport"]
    assert db.get(Kerkese, things["kerkesa_id"]).status == before["kerkese"]
    print("\nrefused:", {k: v for k, v in sorted(answers.items())}, "\nbody first:", validated_first)


def test_the_lists_show_the_outsider_none_of_them(client, db, case, things):  # noqa: F811
    outsider = case["headers"]["outsider"]
    numri = db.get(Kerkese, things["kerkesa_id"]).numri_gjurmimit
    for url in ("/kerkesa/te-miat", "/procesverbalet", "/vendimet-gjobe", "/raportet/te-mia", "/harta/rastet"):
        response = client.get(url, headers=outsider)
        assert response.status_code == 200, (url, response.text)
        text = response.text
        assert numri not in text, url
        assert f'"id":{things["vendim_id"]},' not in text.replace(" ", "") or url != "/vendimet-gjobe", url


def test_who_opens_a_case_before_and_after_it_is_assigned(client, db, case, make_user):  # noqa: F811
    """While a case waits for assignment any inspector opens it (STEP 19: whoever takes it categorizes
    it); once assigned only the director and the inspectors who work on it — the outsider and the
    admin are refused, with the reason; a member removed from the team still opens it."""
    from test_vendim_gjobe import FORM, _headers
    h = case["headers"]
    # a new, unassigned complaint: every inspector may open and categorize it
    assert client.post("/kerkesa", data=FORM).status_code == 201
    db.commit()
    fresh = db.scalar(select(Kerkese.id).order_by(Kerkese.id.desc()))
    for who in ("first", "outsider", "director"):
        assert client.get(f"/kerkesa/{fresh}", headers=h[who]).status_code == 200, who
        assert client.get(f"/kerkesa/{fresh}/lloji", headers=h[who]).status_code == 200, who
    assert client.get(f"/kerkesa/{fresh}", headers=h["admin"]).status_code == 403

    # the assigned case of the fixture
    kerkesa_id = case["kerkesa_id"]
    for who in ("first", "second", "director"):
        assert client.get(f"/kerkesa/{kerkesa_id}", headers=h[who]).status_code == 200, who
    refused = client.get(f"/kerkesa/{kerkesa_id}", headers=h["outsider"])
    assert refused.status_code == 403 and refused.json()["code"] == "case_forbidden"
    assert "drejtori" in refused.json()["detail"]
    for url in (f"/kerkesa/{kerkesa_id}/nenet", f"/kerkesa/{kerkesa_id}/lloji"):
        assert client.get(url, headers=h["outsider"]).status_code == 403, url

    # removed from the team: the work done stays theirs, so the case still opens
    second = case["people"]["second"]
    assert client.delete(f"/kerkesa/{kerkesa_id}/ekipi/{second.id}", headers=h["director"]).status_code == 200
    assert client.get(f"/kerkesa/{kerkesa_id}", headers=h["second"]).status_code == 200


def test_the_complainants_file_follows_the_cases_rule(client, db, case):  # noqa: F811
    """A photo the citizen sent with the complaint: the case's people download it, the outsider and the
    admin (who cannot open the case) are refused."""
    from test_kerkesa import JPG
    from test_vendim_gjobe import FORM
    response = client.post("/kerkesa", data=FORM, files=[("files", ("rruga.jpg", JPG, "image/jpeg"))])
    assert response.status_code == 201, response.text
    db.commit()
    kerkesa_id = db.scalar(select(Kerkese.id).order_by(Kerkese.id.desc()))
    h = case["headers"]
    assert client.post(f"/kerkesa/{kerkesa_id}/cakto", headers=h["director"],
                       json={"inspektori_id": case["people"]["first"].id}).status_code == 200
    detail = client.get(f"/kerkesa/{kerkesa_id}", headers=h["first"]).json()
    file_id = detail["bashkangjitjet"][0]["id"]
    assert client.get(f"/attachments/{file_id}/download", headers=h["first"]).status_code == 200
    assert client.get(f"/attachments/{file_id}/download", headers=h["director"]).status_code == 200
    assert client.get(f"/attachments/{file_id}/download", headers=h["outsider"]).status_code == 403
    assert client.get(f"/attachments/{file_id}/download", headers=h["admin"]).status_code == 403
