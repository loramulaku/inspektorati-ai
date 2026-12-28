"""Integration tests (STEP 39): the director's page "Caktimi i rasteve" — every case is in exactly one of the
five tabs (GET /kerkesa/caktimi), the counts follow at once, and the search finds a case by any of its names.

Before STEP 39 "Të caktuarat" listed only status "caktuar": a case vanished from every tab once its
procesverbal was confirmed, and a case with a cancellation request sat in two tabs at once.
"""

from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.db.models import AuditLog, Kategori, Kerkese, Lokacion, Njoftim

TABS = ("waiting", "assigned", "requests", "cancelled", "closed")
TODAY = date.today()
FORM = {
    "lloji": "ankese", "emri": "Arben", "mbiemri": "Krasniqi", "numri_personal": "1234567890",
    "telefoni": "+383 44 123 456", "lokacioni": "Rruga Dëshmorët",
    "pershkrimi": "Kontejnerët nuk janë zbrazur prej dy javësh.", "deklarata_pranuar": "true",
}


@pytest.fixture
def people(db, make_user, login, auth_header):
    def person(role, emri=None, mbiemri=None):
        user = make_user(role)
        if emri:
            user.emri, user.mbiemri = emri, mbiemri
            db.commit()
        return user, auth_header(login(user.email)["access_token"])

    return {"director": person("drejtor"), "first": person("inspektor", emri="Dritëro", mbiemri="Çeku"),
            "second": person("inspektor", emri="Valon", mbiemri="Berisha")}


@pytest.fixture
def new_case(client, db):
    def make(**form):
        assert client.post("/kerkesa", data={**FORM, **form}).status_code == 201
        db.commit()
        return db.scalar(select(Kerkese.id).order_by(Kerkese.id.desc()))
    return make


def page(client, headers, tab="waiting", q=""):
    response = client.get("/kerkesa/caktimi", headers=headers, params={"tab": tab, "q": q})
    assert response.status_code == 200, response.text
    return response.json()


def where(client, headers, kerkesa_id):
    """The tabs the case is listed in (must be exactly one) — and the counts agree with the lists."""
    found = []
    counts = None
    for tab in TABS:
        body = page(client, headers, tab)
        counts = counts or body["numrat"]
        assert body["numrat"] == counts  # the same counts on every tab
        assert counts[tab] == len(body["rastet"]), tab
        if kerkesa_id in [row["id"] for row in body["rastet"]]:
            found.append(tab)
    return found


def item(client, headers, tab, kerkesa_id):
    return next(row for row in page(client, headers, tab)["rastet"] if row["id"] == kerkesa_id)


def test_a_case_walks_through_every_tab_and_is_always_in_exactly_one(client, db, people, new_case):
    (_, dh), (first, fh), (second, _) = people["director"], people["first"], people["second"]
    k = new_case()
    assert where(client, dh, k) == ["waiting"]
    waiting = item(client, dh, "waiting", k)
    assert waiting["gati"] is True and waiting["inspektori"] is None and waiting["afati"]["afati_efektiv"]

    # assigned: it leaves "waiting" at once, with the inspector, the date and the deadline
    assert client.post(f"/kerkesa/{k}/cakto", headers=dh, json={"inspektori_id": first.id}).status_code == 200
    assert where(client, dh, k) == ["assigned"]
    row = item(client, dh, "assigned", k)
    assert row["inspektori"]["id"] == first.id and row["caktuar_at"] and row["afati"]["dite_mbetur"] is not None
    assert [m["id"] for m in row["ekipi"]] == [first.id] and row["mund_hiqet"] is True

    # a team: still one row, both inspectors
    assert client.post(f"/kerkesa/{k}/ekipi", headers=dh, json={"inspektori_id": second.id}).status_code == 200
    assert [m["id"] for m in item(client, dh, "assigned", k)["ekipi"]] == [first.id, second.id]

    # un-assign ("Kthe në pritje"): back to waiting, the team leaves, both notified, audited
    response = client.post(f"/kerkesa/{k}/hiq-caktimin", headers=dh, json={"arsyeja": "Gabim në caktim"})
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "per_caktim" and response.json()["ekipi"] == []
    assert where(client, dh, k) == ["waiting"]
    db.commit()  # a fresh snapshot (REPEATABLE READ)
    codes = {n.perdoruesi_id: n.kodi for n in db.scalars(select(Njoftim).where(Njoftim.kodi == "kerkesa_kthyer_ne_pritje"))}
    assert codes == {first.id: "kerkesa_kthyer_ne_pritje", second.id: "kerkesa_kthyer_ne_pritje"}
    audit = db.scalar(select(AuditLog).where(AuditLog.veprimi == "caktim_hequr"))
    assert audit.vlera_vjeter["inspektori_id"] == first.id and audit.vlera_re["arsyeja"] == "Gabim në caktim"
    assert client.get("/kerkesa/te-miat", headers=fh).json() == []

    # assigned again; the inspector asks to cancel → only in "requests"
    assert client.post(f"/kerkesa/{k}/cakto", headers=dh, json={"inspektori_id": first.id}).status_code == 200
    assert client.post(f"/kerkesa/{k}/kerko-anulim", headers=fh, json={"arsyeja": "Dublikatë"}).status_code == 200
    assert where(client, dh, k) == ["requests"]
    request = item(client, dh, "requests", k)["anulim_kerkuar"]
    assert request["nga"]["id"] == first.id and request["arsyeja"] == "Dublikatë" and request["at"]

    # refused → back in "assigned" with the same inspector, who is notified
    assert client.post(f"/kerkesa/{k}/refuzo-anulim", headers=dh, json={"arsyeja": "Vazhdoni"}).status_code == 200
    assert where(client, dh, k) == ["assigned"]
    assert item(client, dh, "assigned", k)["inspektori"]["id"] == first.id
    db.commit()  # a fresh snapshot (REPEATABLE READ)
    assert db.scalar(select(Njoftim.kodi).where(Njoftim.perdoruesi_id == first.id).order_by(Njoftim.id.desc()).limit(1)) \
        == "anulim_refuzuar"

    # the inspector goes on leave today: nothing started, so it needs another inspector → "waiting"
    leave = client.post(f"/inspektore/{first.id}/pushim", headers=dh, json={
        "lloji": "mjekesor", "data_fillimit": TODAY.isoformat(),
        "data_parashikuar_kthimit": (TODAY + timedelta(days=3)).isoformat()})
    assert leave.status_code == 201, leave.text
    assert where(client, dh, k) == ["waiting"]
    stranded = item(client, dh, "waiting", k)
    assert stranded["ne_pushim"] is True and stranded["gati"] is True and stranded["inspektori"]["id"] == first.id
    # "Ricakto" to someone at work → "assigned"
    assert client.post(f"/kerkesa/{k}/cakto", headers=dh, json={"inspektori_id": second.id}).status_code == 200
    assert where(client, dh, k) == ["assigned"]

    # the work goes on (procesverbal, re-inspection): it stays in "assigned" — before STEP 39 it vanished
    for stage in ("procesverbal", "riinspektim"):
        db.get(Kerkese, k).status = stage
        db.commit()
        assert where(client, dh, k) == ["assigned"], stage
        assert item(client, dh, "assigned", k)["mund_hiqet"] is False

    # closed in the register → "closed"
    closed = client.patch(f"/evidenca/kerkese/{k}", headers=dh, json={
        "rezultati": "miratuar", "data_perfundimit": TODAY.isoformat(), "numri_protokollit": "13/39001/26"})
    assert closed.status_code == 200, closed.text
    assert where(client, dh, k) == ["closed"]
    assert item(client, dh, "closed", k)["data_perfundimit"] == TODAY.isoformat()


def test_an_approved_request_moves_the_case_to_cancelled(client, db, people, new_case):
    (_, dh), (first, fh) = people["director"], people["first"]
    k = new_case()
    client.post(f"/kerkesa/{k}/cakto", headers=dh, json={"inspektori_id": first.id})
    client.post(f"/kerkesa/{k}/kerko-anulim", headers=fh, json={"arsyeja": "Dublikatë"})
    before = page(client, dh)["numrat"]
    assert client.post(f"/kerkesa/{k}/anulo", headers=dh, json={}).status_code == 200
    assert where(client, dh, k) == ["cancelled"]
    after = page(client, dh)["numrat"]
    assert (before["requests"] - after["requests"], after["cancelled"] - before["cancelled"]) == (1, 1)
    cancelled = item(client, dh, "cancelled", k)
    assert cancelled["status"] == "anuluar" and cancelled["anulimi"]["arsyeja"] == "Dublikatë"


def test_every_status_is_in_exactly_one_tab(client, db, people, new_case):
    """None missing, none twice: each status of the workflow, with and without a request."""
    dh = people["director"][1]
    first = people["first"][0]
    statuses = Kerkese.__table__.c.status.type.enums
    ids = {}
    for status in statuses:
        for pending in (False, True):
            k = new_case()
            row = db.get(Kerkese, k)
            row.status = status
            if status not in ("e_re", "kategorizuar", "per_caktim"):
                row.inspektori_id = first.id
            if pending:
                row.anulim_kerkuar_nga, row.anulim_kerkuar_arsyeja = first.id, "x"
            ids[k] = (status, pending)
    db.commit()
    seen = {}
    for tab in TABS:
        for listed in page(client, dh, tab)["rastet"]:
            assert listed["id"] not in seen, (listed["id"], ids[listed["id"]], seen[listed["id"]], tab)
            seen[listed["id"]] = tab
    assert set(seen) == set(ids)
    assert seen[next(k for k, v in ids.items() if v == ("procesverbal", False))] == "assigned"
    assert seen[next(k for k, v in ids.items() if v == ("caktuar", True))] == "requests"
    assert seen[next(k for k, v in ids.items() if v == ("anuluar", True))] == "cancelled"
    # "Të caktuarat" of the older endpoint = assigned + requests
    old = {row["id"] for row in client.get("/kerkesa/te-caktuara", headers=dh).json()}
    assert old == {k for k, tab in seen.items() if tab in ("assigned", "requests")}


def test_unassign_is_refused_once_work_started(client, db, people, new_case):
    (_, dh), (first, _) = people["director"], people["first"]
    k = new_case()
    assert client.post(f"/kerkesa/{k}/hiq-caktimin", headers=dh).json()["code"] == "cannot_unassign"  # not assigned
    client.post(f"/kerkesa/{k}/cakto", headers=dh, json={"inspektori_id": first.id})
    db.get(Kerkese, k).status = "procesverbal"
    db.commit()
    assert client.post(f"/kerkesa/{k}/hiq-caktimin", headers=dh).status_code == 409
    assert client.post("/kerkesa/999999/hiq-caktimin", headers=dh).status_code == 404


# --- the search -------------------------------------------------------------------------------------

@pytest.fixture
def searchable(client, db, people, new_case):
    (_, dh), (first, _) = people["director"], people["first"]
    a = new_case(emri="Shpëtim", mbiemri="Gashi", lokacioni="Rruga e Çarshisë 4")
    b = new_case(emri="Arta", mbiemri="Krasniqi", lokacioni="Rruga Dëshmorët")
    db.get(Kerkese, a).numri_protokollit = "13/50123/26"
    place = db.get(Lokacion, db.get(Kerkese, b).lokacion_id)
    place.vendbanimi = "Ferizaj"
    db.get(Kerkese, b).kategori_id = db.scalar(select(Kategori.id).where(Kategori.emri == "Tregje"))
    db.commit()
    client.post(f"/kerkesa/{b}/cakto", headers=dh, json={"inspektori_id": first.id})
    return a, b


@pytest.mark.parametrize("q, tab, expected", [
    ("shpetim", "waiting", "a"),  # ë = e, lower case
    ("GASHI", "waiting", "a"),
    ("carshise", "waiting", "a"),  # ç = c, the address
    ("50123", "waiting", "a"),  # the protocol number
    ("tregje", "assigned", "b"),  # the subcategory
    ("dritero", "assigned", "b"),  # the inspector (ë)
    ("ceku", "assigned", "b"),  # ç
    ("ferizaj", "assigned", "b"),  # the village
    ("arta krasniqi", "assigned", "b"),  # every word must match
])
def test_the_search_finds_a_case_by_any_of_its_names(client, people, searchable, q, tab, expected):
    a, b = searchable
    body = page(client, people["director"][1], tab, q)
    assert [row["id"] for row in body["rastet"]] == [{"a": a, "b": b}[expected]]
    assert body["numrat"][tab] == 1 and sum(body["numrat"].values()) == 1


def test_the_search_by_case_number_and_no_results(client, db, people, searchable):
    a, b = searchable
    dh = people["director"][1]
    number = db.get(Kerkese, b).numri_gjurmimit
    assert [r["id"] for r in page(client, dh, "assigned", number.lower())["rastet"]] == [b]
    empty = page(client, dh, "waiting", "asnjërast")
    assert empty["rastet"] == [] and set(empty["numrat"].values()) == {0}
    # LIKE wildcards are plain text, not patterns
    assert page(client, dh, "waiting", "%")["rastet"] == [] and page(client, dh, "waiting", "_")["rastet"] == []
    assert page(client, dh, "waiting", "  ")["numrat"]["waiting"] == 1  # blank = no search
    assert client.get("/kerkesa/caktimi", headers=dh, params={"tab": "x"}).status_code == 422
