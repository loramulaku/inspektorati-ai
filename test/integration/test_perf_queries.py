"""Integration tests (STEP 37, phase 4): the lists ask the database a fixed number of times.

Before STEP 37 the case lists asked five or six queries per case (333 for the director's 55 assigned
cases on a copy of the real data), the procesverbal list seven per row, the admin category list one per
foreign key per category. Each list here is measured with two cases and again with six: the count must
not grow with the rows. A list that starts asking per row again fails here before it gets slow.
"""

import pytest
from sqlalchemy import event, select

from app.db.models import Kategori, Kerkese, MaseShkallezimi
from app.db.session import engine
from helpers import PASSWORD

FORM = {
    "lloji": "ankese", "emri": "Arben", "mbiemri": "Krasniqi", "numri_personal": "1234567890",
    "telefoni": "+383 44 123 456", "lokacioni": "Rruga Dëshmorët",
    "pershkrimi": "Dikush hedh mbeturina çdo natë pranë kontejnerëve te tregu.", "deklarata_pranuar": "true",
}
ARTICLE = 241  # a penal article with a fine (as in test_vendim_gjobe)


def _headers(client, email):
    token = client.post("/auth/login", json={"email": email, "password": PASSWORD}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def office(client, db, make_user):
    people = {"director": make_user("drejtor"), "admin": make_user("admin"), "first": make_user("inspektor"),
              "second": make_user("inspektor")}
    return {"people": people, "headers": {name: _headers(client, u.email) for name, u in people.items()}}


def add_cases(client, db, office, count):
    """count complaints: each assigned to the first inspector with the second in the team, an article
    confirmed and a procesverbal with the fine measure; every other one also has its draft decision, and
    one more complaint waits in the director's queue."""
    h, people = office["headers"], office["people"]
    sector = db.scalar(select(Kategori.id).where(Kategori.emri == "Tregje"))
    fine = db.scalar(select(MaseShkallezimi.id).where(MaseShkallezimi.emri == "Gjobë"))
    for index in range(count):
        assert client.post("/kerkesa", data=FORM).status_code == 201
        db.commit()
        kerkesa_id = db.scalar(select(Kerkese.id).order_by(Kerkese.id.desc()))
        db.get(Kerkese, kerkesa_id).kategori_id = sector
        db.commit()
        assert client.post(f"/kerkesa/{kerkesa_id}/cakto", headers=h["director"],
                           json={"inspektori_id": people["first"].id}).status_code == 200
        assert client.post(f"/kerkesa/{kerkesa_id}/ekipi", headers=h["director"],
                           json={"inspektori_id": people["second"].id}).status_code == 200
        assert client.post(f"/kerkesa/{kerkesa_id}/nenet/{ARTICLE}", headers=h["first"]).status_code == 201
        pv = client.post(f"/kerkesa/{kerkesa_id}/procesverbal", headers=h["first"]).json()
        body = {"ora_fillimit": "09:30", "ora_perfundimit": "10:15", "subjekti": "Kafe Bar Dardania",
                "udhehequr_nga": "Besnik Hoxha", "adresa": "Rr. Dëshmorët 5",
                "gjetjet": "Mbeturinat ishin hedhur jashtë kontejnerëve.", "masa_id": fine}
        assert client.patch(f"/procesverbal/{pv['id']}", headers=h["first"], json=body).status_code == 200
        if index % 2 == 0:
            assert client.post(f"/procesverbal/{pv['id']}/perfundo", headers=h["first"]).status_code == 200
            assert client.post(f"/procesverbal/{pv['id']}/vendim-gjobe", headers=h["first"],
                               json={"skenari": "A"}).status_code in (200, 201)
    assert client.post("/kerkesa", data=FORM).status_code == 201  # unassigned: in the queue
    db.commit()


def queries(client, url, headers):
    """(status, number of SQL statements) of one request."""
    seen = []

    def count(*_args, **_kwargs):
        seen.append(1)

    event.listen(engine, "before_cursor_execute", count)
    try:
        response = client.get(url, headers=headers)
    finally:
        event.remove(engine, "before_cursor_execute", count)
    assert response.status_code == 200, (url, response.text)
    return len(seen), response.json()


LISTS = [
    ("/kerkesa/te-caktuara", "director"),
    ("/kerkesa/te-miat", "first"),
    ("/kerkesa/te-miat", "second"),
    ("/kerkesa/anuluara", "director"),
    ("/kerkesa/per-caktim", "director"),
    ("/kerkesa/caktimi?tab=assigned", "director"),  # STEP 39: the five tabs and the search
    ("/kerkesa/caktimi?tab=waiting", "director"),
    ("/kerkesa/caktimi?tab=assigned&q=krasniqi+dardania", "director"),
    ("/kerkesa?status=e_re,ne_shqyrtim,e_caktuar,ne_proces", "director"),
    ("/procesverbalet", "director"),
    ("/procesverbalet", "first"),
    ("/vendimet-gjobe", "director"),
    ("/vendimet-gjobe", "second"),
    ("/admin/kategorite", "admin"),
    ("/admin/nenkategorite", "admin"),
    ("/admin/statistika", "admin"),
    ("/admin/audit?per_page=100", "admin"),
]


def test_no_list_asks_once_per_row(client, db, office):
    add_cases(client, db, office, 2)
    few = {(url, who): queries(client, url, office["headers"][who]) for url, who in LISTS}
    add_cases(client, db, office, 4)
    for url, who in LISTS:
        before, _ = few[(url, who)]
        after, body = queries(client, url, office["headers"][who])
        assert after <= before, f"{url} as {who}: {before} queries with 2 cases, {after} with 6"


def test_the_batched_lists_say_the_same_as_one_case_alone(client, db, office):
    """The preloaded rows give the same answer as the case page, field by field."""
    add_cases(client, db, office, 3)
    h = office["headers"]
    _, listed = queries(client, "/kerkesa/te-miat", h["first"])  # every open case of the inspector
    by_id = {row["id"]: row for row in listed}
    assert len(by_id) == 3
    for kerkesa_id, row in by_id.items():
        alone = client.get(f"/kerkesa/{kerkesa_id}", headers=h["first"]).json()
        for field in ("inspektori", "ekipi", "procesverbal_id", "procesverbal_status", "vendim_gjobe"):
            assert row[field] == alone[field], (kerkesa_id, field)
    states = [row["vendim_gjobe"] for row in listed]
    assert sum(1 for s in states if s["vendim_id"]) == 2  # cases 0 and 2 have a draft
    assert all(s["mungon"] == ["procesverbali"] for s in states if not s["vendim_id"])
    assert [m["kryesor"] for m in listed[0]["ekipi"]] == [True, False]
