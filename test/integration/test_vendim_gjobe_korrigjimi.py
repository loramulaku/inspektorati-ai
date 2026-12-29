"""Integration tests (STEP 39): the fine decision is editable everywhere.

- A draft: every field and every paragraph — the fixed ones too (the decision's own wording, `tekste`;
  emptied, a paragraph goes back to the template) — saved and printed exactly as edited.
- An issued decision: "Korrigjo vendimin" needs a reason; the version before is kept (version 1 = as issued),
  each version with who / when / why / what changed, viewable and printable (an older one stamped as
  replaced); the audit log has the change; the PDF prints the current version; the weekly report line
  follows a new amount. Only the author (who issued or created it) and the director may correct.
- All four scenarios (A–D).
"""

import io
import re
from datetime import date

import pytest
from pypdf import PdfReader
from sqlalchemy import select

from app.db.models import AuditLog, Njoftim, RaportRresht, VendimGjobe, VendimGjobeVersion
from app.services import vendim_gjobe_dokument as dokument
from test_vendim_gjobe import case, fill_a, generate, issued, procesverbal  # noqa: F401  (case is a fixture)

FILL = {
    "A": {"pala": {"nr_personal": "1006543229", "vendbanimi": "Vushtrri", "rruga": "Dëshmorët"}},
    "B": {"pala": {"biznesi": "Transporti Kosova", "forma": "SH.P.K.", "nrb": "810123456", "adresa_selise": "Rr. Dëshmorët 7"},
          "automjeti": {"lloji": "Kamion", "marka": "MAN", "ngjyra": "E bardhë", "vin": "WMA06XZZ1KM123456",
                        "targat": "02-123-AB"}},
    "C": {"pala": {"emri": "Besnik", "mbiemri": "Hoxha", "vendbanimi": "Vushtrri"},
          "automjeti": {"lloji": "Veturë", "marka": "Golf", "ngjyra": "E zezë", "targat": "02-456-CD",
                        "vin": "WVWZZZ1KZ6W123456"}},
    "D": {"pala": {"forma": "N.T.P.", "biznesi": "Kafe Bar Dardania", "nrb": "810654321", "rruga": "Dëshmorët",
                   "seli": "Vushtrri", "pergjegjesi": "Besnik Hoxha", "nr_personal": "1006543229",
                   "urdhresa": "largimin e mbeturinave brenda 3 ditëve"},
          "d_veprimi": "nuk_ka_vepruar", "d_pershkrimi": "mbeturinat janë ende pranë tregut",
          "pv_meparshem_nr": "PV-0042", "pv_meparshem_data": "2026-12-01"},
}
OWN = {
    "baza": "Bazuar në Ligjin për Inspektimet dhe në Rregulloren komunale, Inspektori komunal (tekst i vetë vendimit).",
    "pika-fuqia": "Vendimi hyn në fuqi ditën kur i dorëzohet palës (tekst i vetë vendimit).",
    "andaj": "Andaj, u vendos si në dispozitiv (tekst i vetë vendimit).",
    "fletepagesa": "Kopja e fletëpagesës dorëzohet në zyrën e Inspektoratit (tekst i vetë vendimit).",
    "keshilla": "Kundër këtij vendimi lejohet ankesa brenda 15 ditëve (tekst i vetë vendimit).",
    "verejtje": "Pagesa brenda afatit e përgjysmon gjobën (tekst i vetë vendimit).",
}


def squash(text):
    return re.sub(r"\s+", "", text)


def pdf_text(response):
    assert response.status_code == 200, response.text
    return squash("".join(page.extract_text() for page in PdfReader(io.BytesIO(response.content)).pages))


def headers(case, who="first"):
    return case["headers"][who]


def get(client, case, vendim_id, who="first"):
    return client.get(f"/vendim-gjobe/{vendim_id}", headers=headers(case, who)).json()


def patch(client, case, vendim_id, body, who="first"):
    response = client.patch(f"/vendim-gjobe/{vendim_id}", headers=headers(case, who), json=body)
    assert response.status_code == 200, response.text
    return response.json()


def correct(client, case, vendim_id, changes, reason="Gabim shtypi në emër", who="first"):
    return client.post(f"/vendim-gjobe/{vendim_id}/korrigjo", headers=headers(case, who),
                       json={"arsyeja": reason, "ndryshimet": changes})


def assert_document_in_pdf(client, case, vendim_id, path="pdf"):
    """Every block of the decision, in order, in its PDF (the page and the PDF are built the same way)."""
    v = get(client, case, vendim_id)
    whole = pdf_text(client.get(f"/vendim-gjobe/{vendim_id}/{path}", headers=headers(case)))
    position = 0
    for block in dokument.build_document(v, v["shablloni"]):
        if block["kind"] in ("emblems", "signature"):
            continue
        words = squash(dokument.block_text(block))
        found = whole.find(words, position)
        assert found >= 0, (block["id"], dokument.block_text(block)[:90])
        position = found + len(words)
    return whole


# --- the draft --------------------------------------------------------------------------------------------------

def test_every_fixed_paragraph_of_a_draft_is_editable_and_printed(client, db, case):  # noqa: F811
    v = generate(client, case, procesverbal(client, db, case)).json()
    standard = v["tekste_standarde"]
    assert set(standard) == {"baza", "pika-fuqia", "andaj", "fletepagesa", "foto", "keshilla", "verejtje"}
    saved = patch(client, case, v["id"], {"tekste": OWN})
    assert saved["tekste"] == OWN
    whole = assert_document_in_pdf(client, case, v["id"])
    for text in OWN.values():
        assert squash(text) in whole
    assert squash(standard["andaj"]) not in whole  # replaced, not added
    # the document marks each own paragraph as a field of its own (clicking it opens its editor)
    blocks = {b["id"]: b for b in dokument.build_document(saved, saved["shablloni"])}
    assert any(r.get("field") == "tekste.andaj" for r in blocks["andaj"]["runs"])
    assert blocks["keshilla"]["runs"][0]["t"] == dokument.TEXTS["advice"]  # the bold label stays

    # emptied → the template's text again; unknown paragraphs are refused
    back = patch(client, case, v["id"], {"tekste": {"andaj": "", "baza": None}})
    assert set(back["tekste"]) == set(OWN) - {"andaj", "baza"}
    assert squash(standard["andaj"]) in pdf_text(client.get(f"/vendim-gjobe/{v['id']}/pdf", headers=headers(case)))
    assert client.patch(f"/vendim-gjobe/{v['id']}", headers=headers(case), json={"tekste": {"titulli": "x"}}).status_code == 422
    db.commit()
    audit = db.scalars(select(AuditLog).where(AuditLog.veprimi == "vendim_gjobe_ruajtur").order_by(AuditLog.id.desc())).first()
    assert audit.vlera_re["fushat"] == ["tekste.andaj", "tekste.baza"]


def test_a_text_that_says_what_the_template_says_is_not_its_own(client, db, case):  # noqa: F811
    """'Rikthe tekstin standard' sends the template's wording back (bug found by Selenium in STEP 39: it was then
    stored as the decision's own text, so a later template change would not reach it)."""
    v = generate(client, case, procesverbal(client, db, case)).json()
    standard = v["tekste_standarde"]
    patch(client, case, v["id"], {"tekste": {"keshilla": "Një tekst i vetë.", "andaj": OWN["andaj"]}})
    back = patch(client, case, v["id"], {"tekste": {"keshilla": f"  {standard['keshilla']} "}})
    assert back["tekste"] == {"andaj": OWN["andaj"]}
    assert patch(client, case, v["id"], {"tekste": {"verejtje": standard["verejtje"]}})["tekste"] == {"andaj": OWN["andaj"]}


def test_every_field_of_a_draft_is_saved(client, db, case):  # noqa: F811
    v = generate(client, case, procesverbal(client, db, case)).json()
    fill_a(client, case, v["id"])
    body = {"pala": {"emri": "Arta", "mbiemri": "Gashi"}, "shuma": 100, "nr_fatures": "F-77", "data_vendimit": "2026-12-20",
            "arsyetimi": ["Paragrafi i parë i ndryshuar.", "Paragrafi i dytë."], "fillimi": "informacion_foto"}
    saved = patch(client, case, v["id"], body)
    again = get(client, case, v["id"], who="second")  # another team member sees the same
    for key in ("shuma", "nr_fatures", "data_vendimit", "arsyetimi", "fillimi"):
        assert saved[key] == again[key] == body[key], key
    assert again["pala"]["emri"] == "Arta" and again["pala"]["rruga"] == "Dëshmorët"
    whole = assert_document_in_pdf(client, case, v["id"])
    assert squash("Paragrafi i parë i ndryshuar.") in whole and squash("Faturën Nr F-77") in whole


# --- the issued decision: "Korrigjo vendimin" ------------------------------------------------------------------

@pytest.mark.parametrize("skenari", ["A", "B", "C", "D"])
def test_each_scenario_is_edited_issued_corrected_and_printed_as_it_reads(client, db, case, skenari):  # noqa: F811
    v = generate(client, case, procesverbal(client, db, case), skenari=skenari).json()
    patch(client, case, v["id"], {**FILL[skenari], "tekste": {"andaj": OWN["andaj"]}, "shuma": 50})
    response = client.post(f"/vendim-gjobe/{v['id']}/lesho", headers=headers(case))
    assert response.status_code == 200, response.text
    first = response.json()
    assert first["versioni"] == 1 and first["mund_ta_korrigjoje"] is True
    assert squash(OWN["andaj"]) in assert_document_in_pdf(client, case, v["id"])

    group = "automjeti" if skenari in ("B", "C") else "pala"
    key = "marka" if group == "automjeti" else ("biznesi" if skenari == "D" else "rruga")
    changes = {group: {key: "Korrigjuar 39"}, "shuma": 100, "tekste": {"verejtje": OWN["verejtje"]},
               "arsyetimi": ["Arsyetimi pas korrigjimit."]}
    response = correct(client, case, v["id"], changes, reason=f"Korrigjim në skenarin {skenari}")
    assert response.status_code == 200, response.text
    now = response.json()
    assert (now["versioni"], now["statusi"], now["numri"], now["shuma"]) == (2, "leshuar", first["numri"], 100)
    whole = assert_document_in_pdf(client, case, v["id"])
    for text in ("Korrigjuar 39", OWN["verejtje"], OWN["andaj"], "Arsyetimi pas korrigjimit."):
        assert squash(text) in whole, text
    assert "ZËVENDËSUAR" not in whole

    # the history: version 1 as issued, version 2 with who / why / what
    history = client.get(f"/vendim-gjobe/{v['id']}/versionet", headers=headers(case, "director")).json()
    assert [(h["versioni"], h["aktual"]) for h in history] == [(1, False), (2, True)]
    assert history[0]["arsyeja"] is None and history[0]["ndryshuar_nga"]["id"] == case["people"]["first"].id
    assert history[1]["arsyeja"] == f"Korrigjim në skenarin {skenari}"
    assert set(history[1]["fushat"]) == {f"{group}.{key}", "shuma", "tekste.verejtje", "arsyetimi"}
    old = client.get(f"/vendim-gjobe/{v['id']}/versionet/1", headers=headers(case)).json()["te_dhenat"]
    assert old["shuma"] == 50 and old["tekste"] == {"andaj": OWN["andaj"]}
    old_pdf = pdf_text(client.get(f"/vendim-gjobe/{v['id']}/versionet/1/pdf", headers=headers(case)))
    assert "ZËVENDËSUAR" in old_pdf and "Korrigjuar39" not in old_pdf and squash(OWN["andaj"]) in old_pdf
    current_pdf = pdf_text(client.get(f"/vendim-gjobe/{v['id']}/versionet/2/pdf", headers=headers(case)))
    assert "ZËVENDËSUAR" not in current_pdf and "Korrigjuar39" in current_pdf


def test_a_correction_is_audited_kept_and_followed_by_the_weekly_line(client, db, case):  # noqa: F811
    pv_id = procesverbal(client, db, case)
    weekly = client.post("/raportet", headers=headers(case), json={"lloji": "javor", "data": date.today().isoformat()})
    assert weekly.status_code in (200, 201), weekly.text
    v = issued(client, case, pv_id)
    first = case["people"]["first"]
    assert correct(client, case, v["id"], {"shuma": 100, "pala": {"rruga": "Skënderbeu"}}).status_code == 200
    # STEP 42: the director only reads; another inspector of the case team corrects too
    assert correct(client, case, v["id"], {"pala": {"rruga": "Skënderbeu 2"}}, reason="Numri i shtëpisë",
                   who="director").status_code == 403
    assert correct(client, case, v["id"], {"pala": {"rruga": "Skënderbeu 2"}}, reason="Numri i shtëpisë",
                   who="second").status_code == 200
    second = case["people"]["second"]
    db.commit()
    rows = db.scalars(select(VendimGjobeVersion).where(VendimGjobeVersion.vendim_id == v["id"]).order_by(VendimGjobeVersion.versioni)).all()
    assert [r.versioni for r in rows] == [1, 2, 3]
    assert [r.te_dhenat["pala"]["rruga"] for r in rows] == ["Dëshmorët", "Skënderbeu", "Skënderbeu 2"]
    assert rows[2].ndryshuar_nga == second.id and rows[2].arsyeja == "Numri i shtëpisë"
    audits = db.scalars(select(AuditLog).where(AuditLog.veprimi == "vendim_gjobe_korrigjuar").order_by(AuditLog.id)).all()
    assert [a.perdoruesi_id for a in audits] == [first.id, second.id]
    assert audits[0].vlera_vjeter == {"shuma": 50, "pala": rows[0].te_dhenat["pala"]}
    assert audits[0].vlera_re["shuma"] == 100 and audits[0].vlera_re["versioni"] == 2
    assert audits[0].vlera_re["arsyeja"] == "Gabim shtypi në emër"
    # the weekly report's line names the new amount
    lines = [r.veprimi for r in db.scalars(select(RaportRresht).where(RaportRresht.procesverbal_id == pv_id))]
    assert lines and all(line.endswith(f"U shqiptua gjobë 100 € me vendimin {v['numri']}.") and "50 €" not in line
                         for line in lines)
    # the directors are told of every correction (only inspectors correct now)
    notes = db.scalars(select(Njoftim).where(Njoftim.kodi == "vendim_gjobe_korrigjuar").order_by(Njoftim.id)).all()
    assert [n.perdoruesi_id for n in notes] == [case["people"]["director"].id] * 2
    assert [n.parametrat["versioni"] for n in notes] == [2, 3]


def test_only_the_author_and_the_case_team_correct(client, db, case):  # noqa: F811
    """STEP 42: the director's right to correct went to the case team; the director, the admin and an inspector
    outside the team only read."""
    v = issued(client, case, procesverbal(client, db, case))
    for who, code in (("director", 403), ("admin", 403), ("outsider", 403)):
        assert correct(client, case, v["id"], {"shuma": 100}, who=who).status_code == code, who
    assert get(client, case, v["id"], who="director")["mund_ta_korrigjoje"] is False
    assert get(client, case, v["id"], who="admin")["mund_ta_korrigjoje"] is False
    assert get(client, case, v["id"], who="second")["mund_ta_korrigjoje"] is True  # a team member, not the author
    assert correct(client, case, v["id"], {"shuma": 100}, who="second").status_code == 200
    # the admin reads the history; an inspector outside the team does not
    assert [r["versioni"] for r in client.get(f"/vendim-gjobe/{v['id']}/versionet", headers=headers(case, "admin")).json()] in ([1, 2], [2, 1])
    assert client.get(f"/vendim-gjobe/{v['id']}/versionet/1", headers=headers(case, "outsider")).status_code == 403


def test_a_correction_needs_a_reason_and_a_change_and_an_issued_decision(client, db, case):  # noqa: F811
    pv_id = procesverbal(client, db, case)
    draft = generate(client, case, pv_id).json()
    assert correct(client, case, draft["id"], {"shuma": 100}).json()["code"] == "vendim_not_issued"
    fill_a(client, case, draft["id"])
    client.post(f"/vendim-gjobe/{draft['id']}/lesho", headers=headers(case))
    assert correct(client, case, draft["id"], {"shuma": 100}, reason="   ").json()["code"] == "reason_required"
    assert correct(client, case, draft["id"], {"shuma": 50}).json()["code"] == "vendim_nothing_changed"
    assert correct(client, case, draft["id"], {"shuma": 70}).json()["code"] == "amount_out_of_range"
    assert correct(client, case, draft["id"], {"pala": {"rruga": ""}}).json()["code"] == "vendim_incomplete"
    # the autosave stays for drafts; the number is never changed by a correction
    assert client.patch(f"/vendim-gjobe/{draft['id']}", headers=headers(case), json={"shuma": 100}).status_code == 409
    response = correct(client, case, draft["id"], {"numri_manual": True, "shuma": 100})
    assert response.status_code == 200 and response.json()["numri_manual"] is False
    db.commit()
    assert db.get(VendimGjobe, draft["id"]).versioni == 2
    assert client.get(f"/vendim-gjobe/{draft['id']}/versionet/9", headers=headers(case)).status_code == 404


def test_an_annulled_decision_is_not_corrected_and_prints_annulled(client, db, case):  # noqa: F811
    v = issued(client, case, procesverbal(client, db, case))
    assert correct(client, case, v["id"], {"shuma": 100}).status_code == 200
    assert client.post(f"/vendim-gjobe/{v['id']}/anulo", headers=headers(case, "director"),
                       json={"arsyeja": "Pala e gabuar"}).status_code == 403  # STEP 42: the team annuls
    assert client.post(f"/vendim-gjobe/{v['id']}/anulo", headers=headers(case),
                       json={"arsyeja": "Pala e gabuar"}).status_code == 200
    assert correct(client, case, v["id"], {"shuma": 50}).json()["code"] == "vendim_not_issued"
    current = pdf_text(client.get(f"/vendim-gjobe/{v['id']}/versionet/2/pdf", headers=headers(case)))
    assert "IANULUAR" in current and "ZËVENDËSUAR" not in current
