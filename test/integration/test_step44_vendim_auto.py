"""STEP 44: the fine decision's draft is generated automatically once the procesverbal is confirmed.

The same create() as "Gjenero vendim" (the same logic, templates, checks), run after the response; while it runs
the button says "Po përgatitet…" (pergatitet); without the AI the template text is used, so it is never blocked.
"""

import pytest
from sqlalchemy import select

from app.core import config
from app.db.models import AuditLog, VendimGjobe
from app.services import vendim_gjobe as service
from test_vendim_gjobe import case, generate, procesverbal  # noqa: F401 — the fixture


@pytest.fixture
def auto():
    config.VENDIM_AUTO = True
    yield
    config.VENDIM_AUTO = False


def drafts(db, pv_id):
    db.expire_all()
    return db.scalars(select(VendimGjobe).where(VendimGjobe.procesverbal_id == pv_id)).all()


def test_confirming_a_fine_procesverbal_generates_its_draft(client, db, case, auto):  # noqa: F811
    pv_id = procesverbal(client, db, case)
    [decision] = drafts(db, pv_id)
    assert decision.statusi == "draft" and decision.skenari == "A" and decision.arsyetimi
    assert decision.inspektori_id == case["people"]["first"].id
    # the button opens the ready draft: it is there, nothing is being prepared any more
    state = client.get(f"/procesverbal/{pv_id}/vendim-gjobe", headers=case["headers"]["first"]).json()
    assert state["vendim_id"] == decision.id and state["pergatitet"] is False and state["mungon"] == []
    # "Gjenero vendim" returns the same draft (one per procesverbal)
    response = generate(client, case, pv_id)
    assert response.status_code == 200 and response.json()["id"] == decision.id
    assert db.scalar(select(AuditLog.id).where(AuditLog.veprimi == "vendim_gjobe_krijuar")) is not None


def test_without_ai_the_draft_uses_the_template(client, db, case, auto, monkeypatch):  # noqa: F811
    monkeypatch.setattr(service.ai, "enabled", lambda: False)
    pv_id = procesverbal(client, db, case)
    [decision] = drafts(db, pv_id)
    assert decision.arsyetimi_burimi == "shabllon" and len(decision.arsyetimi) > 0


def test_no_draft_without_a_fine_or_when_switched_off(client, db, case, auto):  # noqa: F811
    assert drafts(db, procesverbal(client, db, case, fine=False)) == []


def test_switched_off_nothing_is_generated(client, db, case):  # noqa: F811
    assert drafts(db, procesverbal(client, db, case)) == []


def test_while_it_runs_the_button_says_it_is_being_prepared(client, db, case, auto, monkeypatch):  # noqa: F811
    pv_id = procesverbal(client, db, case, confirm=False)
    monkeypatch.setattr(service, "generate_draft", lambda *a: None)  # it "runs" until the flag is cleared
    response = client.post(f"/procesverbal/{pv_id}/perfundo", headers=case["headers"]["first"])
    assert response.status_code == 200 and response.json()["vendim_gjobe"]["pergatitet"] is True
    assert client.get(f"/procesverbal/{pv_id}/vendim-gjobe", headers=case["headers"]["first"]).json()["pergatitet"] is True
    service._preparing.discard(pv_id)


def test_a_failure_leaves_the_manual_button(client, db, case, auto, monkeypatch):  # noqa: F811
    def broken(*args, **kwargs):
        raise RuntimeError("boom")
    monkeypatch.setattr(service, "create", broken)
    pv_id = procesverbal(client, db, case)
    assert drafts(db, pv_id) == [] and not service.is_preparing(pv_id)
    monkeypatch.undo()
    assert generate(client, case, pv_id).status_code == 201
