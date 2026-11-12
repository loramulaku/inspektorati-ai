"""Unit tests: the leave-return rule, email capture and translatable error codes."""

import asyncio
import json
from datetime import date

import pytest

from app.api.routes.pushimet import evaluate_return
from app.core import config
from app.core.errors import ApiError, api_error_handler
from app.services import email


@pytest.mark.parametrize("actual, expected", [
    (date(2026, 11, 10), (True, None)),   # back exactly on the expected day
    (date(2026, 11, 8), (True, None)),    # early
    (date(2026, 11, 12), (False, "Kthim me vonesë: 2 ditë")),
])
def test_return_on_time_or_late(actual, expected):
    assert evaluate_return(date(2026, 11, 10), actual) == expected


def test_late_return_keeps_the_directors_note():
    assert evaluate_return(date(2026, 11, 10), date(2026, 11, 11), "Mungesë e paarsyetuar") == (
        False, "Mungesë e paarsyetuar")


def test_disabled_email_is_captured_not_sent(monkeypatch):
    monkeypatch.setattr(config, "EMAIL_ENABLED", False)
    monkeypatch.setattr(email.smtplib, "SMTP", lambda *a, **k: pytest.fail("must not connect"))
    email.OUTBOX.clear()
    assert email.send("a@example.com", "Lënda", "Teksti") is False
    assert email.OUTBOX == [{"to": "a@example.com", "subject": "Lënda", "body": "Teksti"}]


def test_enabled_email_without_host_is_still_captured(monkeypatch):
    monkeypatch.setattr(config, "EMAIL_ENABLED", True)
    monkeypatch.setattr(config, "SMTP_HOST", "")
    email.OUTBOX.clear()
    email.send("a@example.com", "S", "B")
    assert len(email.OUTBOX) == 1


def test_enabled_email_is_sent_over_smtp(monkeypatch):
    sent = []

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            sent.append(("connect", host, port))

        def starttls(self):
            sent.append("starttls")

        def login(self, user, password):
            sent.append(("login", user))

        def send_message(self, message):
            sent.append(("to", message["To"]))

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    for name, value in (("EMAIL_ENABLED", True), ("SMTP_HOST", "smtp.example.com"), ("SMTP_PORT", 587),
                        ("SMTP_USER", "user"), ("SMTP_PASSWORD", "secret")):
        monkeypatch.setattr(config, name, value)
    monkeypatch.setattr(email.smtplib, "SMTP", FakeSMTP)
    assert email.send("i@example.com", "S", "B") is True
    assert sent == [("connect", "smtp.example.com", 587), "starttls", ("login", "user"), ("to", "i@example.com")]


def test_smtp_failure_never_raises(monkeypatch):
    def broken(*args, **kwargs):
        raise OSError("connection refused")

    monkeypatch.setattr(config, "EMAIL_ENABLED", True)
    monkeypatch.setattr(config, "SMTP_HOST", "smtp.example.com")
    monkeypatch.setattr(email.smtplib, "SMTP", broken)
    assert email.send("i@example.com", "S", "B") is False


def test_api_error_carries_a_code_and_keeps_the_albanian_detail():
    error = ApiError(409, "leave_overlap", "Inspektori ka tashmë një pushim")
    response = asyncio.run(api_error_handler(None, error))
    assert response.status_code == 409
    assert json.loads(response.body) == {"detail": "Inspektori ka tashmë një pushim", "code": "leave_overlap"}


def test_captured_email_is_also_written_to_the_capture_file(monkeypatch, tmp_path):
    capture = tmp_path / "emails.jsonl"
    monkeypatch.setattr(config, "EMAIL_ENABLED", False)
    monkeypatch.setenv("EMAIL_CAPTURE_FILE", str(capture))
    email.send("a@example.com", "Lënda 1", "Teksti 1")
    email.send("b@example.com", "Lënda 2", "Teksti 2")
    lines = [json.loads(line) for line in capture.read_text(encoding="utf-8").splitlines()]
    assert lines == [{"to": "a@example.com", "subject": "Lënda 1", "body": "Teksti 1"},
                     {"to": "b@example.com", "subject": "Lënda 2", "body": "Teksti 2"}]
