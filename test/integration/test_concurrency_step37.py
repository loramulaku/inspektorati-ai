"""Integration tests (STEP 37, phase 1): the same state change pressed twice at the same moment.

Two tabs, or two members of the case team, press "Lësho vendimin" (or "Konfirmo përfundimin") at the same
instant. Before STEP 37 both requests read the row as a draft and both went through: the decision was
issued twice (two links, two lines in the weekly report, two audits, the directors notified twice), the
procesverbal confirmed twice (two PDFs). The row is now locked while it changes: the second request waits,
sees the first one's result and is refused. The work after the checks is slowed down so the two requests
really overlap.
"""

import threading
import time

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db.models import Attachment, AuditLog, Njoftim, Vendim, VendimGjobe
from app.main import app
from app.services import procesverbal as minutes
from app.services import vendim_gjobe as decisions
from test_vendim_gjobe import case, fill_a, generate, procesverbal  # noqa: F401  (case is a fixture)


def at_once(*requests):
    """Run the requests in parallel threads, each with its own client (its own database session)."""
    start = threading.Barrier(len(requests))
    results = [None] * len(requests)

    def run(index, request):
        other = TestClient(app)
        start.wait()
        results[index] = request(other)

    threads = [threading.Thread(target=run, args=(i, r)) for i, r in enumerate(requests)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(60)
    return results


def slowed(monkeypatch, module, name):
    original = getattr(module, name)

    def slow(*args, **kwargs):
        time.sleep(0.5)  # the row has been read and checked; the other request arrives meanwhile
        return original(*args, **kwargs)

    monkeypatch.setattr(module, name, slow)


def count(db, model, *where):
    db.commit()
    return db.scalar(select(func.count()).select_from(model).where(*where))


def test_a_decision_issued_twice_at_the_same_moment_is_issued_once(client, db, case, monkeypatch):  # noqa: F811
    pv_id = procesverbal(client, db, case)
    vendim = generate(client, case, pv_id).json()
    fill_a(client, case, vendim["id"])
    slowed(monkeypatch, decisions, "template_values")
    first, second = case["headers"]["first"], case["headers"]["second"]  # two members of the case team
    url = f"/vendim-gjobe/{vendim['id']}/lesho"
    answers = at_once(lambda c: c.post(url, headers=first), lambda c: c.post(url, headers=second))

    assert sorted(a.status_code for a in answers) == [200, 409], [a.text for a in answers]
    refused = next(a for a in answers if a.status_code == 409)
    assert refused.json()["code"] == "vendim_not_draft"
    issued = next(a for a in answers if a.status_code == 200).json()
    db.commit()
    assert db.get(VendimGjobe, vendim["id"]).numri == issued["numri"]
    assert count(db, Vendim, Vendim.procesverbal_id == pv_id) == 1
    assert count(db, AuditLog, AuditLog.veprimi == "vendim_gjobe_leshuar") == 1
    assert count(db, Njoftim, Njoftim.kodi == "vendim_gjobe_leshuar") == 1  # one director, notified once


def test_a_procesverbal_confirmed_twice_at_the_same_moment_has_one_pdf(client, db, case, monkeypatch):  # noqa: F811
    pv_id = procesverbal(client, db, case, confirm=False)
    slowed(monkeypatch, minutes, "missing_fields")
    first, second = case["headers"]["first"], case["headers"]["second"]
    url = f"/procesverbal/{pv_id}/perfundo"
    answers = at_once(lambda c: c.post(url, headers=first), lambda c: c.post(url, headers=second))

    codes = sorted(a.status_code for a in answers)
    assert codes[0] == 200 and codes[1] in (409, 422), [a.text for a in answers]
    assert count(db, Attachment, Attachment.procesverbal_id == pv_id) == 1
    assert count(db, AuditLog, AuditLog.veprimi == "procesverbal_perfunduar") == 1


def test_a_delivery_recorded_twice_at_the_same_moment_is_applied_one_after_the_other(client, db, case, monkeypatch):  # noqa: F811
    """Two follow-ups at once stay consistent: each is applied on the other's result (one after the other)."""
    pv_id = procesverbal(client, db, case)
    vendim = generate(client, case, pv_id).json()
    fill_a(client, case, vendim["id"])
    assert client.post(f"/vendim-gjobe/{vendim['id']}/lesho", headers=case["headers"]["first"]).status_code == 200
    db.commit()
    day = db.get(VendimGjobe, vendim["id"]).data_vendimit.isoformat()
    slowed(monkeypatch, decisions, "_audit")
    url = f"/vendim-gjobe/{vendim['id']}/dorezimi"
    # two inspectors of the case's team (STEP 42: the follow-up is the team's, the director only reads)
    first, second = case["headers"]["first"], case["headers"]["second"]
    answers = at_once(lambda c: c.post(url, headers=first, json={"data": day}),
                      lambda c: c.post(url, headers=second, json={"data": day}))
    assert [a.status_code for a in answers] == [200, 200], [a.text for a in answers]
    db.commit()  # a fresh snapshot
    audits = db.scalars(select(AuditLog).where(AuditLog.veprimi == "vendim_gjobe_dorezuar").order_by(AuditLog.id)).all()
    assert len(audits) == 2
    # serialised: the second saw the first's delivery date as its "before"
    assert audits[1].vlera_vjeter == {"dorezuar_data": day}
