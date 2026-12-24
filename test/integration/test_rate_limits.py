"""Rate limits (STEP 37, phase 7): the login and the citizens' public form (app/core/limits.py).

Before: unlimited password guesses against any account, and unlimited complaints from one address.
Now: 429 with Retry-After after a few wrong passwords (per account + address, and per address) and after
too many complaints in an hour; a correct login clears the account's failures; a locked account cannot be
probed (the password is not even checked). Small limits here; the other suites run with huge ones.
"""

import pytest

from app.core import limits
from helpers import PASSWORD
from test_kerkesa import VALID as FORM


@pytest.fixture
def small(monkeypatch):
    monkeypatch.setattr(limits, "login_account", limits.Window(3, 900))
    monkeypatch.setattr(limits, "login_address", limits.Window(6, 900))
    monkeypatch.setattr(limits, "complaints", limits.Window(2, 3600))


def login(client, email, password):
    return client.post("/auth/login", json={"email": email, "password": password})


def test_wrong_passwords_lock_the_account_for_a_while(client, make_user, small):
    user = make_user("inspektor")
    for _ in range(3):
        assert login(client, user.email, "gabim-gabim").status_code == 401
    locked = login(client, user.email, PASSWORD)  # even the right password: no probing while locked
    assert locked.status_code == 429 and locked.json()["code"] == "too_many_logins"
    assert 1 <= int(locked.headers["Retry-After"]) <= 900
    assert "Provoni përsëri pas 15 minutash" in locked.json()["detail"]
    # another account from the same address is not locked by this one
    other = make_user("inspektor")
    assert login(client, other.email, "gabim-gabim").status_code == 401


def test_a_correct_login_clears_the_failures(client, make_user, small):
    user = make_user("inspektor")
    for _ in range(2):
        assert login(client, user.email, "gabim-gabim").status_code == 401
    assert login(client, user.email, PASSWORD).status_code == 200
    for _ in range(2):  # counting starts again
        assert login(client, user.email, "gabim-gabim").status_code == 401
    assert login(client, user.email, PASSWORD).status_code == 200


def test_one_address_trying_many_accounts_is_stopped(client, make_user, small):
    users = [make_user("inspektor") for _ in range(3)]
    for user in users:
        for _ in range(2):
            assert login(client, user.email, "gabim-gabim").status_code == 401
    response = login(client, "kushdo@shembull.com", "gabim-gabim")  # 6 failures from this address already
    assert response.status_code == 429


def test_the_public_form_takes_a_few_complaints_an_hour_from_one_address(client, small):
    for _ in range(2):
        assert client.post("/kerkesa", data=FORM).status_code == 201
    refused = client.post("/kerkesa", data=FORM)
    assert refused.status_code == 429 and refused.json()["code"] == "too_many_complaints"
    assert int(refused.headers["Retry-After"]) > 0
    assert client.get("/kerkesa/gjurmo/VU-0000-0000").status_code == 404  # tracking is not limited


def test_the_window_slides():
    window = limits.Window(2, 60)
    window.add("a", now=0)
    window.add("a", now=10)
    assert window.retry_after("a", now=20) == 40  # until the first hit is a minute old
    assert window.retry_after("a", now=60.5) == 0
    window.add("b", now=0)
    window.reset("b")
    assert window.retry_after("b", now=1) == 0 and "b" not in window.hits
