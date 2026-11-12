"""Outgoing email (the inspector is emailed when a case is assigned to them).

EMAIL_ENABLED=true + SMTP_* in backend/.env sends real mail (STARTTLS on port
587, SSL on 465). Otherwise (the default, and always in tests) nothing is
sent: the message is kept in OUTBOX and logged, so it can be checked.
EMAIL_CAPTURE_FILE (set only by the browser tests' server) also appends each
captured message to that file as one JSON line, so a test in another process
can read it.
A sending error is logged and never breaks the action that triggered it.
"""

import json
import logging
import os
import smtplib
from email.message import EmailMessage

from app.core import config

log = logging.getLogger(__name__)

OUTBOX = []  # messages captured while sending is disabled (newest last)


def send(to, subject, body):
    """Send (or capture) one email. Returns True if it was handed to the SMTP server."""
    message = EmailMessage()
    message["From"] = config.SMTP_FROM
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)

    if not (config.EMAIL_ENABLED and config.SMTP_HOST):
        captured = {"to": to, "subject": subject, "body": body}
        OUTBOX.append(captured)
        capture_file = os.getenv("EMAIL_CAPTURE_FILE")
        if capture_file:
            with open(capture_file, "a", encoding="utf-8") as out:
                out.write(json.dumps(captured, ensure_ascii=False) + "\n")
        log.info("Email not sent (EMAIL_ENABLED=false), captured for %s: %s", to, subject)
        return False
    try:
        if config.SMTP_PORT == 465:
            server = smtplib.SMTP_SSL(config.SMTP_HOST, config.SMTP_PORT, timeout=15)
        else:
            server = smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=15)
            server.starttls()
        with server:
            if config.SMTP_USER:
                server.login(config.SMTP_USER, config.SMTP_PASSWORD)
            server.send_message(message)
        return True
    except (smtplib.SMTPException, OSError) as error:
        log.warning("Email to %s failed: %s", to, error)
        return False
