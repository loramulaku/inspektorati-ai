"""LIVE end-to-end test of the whole AI journey, with REAL services (not mocked).

Skipped unless E2E_LIVE=1. Then the backend is the real app (AI_ENABLED=true):
real Gemini in the background (ONE request, uses the free quota), the full RAG
index backend/data/chroma, MySQL (the test database `inspektorati_test`, never
the real one) and a real browser. Run it on its own:

    $env:E2E_LIVE = "1"; backend\\venv\\Scripts\\python.exe -m pytest test\\e2e\\test_live_journey.py -v -s

If Gemini refuses (e.g. the daily quota) the journey checks the designed
fallback instead (manual categorization, search on the citizen's text) and
prints "DEGRADED" with the reason: that run is NOT a full pass of the AI path.
"""

import json
import os
import time

import pytest
from selenium.webdriver.common.by import By
from sqlalchemy import select

from app.ai import rag
from app.ai.catalog import load_catalog
from app.db.models import AuditLog, Kategori, Kerkese, KerkeseAI
from app.db.session import SessionLocal
from helpers import BACKEND_DIR

pytestmark = pytest.mark.skipif(os.getenv("E2E_LIVE") != "1", reason="live test with real Gemini: set E2E_LIVE=1")

CATALOG = load_catalog()
# Complaint #16 of the RAG evaluation set: central heating not started (Neni 159.2).
EXAMPLE = next(e for e in json.loads((BACKEND_DIR / "data" / "eval_rag.json").read_text(encoding="utf-8"))
               if e["id"] == 16)
EXPECTED_NR = EXAMPLE["nr_e_sakte"]
EXPECTED_CATEGORY = "Ngrohje qendrore"
URGENCY_LABEL = {"e_ulet": "E ulët", "mesme": "Mesme", "e_larte": "E lartë"}
AI_WAIT_SECONDS = 120


def wait_for_ai(kerkesa_id):
    """The background AI writes kerkesa_ai (on success AND on failure)."""
    deadline = time.time() + AI_WAIT_SECONDS
    while time.time() < deadline:
        with SessionLocal() as db:
            row = db.scalar(select(KerkeseAI).where(KerkeseAI.kerkesa_id == kerkesa_id))
            if row is not None:
                return row
        time.sleep(2)
    pytest.fail(f"The background AI wrote nothing within {AI_WAIT_SECONDS} s")


def audit_log(kerkesa_id):
    with SessionLocal() as db:
        return [(a.veprimi, a.eshte_ai, a.vlera_re) for a in db.scalars(
            select(AuditLog).where(AuditLog.kerkesa_id == kerkesa_id).order_by(AuditLog.id))]


def complaint(kerkesa_id):
    with SessionLocal() as db:
        kerkese = db.get(Kerkese, kerkesa_id)
        kategoria = db.get(Kategori, kerkese.kategori_id).emri if kerkese.kategori_id else None
        return kerkese.status, kategoria, kerkese.urgjenca, kerkese.numri_gjurmimit


def token(api, user):
    status, body = api._call("POST", "/auth/login", {"email": user["email"], "password": user["password"]})
    assert status == 200, body
    return body["access_token"]


def test_complete_ai_journey_with_real_services(app, api, seed_users):
    report = []

    # 1) a citizen submits a complaint (public form API)
    kerkesa_id = api.create_kerkesa(EXAMPLE["teksti"], lokacioni="Blloku i ri")
    report.append(f"1) kërkesa #{kerkesa_id} u paraqit")

    # 2) the real Gemini categorizes it in the background
    ai = wait_for_ai(kerkesa_id)
    status, kategoria, urgjenca, numri = complaint(kerkesa_id)
    log = audit_log(kerkesa_id)
    degraded = ai.kategoria_propozuar is None
    if degraded:
        reason = log[-1][2].get("gabimi", "") if log else ""
        assert status == "per_caktim" and kategoria is None  # still reaches the director's queue
        assert log[-1][:2] == ("ai_kategorizim_deshtoi", True)
        report.append(f"2) DEGRADED: AI nuk u përgjigj ({reason[:160]}) -> kategorizim manual")
    else:
        assert status == "per_caktim"  # categorized -> the director's queue
        assert kategoria == ai.kategoria_propozuar
        assert urgjenca == ai.urgjenca_propozuar
        assert ai.permbledhja, "the AI must return the formal summary"
        assert 0 <= float(ai.besueshmeria) <= 1
        assert log[-1][:2] == ("ai_kategorizim", True)
        report.append(f"2) AI: {kategoria} · {urgjenca} · besueshmëria {float(ai.besueshmeria):.2f} · "
                      f"përmbledhja: “{ai.permbledhja}”")

    # 3) the inspector checks the categorization, then the director assigns the case
    inspektor = seed_users["inspektor"]
    app.login(inspektor["email"], inspektor["password"], expect_path="/inspektor")
    app.open(f"/kerkesat/{kerkesa_id}/kategorizim")
    app.wait_text(f"Kërkesa {numri} · konfirmo ose korrigjo AI-në")
    if degraded:
        app.wait_text("AI nuk arriti ta analizojë këtë kërkesë.")
        app.find(f"[aria-label='Nënkategoria'] [role=radio][aria-label='{EXPECTED_CATEGORY}']").click()
    else:
        # the screen shows what the database holds
        app.wait_text(f"Besueshmëria {round(float(ai.besueshmeria) * 100)}%")
        chosen = app.find("[aria-label='Nënkategoria'] [role=radio][aria-checked=true]")
        assert chosen.get_attribute("aria-label") == kategoria
        assert URGENCY_LABEL[urgjenca] in app.text()
        assert "Për caktim" in app.text()
    app.click_text("Ruaj kategorizimin", "button")
    app.wait_text("Kategorizimi u ruajt.")
    status, kategoria_final, _, _ = complaint(kerkesa_id)
    human_step = audit_log(kerkesa_id)[-1]
    assert status == "per_caktim"
    assert human_step[1] is False
    assert human_step[0] == ("kategorizim_manual" if degraded else "kategorizim_konfirmuar")
    assigned = api.assign(kerkesa_id, seed_users)  # the director confirms the proposed inspector
    status, _, _, _ = complaint(kerkesa_id)
    assert status == "caktuar" and assigned["override"] is False
    assert audit_log(kerkesa_id)[-1][:2] == ("caktim_propozuar", False)
    report.append(f"3) inspektori: {human_step[0]} -> {kategoria_final}; drejtori: caktim -> "
                  f"{assigned['inspektori']['emri']} {assigned['inspektori']['mbiemri']}, statusi {status}")

    # 4) "Baza ligjore" for this complaint (GET /kerkesa/{id}/nenet, made by the screen)
    app.click_text("Gjej nenin në bazën ligjore →", "a")
    source = "teksti i qytetarit" if degraded else "përmbledhja e AI-së"
    app.wait_text(f"Për kërkesën {numri} · pyetja: {source}")
    main = app.find("[data-testid=neni-kryesor]").text

    lookups = [entry for entry in audit_log(kerkesa_id) if entry[0] == "rag_nenet"]
    assert len(lookups) == 1 and lookups[0][1] is True
    recorded = lookups[0][2]
    assert recorded["burimi_i_pyetjes"] == ("teksti_qytetarit" if degraded else "permbledhja_ai")
    top3 = [r["nr"] for r in recorded["rezultatet"]]

    # API: the same query (manual search, not recorded) gives the same ranking
    query = EXAMPLE["teksti"] if degraded else ai.permbledhja
    status_code, body = api._call("POST", "/ligji/kerko", {"query": query, "k": 5}, token=token(api, inspektor))
    assert status_code == 200, body
    results = body["rezultatet"]
    assert [r["nr"] for r in results[:3]] == top3
    for r in results:
        assert 0 <= r["ngjashmeria"] <= 1
        row = CATALOG[r["nr"]]
        assert r["denimi_i_pasigurt"] == rag.is_penalty_uncertain(row["neni_ndeshkues"], row["gjoba"])

    # frontend: the main card is the first result, with its % and penalty flag
    assert main == results[0]["neni"]
    assert app.find("[data-testid=perputhja]").text == f"{round(results[0]['ngjashmeria'] * 100)}%"
    flag_shown = bool(app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=denimi-pasigurt]"))
    assert flag_shown == results[0]["denimi_i_pasigurt"]

    # the correct article
    assert EXPECTED_NR in top3, f"nr {EXPECTED_NR} not in the top 3: {top3}"
    rank = top3.index(EXPECTED_NR) + 1
    report.append(f"4) RAG ({recorded['burimi_i_pyetjes']}): {CATALOG[EXPECTED_NR]['neni']} (nr {EXPECTED_NR}) "
                  f"në vendin {rank}, ngjashmëria {results[rank - 1]['ngjashmeria']:.2f}, "
                  f"dënim i pasigurt = {results[rank - 1]['denimi_i_pasigurt']}; audit rag_nenet ✓")

    print("\n" + ("DEGRADED (Gemini nuk u përgjigj)" if degraded else "LIVE OK") + "\n" + "\n".join(report))


def test_graceful_degradation_without_ai_and_without_index(degraded_api, seed_users):
    """Real backend with an invalid Gemini key and no RAG index (uses no quota)."""
    api = degraded_api
    kerkesa_id = api.create_kerkesa("Ngrohja qendrore në bllokun tonë ende nuk është lëshuar, në banesa bën ftohtë.")

    ai = wait_for_ai(kerkesa_id)
    assert ai.kategoria_propozuar is None
    status, kategoria, _, _ = complaint(kerkesa_id)
    assert (status, kategoria) == ("per_caktim", None)  # in the queue even without the AI
    failure = audit_log(kerkesa_id)[-1]
    assert failure[:2] == ("ai_kategorizim_deshtoi", True)

    inspector = token(api, seed_users["inspektor"])
    code, detail = api._call("GET", f"/kerkesa/{kerkesa_id}", token=inspector)
    assert code == 200 and detail["ai"]["deshtoi"] is True

    # manual categorization still works
    code, kategorite = api._call("GET", "/kategorite", token=inspector)
    heating = next(k["id"] for k in kategorite["nenkategorite"] if k["emri"] == EXPECTED_CATEGORY)
    code, body = api._call("PATCH", f"/kerkesa/{kerkesa_id}/kategorizim",
                           {"kategori_id": heating, "urgjenca": "mesme", "shkallezim_nivel": 1}, token=inspector)
    assert code == 200, body
    assert complaint(kerkesa_id)[:2] == ("per_caktim", EXPECTED_CATEGORY)
    assert audit_log(kerkesa_id)[-1][:2] == ("kategorizim_manual", False)

    # no index -> 503 with a clear message, for both search routes
    for method, path, payload in (("POST", "/ligji/kerko", {"query": "ngrohja qendrore"}),
                                  ("GET", f"/kerkesa/{kerkesa_id}/nenet", None)):
        code, body = api._call(method, path, payload, token=inspector)
        assert code == 503, (path, body)
        assert "indeksi nuk është ndërtuar" in body["detail"]
    print(f"\nDegradim i kontrolluar: AI dështoi ({failure[2]['gabimi'][:80]}…) -> manual ✓; pa indeks -> 503 ✓")
