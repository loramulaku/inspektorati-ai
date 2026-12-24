"""Unexpected errors and the database down (STEP 37, phase 7).

Before: an error no route handled came back as a bare "Internal Server Error" without the CORS headers, so
the browser reported "no connection"; the database down did the same. Now: JSON with a code the frontend
translates (server_error / db_unavailable), the CORS headers, never a stack trace.
"""

import pytest
from sqlalchemy.exc import OperationalError

from app.core import config
from app.db.session import get_db
from app.main import app

ORIGIN = config.FRONTEND_ORIGINS[0]


class BrokenSession:
    def __init__(self, error):
        self.error = error

    def __getattr__(self, name):
        def fail(*args, **kwargs):
            raise self.error
        return fail


@pytest.fixture
def broken_db():
    def use(error):
        app.dependency_overrides[get_db] = lambda: BrokenSession(error)
    yield use
    app.dependency_overrides.pop(get_db, None)


def test_the_database_down_is_a_readable_503(client, broken_db):
    broken_db(OperationalError("SELECT 1", {}, Exception("2003: Can't connect to MySQL server")))
    response = client.get("/kerkesa/gjurmo/VU-2026-0001", headers={"Origin": ORIGIN})
    assert response.status_code == 503
    assert response.json() == {"detail": "Baza e të dhënave nuk përgjigjet për momentin. Provoni përsëri pas pak.",
                               "code": "db_unavailable"}
    assert response.headers["access-control-allow-origin"] == ORIGIN  # the browser can read it
    assert "MySQL" not in response.text and "Traceback" not in response.text


def test_any_other_error_is_a_readable_500_without_the_stack_trace(client, broken_db):
    broken_db(RuntimeError("secret internal detail"))
    response = client.get("/kerkesa/gjurmo/VU-2026-0001", headers={"Origin": ORIGIN})
    assert response.status_code == 500
    assert response.json()["code"] == "server_error"
    assert response.headers["access-control-allow-origin"] == ORIGIN
    assert "secret" not in response.text and "Traceback" not in response.text


def test_the_expected_errors_are_unchanged(client):
    response = client.get("/kerkesa/gjurmo/VU-0000-0000")
    assert response.status_code == 404 and response.json()["code"] == "tracking_not_found"
    assert client.get("/auth/me").status_code == 401
