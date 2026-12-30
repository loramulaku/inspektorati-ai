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

from app.ai import gateway
from app.ai import vendimi as ai
from app.core.festat import next_working_day
from app.db.models import (
    Ankese,
    Attachment,
    AuditLog,
    BisedaMesazh,
    Kategori,
    Kerkese,
    MaseShkallezimi,
    Njoftim,
    Procesverbal,
    RaportRresht,
    VendimGjobe,
)
from app.services.vendim_gjobe import term_end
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
    assert state == {"vendim_id": None, "statusi": None, "numri": None, "mungon": ["procesverbali", "masa", "neni"],
                     "pergatitet": False}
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
    reopen = client.post(f"/procesverbal/{pv_id}/rihap", headers=case["headers"]["first"])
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
    # STEP 42: the number is the team's to write; the director only reads
    assert client.post(f"/vendim-gjobe/{v['id']}/numri", headers=case["headers"]["director"], json={"numri": 57}).status_code == 403
    taken = client.post(f"/vendim-gjobe/{v['id']}/numri", headers=case["headers"]["first"], json={"numri": 1})
    assert taken.status_code == 409 and taken.json()["code"] == "number_taken"
    numbered = client.post(f"/vendim-gjobe/{v['id']}/numri", headers=case["headers"]["first"], json={"numri": 57})
    assert numbered.status_code == 200 and numbered.json()["numri"] == "13 Nr.57"
    db.commit()
    assert db.get(Kerkese, second_case).numri_references_dokumentit == "13 Nr.57"
    assert client.post(f"/vendim-gjobe/{v['id']}/numri", headers=case["headers"]["first"],
                       json={"numri": 58}).status_code == 409  # entered once


def test_delivered_paid_and_the_fifty_percent_rule(client, db, case):
    h = case["headers"]["first"]
    v = issued(client, case, procesverbal(client, db, case))
    today = date.today()
    assert client.post(f"/vendim-gjobe/{v['id']}/dorezimi", headers=h,
                       json={"data": (today + timedelta(days=1)).isoformat()}).status_code == 422
    delivered = client.post(f"/vendim-gjobe/{v['id']}/dorezimi", headers=h, json={"data": today.isoformat()}).json()
    assert delivered["afati_ankeses"] == next_working_day(today + timedelta(days=8)).isoformat()
    assert delivered["afati_pageses"] == next_working_day(today + timedelta(days=15)).isoformat()
    low = client.post(f"/vendim-gjobe/{v['id']}/pagesa", headers=h, json={"data": today.isoformat(), "shuma": 20})
    assert low.status_code == 422 and low.json()["code"] == "payment_too_low"
    # STEP 42: the director no longer records a payment (403); the team does
    assert client.post(f"/vendim-gjobe/{v['id']}/pagesa", headers=case["headers"]["director"],
                       json={"data": today.isoformat(), "shuma": 25}).status_code == 403
    paid = client.post(f"/vendim-gjobe/{v['id']}/pagesa", headers=h, json={"data": today.isoformat(), "shuma": 25}).json()
    assert paid["paguar_50"] is True and float(paid["paguar_shuma"]) == 25.0
    full = client.post(f"/vendim-gjobe/{v['id']}/pagesa", headers=h, json={"data": today.isoformat(), "shuma": 50}).json()
    assert full["paguar_50"] is False
    assert [a.vlera_re["rregulli_50"] for a in audits(db, "vendim_gjobe_paguar")] == [True, False]


def test_the_terms_of_the_decision_move_past_weekends_and_holidays(client, db, case):
    """STEP 37: the appeal term (8 days) and the payment term (15 days) ending on a Saturday, a Sunday or an
    official holiday end on the next working day, like every LPPA deadline; the 50 % still counts on that day."""
    assert term_end(date(2026, 12, 5), 15) == date(2026, 12, 21)  # Sunday 20 → Monday 21
    assert term_end(date(2026, 12, 5), 8) == date(2026, 12, 14)   # Sunday 13 → Monday 14
    assert term_end(date(2026, 12, 10), 15) == date(2026, 12, 28)  # Friday 25 (Christmas) + the weekend → Monday 28
    assert term_end(date(2026, 12, 24), 8) == date(2027, 1, 4)    # 1 and 2 January are holidays, then Sunday 3
    assert term_end(date(2026, 12, 7), 8) == date(2026, 12, 15)   # a working Tuesday stays
    h = case["headers"]["first"]
    v = issued(client, case, procesverbal(client, db, case))
    decision = db.get(VendimGjobe, v["id"])
    decision.data_vendimit = date(2026, 12, 1)
    db.commit()
    delivered = client.post(f"/vendim-gjobe/{v['id']}/dorezimi", headers=h, json={"data": "2026-12-05"}).json()
    assert (delivered["afati_ankeses"], delivered["afati_pageses"]) == ("2026-12-14", "2026-12-21")
    # paid half on Monday 21: still within the term (before, the term had ended on Sunday 20 and 25 € was refused)
    paid = client.post(f"/vendim-gjobe/{v['id']}/pagesa", headers=h, json={"data": "2026-12-21", "shuma": 25})
    assert paid.status_code == 200, paid.json()
    assert paid.json()["paguar_50"] is True
    # a day later half is not enough
    late = client.post(f"/vendim-gjobe/{v['id']}/pagesa", headers=h, json={"data": "2026-12-22", "shuma": 25})
    assert late.status_code == 422 and late.json()["code"] == "payment_too_low"


def test_unpaid_past_the_payment_deadline_is_in_the_alerts(client, db, case):
    v = issued(client, case, procesverbal(client, db, case))
    decision = db.get(VendimGjobe, v["id"])
    decision.data_vendimit = date.today() - timedelta(days=30)
    decision.dorezuar_data = date.today() - timedelta(days=20)
    db.commit()
    alerts = client.get("/afatet/paralajmerime", headers=case["headers"]["director"]).json()
    late = (date.today() - term_end(date.today() - timedelta(days=20), 15)).days  # 5, less when the term ended on a weekend
    assert [(a["id"], a["numri"], a["dite_vonese"]) for a in alerts["gjoba_pa_paguar"]] == [(v["id"], "13 Nr.1", late)]
    assert "1006543229" not in str(alerts)
    decision = db.get(VendimGjobe, v["id"])
    decision.paguar_data, decision.paguar_shuma = date.today(), 50
    db.commit()
    assert client.get("/afatet/paralajmerime", headers=case["headers"]["director"]).json()["gjoba_pa_paguar"] == []


def test_only_the_case_team_annuls_with_a_reason(client, db, case):
    """STEP 42: annulling moved from the director to the case team (the decision logic is unchanged)."""
    v = issued(client, case, procesverbal(client, db, case))
    url = f"/vendim-gjobe/{v['id']}/anulo"
    assert client.post(url, headers=case["headers"]["director"], json={"arsyeja": "Gabim"}).status_code == 403
    assert client.post(url, headers=case["headers"]["admin"], json={"arsyeja": "Gabim"}).status_code == 403
    assert client.post(url, headers=case["headers"]["outsider"], json={"arsyeja": "Gabim"}).status_code == 403
    assert client.get(f"/vendim-gjobe/{v['id']}", headers=case["headers"]["director"]).json()["mund_ta_anuloje"] is False
    assert client.get(f"/vendim-gjobe/{v['id']}", headers=case["headers"]["first"]).json()["mund_ta_anuloje"] is True
    assert client.post(url, headers=case["headers"]["first"], json={"arsyeja": "  "}).status_code == 422
    annulled = client.post(url, headers=case["headers"]["first"], json={"arsyeja": "Pala e gabuar"}).json()
    assert annulled["statusi"] == "anuluar" and annulled["arsyeja_anulimit"] == "Pala e gabuar"
    assert [a.vlera_re["arsyeja"] for a in audits(db, "vendim_gjobe_anuluar")] == ["Pala e gabuar"]
    db.commit()
    assert db.get(Kerkese, case["kerkesa_id"]).numri_references_dokumentit is None
    rows = db.scalars(select(RaportRresht).where(RaportRresht.procesverbal_id == annulled["procesverbal_id"])).all()
    assert all("U shqiptua gjobë" not in (r.veprimi or "") for r in rows)
    assert client.post(url, headers=case["headers"]["first"], json={"arsyeja": "Sërish"}).status_code == 409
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
    # STEP 40: the director sees a decision only once it is issued (a draft is the inspectors' work in progress)
    for who, code in (("first", 200), ("second", 200), ("director", 403), ("admin", 200), ("outsider", 403)):
        assert client.get(url, headers=h[who]).status_code == code, who
    for who, code in (("director", 403), ("admin", 403), ("outsider", 403)):
        assert client.patch(url, headers=h[who], json={"shuma": 100}).status_code == code, who
        assert client.post(f"{url}/lesho", headers=h[who]).status_code == code, who
    admin_view = client.get(url, headers=h["admin"]).json()
    assert admin_view["mund_ta_ndryshoje"] is False and admin_view["mund_ta_anuloje"] is False
    assert client.get(url).status_code == 401
    fill_a(client, case, v["id"])
    assert client.post(f"{url}/lesho", headers=h["second"]).status_code == 200
    director_view = client.get(url, headers=h["director"])
    assert director_view.status_code == 200 and director_view.json()["mund_ta_anuloje"] is False  # STEP 42: reads only
    assert client.get(url, headers=h["first"]).json()["mund_ta_anuloje"] is True  # the case team annuls


def test_the_list_masks_personal_numbers_and_vin(client, db, case):
    pv_id = procesverbal(client, db, case)
    v = generate(client, case, pv_id, skenari="C").json()
    client.patch(f"/vendim-gjobe/{v['id']}", headers=case["headers"]["first"],
                 json={"pala": {"nr_personal": "1006543229"}, "automjeti": {"vin": "WVWZZZ1JZXW000001"}})
    assert client.get("/vendimet-gjobe", headers=case["headers"]["director"]).json() == []  # a draft: not the director's (STEP 40)
    fill_a(client, case, v["id"], automjeti={"lloji": "Veturë", "marka": "VW Golf", "ngjyra": "e zezë", "targat": "01-123-AB",
                                            "vin": "WVWZZZ1JZXW000001", "regjistrim_deri": "2027-03-15"})
    response = client.post(f"/vendim-gjobe/{v['id']}/lesho", headers=case["headers"]["first"])
    assert response.status_code == 200, response.text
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


# --- found by the STEP 35 verification --------------------------------------------------------------------------

def test_the_photos_line_needs_photos_of_the_case(client, db, case):
    """A decision may not say "Bashkëngjitur … foto-dëshmitë" / "… dhe foto." for a case without photos."""
    pv_id = procesverbal(client, db, case)
    v = generate(client, case, pv_id).json()
    url, h = f"/vendim-gjobe/{v['id']}", case["headers"]["first"]
    assert v["foto_bashkangjitur"] is False and v["foto_numri"] == 0
    refused = client.patch(url, headers=h, json={"foto_bashkangjitur": True})
    assert refused.status_code == 422 and refused.json()["code"] == "vendim_no_photos"
    assert client.get(url, headers=h).json()["foto_bashkangjitur"] is False
    db.add(Attachment(lloji="foto", path="uploads/test/vendi.jpg", kerkesa_id=case["kerkesa_id"]))
    db.commit()
    allowed = client.patch(url, headers=h, json={"foto_bashkangjitur": True})
    assert allowed.status_code == 200 and allowed.json()["foto_bashkangjitur"] is True
    assert allowed.json()["foto_numri"] == 1
    assert client.patch(url, headers=h, json={"foto_bashkangjitur": False}).json()["foto_bashkangjitur"] is False


def test_each_penal_article_enforces_its_own_range_at_the_limits(client, db, case):
    """Catalog row 26: 150–750 € for the legal person (164.1.2), 100–500 € for the natural person (165.1.1)."""
    pv_id = procesverbal(client, db, case, articles=(26,))
    v = generate(client, case, pv_id, nr=26).json()
    url, h = f"/vendim-gjobe/{v['id']}", case["headers"]["first"]
    assert v["neni_ndeshkues"] == "164.1.2" and v["intervalet"] == [[150, 750]]
    for amount, code in ((150, 200), (750, 200), (149, 422), (751, 422)):
        assert client.patch(url, headers=h, json={"shuma": amount}).status_code == code, amount
    natural = client.patch(url, headers=h, json={"neni_ndeshkues": "165.1.1", "shuma": 100})
    assert natural.status_code == 200 and natural.json()["intervalet"] == [[100, 500]]
    for amount, code in ((500, 200), (99, 422), (501, 422), (750, 422)):  # 750 € is only the legal person's
        response = client.patch(url, headers=h, json={"shuma": amount})
        assert response.status_code == code, amount
        if code == 422:
            assert response.json()["code"] == "amount_out_of_range" and "100–500 €" in response.json()["detail"]
    assert client.get(url, headers=h).json()["shuma"] == 500


def test_one_call_through_the_gateway_and_the_template_without_quota(client, db, case, monkeypatch):
    calls = []

    def answer(feature, request, **_):
        calls.append((feature, request))
        return {"paragrafet": ["Inspektorati Komunal ka hasur në parregullsi."] * 4}

    monkeypatch.setattr(ai, "enabled", lambda: True)
    monkeypatch.setattr(gateway, "call", answer)
    pv_id = procesverbal(client, db, case)
    v = generate(client, case, pv_id, skenari="C").json()
    assert [feature for feature, _ in calls] == ["raport"] and v["arsyetimi_burimi"] == "ai"
    url, h = f"/vendim-gjobe/{v['id']}", case["headers"]["first"]
    client.patch(url, headers=h, json={"pala": {"nr_personal": "1006543229"},
                                       "automjeti": {"vin": "WVWZZZ1JZXW000001", "targat": "11-123-AB"}})
    assert generate(client, case, pv_id, skenari="C").json()["id"] == v["id"] and len(calls) == 1  # no new call

    def exhausted(feature, request, **_):
        calls.append((feature, request))
        raise gateway.AIUnavailable("exhausted", "Kuota ditore e Gemini është shteruar")

    monkeypatch.setattr(gateway, "call", exhausted)
    rewritten = client.post(f"{url}/arsyetimi", headers=h).json()
    assert len(calls) == 2 and rewritten["arsyetimi_burimi"] == "shabllon"
    assert rewritten["arsyetimi"][0].startswith("Inspektorati Komunal")
    for _, request in calls:
        for private in ("1006543229", "WVWZZZ1JZXW000001", "11-123-AB", "Besnik", "Hoxha"):
            assert private not in request


def test_personal_numbers_and_the_vin_stay_in_the_decision(client, db, case):
    h = case["headers"]["first"]
    pv_id = procesverbal(client, db, case)
    client.post("/raportet", headers=h, json={"lloji": "javor", "data": date.today().isoformat()})
    v = generate(client, case, pv_id, skenari="C").json()
    url = f"/vendim-gjobe/{v['id']}"
    body = {"pala": {"emri": "Besnik", "mbiemri": "Hoxha", "vendbanimi": "Vushtrri", "nr_personal": "1006543229"},
            "automjeti": {"lloji": "veturë", "marka": "VW Golf", "ngjyra": "e zezë", "targat": "11-123-AB",
                          "vin": "WVWZZZ1JZXW000001"}}
    assert client.patch(url, headers=h, json=body).status_code == 200
    assert client.post(f"{url}/lesho", headers=h).status_code == 200
    db.commit()
    stored = [n.teksti for n in db.scalars(select(Njoftim)).all()]
    stored += [str(n.parametrat) for n in db.scalars(select(Njoftim)).all()]
    stored += [f"{r.subjekti_vendi} {r.aktiviteti} {r.veprimi} {r.hapi_pasues}" for r in db.scalars(select(RaportRresht)).all()]
    stored += [m.teksti or "" for m in db.scalars(select(BisedaMesazh)).all()]
    stored += [f"{a.vlera_vjeter} {a.vlera_re}" for a in db.scalars(select(AuditLog)).all()]
    director = case["headers"]["director"]
    pages = [client.get(path, headers=director).text
             for path in ("/harta/rastet", "/evidenca", "/raportet", "/vendimet-gjobe", "/njoftimet")]
    for text in stored + pages:
        assert "1006543229" not in text and "WVWZZZ1JZXW000001" not in text


def test_two_inspectors_editing_the_same_draft_keep_each_others_fields(client, db, case):
    pv_id = procesverbal(client, db, case)
    v = generate(client, case, pv_id).json()
    assert generate(client, case, pv_id, who="second").json()["id"] == v["id"]  # the same draft for the colleague
    url, first, second = f"/vendim-gjobe/{v['id']}", case["headers"]["first"], case["headers"]["second"]
    count = len(v["arsyetimi"])
    # each sends only what was typed: another party field, another paragraph (null = unchanged)
    assert client.patch(url, headers=first, json={"pala": {"vendbanimi": "Vushtrri"},
                                                  "arsyetimi": ["Paragrafi i parë."] + [None] * (count - 1)}).status_code == 200
    after = client.patch(url, headers=second, json={"pala": {"nr_personal": "1006543229"},
                                                    "arsyetimi": [None] * (count - 1) + ["Paragrafi i fundit."]}).json()
    assert after["pala"]["vendbanimi"] == "Vushtrri" and after["pala"]["nr_personal"] == "1006543229"
    assert after["arsyetimi"][0] == "Paragrafi i parë." and after["arsyetimi"][-1] == "Paragrafi i fundit."
    assert after["arsyetimi"][1:-1] == v["arsyetimi"][1:-1]
    # the colleague issues it: the other one's late autosave is refused, the decision stays as issued
    assert client.post(f"{url}/lesho", headers=second).status_code == 200
    late = client.patch(url, headers=first, json={"nr_fatures": "999"})
    assert late.status_code == 409 and late.json()["code"] == "vendim_not_draft"
    assert client.get(url, headers=first).json()["nr_fatures"] != "999"
