"""Security checks (STEP 37, phase 7) that the other suites did not cover yet.

- SQL injection: every free-text filter and search takes the classic payloads as plain text — a normal
  answer (or a 4xx for a malformed value), never a 500, never more rows than the honest query, and the
  tables are still there afterwards. (All queries go through SQLAlchemy with bound parameters; this checks
  that nothing builds SQL from text.)
- The login with an injected e-mail is just a wrong login.
- Stored XSS: a complaint full of HTML comes back unchanged inside JSON (application/json, never HTML), and
  the frontend never puts text into innerHTML / dangerouslySetInnerHTML (a static scan of frontend/src).
- Uploads: an 11 MB file and a renamed executable are refused on the public form; a file name with "../" is
  never used as a path (stored under a random name inside UPLOAD_DIR), and a stored path tampered to point
  outside UPLOAD_DIR is never served.
- CORS: an unknown origin gets no Access-Control-Allow-Origin.
"""

import re
from pathlib import Path

import pytest
from sqlalchemy import inspect

from app.db.session import engine
from helpers import PASSWORD
from test_kerkesa import VALID, submit

FRONTEND_SRC = Path(__file__).resolve().parents[2] / "frontend" / "src"
PAYLOADS = ["' OR '1'='1", "1; DROP TABLE kerkesat; --", "\" OR 1=1 --", "%' OR '%'='", "') UNION SELECT password_hash FROM perdoruesit --",
            "\\'; SELECT SLEEP(5); --"]


@pytest.fixture
def tokens(make_user, login):
    people = {role: make_user(role) for role in ("admin", "drejtor", "inspektor")}
    return {role: {"Authorization": f"Bearer {login(user.email)['access_token']}"} for role, user in people.items()}


def test_injected_text_in_filters_and_searches_is_only_text(client, tokens):
    submit(client)  # one real complaint, so an injection that "worked" would show more than the honest answer
    tables_before = set(inspect(engine).get_table_names())
    probes = [
        ("admin", "/admin/audit", "entiteti"), ("admin", "/admin/audit", "veprimi"),
        ("inspektor", "/biseda/kerko", "q"),
        ("drejtor", "/kerkesa", "status"),
        ("drejtor", "/harta/rastet", "nenkategoria"), ("drejtor", "/harta/rastet", "statusi"),
        ("drejtor", "/harta/rastet", "vendbanimi"), ("drejtor", "/harta/rastet", "periudha"),
    ]
    for role, path, name in probes:
        honest = client.get(path, headers=tokens[role], params={name: "asgje-e-tille"})
        for payload in PAYLOADS:
            response = client.get(path, headers=tokens[role], params={name: payload})
            assert response.status_code < 500, (path, name, payload, response.text[:300])
            if response.status_code == 200 and honest.status_code == 200:
                assert len(response.text) <= len(honest.text) + 200, (path, name, payload)  # no extra rows
    for payload in PAYLOADS:  # the case number and the tracking code are path parameters
        assert client.get(f"/kerkesa/gjurmo/{payload}").status_code in (404, 422)
    assert set(inspect(engine).get_table_names()) == tables_before


def test_an_injected_email_is_only_a_wrong_login(client, make_user):
    make_user("admin")
    for payload in ("' OR '1'='1' --", "admin1@example.com' --", "\" OR \"\"=\""):
        response = client.post("/auth/login", json={"email": payload, "password": PASSWORD})
        assert response.status_code in (401, 422), response.text
        assert "access_token" not in response.text


def test_html_in_a_complaint_comes_back_as_text_in_json(client, tokens):
    evil = '<script>alert(1)</script><img src=x onerror="alert(2)"> Trotuari i zënë'
    created = submit(client, pershkrimi=evil, lokacioni='<b onmouseover="x()">Rruga</b>')
    assert created.status_code == 201, created.text
    numri = created.json()["numri_gjurmimit"]
    tracked = client.get(f"/kerkesa/gjurmo/{numri}")
    assert tracked.headers["content-type"].startswith("application/json")
    listing = client.get("/kerkesa", headers=tokens["drejtor"])
    assert listing.headers["content-type"].startswith("application/json")
    case = next(k for k in listing.json() if k["numri_gjurmimit"] == numri)
    detail = client.get(f"/kerkesa/{case['id']}", headers=tokens["drejtor"])
    assert detail.headers["content-type"].startswith("application/json")
    assert evil in detail.json()["teksti_origjinal"]  # stored and returned unchanged: React prints it as text


def test_the_frontend_never_puts_text_into_raw_html():
    """innerHTML / dangerouslySetInnerHTML only with constant SVG markup or a number."""
    allowed = re.compile(r"innerHTML = (komunaSvg\(\)|komunaIconSvg\([^)]*\)|'<svg [^']*'|`\$\{svg\}<span>\$\{Number\([^)]*\)\}</span>`)")
    found = []
    for file in FRONTEND_SRC.rglob("*.js*"):
        if ".test." in file.name:
            continue
        for number, line in enumerate(file.read_text(encoding="utf-8").splitlines(), 1):
            if "dangerouslySetInnerHTML" in line or ("innerHTML" in line and not allowed.search(line)):
                found.append(f"{file.relative_to(FRONTEND_SRC)}:{number}: {line.strip()[:120]}")
    assert found == []


def test_an_oversized_file_and_a_renamed_program_are_refused(client):
    big = submit(client, files=[("leja.pdf", b"%PDF-1.4\n" + b"0" * (10 * 1024 * 1024 + 1), "application/pdf")])
    assert big.status_code == 422, big.text[:300]
    program = submit(client, files=[("foto.jpg", b"MZ\x90\x00" + b"\x00" * 200, "image/jpeg")])
    assert program.status_code == 422, program.text[:300]
    assert VALID["emri"] not in big.text + program.text  # the refusal does not echo the citizen's data


def test_a_file_name_never_becomes_a_path(client, db, make_user, login):
    from io import BytesIO

    from PIL import Image
    from sqlalchemy import select

    from app.core import config
    from app.db.models import Attachment, Kerkese

    image = BytesIO()
    Image.new("RGB", (8, 8), (200, 30, 30)).save(image, "JPEG")
    response = submit(client, files=[("../../../../evil.jpg", image.getvalue(), "image/jpeg")])
    assert response.status_code == 201, response.text[:300]
    db.commit()
    stored = db.scalar(select(Attachment).order_by(Attachment.id.desc()))
    assert ".." not in stored.path and "evil" not in stored.path
    assert (config.UPLOAD_DIR / stored.path).resolve().is_relative_to(config.UPLOAD_DIR.resolve())

    # a stored path pointing outside UPLOAD_DIR (tampered in the database) is never served
    director = make_user("drejtor")
    headers = {"Authorization": f"Bearer {login(director.email)['access_token']}"}
    stored.path = "../../../../Windows/win.ini"
    db.commit()
    kerkesa_id = db.scalar(select(Kerkese.id).order_by(Kerkese.id.desc()))
    assert stored.kerkesa_id == kerkesa_id
    answer = client.get(f"/attachments/{stored.id}/download", headers=headers)
    assert answer.status_code == 404, answer.text[:200]


def test_an_unknown_origin_is_not_allowed(client):
    response = client.get("/kerkesa/gjurmo/VU-2026-0001", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in {k.lower() for k in response.headers}
    preflight = client.options("/auth/login", headers={"Origin": "https://evil.example",
                                                      "Access-Control-Request-Method": "POST"})
    assert preflight.headers.get("access-control-allow-origin") != "https://evil.example"
