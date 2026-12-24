"""STEP 31: the team chat "Biseda e ekipit" — access by role (admin, no login and deactivated users
blocked, their socket closed), the group is every active inspector + director (a new one joins at
once), real-time delivery over the WebSocket and the polling fallback, unread counts, @mentions that
notify, #VU-… case links, pins (director only), attachment rules, the 5-minute edit / delete window
(audited), the "në pushim" badge, history pages and search."""

import json
from datetime import date, datetime, timedelta

import anyio
import pytest
from sqlalchemy import select

from app.core import config
from app.core.security import create_access_token
from app.db.models import Attachment, AuditLog, BisedaMesazh, Kerkese, Njoftim, Pushim
from app.services import biseda as chat

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
PDF = b"%PDF-1.4\n" + b"0" * 64
GIF = b"GIF89a" + b"\x00" * 64

FORM = {"lloji": "ankese", "emri": "Arben", "mbiemri": "Krasniqi", "numri_personal": "1234567890",
        "telefoni": "+383 44 123 456", "lokacioni": "Lagjja e re", "deklarata_pranuar": "true",
        "pershkrimi": "Një firmë ndërtimi i ka lënë materialet në trotuar, njerëzit ecin nëpër rrugë."}


def protocols(token):
    """The chat socket's handshake: the token in Sec-WebSocket-Protocol, never in the URL (STEP 37)."""
    return ["inspektorati", f"bearer.{token}"]


@pytest.fixture
def person(db, make_user, auth_header):
    """A user with a name of its own and their headers: person("drejtor", "Drita", "Gashi")."""

    def make(role="inspektor", emri="Test", mbiemri="Inspektor", aktiv=True):
        user = make_user(role, aktiv=aktiv)
        user.emri, user.mbiemri = emri, mbiemri
        db.commit()
        token = create_access_token(user.id, user.role)
        return user, auth_header(token), token

    return make


@pytest.fixture
def team(person):
    """The director Drita Gashi and the inspectors Agim Berisha and Besa Krasniqi."""
    return {"drita": person("drejtor", "Drita", "Gashi"), "agim": person("inspektor", "Agim", "Berisha"),
            "besa": person("inspektor", "Besa", "Krasniqi")}


def post(client, headers, text="", mentions=None, file=None):
    data = {"teksti": text}
    if mentions is not None:
        data["permendjet"] = json.dumps(mentions)
    files = {"skedari": file} if file else None
    return client.post("/biseda/mesazhet", headers=headers, data=data, files=files)


def receive(socket, timeout=5):
    """The next event of a test socket (its JSON), or ("closed", code); fails instead of hanging."""

    async def next_message():
        with anyio.fail_after(timeout):
            return await socket._send_rx.receive()

    message = socket.portal.call(next_message)
    if message["type"] == "websocket.close":
        return ("closed", message.get("code"))
    return json.loads(message["text"])


def receive_kind(socket, kind):
    """Skip the presence events: the next event of `kind`."""
    while True:
        event = receive(socket)
        if isinstance(event, tuple) or event["lloji"] == kind:
            return event


# --- who may use the chat -------------------------------------------------------------------------

def test_only_active_inspectors_and_directors_may_use_the_chat(client, person, team):
    _, admin, _ = person("admin", "Ada", "Admin")
    _, gone, _ = person("inspektor", "Ish", "Inspektor", aktiv=False)
    for headers, expected in [(team["agim"][1], 200), (team["drita"][1], 200), (admin, 403), ({}, 401), (gone, 401)]:
        assert client.get("/biseda/mesazhet", headers=headers).status_code == expected
        assert client.get("/biseda/statusi", headers=headers).status_code == expected
    assert post(client, admin, "Përshëndetje").status_code == 403
    assert post(client, {}, "Përshëndetje").status_code == 401  # a citizen has no account


def test_the_group_is_every_active_inspector_and_director_and_a_new_one_joins_at_once(client, person, team):
    body = client.get("/biseda/anetaret", headers=team["agim"][1]).json()
    assert body["emri"] == "Drejtoria e Inspekcionit"
    names = [f"{m['emri']} {m['mbiemri']}" for m in body["anetaret"]]
    assert names[0] == "Drita Gashi"  # directors first
    assert set(names) == {"Drita Gashi", "Agim Berisha", "Besa Krasniqi"}
    post(client, team["drita"][1], "Mirë se vini!")

    # a newly registered inspector is in at once (nothing to join) and sees the history
    vesa, headers, _ = person("inspektor", "Vesa", "Hoxha")
    assert [m["teksti"] for m in client.get("/biseda/mesazhet", headers=headers).json()["mesazhet"]] == ["Mirë se vini!"]
    assert "Vesa Hoxha" in [f"{m['emri']} {m['mbiemri']}" for m in
                            client.get("/biseda/anetaret", headers=headers).json()["anetaret"]]

    # deactivated: out at once (not listed, no access)
    admin_headers = person("admin", "Ada", "Admin")[1]
    assert client.post(f"/admin/users/{vesa.id}/deactivate", headers=admin_headers).status_code == 200
    assert client.get("/biseda/mesazhet", headers=headers).status_code == 401
    assert "Vesa Hoxha" not in [f"{m['emri']} {m['mbiemri']}" for m in
                                client.get("/biseda/anetaret", headers=team["agim"][1]).json()["anetaret"]]


def test_the_token_travels_in_the_protocols_never_in_the_url(client, team):
    """STEP 37: a URL is written to the access log and the browser console, so the token is not read from it."""
    _, _, token = team["besa"]
    with client.websocket_connect(f"/biseda/ws?token={token}") as socket:
        assert receive(socket) == ("closed", chat.CLOSE_BAD_TOKEN)
    with client.websocket_connect("/biseda/ws", subprotocols=protocols(token)) as socket:
        assert socket.accepted_subprotocol == "inspektorati"  # the browser requires the answer to pick one
        assert receive(socket)["lloji"] == "prania"


def test_the_socket_refuses_non_members_and_closes_when_a_member_is_deactivated(client, person, team):
    admin, admin_headers, admin_token = person("admin", "Ada", "Admin")
    with client.websocket_connect("/biseda/ws", subprotocols=protocols(admin_token)) as socket:
        assert receive(socket) == ("closed", chat.CLOSE_NOT_ALLOWED)
    with client.websocket_connect("/biseda/ws", subprotocols=protocols('jo-nje-token')) as socket:
        assert receive(socket) == ("closed", chat.CLOSE_BAD_TOKEN)  # the client refreshes and retries

    besa, _, besa_token = team["besa"]
    with client.websocket_connect("/biseda/ws", subprotocols=protocols(besa_token)) as socket:
        assert receive(socket) == {"lloji": "prania", "perdoruesi_id": besa.id, "online": True}
        assert client.post(f"/admin/users/{besa.id}/deactivate", headers=admin_headers).status_code == 200
        assert receive(socket) == ("closed", chat.CLOSE_NOT_ALLOWED)


def test_the_socket_takes_only_pages_from_an_allowed_origin(client, team, monkeypatch):
    """STEP 36: the same origins as CORS (FRONTEND_ORIGIN; in development also on 127.0.0.1): a page from
    elsewhere is closed with 4408 and the client stops; a client without an Origin is judged by its token."""
    monkeypatch.setattr(config, "FRONTEND_ORIGINS", config.allowed_origins("http://localhost:5173", True))
    agim, _, token = team["agim"]
    with client.websocket_connect("/biseda/ws", subprotocols=protocols(token), headers={"origin": "http://localhost:5174"}) as socket:
        assert receive(socket) == ("closed", chat.CLOSE_BAD_ORIGIN)
    with client.websocket_connect("/biseda/ws", subprotocols=protocols(token), headers={"origin": "https://evil.example"}) as socket:
        assert receive(socket) == ("closed", chat.CLOSE_BAD_ORIGIN)
    for origin in ("http://localhost:5173", "http://127.0.0.1:5173"):
        with client.websocket_connect("/biseda/ws", subprotocols=protocols(token), headers={"origin": origin}) as socket:
            assert receive(socket) == {"lloji": "prania", "perdoruesi_id": agim.id, "online": True}
    with client.websocket_connect("/biseda/ws", subprotocols=protocols(token)) as socket:
        assert receive(socket)["lloji"] == "prania"


def test_cors_answers_the_allowed_origins_only(client):
    for origin in config.FRONTEND_ORIGINS:
        response = client.options("/biseda/mesazhet", headers={"Origin": origin, "Access-Control-Request-Method": "POST"})
        assert response.headers.get("access-control-allow-origin") == origin
    response = client.options("/biseda/mesazhet", headers={"Origin": "https://evil.example",
                                                           "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in response.headers


def test_the_socket_closes_when_a_member_becomes_an_admin(client, person, team):
    _, admin_headers, _ = person("admin", "Ada", "Admin")
    agim, _, token = team["agim"]
    with client.websocket_connect("/biseda/ws", subprotocols=protocols(token)) as socket:
        receive_kind(socket, "prania")
        assert client.patch(f"/admin/users/{agim.id}", headers=admin_headers, json={"role": "admin"}).status_code == 200
        assert receive(socket) == ("closed", chat.CLOSE_NOT_ALLOWED)


# --- real time, polling, unread -----------------------------------------------------------------

def test_typing_is_relayed_to_the_others_at_most_every_few_seconds(client, team, monkeypatch):
    """STEP 37: "po shkruan…" — the client sends "shkruan" while its user types; everyone gets
    {"lloji": "shkruan", "perdoruesi_id"} (the typist's own page ignores its own), throttled, never stored."""
    agim, _, agim_token = team["agim"]
    _, _, besa_token = team["besa"]
    clock = {"now": 1000.0}
    monkeypatch.setattr("app.api.routes.biseda.time.monotonic", lambda: clock["now"])
    with client.websocket_connect("/biseda/ws", subprotocols=protocols(besa_token)) as besa:
        receive_kind(besa, "prania")
        with client.websocket_connect("/biseda/ws", subprotocols=protocols(agim_token)) as typist:
            assert receive_kind(besa, "prania")["perdoruesi_id"] == agim.id
            typist.send_text("shkruan")
            assert receive_kind(besa, "shkruan") == {"lloji": "shkruan", "perdoruesi_id": agim.id}
            typist.send_text("shkruan")  # at once again: not relayed
            typist.send_text("ping")
            clock["now"] += chat.TYPING_EVERY_S
            typist.send_text("shkruan")
            assert receive_kind(besa, "shkruan") == {"lloji": "shkruan", "perdoruesi_id": agim.id}
            typist.send_text("<script>alert(1)</script>")  # anything else is ignored
    assert client.get("/biseda/mesazhet", headers=team["besa"][1]).json()["mesazhet"] == []

def test_a_message_reaches_every_open_socket_at_once(client, team):
    agim, agim_headers, agim_token = team["agim"]
    _, _, besa_token = team["besa"]
    with client.websocket_connect("/biseda/ws", subprotocols=protocols(agim_token)) as first, \
            client.websocket_connect("/biseda/ws", subprotocols=protocols(besa_token)) as second:
        assert post(client, agim_headers, "Takim në 10:00").status_code == 201
        for socket in (first, second):
            event = receive_kind(socket, "i_ri")
            assert event["mesazhi"]["teksti"] == "Takim në 10:00"
            assert event["mesazhi"]["autori"] == {"id": agim.id, "emri": "Agim", "mbiemri": "Berisha", "role": "inspektor"}
        online = {m["id"]: m["online"] for m in client.get("/biseda/anetaret", headers=agim_headers).json()["anetaret"]}
        assert online[agim.id] is True and online[team["drita"][0].id] is False


def test_polling_returns_new_and_changed_messages(client, team):
    _, agim, _ = team["agim"]
    _, besa, _ = team["besa"]
    first = post(client, agim, "Mesazhi i parë").json()
    page = client.get("/biseda/mesazhet", headers=besa).json()
    second = post(client, agim, "Mesazhi i dytë").json()
    assert client.patch(f"/biseda/mesazhet/{first['id']}", headers=agim, json={"teksti": "Mesazhi i parë (ndryshuar)"}).status_code == 200
    body = client.get("/biseda/te-reja", headers=besa, params={"pas": first["id"], "ndryshuar_pas": page["koha"]}).json()
    assert [m["id"] for m in body["mesazhet"]] == [second["id"]]
    assert [(m["id"], m["teksti"], m["ndryshuar"]) for m in body["ndryshuar"]] == [
        (first["id"], "Mesazhi i parë (ndryshuar)", True)]
    assert body["pa_lexuar"] == 2


def test_unread_counts_only_the_others_messages_after_the_last_read(client, team):
    _, agim, _ = team["agim"]
    _, besa, _ = team["besa"]
    ids = [post(client, agim, f"Mesazh {n}").json()["id"] for n in range(3)]
    post(client, besa, "Imi")  # one's own message is read
    assert client.get("/biseda/statusi", headers=agim).json() == {"pa_lexuar": 1}
    assert client.get("/biseda/statusi", headers=team["drita"][1]).json() == {"pa_lexuar": 4}
    page = client.get("/biseda/mesazhet", headers=team["drita"][1]).json()
    assert page["lexuar_deri"] == 0  # "Mesazhet e reja" goes before the first message
    assert client.post("/biseda/lexuar", headers=team["drita"][1], json={"id": ids[1]}).json() == {"pa_lexuar": 2}
    assert client.post("/biseda/lexuar", headers=team["drita"][1], json={"id": ids[0]}).json() == {"pa_lexuar": 2}  # never back
    assert client.post("/biseda/lexuar", headers=team["drita"][1], json={"id": 10**9}).json() == {"pa_lexuar": 0}
    assert client.get("/biseda/mesazhet", headers=team["drita"][1]).json()["lexuar_deri"] == max(ids) + 1
    # a deleted message no longer counts
    # (Besa's own message marked everything before it as read)
    assert client.get("/biseda/statusi", headers=besa).json() == {"pa_lexuar": 0}
    extra = post(client, agim, "Gabim").json()
    assert client.get("/biseda/statusi", headers=besa).json() == {"pa_lexuar": 1}
    client.delete(f"/biseda/mesazhet/{extra['id']}", headers=agim)
    assert client.get("/biseda/statusi", headers=besa).json() == {"pa_lexuar": 0}


def test_history_comes_in_pages_from_the_newest(client, team):
    _, agim, _ = team["agim"]
    ids = [post(client, agim, f"Nr {n}").json()["id"] for n in range(35)]
    first = client.get("/biseda/mesazhet", headers=agim).json()
    assert [m["id"] for m in first["mesazhet"]] == ids[5:] and first["ka_me_shume"] is True
    older = client.get("/biseda/mesazhet", headers=agim, params={"para": ids[5]}).json()
    assert [m["id"] for m in older["mesazhet"]] == ids[:5] and older["ka_me_shume"] is False


# --- mentions and case links ----------------------------------------------------------------------

def test_a_mention_notifies_that_person_only(client, db, person, team):
    agim, agim_headers, _ = team["agim"]
    besa = team["besa"][0]
    drita = team["drita"][0]
    admin = person("admin", "Ada", "Admin")[0]
    body = post(client, agim_headers, "@Besa Krasniqi a mund ta shohësh rastin? @Ada Admin",
                mentions=[besa.id, drita.id, admin.id, agim.id]).json()
    # Drita was chosen but is not in the text, Ada is not in the group, Agim is the author
    assert body["permendjet"] == [besa.id]
    db.commit()
    notes = db.scalars(select(Njoftim).where(Njoftim.lloji == "biseda")).all()
    assert [(n.perdoruesi_id, n.kodi, n.parametrat["emri"]) for n in notes] == [(besa.id, "biseda_permendje", "Agim Berisha")]
    shown = client.get("/njoftimet", headers=team["besa"][1]).json()
    assert shown[0]["kodi"] == "biseda_permendje" and shown[0]["parametrat"]["emri"] == "Agim Berisha"

    # an edit that adds a mention notifies only the new person
    client.patch(f"/biseda/mesazhet/{body['id']}", headers=agim_headers,
                 json={"teksti": "@Besa Krasniqi dhe @Drita Gashi, shihni rastin", "permendjet": [drita.id]})
    db.commit()
    assert sorted(n.perdoruesi_id for n in db.scalars(select(Njoftim).where(Njoftim.lloji == "biseda"))) == sorted(
        [besa.id, drita.id])


def test_a_tracking_number_becomes_a_link_to_the_case(client, db, person, team):
    assert client.post("/kerkesa", data=FORM).status_code == 201
    db.commit()
    kerkese = db.scalar(select(Kerkese).order_by(Kerkese.id.desc()))
    short = kerkese.numri_gjurmimit.removeprefix("VU-")
    body = post(client, team["agim"][1], f"Shih #{kerkese.numri_gjurmimit}, #{short} dhe #VU-1999-9999").json()
    assert body["rastet"] == [
        {"teksti": f"#{kerkese.numri_gjurmimit}", "numri": kerkese.numri_gjurmimit, "id": kerkese.id},
        {"teksti": f"#{short}", "numri": kerkese.numri_gjurmimit, "id": kerkese.id},
    ]  # a number that is no case stays text
    # opening it follows the case's own permission: staff may, the admin (not in the chat) may not
    assert client.get(f"/kerkesa/{kerkese.id}", headers=team["agim"][1]).status_code == 200
    assert client.get(f"/kerkesa/{kerkese.id}", headers=person("admin", "Ada", "Admin")[1]).status_code == 403


# --- pins -------------------------------------------------------------------------------------------

def test_only_the_director_pins_announcements(client, db, team):
    message = post(client, team["agim"][1], "Nesër mbledhje e përgjithshme").json()
    assert client.post(f"/biseda/mesazhet/{message['id']}/ngulur", headers=team["agim"][1]).status_code == 403
    body = client.post(f"/biseda/mesazhet/{message['id']}/ngulur", headers=team["drita"][1]).json()
    assert body["ngulur"] is True and body["ngulur_nga"] == "Drita Gashi"
    assert [m["id"] for m in client.get("/biseda/ngulura", headers=team["besa"][1]).json()] == [message["id"]]
    assert client.delete(f"/biseda/mesazhet/{message['id']}/ngulur", headers=team["besa"][1]).status_code == 403
    client.delete(f"/biseda/mesazhet/{message['id']}/ngulur", headers=team["drita"][1])
    assert client.get("/biseda/ngulura", headers=team["besa"][1]).json() == []
    db.commit()
    actions = db.scalars(select(AuditLog.veprimi).where(AuditLog.entiteti == "biseda_mesazh")).all()
    assert actions == ["biseda_ngulur", "biseda_ngulja_hequr"]


# --- attachments --------------------------------------------------------------------------------

def test_attachments_are_jpg_png_or_pdf_within_the_size_limit(client, db, person, team, monkeypatch):
    _, agim, _ = team["agim"]
    photo = post(client, agim, "", file=("foto e rrugës.png", PNG, "image/png"))
    assert photo.status_code == 201, photo.text
    assert photo.json()["skedari"]["emri"] == "foto e rrugës.png" and photo.json()["skedari"]["lloji"] == "foto"
    assert post(client, agim, "Procesverbali", file=("pv.pdf", PDF, "application/pdf")).status_code == 201
    wrong = post(client, agim, "", file=("animacion.png", GIF, "image/png"))  # the content decides, not the name
    assert wrong.status_code == 422 and wrong.json()["code"] == "file_type_invalid"
    assert post(client, agim, "").json()["code"] == "chat_empty"

    monkeypatch.setattr(config, "BISEDA_MAX_MB", 0.00005)  # ≈ 52 bytes
    big = post(client, agim, "", file=("e madhe.png", PNG, "image/png"))
    assert big.status_code == 422 and big.json()["code"] == "chat_file_too_big"

    # the file is for the group: a member downloads it, the admin does not
    file_id = photo.json()["skedari"]["id"]
    assert client.get(f"/attachments/{file_id}/download", headers=team["besa"][1]).status_code == 200
    assert client.get(f"/attachments/{file_id}/download", headers=person("admin", "Ada", "Admin")[1]).status_code == 403


# --- the 5-minute window ------------------------------------------------------------------------

def age(db, message_id, minutes):
    db.commit()
    db.get(BisedaMesazh, message_id).created_at = datetime.now() - timedelta(minutes=minutes)
    db.commit()


def test_own_messages_can_be_edited_and_deleted_for_five_minutes(client, db, team):
    _, agim, _ = team["agim"]
    message = post(client, agim, "Takim në 9", file=("foto.png", PNG, "image/png")).json()
    assert client.patch(f"/biseda/mesazhet/{message['id']}", headers=team["besa"][1],
                        json={"teksti": "x"}).json()["code"] == "chat_not_author"
    edited = client.patch(f"/biseda/mesazhet/{message['id']}", headers=agim, json={"teksti": "Takim në 10"}).json()
    assert edited["teksti"] == "Takim në 10" and edited["ndryshuar"] is True

    path = config.UPLOAD_DIR / db.get(Attachment, message["skedari"]["id"]).path
    assert path.is_file()
    deleted = client.delete(f"/biseda/mesazhet/{message['id']}", headers=agim).json()
    assert (deleted["fshire"], deleted["teksti"], deleted["skedari"]) == (True, None, None)
    assert not path.exists()  # the file goes too
    assert client.patch(f"/biseda/mesazhet/{message['id']}", headers=agim, json={"teksti": "y"}).json()["code"] == "chat_message_deleted"
    shown = client.get("/biseda/mesazhet", headers=team["besa"][1]).json()["mesazhet"]
    assert [(m["id"], m["fshire"], m["teksti"]) for m in shown] == [(message["id"], True, None)]  # "Mesazhi u fshi"

    db.commit()
    audit = db.scalars(select(AuditLog).where(AuditLog.entiteti == "biseda_mesazh").order_by(AuditLog.id)).all()
    assert [(a.veprimi, a.vlera_vjeter) for a in audit] == [
        ("biseda_ndryshuar", {"teksti": "Takim në 9"}), ("biseda_fshire", {"teksti": "Takim në 10", "skedari": "foto.png"})]


def test_after_five_minutes_a_message_stays_as_it_is(client, db, team):
    _, agim, _ = team["agim"]
    message = post(client, agim, "Raporti u dorëzua").json()
    age(db, message["id"], 4)
    assert client.patch(f"/biseda/mesazhet/{message['id']}", headers=agim, json={"teksti": "Raporti u dorëzua sot"}).status_code == 200
    age(db, message["id"], 6)
    for response in (client.patch(f"/biseda/mesazhet/{message['id']}", headers=agim, json={"teksti": "x"}),
                     client.delete(f"/biseda/mesazhet/{message['id']}", headers=agim)):
        assert response.status_code == 409 and response.json()["code"] == "chat_edit_window"


# --- leave, search ------------------------------------------------------------------------------

def test_an_inspector_on_leave_today_has_the_leave_badge(client, db, team):
    besa, agim = team["besa"][0], team["agim"][0]
    db.add(Pushim(inspektori_id=besa.id, lloji="vjetor", data_fillimit=date.today() - timedelta(days=1),
                  data_parashikuar_kthimit=date.today() + timedelta(days=3)))
    db.add(Pushim(inspektori_id=agim.id, lloji="vjetor", data_fillimit=date.today() - timedelta(days=9),
                  data_parashikuar_kthimit=date.today() - timedelta(days=2), data_reale_kthimit=date.today() - timedelta(days=2)))
    db.commit()
    members = {m["id"]: m["ne_pushim"] for m in client.get("/biseda/anetaret", headers=team["drita"][1]).json()["anetaret"]}
    assert members == {besa.id: True, agim.id: False, team["drita"][0].id: False}


def test_search_finds_messages_case_and_accents_ignored(client, team):
    _, agim, _ = team["agim"]
    post(client, agim, "Kontrolli në Tregun e Gjelbër")
    post(client, agim, "Asgjë tjetër")
    gone = post(client, agim, "Tregu u mbyll").json()
    client.delete(f"/biseda/mesazhet/{gone['id']}", headers=agim)
    assert [m["teksti"] for m in client.get("/biseda/kerko", headers=team["besa"][1], params={"q": "gjelber"}).json()] == [
        "Kontrolli në Tregun e Gjelbër"]
    assert [m["teksti"] for m in client.get("/biseda/kerko", headers=team["besa"][1], params={"q": "TREG"}).json()] == [
        "Kontrolli në Tregun e Gjelbër"]  # a deleted message is not found
    assert client.get("/biseda/kerko", headers=team["besa"][1], params={"q": "%"}).json() == []
