"""Unit tests for the role check, the token check and the CORS setting,
called directly as plain functions (no database, no HTTP)."""

import importlib
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from app.api.deps import get_current_user, require_role
from app.core import config
from app.core.security import create_refresh_token
from app.services.users import ensure_sector_exists, utcnow


def user(role):
    return SimpleNamespace(id=1, role=role, aktiv=True)


# --- require_role ------------------------------------------------------------------

def test_require_role_lets_the_right_role_through():
    checker = require_role("admin")
    me = user("admin")
    assert checker(user=me) is me


def test_require_role_accepts_any_of_several_roles():
    checker = require_role("drejtor", "admin")
    assert checker(user=user("drejtor")).role == "drejtor"


@pytest.mark.parametrize("role", ["inspektor", "drejtor"])
def test_require_role_refuses_other_roles_with_403(role):
    with pytest.raises(HTTPException) as error:
        require_role("admin")(user=user(role))
    assert error.value.status_code == 403
    assert error.value.detail == "Nuk keni leje për këtë veprim"


# --- get_current_user (the parts that never reach the database) ------------------

def test_no_token_is_401():
    with pytest.raises(HTTPException) as error:
        get_current_user(credentials=None, db=None)
    assert error.value.status_code == 401


def test_refresh_token_used_as_access_token_is_401():
    token, _ = create_refresh_token(1)
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
    with pytest.raises(HTTPException) as error:
        get_current_user(credentials=credentials, db=None)
    assert error.value.status_code == 401


# --- small service helpers ---------------------------------------------------------

def test_no_sector_needs_no_database_check():
    assert ensure_sector_exists(db=None, sektori_id=None) is None


def test_utcnow_has_no_timezone_like_mysql_datetime():
    assert utcnow().tzinfo is None


# --- FRONTEND_ORIGIN (CORS) parsing -------------------------------------------------

def test_frontend_origins_is_a_trimmed_comma_separated_list(monkeypatch):
    monkeypatch.setenv("FRONTEND_ORIGIN", " http://localhost:5173 , https://inspektorati.example/,, ")
    monkeypatch.setenv("APP_ENV", "production")
    try:
        reloaded = importlib.reload(config)
        assert reloaded.FRONTEND_ORIGINS == ["http://localhost:5173", "https://inspektorati.example"]
    finally:
        monkeypatch.undo()
        importlib.reload(config)


def test_in_development_localhost_and_127_0_0_1_are_the_same_frontend(monkeypatch):
    """STEP 36: the page may be opened as localhost or as 127.0.0.1 (same port): both may call the API and
    open the chat's socket. In production the list is exactly .env's."""
    assert config.allowed_origins("http://localhost:5173", True) == ["http://localhost:5173", "http://127.0.0.1:5173"]
    assert config.allowed_origins("http://127.0.0.1:5173", True) == ["http://127.0.0.1:5173", "http://localhost:5173"]
    assert config.allowed_origins("http://localhost:5173, http://127.0.0.1:5173", True) == [
        "http://localhost:5173", "http://127.0.0.1:5173"]
    assert config.allowed_origins("https://inspektorati.example", True) == ["https://inspektorati.example"]
    assert config.allowed_origins("http://localhost:5173", False) == ["http://localhost:5173"]
    monkeypatch.delenv("FRONTEND_ORIGIN", raising=False)
    monkeypatch.delenv("APP_ENV", raising=False)
    try:
        with monkeypatch.context() as m:
            m.setattr("dotenv.load_dotenv", lambda *a, **k: None)
            reloaded = importlib.reload(config)
            assert reloaded.FRONTEND_ORIGINS == ["http://localhost:5173", "http://127.0.0.1:5173"]  # never 5174
    finally:
        monkeypatch.undo()
        importlib.reload(config)


def test_a_slow_free_tier_answer_is_waited_for_not_asked_twice():
    """STEP 37: at 30 s a slow Gemini answer (they take 13–25 s, at times more) was cut off and asked again,
    and the abandoned request still counted against the free day. The default and the example are 60 s."""
    import re
    from pathlib import Path

    backend = Path(config.__file__).resolve().parents[2]
    default = re.search(r'getenv\("AI_TIMEOUT_SECONDS", "(\d+)"\)', (backend / "app/core/config.py").read_text(encoding="utf-8"))
    example = re.search(r"^AI_TIMEOUT_SECONDS=(\d+)", (backend / ".env.example").read_text(encoding="utf-8"), re.M)
    assert int(default.group(1)) >= 60 and int(example.group(1)) >= 60
