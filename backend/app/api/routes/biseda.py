"""The team chat "Biseda e ekipit" (STEP 31): active inspectors and directors only (admin 403, no
login / deactivated 401). REST for history, sending and changes; a WebSocket for real time
(app/services/biseda.py); the client polls /biseda/te-reja when its socket is down."""

import asyncio
import time
from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.core import config
from app.core.security import ACCESS, decode_token
from app.db.models import Perdorues
from app.db.session import SessionLocal, get_db
from app.services import biseda as chat

router = APIRouter(prefix="/biseda", tags=["biseda"])

member = require_role(*chat.MEMBER_ROLES)
director = require_role("drejtor")


class EditIn(BaseModel):
    teksti: str = Field(default="", max_length=chat.MAX_TEXT + 1000)
    permendjet: list[int] = []


class ReadIn(BaseModel):
    id: int


@router.get("/mesazhet")
def messages(para: int | None = None, limit: int = chat.PAGE, db: Session = Depends(get_db),
             user: Perdorues = Depends(member)):
    """A page of history, oldest first: the newest page, or the one before message `para`."""
    return chat.history(db, user, para, limit)


@router.get("/te-reja")
def updates(pas: int = 0, ndryshuar_pas: datetime | None = None, db: Session = Depends(get_db),
            user: Perdorues = Depends(member)):
    """Polling (the socket is down): new messages after `pas` and the ones changed since `ndryshuar_pas`."""
    return chat.updates(db, user, pas, ndryshuar_pas)


@router.post("/mesazhet", status_code=201)
def send(teksti: str = Form(default=""), permendjet: str = Form(default=""), skedari: UploadFile | None = File(default=None),
         db: Session = Depends(get_db), user: Perdorues = Depends(member)):
    return chat.send(db, user, teksti, chat.parse_mentions(permendjet), skedari)


@router.patch("/mesazhet/{mesazh_id}")
def edit(mesazh_id: int, data: EditIn, db: Session = Depends(get_db), user: Perdorues = Depends(member)):
    return chat.edit(db, user, mesazh_id, data.teksti, data.permendjet)


@router.delete("/mesazhet/{mesazh_id}")
def delete(mesazh_id: int, db: Session = Depends(get_db), user: Perdorues = Depends(member)):
    return chat.delete(db, user, mesazh_id)


@router.post("/mesazhet/{mesazh_id}/ngulur")
def pin(mesazh_id: int, db: Session = Depends(get_db), user: Perdorues = Depends(director)):
    return chat.set_pinned(db, user, mesazh_id, True)


@router.delete("/mesazhet/{mesazh_id}/ngulur")
def unpin(mesazh_id: int, db: Session = Depends(get_db), user: Perdorues = Depends(director)):
    return chat.set_pinned(db, user, mesazh_id, False)


@router.get("/ngulura")
def pinned(db: Session = Depends(get_db), user: Perdorues = Depends(member)):
    return chat.pinned(db)


@router.get("/kerko")
def search(q: str = Query(default="", max_length=200), db: Session = Depends(get_db), user: Perdorues = Depends(member)):
    return chat.search(db, q)


@router.post("/lexuar")
def read(data: ReadIn, db: Session = Depends(get_db), user: Perdorues = Depends(member)):
    return chat.mark_read(db, user, data.id)


@router.get("/statusi")
def state(db: Session = Depends(get_db), user: Perdorues = Depends(member)):
    """The sidebar badge: how many messages this person has not read."""
    return {"pa_lexuar": chat.unread_count(db, user)}


@router.get("/anetaret")
def group(db: Session = Depends(get_db), user: Perdorues = Depends(member)):
    """The group: its name, the members (online, "në pushim") and the file size limit."""
    return {"emri": chat.GROUP_NAME, "anetaret": chat.members(db), "max_mb": config.BISEDA_MAX_MB,
            "afati_minuta": int(chat.EDIT_WINDOW.total_seconds() // 60)}


def _socket_user(token):
    """(user id, None) for a member's access token; else (None, the close code)."""
    payload = decode_token(token or "", ACCESS)
    if payload is None:
        return None, chat.CLOSE_BAD_TOKEN
    with SessionLocal() as db:
        user = db.get(Perdorues, int(payload["sub"]))
        return (user.id, None) if chat.is_member(user) else (None, chat.CLOSE_NOT_ALLOWED)


PROTOCOL = "inspektorati"
BEARER = "bearer."


def socket_token(websocket):
    """The access token from the handshake's Sec-WebSocket-Protocol: ["inspektorati", "bearer.<token>"]
    (STEP 37). Never in the URL: a URL ends up in the server's access log and the browser's console."""
    for offered in websocket.scope.get("subprotocols") or []:
        if offered.startswith(BEARER):
            return offered[len(BEARER):]
    return ""


@router.websocket("/ws")
async def socket(websocket: WebSocket):
    """Real time: events {"lloji": "i_ri" | "ndryshuar" | "fshire" | "ngulur" | "prania" | "shkruan", …}.
    The client sends "ping" (keep-alive) and "shkruan" while its user types (STEP 37): relayed to everyone as
    {"lloji": "shkruan", "perdoruesi_id"} at most once every TYPING_EVERY_S seconds per socket, never stored.
    A bad / expired token: closed with 4401 (the client refreshes it); not a member: 4403 (it stops).
    A browser page from an address that is not allowed (the same list as CORS, FRONTEND_ORIGIN): 4408.
    Clients that send no Origin (not a browser) are judged by their token alone.
    The token comes in the subprotocols (socket_token); the answer picks "inspektorati" (a browser that
    offered protocols drops a handshake that picks none)."""
    chosen = PROTOCOL if PROTOCOL in (websocket.scope.get("subprotocols") or []) else None
    origin = (websocket.headers.get("origin") or "").rstrip("/")
    if origin and origin not in config.FRONTEND_ORIGINS:
        await websocket.accept(subprotocol=chosen)
        await websocket.close(code=chat.CLOSE_BAD_ORIGIN)
        return
    user_id, refusal = await run_in_threadpool(_socket_user, socket_token(websocket))
    await websocket.accept(subprotocol=chosen)
    if refusal:
        await websocket.close(code=refusal)
        return
    queue, loop = chat.new_queue()
    if chat.hub.add(user_id, queue, loop):
        chat.hub.publish({"lloji": "prania", "perdoruesi_id": user_id, "online": True})
    sender = asyncio.create_task(chat.pump(websocket, queue))
    typed = 0.0
    try:
        while True:
            text = await websocket.receive_text()  # "ping", or "shkruan"; anything else is ignored
            if text == "shkruan" and time.monotonic() - typed >= chat.TYPING_EVERY_S:
                typed = time.monotonic()
                chat.hub.publish({"lloji": "shkruan", "perdoruesi_id": user_id})
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        sender.cancel()
        if chat.hub.remove(user_id, queue) and user_id not in chat.hub.online_ids():
            chat.hub.publish({"lloji": "prania", "perdoruesi_id": user_id, "online": False})
