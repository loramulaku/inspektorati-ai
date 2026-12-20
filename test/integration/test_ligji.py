"""Integration tests for EPIC 5: the legal search (RAG) API.

The search uses the REAL local embedding model on the small test index
(fixture rag_index). Gemini is faked where a complaint needs an AI summary.
"""

import inspect

import pytest
from sqlalchemy import select

from app.ai import gateway, gemini
from app.core import config
from app.db.models import AuditLog, Kerkese
from helpers import RAG_TARGETS

LIGHTING = "Gjysma e llambave në rrugën tonë janë të djegura prej një muaji dhe natën është errësirë e plotë."
FORM = {
    "lloji": "ankese", "emri": "Arben", "mbiemri": "Krasniqi", "numri_personal": "1234567890",
    "telefoni": "+383 44 123 456", "lokacioni": "Rruga Dëshmorët", "pershkrimi": LIGHTING,
    "deklarata_pranuar": "true",
}
# The formal summary points to a DIFFERENT article than the citizen's text,
# so the tests can tell which of the two was searched.
DIGGING_SUMMARY = "Kryerja e gropimit të sipërfaqes publike pa lejen e organit kompetent."


@pytest.fixture(autouse=True)
def index(rag_index):
    return rag_index


@pytest.fixture
def staff(make_user, login, auth_header):
    return auth_header(login(make_user("inspektor").email)["access_token"])


@pytest.fixture
def kerkesa_id(client, db):
    assert client.post("/kerkesa", data=FORM).status_code == 201
    db.commit()
    return db.scalar(select(Kerkese.id).order_by(Kerkese.id.desc()))


def with_summary(client, staff, kerkesa_id, monkeypatch, summary):
    answer = {
        "kategoria_propozuar": "Rrugë & Trotuar / Gërmime", "lokacioni_nxjerre": None, "subjekti_nxjerre": None,
        "kohezgjatja": None, "urgjenca_propozuar": "mesme", "info_mungon": [], "besueshmeria": 0.9,
        "permbledhja": summary,
    }
    monkeypatch.setattr(gemini, "classify", lambda text, lokacioni=None, model_name=None, types=None, manual=False: dict(answer))
    assert client.post(f"/kerkesa/{kerkesa_id}/analyze", headers=staff).status_code == 200


def test_manual_search_returns_ranked_articles(client, staff):
    response = client.post("/ligji/kerko", json={"query": LIGHTING, "k": 4}, headers=staff)
    assert response.status_code == 200
    body = response.json()
    assert body["query"] == LIGHTING
    results = body["rezultatet"]
    assert len(results) == 4
    assert results[0]["nr"] == RAG_TARGETS["ndricimi"]
    assert [r["ngjashmeria"] for r in results] == sorted((r["ngjashmeria"] for r in results), reverse=True)
    assert results[0]["denimi_i_pasigurt"] is True
    assert results[0]["burimi"] == f"shp_catalog.json · nr {RAG_TARGETS['ndricimi']}"


def test_manual_search_uses_the_default_k(client, staff):
    response = client.post("/ligji/kerko", json={"query": "mbeturina në lumë"}, headers=staff)
    assert len(response.json()["rezultatet"]) == config.RAG_TOP_K


def test_query_is_trimmed(client, staff):
    response = client.post("/ligji/kerko", json={"query": "   ngrohja qendrore   ", "k": 1}, headers=staff)
    assert response.json()["query"] == "ngrohja qendrore"


@pytest.mark.parametrize("payload", [
    {"query": "ab"},
    {"query": "   "},
    {"query": "x" * 1001},
    {"query": "ndriçimi", "k": 0},
    {"query": "ndriçimi", "k": 11},
    {},
])
def test_invalid_search_is_rejected(client, staff, payload):
    assert client.post("/ligji/kerko", json=payload, headers=staff).status_code == 422


def test_complaint_without_ai_searches_the_citizen_text(client, staff, kerkesa_id):
    response = client.get(f"/kerkesa/{kerkesa_id}/nenet", headers=staff)
    assert response.status_code == 200
    body = response.json()
    assert body["kerkesa_id"] == kerkesa_id
    assert body["numri_gjurmimit"].startswith("VU-")
    assert body["burimi_i_pyetjes"] == "teksti_qytetarit"
    assert body["pyetja"] == LIGHTING
    assert body["rezultatet"][0]["nr"] == RAG_TARGETS["ndricimi"]


def test_complaint_with_ai_summary_searches_the_summary(client, staff, kerkesa_id, monkeypatch):
    with_summary(client, staff, kerkesa_id, monkeypatch, DIGGING_SUMMARY)
    body = client.get(f"/kerkesa/{kerkesa_id}/nenet", headers=staff).json()
    assert body["burimi_i_pyetjes"] == "permbledhja_ai"
    assert body["pyetja"] == DIGGING_SUMMARY
    assert body["rezultatet"][0]["nr"] == RAG_TARGETS["gropimi"]


def test_failed_ai_falls_back_to_the_citizen_text(client, staff, kerkesa_id, monkeypatch):
    def broken(text, lokacioni=None, model_name=None, types=None, manual=False):
        raise gemini.AIError("no answer")

    monkeypatch.setattr(gemini, "classify", broken)
    client.post(f"/kerkesa/{kerkesa_id}/analyze", headers=staff)
    body = client.get(f"/kerkesa/{kerkesa_id}/nenet", headers=staff).json()
    assert body["burimi_i_pyetjes"] == "teksti_qytetarit"


def test_complaint_lookup_is_recorded_in_the_audit_log(client, db, staff, kerkesa_id):
    body = client.get(f"/kerkesa/{kerkesa_id}/nenet?k=5", headers=staff).json()
    db.commit()
    rows = db.scalars(select(AuditLog).where(AuditLog.veprimi == "rag_nenet")).all()
    assert len(rows) == 1
    audit = rows[0]
    assert audit.eshte_ai is True and audit.kerkesa_id == kerkesa_id
    assert audit.vlera_re["burimi_i_pyetjes"] == "teksti_qytetarit"
    assert audit.vlera_re["modeli"] == config.EMBEDDING_MODEL
    assert [r["nr"] for r in audit.vlera_re["rezultatet"]] == [r["nr"] for r in body["rezultatet"][:3]]


def test_manual_search_is_not_recorded(client, db, staff):
    client.post("/ligji/kerko", json={"query": LIGHTING}, headers=staff)
    db.commit()
    assert db.scalars(select(AuditLog).where(AuditLog.veprimi == "rag_nenet")).all() == []


def test_complaint_k_is_validated(client, staff, kerkesa_id):
    assert len(client.get(f"/kerkesa/{kerkesa_id}/nenet?k=2", headers=staff).json()["rezultatet"]) == 2
    assert client.get(f"/kerkesa/{kerkesa_id}/nenet?k=0", headers=staff).status_code == 422


def test_unknown_complaint_is_404(client, staff):
    response = client.get("/kerkesa/999999/nenet", headers=staff)
    assert response.status_code == 404
    assert response.json()["detail"] == "Kërkesa nuk u gjet"


def test_missing_index_is_503(client, staff, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CHROMA_DIR", tmp_path)
    response = client.post("/ligji/kerko", json={"query": LIGHTING}, headers=staff)
    assert response.status_code == 503
    assert "indeksi nuk është ndërtuar" in response.json()["detail"]


def test_drejtor_may_search(client, make_user, login, auth_header, kerkesa_id):
    headers = auth_header(login(make_user("drejtor").email)["access_token"])
    assert client.post("/ligji/kerko", json={"query": LIGHTING}, headers=headers).status_code == 200
    assert client.get(f"/kerkesa/{kerkesa_id}/nenet", headers=headers).status_code == 200


@pytest.mark.parametrize("call", [
    lambda c, h, i: c.post("/ligji/kerko", json={"query": LIGHTING}, headers=h),
    lambda c, h, i: c.get(f"/kerkesa/{i}/nenet", headers=h),
])
def test_citizens_and_admins_cannot_search(client, make_user, login, auth_header, kerkesa_id, call):
    assert call(client, {}, kerkesa_id).status_code == 401
    admin = auth_header(login(make_user("admin").email)["access_token"])
    assert call(client, admin, kerkesa_id).status_code == 403


# --- STEP 19: the complaint's subcategory scopes the search; weak matches are flagged ----------------

def categorize(client, db, staff, kerkesa_id, name):
    from app.db.models import Kategori

    sub = db.scalar(select(Kategori).where(Kategori.emri == name))
    response = client.patch(f"/kerkesa/{kerkesa_id}/kategorizim", headers=staff,
                            json={"kategori_id": sub.id, "urgjenca": "mesme", "shkallezim_nivel": 1})
    assert response.status_code == 200, response.text


def test_complaint_search_stays_inside_its_subcategory(client, db, staff, kerkesa_id):
    categorize(client, db, staff, kerkesa_id, "Ndriçim publik")
    body = client.get(f"/kerkesa/{kerkesa_id}/nenet", headers=staff).json()
    assert body["nenkategoria"] == "Ndriçim publik" and body["fusha"] == "Ndriçim publik"
    assert [r["nr"] for r in body["rezultatet"]] == [RAG_TARGETS["ndricimi"]]  # the only labelled lighting row
    assert all(r["nenkategoria"] == "Ndriçim publik" for r in body["rezultatet"])
    db.commit()
    audit = db.scalars(select(AuditLog).where(AuditLog.veprimi == "rag_nenet")).all()[-1]
    assert audit.vlera_re["fusha"] == "Ndriçim publik"


def test_a_subcategory_without_labelled_articles_searches_everything(client, db, staff, kerkesa_id):
    categorize(client, db, staff, kerkesa_id, "Parkim")  # no Parkim rows are labelled in the test index
    body = client.get(f"/kerkesa/{kerkesa_id}/nenet", headers=staff).json()
    assert body["nenkategoria"] == "Parkim" and body["fusha"] is None
    assert len(body["rezultatet"]) == config.RAG_TOP_K and body["rezultatet"][0]["nr"] == RAG_TARGETS["ndricimi"]


def test_manual_search_can_be_scoped(client, staff):
    scoped = client.post("/ligji/kerko", headers=staff,
                         json={"query": "ngrohja nuk ka filluar", "nenkategoria": "Ngrohje qendrore"}).json()
    assert scoped["fusha"] == "Ngrohje qendrore"
    assert all(r["nenkategoria"] == "Ngrohje qendrore" for r in scoped["rezultatet"])
    unknown = client.post("/ligji/kerko", headers=staff, json={"query": "ngrohja nuk ka filluar", "nenkategoria": "Ndërtimi"})
    assert unknown.json()["fusha"] is None  # not one of the AI's 13: the whole catalog


def test_weak_matches_are_flagged(client, staff, monkeypatch):
    monkeypatch.setattr(config, "RAG_MIN_SIMILARITY", 0.99)
    results = client.post("/ligji/kerko", headers=staff, json={"query": LIGHTING}).json()["rezultatet"]
    assert all(r["perputhje_e_dobet"] for r in results)
    monkeypatch.setattr(config, "RAG_MIN_SIMILARITY", 0.0)
    results = client.post("/ligji/kerko", headers=staff, json={"query": LIGHTING}).json()["rezultatet"]
    assert not any(r["perputhje_e_dobet"] for r in results)


# --- the page is purely local: no Gemini call, even with the AI on -------------------------------------

@pytest.mark.parametrize("summary", [DIGGING_SUMMARY, None])
def test_the_legal_search_never_calls_gemini(client, db, staff, kerkesa_id, monkeypatch, summary):
    if summary:
        with_summary(client, staff, kerkesa_id, monkeypatch, summary)  # the STORED summary is the query
    calls = []

    def forbidden(*args, **kwargs):
        calls.append(args)
        raise gemini.AIError("quota")

    # the AI is on and has a key: nothing but the code itself keeps Gemini out
    monkeypatch.setattr(config, "AI_ENABLED", True)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(gemini, "classify", forbidden)
    monkeypatch.setattr(gateway, "_model", forbidden)
    monkeypatch.setattr(gateway.genai.GenerativeModel, "generate_content", forbidden)
    attempts = gateway.ATTEMPTS

    response = client.get(f"/kerkesa/{kerkesa_id}/nenet", headers=staff)
    assert response.status_code == 200
    assert response.json()["pyetja"] == (summary or LIGHTING)  # no summary: the citizen's text, at once
    assert response.json()["rezultatet"]
    assert client.post("/ligji/kerko", json={"query": LIGHTING}, headers=staff).status_code == 200
    assert calls == [] and gateway.ATTEMPTS == attempts


def test_the_search_runs_in_the_thread_pool():
    """FastAPI runs a plain "def" route in a worker thread; an "async def" one would block every
    other request while the model embeds the question."""
    from app.api.routes import ligji

    assert not inspect.iscoroutinefunction(ligji.nenet) and not inspect.iscoroutinefunction(ligji.kerko)
