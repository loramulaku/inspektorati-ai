"""Integration tests (STEP 35): the fine decision "Vendim për ndëshkim me gjobë".

The button (enabled only with a confirmed procesverbal, the measure "Gjobë" and a confirmed article —
otherwise exactly what is missing); the fined party never prefilled from the complainant; generate →
draft (regenerating opens the same draft) → autosave → issue (the number of the year, locked, audited,
the directors notified, the Evidenca reference, the weekly report line) → delivered (deadlines) → paid
(the 50 % rule) → annulled by the director; the unpaid fine in the deadline alerts; the roles (the case
team / the director / the admin read-only / anyone else 403); masking in the list; the template
settings, versioned and audited.
"""

from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.ai import vendimi as ai
from app.db.models import (
    Ankese,
    AuditLog,
    Kategori,
    Kerkese,
    MaseShkallezimi,
    Njoftim,
    Procesverbal,
    RaportRresht,
    VendimGjobe,
)
from helpers import PASSWORD

FORM = {
    "lloji": "ankese", "emri": "Arben", "mbiemri": "Krasniqi", "numri_personal": "1234567890",
    "telefoni": "+383 44 123 456", "lokacioni": "Rruga Dëshmorët",
    "pershkrimi": "Dikush hedh mbeturina çdo natë pranë kontejnerëve te tregu.", "deklarata_pranuar": "true",
}
ARTICLE = 241  # Neni 126.3, pika 1 → Neni 168: 50 € or 100 €
SECOND_ARTICLE = 141  # Neni 80.1 → 165.1.7 (100–500 €) or 164.1.6 (150–750 €)


def _headers(client, email):
    token = client.post("/auth/login", json={"email": email, "password": PASSWORD}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def case(client, db, make_user):
    """A director, an admin, the team inspector (card KVU 0019), an outsider; a case assigned to the team."""
    people = {"director": make_user("drejtor"), "admin": make_user("admin"), "first": make_user("inspektor"),
              "second": make_user("inspektor"), "outsider": make_user("inspektor")}
    people["first"].nr_karteles = "KVU 0019"
    db.commit()
    headers = {name: _headers(client, user.email) for name, user in people.items()}
    assert client.post("/kerkesa", data=FORM).status_code == 201
    db.commit()
    kerkesa_id = db.scalar(select(Kerkese.id).order_by(Kerkese.id.desc()))
    kerkese = db.get(Kerkese, kerkesa_id)
    kerkese.kategori_id = db.scalar(select(Kategori.id).where(Kategori.emri == "Tregje"))
    db.commit()
    assert client.post(f"/kerkesa/{kerkesa_id}/cakto", headers=headers["director"],
                       json={"inspektori_id": people["first"].id}).status_code == 200
    assert client.post(f"/kerkesa/{kerkesa_id}/ekipi", headers=headers["director"],
                       json={"inspektori_id": people["second"].id}).status_code == 200
    return {"people": people, "headers": headers, "kerkesa_id": kerkesa_id}


def fine_measure(db):
    measure = db.scalar(select(MaseShkallezimi).where(MaseShkallezimi.emri == "Gjobë"))
    db.commit()
    return measure.id


def procesverbal(client, db, case, confirm=True, fine=True, articles=(ARTICLE,)):
    h = case["headers"]["first"]
    for nr in articles:
        assert client.post(f"/kerkesa/{case['kerkesa_id']}/nenet/{nr}", headers=h).status_code == 201
    response = client.post(f"/kerkesa/{case['kerkesa_id']}/procesverbal", headers=h)
    assert response.status_code == 201, response.text
    pv = response.json()
    body = {"ora_fillimit": "09:30", "ora_perfundimit": "10:15", "subjekti": "Kafe Bar Dardania",
            "udhehequr_nga": "Besnik Hoxha", "adresa": "Rr. Dëshmorët 5",
            "gjetjet": "Mbeturinat ishin hedhur jashtë kontejnerëve pranë tregut.",
            "masa_id": fine_measure(db) if fine else None}
    assert client.patch(f"/procesverbal/{pv['id']}", headers=h, json=body).status_code == 200
    if confirm:
        response = client.post(f"/procesverbal/{pv['id']}/perfundo", headers=h)
        assert response.status_code == 200, response.text
    return pv["id"]


def generate(client, case, pv_id, who="first", skenari="A", nr=None):
    body = {"skenari": skenari, **({"nr_katalogut": nr} if nr else {})}
    return client.post(f"/procesverbal/{pv_id}/vendim-gjobe", headers=case["headers"][who], json=body)


def fill_a(client, case, vendim_id, **extra):
    body = {"pala": {"nr_personal": "1006543229", "vendbanimi": "Vushtrri", "rruga": "Dëshmorët"}, **extra}
    response = client.patch(f"/vendim-gjobe/{vendim_id}", headers=case["headers"]["first"], json=body)
    assert response.status_code == 200, response.text
    return response.json()


def issued(client, case, pv_id):
    vendim = generate(client, case, pv_id).json()
    fill_a(client, case, vendim["id"])
    response = client.post(f"/vendim-gjobe/{vendim['id']}/lesho", headers=case["headers"]["first"])
    assert response.status_code == 200, response.text
    return response.json()


def audits(db, veprimi):
    db.commit()
    return db.scalars(select(AuditLog).where(AuditLog.veprimi == veprimi).order_by(AuditLog.id)).all()


# --- the button ---------------------------------------------------------------------------------------------

def test_the_button_says_exactly_what_is_missing(client, db, case):
    h = case["headers"]["first"]
    pv_id = procesverbal(client, db, case, confirm=False, fine=False, articles=())
    state = client.get(f"/procesverbal/{pv_id}/vendim-gjobe", headers=h).json()
    assert state == {"vendim_id": None, "statusi": None, "numri": None, "mungon": ["procesverbali", "masa", "neni"]}
    assert generate(client, case, pv_id).status_code == 409
    client.patch(f"/procesverbal/{pv_id}", headers=h, json={"masa_id": fine_measure(db)})
    assert client.get(f"/procesverbal/{pv_id}/vendim-gjobe", headers=h).json()["mungon"] == ["procesverbali", "neni"]
    assert client.post(f"/kerkesa/{case['kerkesa_id']}/nenet/{ARTICLE}", headers=h).status_code == 201
    assert client.get(f"/procesverbal/{pv_id}/vendim-gjobe", headers=h).json()["mungon"] == ["procesverbali"]
    assert client.post(f"/procesverbal/{pv_id}/perfundo", headers=h).status_code == 200
    state = client.get(f"/procesverbal/{pv_id}", headers=h).json()["vendim_gjobe"]
    assert state["mungon"] == []
    # the case page gets the same state
    detail = client.get(f"/kerkesa/{case['kerkesa_id']}", headers=h).json()
    assert detail["vendim_gjobe"]["mungon"] == []


def test_another_measure_keeps_the_button_disabled(client, db, case):
    pv_id = procesverbal(client, db, case, fine=False)
    assert client.get(f"/procesverbal/{pv_id}/vendim-gjobe", headers=case["headers"]["first"]).json()["mungon"] == ["masa"]


# --- generate → draft --------------------------------------------------------------------------------------------

def test_the_draft_is_filled_by_the_system_never_from_the_complainant(client, db, case):
    pv_id = procesverbal(client, db, case)
    response = generate(client, case, pv_id)
    assert response.status_code == 201, response.text
    v = response.json()
    assert v["statusi"] == "draft" and v["skenari"] == "A" and v["fillimi"] == "detyre_zyrtare"
    assert v["pala"]["emri"] == "Besnik" and v["pala"]["mbiemri"] == "Hoxha"  # the procesverbal's person in charge
    assert v["pala"]["rruga"] == "Dëshmorët 5"  # the street, without its "Rr."
    text = str(v["pala"]) + str(v["sugjeruar"]) + " ".join(v["arsyetimi"])
    for complainant in ("Arben", "Krasniqi", "1234567890", "+383 44 123 456"):
        assert complainant not in text
    assert v["nr_katalogut"] == ARTICLE and v["neni_shkelur"].startswith("Neni 126.3")
    assert v["neni_ndeshkues"] == "168" and v["shuma"] == 50 and v["intervalet"] == [[50, 50], [100, 100]]
    assert v["shuma_fjale"] == "pesëdhjetë"
    assert v["data_vendimit"] == date.today().isoformat()
    assert v["numri_shfaqur"] == "13 Nr. ___"  # the number is given at issue
    assert v["shablloni"]["llogaria"] == "1000650310000041" and v["shablloni"]["dite_pagese"] == 15
    assert v["nr_karteles_nenshkrimi"] == "KVU 0019"
    assert v["arsyetimi_burimi"] == "shabllon" and len(v["arsyetimi"]) == 2  # AI off in the tests: the template
    assert "me procesverbalin e dt." in v["arsyetimi"][0] and "nenit 168" in v["arsyetimi"][0]
    assert v["sugjeruar"]["arsyetimi.0"] == v["arsyetimi"][0]
    assert v["mungojne"] == ["pala.nr_personal", "pala.vendbanimi"]
    assert len(audits(db, "vendim_gjobe_krijuar")) == 1


def test_generating_again_opens_the_same_draft(client, db, case):
    pv_id = procesverbal(client, db, case)
    first = generate(client, case, pv_id).json()
    again = generate(client, case, pv_id, who="second", skenari="D")
    assert again.status_code == 200 and again.json()["id"] == first["id"] and again.json()["skenari"] == "A"
    db.commit()
    assert db.scalar(select(VendimGjobe.id).where(VendimGjobe.procesverbal_id == pv_id)) == first["id"]
    assert len(db.scalars(select(VendimGjobe)).all()) == 1


def test_several_articles_the_inspector_picks_the_basis(client, db, case):
    pv_id = procesverbal(client, db, case, articles=(ARTICLE, SECOND_ARTICLE))
    v = generate(client, case, pv_id, nr=SECOND_ARTICLE).json()
    assert v["nr_katalogut"] == SECOND_ARTICLE and [n["nr"] for n in v["nenet"]] == [ARTICLE, SECOND_ARTICLE]
    assert v["neni_ndeshkues"] == "165.1.7" and v["shuma"] == 100 and v["intervalet"] == [[100, 500]]
    h = case["headers"]["first"]
    changed = client.patch(f"/vendim-gjobe/{v['id']}", headers=h, json={"neni_ndeshkues": "164.1.6", "shuma": 700})
    assert changed.status_code == 200 and changed.json()["intervalet"] == [[150, 750]]
    # outside the range: blocked with a message
    refused = client.patch(f"/vendim-gjobe/{v['id']}", headers=h, json={"shuma": 800})
    assert refused.status_code == 422 and refused.json()["code"] == "amount_out_of_range"
    assert "150–750 €" in refused.json()["detail"]
    assert client.patch(f"/vendim-gjobe/{v['id']}", headers=h, json={"neni_ndeshkues": "999.9"}).status_code == 422
    other = client.patch(f"/vendim-gjobe/{v['id']}", headers=h, json={"nr_katalogut": ARTICLE}).json()
    assert other["neni_ndeshkues"] == "168" and other["shuma"] == 50  # a new basis resets the fine
    assert client.patch(f"/vendim-gjobe/{v['id']}", headers=h, json={"nr_katalogut": 5}).status_code == 422


def test_unedited_template_reasoning_follows_the_fields(client, db, case):
    pv_id = procesverbal(client, db, case)
    v = generate(client, case, pv_id, skenari="C").json()
    h = case["headers"]["first"]
    assert v["fillimi"] == "informacion_foto" and len(v["arsyetimi"]) == 4
    assert "me datë" not in v["arsyetimi"][1]
    after = client.patch(f"/vendim-gjobe/{v['id']}", headers=h, json={"mpb_data": "2026-12-01"}).json()
    assert "me datë 01.12.2026, është konstatuar" in after["arsyetimi"][1]
    edited = client.patch(f"/vendim-gjobe/{v['id']}", headers=h,
                          json={"arsyetimi": [after["arsyetimi"][0], "Teksti im.", *after["arsyetimi"][2:]]}).json()
    again = client.patch(f"/vendim-gjobe/{v['id']}", headers=h, json={"mpb_data": "2026-12-02"}).json()
    assert again["arsyetimi"][1] == "Teksti im." and edited["sugjeruar"]["arsyetimi.1"] != "Teksti im."


def test_one_ai_call_at_generation(client, db, case, monkeypatch):
    calls = []

    def fake(request):
        calls.append(request)
        return {"paragrafet": ["Inspektorati Komunal ka hasur në parregullsi.",
                               "Me qëllim të evitimit, u shqiptua gjobë prej 900 €."]}

    monkeypatch.setattr(ai, "enabled", lambda: True)
    monkeypatch.setattr(ai, "generate", fake)
    pv_id = procesverbal(client, db, case)
    v = generate(client, case, pv_id).json()
    assert len(calls) == 1 and v["arsyetimi_burimi"] == "ai"
    assert v["arsyetimi"][0] == "Inspektorati Komunal ka hasur në parregullsi."
    assert v["arsyetimi"][1].startswith("Me qëllim të evitimit të kësaj parregullsie")  # the invented sentence → template
    for private in ("Besnik", "Hoxha", "Arben", "1234567890"):
        assert private not in calls[0]
    assert audits(db, "vendim_gjobe_krijuar")[0].eshte_ai is True
    rewritten = client.post(f"/vendim-gjobe/{v['id']}/arsyetimi", headers=case["headers"]["first"])
    assert rewritten.status_code == 200 and len(calls) == 2


# --- issuing -------------------------------------------------------------------------------------------------------

def test_issuing_is_blocked_while_fields_are_missing(client, db, case):
    pv_id = procesverbal(client, db, case)
    v = generate(client, case, pv_id).json()
    response = client.post(f"/vendim-gjobe/{v['id']}/lesho", headers=case["headers"]["first"])
    assert response.status_code == 422 and response.json()["mungojne"] == ["pala.nr_personal", "pala.vendbanimi"]
    invalid = client.patch(f"/vendim-gjobe/{v['id']}", headers=case["headers"]["first"], json={"pala": {"nr_personal": "12"}})
    assert invalid.status_code == 422 and invalid.json()["code"] == "personal_invalid"
    future = (date.today() + timedelta(days=1)).isoformat()
    assert client.patch(f"/vendim-gjobe/{v['id']}", headers=case["headers"]["first"],
                        json={"data_vendimit": future}).status_code == 422


def test_issue_number_lock_audit_evidenca_weekly_row_and_the_director(client, db, case):
    h = case["headers"]["first"]
    pv_id = procesverbal(client, db, case)
    weekly = client.post("/raportet", headers=h, json={"lloji": "javor", "data": date.today().isoformat()})
    assert weekly.status_code in (200, 201), weekly.text
    v = issued(client, case, pv_id)
    year = date.today().year
    assert v["statusi"] == "leshuar" and v["numri"] == "13 Nr.1" and v["numri_rendor"] == 1 and v["numri_viti"] == year
    assert v["mund_ta_ndryshoje"] is False and v["nr_karteles"] == "KVU 0019" and v["shablloni_versioni"] == 1
    # locked
    assert client.patch(f"/vendim-gjobe/{v['id']}", headers=h, json={"shuma": 100}).status_code == 409
    assert client.post(f"/vendim-gjobe/{v['id']}/lesho", headers=h).status_code == 409
    # audited, the directors notified
    assert [a.vlera_re["numri"] for a in audits(db, "vendim_gjobe_leshuar")] == ["13 Nr.1"]
    notes = db.scalars(select(Njoftim).where(Njoftim.kodi == "vendim_gjobe_leshuar")).all()
    assert [n.perdoruesi_id for n in notes] == [case["people"]["director"].id] and notes[0].lloji == "vendim"
    # Evidenca: the case's issued-document reference
    db.commit()
    assert db.get(Kerkese, case["kerkesa_id"]).numri_references_dokumentit == "13 Nr.1"
    row = next(r for r in client.get("/evidenca", headers=case["headers"]["director"]).json()["rreshtat"]
               if r["id"] == case["kerkesa_id"] and r["burimi"] == "kerkese")
    assert row["numri_references_dokumentit"] == "13 Nr.1"
    # the weekly report row of that procesverbal
    db.commit()
    rows = db.scalars(select(RaportRresht).where(RaportRresht.procesverbal_id == pv_id)).all()
    assert rows and all(r.veprimi.endswith("U shqiptua gjobë 50 € me vendimin 13 Nr.1.") for r in rows)
    refreshed = client.post(f"/raportet/{weekly.json()['raport']['id']}/rifresko", headers=h)
    assert refreshed.status_code == 200
    db.commit()
    rows = db.scalars(select(RaportRresht).where(RaportRresht.procesverbal_id == pv_id)).all()
    assert [r.veprimi.count("U shqiptua gjobë") for r in rows] == [1]
    # the procesverbal cannot be reopened under an issued decision
    reopen = client.post(f"/procesverbal/{pv_id}/rihap", headers=case["headers"]["director"])
    assert reopen.status_code == 409 and reopen.json()["code"] == "procesverbal_has_fine"


def test_the_numbers_follow_each_other_in_the_year_and_by_hand_after_the_protocol(client, db, case, make_user):
    first = issued(client, case, procesverbal(client, db, case))
    assert first["numri"] == "13 Nr.1"
    # a second case of the same team
    assert client.post("/kerkesa", data={**FORM, "pershkrimi": "Mbeturina të hedhura pranë shkollës çdo ditë."}).status_code == 201
    db.commit()
    second_case = db.scalar(select(Kerkese.id).order_by(Kerkese.id.desc()))
    assert client.post(f"/kerkesa/{second_case}/cakto", headers=case["headers"]["director"],
                       json={"inspektori_id": case["people"]["first"].id}).status_code == 200
    other = {**case, "kerkesa_id": second_case}
    pv2 = procesverbal(client, db, other)
    v = generate(client, other, pv2).json()
    fill_a(client, other, v["id"], numri_manual=True)
    manual = client.post(f"/vendim-gjobe/{v['id']}/lesho", headers=case["headers"]["first"]).json()
    assert manual["numri"] == "13 Nr. ___" and manual["numri_rendor"] is None
    db.commit()
    assert db.get(Kerkese, second_case).numri_references_dokumentit is None
    taken = client.post(f"/vendim-gjobe/{v['id']}/numri", headers=case["headers"]["director"], json={"numri": 1})
    assert taken.status_code == 409 and taken.json()["code"] == "number_taken"
    numbered = client.post(f"/vendim-gjobe/{v['id']}/numri", headers=case["headers"]["director"], json={"numri": 57})
    assert numbered.status_code == 200 and numbered.json()["numri"] == "13 Nr.57"
    db.commit()
    assert db.get(Kerkese, second_case).numri_references_dokumentit == "13 Nr.57"
    assert client.post(f"/vendim-gjobe/{v['id']}/numri", headers=case["headers"]["director"],
                       json={"numri": 58}).status_code == 409  # entered once


def test_delivered_paid_and_the_fifty_percent_rule(client, db, case):
    h = case["headers"]["first"]
    v = issued(client, case, procesverbal(client, db, case))
    today = date.today()
    assert client.post(f"/vendim-gjobe/{v['id']}/dorezimi", headers=h,
                       json={"data": (today + timedelta(days=1)).isoformat()}).status_code == 422
    delivered = client.post(f"/vendim-gjobe/{v['id']}/dorezimi", headers=h, json={"data": today.isoformat()}).json()
    assert delivered["afati_ankeses"] == (today + timedelta(days=8)).isoformat()
    assert delivered["afati_pageses"] == (today + timedelta(days=15)).isoformat()
    low = client.post(f"/vendim-gjobe/{v['id']}/pagesa", headers=h, json={"data": today.isoformat(), "shuma": 20})
    assert low.status_code == 422 and low.json()["code"] == "payment_too_low"
    paid = client.post(f"/vendim-gjobe/{v['id']}/pagesa", headers=case["headers"]["director"],
                       json={"data": today.isoformat(), "shuma": 25}).json()
    assert paid["paguar_50"] is True and float(paid["paguar_shuma"]) == 25.0
    full = client.post(f"/vendim-gjobe/{v['id']}/pagesa", headers=h, json={"data": today.isoformat(), "shuma": 50}).json()
    assert full["paguar_50"] is False
    assert [a.vlera_re["rregulli_50"] for a in audits(db, "vendim_gjobe_paguar")] == [True, False]


def test_unpaid_past_the_payment_deadline_is_in_the_alerts(client, db, case):
    v = issued(client, case, procesverbal(client, db, case))
    decision = db.get(VendimGjobe, v["id"])
    decision.data_vendimit = date.today() - timedelta(days=30)
    decision.dorezuar_data = date.today() - timedelta(days=20)
    db.commit()
    alerts = client.get("/afatet/paralajmerime", headers=case["headers"]["director"]).json()
    assert [(a["id"], a["numri"], a["dite_vonese"]) for a in alerts["gjoba_pa_paguar"]] == [(v["id"], "13 Nr.1", 5)]
    assert "1006543229" not in str(alerts)
    decision = db.get(VendimGjobe, v["id"])
    decision.paguar_data, decision.paguar_shuma = date.today(), 50
    db.commit()
    assert client.get("/afatet/paralajmerime", headers=case["headers"]["director"]).json()["gjoba_pa_paguar"] == []


def test_only_the_director_annuls_with_a_reason(client, db, case):
    v = issued(client, case, procesverbal(client, db, case))
    url = f"/vendim-gjobe/{v['id']}/anulo"
    assert client.post(url, headers=case["headers"]["first"], json={"arsyeja": "Gabim"}).status_code == 403
    assert client.post(url, headers=case["headers"]["admin"], json={"arsyeja": "Gabim"}).status_code == 403
    assert client.post(url, headers=case["headers"]["director"], json={"arsyeja": "  "}).status_code == 422
    annulled = client.post(url, headers=case["headers"]["director"], json={"arsyeja": "Pala e gabuar"}).json()
    assert annulled["statusi"] == "anuluar" and annulled["arsyeja_anulimit"] == "Pala e gabuar"
    assert [a.vlera_re["arsyeja"] for a in audits(db, "vendim_gjobe_anuluar")] == ["Pala e gabuar"]
    db.commit()
    assert db.get(Kerkese, case["kerkesa_id"]).numri_references_dokumentit is None
    rows = db.scalars(select(RaportRresht).where(RaportRresht.procesverbal_id == annulled["procesverbal_id"])).all()
    assert all("U shqiptua gjobë" not in (r.veprimi or "") for r in rows)
    assert client.post(url, headers=case["headers"]["director"], json={"arsyeja": "Sërish"}).status_code == 409
    # a new decision may be generated for the procesverbal
    again = generate(client, case, annulled["procesverbal_id"])
    assert again.status_code == 201 and again.json()["id"] != v["id"]


def test_the_appeals_of_the_decision(client, db, case):
    v = issued(client, case, procesverbal(client, db, case))
    db.add(Ankese(vendim_id=v["vendim_id"], arsyeja="Kundërshtoj gjobën", numri_protokollit="13/555/26"))
    db.commit()
    appeals = client.get(f"/vendim-gjobe/{v['id']}", headers=case["headers"]["first"]).json()["ankesat"]
    assert [a["numri_protokollit"] for a in appeals] == ["13/555/26"]


# --- roles and masking --------------------------------------------------------------------------------------------

def test_roles(client, db, case):
    pv_id = procesverbal(client, db, case)
    h = case["headers"]
    assert generate(client, case, pv_id, who="director").status_code == 403
    assert generate(client, case, pv_id, who="outsider").status_code == 403
    v = generate(client, case, pv_id, who="second").json()  # any inspector of the team
    url = f"/vendim-gjobe/{v['id']}"
    for who, code in (("first", 200), ("second", 200), ("director", 200), ("admin", 200), ("outsider", 403)):
        assert client.get(url, headers=h[who]).status_code == code, who
    for who, code in (("director", 403), ("admin", 403), ("outsider", 403)):
        assert client.patch(url, headers=h[who], json={"shuma": 100}).status_code == code, who
        assert client.post(f"{url}/lesho", headers=h[who]).status_code == code, who
    admin_view = client.get(url, headers=h["admin"]).json()
    assert admin_view["mund_ta_ndryshoje"] is False and admin_view["mund_ta_anuloje"] is False
    assert client.get(url).status_code == 401


def test_the_list_masks_personal_numbers_and_vin(client, db, case):
    pv_id = procesverbal(client, db, case)
    v = generate(client, case, pv_id, skenari="C").json()
    client.patch(f"/vendim-gjobe/{v['id']}", headers=case["headers"]["first"],
                 json={"pala": {"nr_personal": "1006543229"}, "automjeti": {"vin": "WVWZZZ1JZXW000001"}})
    for who in ("first", "director", "admin"):
        items = client.get("/vendimet-gjobe", headers=case["headers"][who]).json()
        assert [(i["nr_personal"], i["vin"]) for i in items] == [("10065****29", "WVWZZ****01")], who
        assert "1006543229" not in str(items) and "WVWZZZ1JZXW000001" not in str(items)
    assert client.get("/vendimet-gjobe", headers=case["headers"]["outsider"]).json() == []
    full = client.get(f"/vendim-gjobe/{v['id']}", headers=case["headers"]["director"]).json()
    assert full["pala"]["nr_personal"] == "1006543229" and full["automjeti"]["vin"] == "WVWZZZ1JZXW000001"
    # never on the map
    assert "1006543229" not in client.get("/harta/rastet", headers=case["headers"]["director"]).text


# --- the template settings -----------------------------------------------------------------------------------------

def test_the_template_is_editable_versioned_and_audited(client, db, case):
    h = case["headers"]
    current = client.get("/admin/shablloni-vendimit", headers=h["admin"]).json()
    assert current["versioni"] == 1 and current["vlerat"]["prefiksi"] == "13"
    assert client.get("/admin/shablloni-vendimit", headers=h["director"]).status_code == 403
    values = {**current["vlerat"], "dite_ankese": 10, "llogaria": "1000650310000099"}
    assert client.put("/admin/shablloni-vendimit", headers=h["director"], json=values).status_code == 403
    saved = client.put("/admin/shablloni-vendimit", headers=h["admin"], json=values).json()
    assert saved["versioni"] == 2 and [r["versioni"] for r in saved["versionet"]] == [2, 1]
    assert saved["vlerat"]["dite_ankese"] == 10
    log = audits(db, "shablloni_vendimit_ndryshuar")
    assert len(log) == 1 and log[0].vlera_re == {"dite_ankese": 10, "llogaria": "1000650310000099"}
    # the same values again: no new version
    assert client.put("/admin/shablloni-vendimit", headers=h["admin"], json=values).json()["versioni"] == 2
    bad = client.put("/admin/shablloni-vendimit", headers=h["admin"],
                     json={**values, "verejtja": "Paguani {shuma} brenda afatit."})
    assert bad.status_code == 422 and bad.json()["code"] == "template_placeholder"
    # a draft shows the version in effect; an issued decision keeps the one it was issued with
    v = issued(client, case, procesverbal(client, db, case))
    assert v["shablloni"]["llogaria"] == "1000650310000099" and v["shablloni_versioni"] == 2
    client.put("/admin/shablloni-vendimit", headers=h["admin"], json={**values, "llogaria": "1000650310000111"})
    kept = client.get(f"/vendim-gjobe/{v['id']}", headers=h["first"]).json()
    assert kept["shablloni"]["llogaria"] == "1000650310000099"
    assert client.get("/shablloni-vendimit", headers=h["first"]).json()["vlerat"]["llogaria"] == "1000650310000111"


def test_a_confirmed_procesverbal_record_is_untouched(client, db, case):
    pv_id = procesverbal(client, db, case)
    issued(client, case, pv_id)
    db.commit()
    assert db.get(Procesverbal, pv_id).status == "perfunduar"
