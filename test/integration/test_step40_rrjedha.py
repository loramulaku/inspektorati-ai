"""Integration tests (STEP 40): the main flow, from the request to the printed decision, and who sees what.

- The director sees only finished work: a draft procesverbal or a draft decision is never listed, opened,
  printed or linked for them (the API refuses; the button state names no id). Once confirmed / issued, they
  appear in the director's lists, readable and printable.
- An inspector sees only their own (or their team's) requests, procesverbale and decisions.
- "Kërkesat e mia" (GET /kerkesa/te-miat): the article count ("Gjej nenin") and the legal deadline per row.
- The procesverbal list: the subcategory, the case status, the measure and the decision state per row, in a
  fixed number of queries.
"""

from sqlalchemy import select

from app.db.models import Kerkese
from test_vendim_gjobe import ARTICLE, case, fill_a, generate, issued, procesverbal  # noqa: F401  (case is a fixture)


def ids(response):
    assert response.status_code == 200, response.text
    return [row["id"] for row in response.json()]


def test_the_director_never_sees_a_draft_procesverbal(client, db, case):  # noqa: F811
    h, director = case["headers"]["first"], case["headers"]["director"]
    pv_id = procesverbal(client, db, case, confirm=False)
    for path in (f"/procesverbal/{pv_id}", f"/procesverbal/{pv_id}/pdf", f"/procesverbal/{pv_id}/opsionet",
                 f"/procesverbal/{pv_id}/vendim-gjobe"):
        response = client.get(path, headers=director)
        assert response.status_code == 403, (path, response.status_code)
    assert pv_id not in ids(client.get("/procesverbalet", headers=director))
    assert pv_id in ids(client.get("/procesverbalet", headers=h))  # the team works on it
    # the case page still tells the director a procesverbal is under way (no content)
    detail = client.get(f"/kerkesa/{case['kerkesa_id']}", headers=director).json()
    assert detail["procesverbal_status"] == "draft"

    assert client.post(f"/procesverbal/{pv_id}/perfundo", headers=h).status_code == 200
    assert pv_id in ids(client.get("/procesverbalet", headers=director))
    assert client.get(f"/procesverbal/{pv_id}", headers=director).status_code == 200
    assert client.get(f"/procesverbal/{pv_id}/pdf", headers=director).status_code == 200
    # the admin reads every procesverbal (unchanged)
    assert client.get(f"/procesverbal/{pv_id}", headers=case["headers"]["admin"]).status_code == 200


def test_the_director_never_sees_a_draft_decision(client, db, case):  # noqa: F811
    h, director = case["headers"]["first"], case["headers"]["director"]
    pv_id = procesverbal(client, db, case)
    draft = generate(client, case, pv_id).json()
    for path in (f"/vendim-gjobe/{draft['id']}", f"/vendim-gjobe/{draft['id']}/pdf", f"/vendim-gjobe/{draft['id']}/versionet"):
        response = client.get(path, headers=director)
        assert response.status_code == 403, (path, response.status_code)
    assert draft["id"] not in ids(client.get("/vendimet-gjobe", headers=director))
    assert client.patch(f"/vendim-gjobe/{draft['id']}", headers=director, json={"shuma": 100}).status_code == 403
    # every place that shows the decision's button: "a draft exists", but no id to open it
    for state in (client.get(f"/procesverbal/{pv_id}/vendim-gjobe", headers=director).json(),
                  client.get(f"/procesverbal/{pv_id}", headers=director).json()["vendim_gjobe"],
                  client.get(f"/kerkesa/{case['kerkesa_id']}", headers=director).json()["vendim_gjobe"],
                  next(r for r in client.get("/procesverbalet", headers=director).json() if r["id"] == pv_id)["vendim_gjobe"]):
        assert state["vendim_id"] is None and state["statusi"] == "draft", state
    caktimi = client.get("/kerkesa/caktimi?tab=assigned", headers=director).json()["rastet"]
    assert next(r for r in caktimi if r["id"] == case["kerkesa_id"])["vendim_gjobe"]["vendim_id"] is None
    # the team opens it
    assert client.get(f"/procesverbal/{pv_id}/vendim-gjobe", headers=h).json()["vendim_id"] == draft["id"]
    assert draft["id"] in ids(client.get("/vendimet-gjobe", headers=h))

    fill_a(client, case, draft["id"])
    assert client.post(f"/vendim-gjobe/{draft['id']}/lesho", headers=h).status_code == 200
    rows = client.get("/vendimet-gjobe", headers=director).json()
    row = next(r for r in rows if r["id"] == draft["id"])
    assert row["statusi"] == "leshuar" and row["kategoria"] == "Tregje" and row["inspektoret"] and row["leshuar_at"]
    assert client.get(f"/vendim-gjobe/{draft['id']}", headers=director).status_code == 200
    assert client.get(f"/vendim-gjobe/{draft['id']}/pdf", headers=director).status_code == 200
    assert client.get(f"/procesverbal/{pv_id}/vendim-gjobe", headers=director).json()["vendim_id"] == draft["id"]
    # the admin reads drafts too (unchanged): only the director is limited to finished work
    assert client.get("/vendimet-gjobe", headers=case["headers"]["admin"]).status_code == 200


def test_an_inspector_sees_only_their_own_work(client, db, case):  # noqa: F811
    outsider = case["headers"]["outsider"]
    pv_id = procesverbal(client, db, case)
    decision = issued(client, case, pv_id)
    assert case["kerkesa_id"] not in ids(client.get("/kerkesa/te-miat", headers=outsider))
    assert pv_id not in ids(client.get("/procesverbalet", headers=outsider))
    assert decision["id"] not in ids(client.get("/vendimet-gjobe", headers=outsider))
    for path in (f"/kerkesa/{case['kerkesa_id']}", f"/kerkesa/{case['kerkesa_id']}/nenet", f"/procesverbal/{pv_id}",
                 f"/procesverbal/{pv_id}/pdf", f"/vendim-gjobe/{decision['id']}", f"/vendim-gjobe/{decision['id']}/pdf"):
        assert client.get(path, headers=outsider).status_code in (403, 404), path
    assert client.post(f"/kerkesa/{case['kerkesa_id']}/nenet/{ARTICLE}", headers=outsider).status_code in (403, 404)
    assert client.post(f"/kerkesa/{case['kerkesa_id']}/procesverbal", headers=outsider).status_code in (403, 409)
    # both team members see all three
    for who in ("first", "second"):
        h = case["headers"][who]
        assert case["kerkesa_id"] in ids(client.get("/kerkesa/te-miat", headers=h))
        assert pv_id in ids(client.get("/procesverbalet", headers=h))
        assert decision["id"] in ids(client.get("/vendimet-gjobe", headers=h))


def test_my_requests_count_the_articles_and_give_the_deadline(client, db, case):  # noqa: F811
    h = case["headers"]["first"]
    row = next(r for r in client.get("/kerkesa/te-miat", headers=h).json() if r["id"] == case["kerkesa_id"])
    assert row["nenet_numri"] == 0 and row["procesverbal_id"] is None
    assert row["afati"]["afati_efektiv"] and row["afati"]["gjendja_afatit"]
    assert [m["id"] for m in row["ekipi"]] == [case["people"]["first"].id, case["people"]["second"].id]
    found = client.get(f"/kerkesa/{case['kerkesa_id']}/nenet", headers=h).json()
    assert found["rezultatet"] and found["mund_te_konfirmoje"] is True
    for result in found["rezultatet"][:2]:
        assert client.post(f"/kerkesa/{case['kerkesa_id']}/nenet/{result['nr']}", headers=h).status_code == 201
    row = next(r for r in client.get("/kerkesa/te-miat", headers=h).json() if r["id"] == case["kerkesa_id"])
    assert row["nenet_numri"] == 2
    # "Krijo procesverbal" twice (a double click): one procesverbal; the second answers with the first's id
    first = client.post(f"/kerkesa/{case['kerkesa_id']}/procesverbal", headers=h)
    again = client.post(f"/kerkesa/{case['kerkesa_id']}/procesverbal", headers=h)
    assert first.status_code == 201 and again.status_code == 409
    assert again.json()["procesverbal_id"] == first.json()["id"]
    pv = first.json()
    # prefilled from the request: the place, the articles chosen, what the request is about
    assert pv["adresa"] and pv["objekti_inspektuar"]
    assert sorted(a["nr_katalogut"] for a in pv["nenet"]) == sorted(r["nr"] for r in found["rezultatet"][:2])
    db.commit()
    assert db.scalar(select(Kerkese.status).where(Kerkese.id == case["kerkesa_id"])) == "caktuar"


def test_the_procesverbal_list_says_what_comes_next(client, db, case):  # noqa: F811
    h = case["headers"]["first"]
    with_fine = procesverbal(client, db, case)
    row = next(r for r in client.get("/procesverbalet", headers=h).json() if r["id"] == with_fine)
    assert row["masa"] == "Gjobë" and row["kategoria"] == "Tregje" and row["status_rastit"]
    assert row["vendim_gjobe"] == {"vendim_id": None, "statusi": None, "numri": None, "mungon": [], "pergatitet": False}  # "Krijo vendim"
    draft = generate(client, case, with_fine).json()
    row = next(r for r in client.get("/procesverbalet", headers=h).json() if r["id"] == with_fine)
    assert row["vendim_gjobe"]["vendim_id"] == draft["id"] and row["vendim_gjobe"]["statusi"] == "draft"


def test_without_a_fine_there_is_no_decision_to_create(client, db, case):  # noqa: F811
    h = case["headers"]["first"]
    pv_id = procesverbal(client, db, case, fine=False)
    row = next(r for r in client.get("/procesverbalet", headers=h).json() if r["id"] == pv_id)
    assert "masa" in row["vendim_gjobe"]["mungon"] and row["vendim_gjobe"]["vendim_id"] is None
    assert generate(client, case, pv_id).status_code == 409
