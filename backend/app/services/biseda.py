"""The team chat "Biseda e ekipit" (STEP 31) — no AI.

One group, "Drejtoria e Inspekcionit": every ACTIVE inspector and director. Membership is not stored,
so a newly registered inspector is in at once and a deactivated one (or one who is no longer an
inspector / director) is out at once: every request checks it, and their open sockets are closed.
Admins and citizens have no access.

- Messages are stored (biseda_mesazhet) and pushed in real time over a WebSocket (the Hub below, in
  this process); a client whose socket is down polls updates() instead.
- biseda_lexuar keeps the last message each person read: the unread count in the sidebar and the
  "Mesazhet e reja" separator.
- "#VU-2026-0007" (also "#2026-0007") becomes a link to that case; opening it follows the case page's
  own permission. "@Emri Mbiemri" mentions (chosen from the autocomplete) notify that person.
- The author may edit or delete a message within 5 minutes (a deleted one shows "Mesazhi u fshi");
  the director may pin announcements on top. Edit / delete / pin / unpin are audited.
- One attachment per message: JPG / PNG / PDF, checked by content, at most BISEDA_MAX_MB.
"""

import asyncio
import json
import logging
import re
import threading
import time
from datetime import datetime, timedelta
from pathlib import PurePath

from fastapi import status
from sqlalchemy import case, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import config
from app.core.errors import ApiError
from app.db.models import Attachment, AuditLog, BisedaLexuar, BisedaMesazh, Kerkese, Njoftim, Perdorues
from app.services import skedaret
from app.services.assignment import on_leave_today
from app.services.kerkesa import normalize_tracking_number

log = logging.getLogger(__name__)

GROUP_NAME = "Drejtoria e Inspekcionit"
MEMBER_ROLES = ("inspektor", "drejtor")
EDIT_WINDOW = timedelta(minutes=5)
PAGE = 30
MAX_PAGE = 100
MAX_TEXT = 4000
MAX_UPDATES = 200
SEARCH_LIMIT = 50
ONLINE_AFTER_POLL_SECONDS = 60  # a polling client counts as online this long after its last poll
FOLDER = "biseda"
# "#VU-2026-0007" or "#2026-0007"
CASE_LINK = re.compile(r"#((?:VU-)?\d{4}-\d{4,})(?!\d)", re.IGNORECASE)

NOT_FOUND = "Mesazhi nuk u gjet"
NOT_AUTHOR = "Mund të ndryshoni ose fshini vetëm mesazhet tuaja"
TOO_LATE = "Mesazhi mund të ndryshohet ose fshihet vetëm brenda 5 minutave"
DELETED = "Mesazhi është fshirë"
EMPTY = "Shkruani një mesazh ose bashkëngjitni një skedar"
TOO_LONG = f"Mesazhi mund të ketë deri në {MAX_TEXT} shenja"
MENTION_TEXT = "{emri} ju përmendi në bisedën e ekipit"


def now():
    return datetime.now()


def max_file_bytes():
    return int(config.BISEDA_MAX_MB * 1024 * 1024)


# --- who is in the group -------------------------------------------------------------------------

def is_member(user):
    return user is not None and bool(user.aktiv) and user.role in MEMBER_ROLES


def members(db: Session):
    """Every active director and inspector (directors first), with online and "në pushim"."""
    rows = db.scalars(select(Perdorues).where(Perdorues.aktiv.is_(True), Perdorues.role.in_(MEMBER_ROLES))
                      .order_by(case((Perdorues.role == "drejtor", 0), else_=1), Perdorues.emri,
                                Perdorues.mbiemri)).all()
    on_leave = set(db.scalars(on_leave_today()))
    online = hub.online_ids()
    return [{"id": u.id, "emri": u.emri, "mbiemri": u.mbiemri, "role": u.role, "online": u.id in online,
             "ne_pushim": u.id in on_leave} for u in rows]


def _full_name(user):
    return f"{user.emri} {user.mbiemri}".strip() if user else ""


# --- reading -------------------------------------------------------------------------------------

def case_number(raw):
    """"VU-2026-0007" / "2026-0007" → "VU-2026-0007" (None if it is not a tracking number)."""
    text = raw.upper()
    return normalize_tracking_number(text if text.startswith("VU-") else f"VU-{text}")


def serialize(db: Session, messages):
    """The messages as the client shows them (authors, file, case links, flags)."""
    if not messages:
        return []
    people_ids = {m.autori_id for m in messages} | {m.ngulur_nga for m in messages if m.ngulur_nga}
    people = {p.id: p for p in db.scalars(select(Perdorues).where(Perdorues.id.in_(people_ids)))}
    file_ids = {m.attachment_id for m in messages if m.attachment_id and not m.fshire_at}
    files = {a.id: a for a in db.scalars(select(Attachment).where(Attachment.id.in_(file_ids)))} if file_ids else {}
    numbers = {case_number(raw) for m in messages if m.teksti and not m.fshire_at for raw in CASE_LINK.findall(m.teksti)}
    numbers.discard(None)
    cases = dict(db.execute(select(Kerkese.numri_gjurmimit, Kerkese.id)
                            .where(Kerkese.numri_gjurmimit.in_(numbers))).all()) if numbers else {}
    result = []
    for m in messages:
        deleted = m.fshire_at is not None
        author = people.get(m.autori_id)
        links = []
        if not deleted and m.teksti:
            for match in CASE_LINK.finditer(m.teksti):
                numri = case_number(match.group(1))
                if numri in cases:
                    links.append({"teksti": match.group(0), "numri": numri, "id": cases[numri]})
        attachment = files.get(m.attachment_id) if not deleted else None
        result.append({
            "id": m.id,
            "autori": {"id": m.autori_id, "emri": author.emri if author else "", "mbiemri": author.mbiemri if author else "",
                       "role": author.role if author else None},
            "teksti": None if deleted else m.teksti,
            "skedari": {"id": attachment.id, "emri": m.skedari_emri, "lloji": attachment.lloji} if attachment else None,
            "permendjet": [] if deleted else (m.permendjet or []),
            "rastet": links,
            "ndryshuar": m.ndryshuar_at is not None and not deleted,
            "fshire": deleted,
            "ngulur": m.ngulur_at is not None,
            "ngulur_nga": _full_name(people.get(m.ngulur_nga)) or None,
            "ngulur_at": m.ngulur_at.isoformat() if m.ngulur_at else None,
            "created_at": m.created_at.isoformat(),
            "ndryshohet_deri": (m.created_at + EDIT_WINDOW).isoformat(),
        })
    return result


def last_read(db: Session, user):
    row = db.get(BisedaLexuar, user.id)
    return row.mesazhi_fundit_id if row else 0


def unread_count(db: Session, user):
    """Messages of the others after the last one this person read (deleted ones do not count)."""
    return db.scalar(select(func.count()).select_from(BisedaMesazh).where(
        BisedaMesazh.id > last_read(db, user), BisedaMesazh.autori_id != user.id,
        BisedaMesazh.fshire_at.is_(None))) or 0


def history(db: Session, user, before=None, limit=PAGE):
    """A page of messages older than `before` (the newest page without it), oldest first."""
    limit = max(1, min(int(limit or PAGE), MAX_PAGE))
    query = select(BisedaMesazh).order_by(BisedaMesazh.id.desc()).limit(limit + 1)
    if before:
        query = query.where(BisedaMesazh.id < before)
    rows = list(db.scalars(query))
    more = len(rows) > limit
    return {"mesazhet": serialize(db, rows[:limit][::-1]), "ka_me_shume": more,
            "lexuar_deri": last_read(db, user), "koha": now().isoformat()}


def updates(db: Session, user, after_id=0, since=None):
    """The polling fallback: messages after `after_id`, and earlier ones edited / deleted / pinned
    since `since` (the "koha" of the previous answer)."""
    hub.seen(user.id)
    new = list(db.scalars(select(BisedaMesazh).where(BisedaMesazh.id > (after_id or 0))
                          .order_by(BisedaMesazh.id).limit(MAX_UPDATES)))
    changed = []
    if since is not None:
        changed = list(db.scalars(select(BisedaMesazh).where(
            BisedaMesazh.id <= (after_id or 0), BisedaMesazh.perditesuar_at > since).order_by(BisedaMesazh.id)))
    return {"mesazhet": serialize(db, new), "ndryshuar": serialize(db, changed), "koha": now().isoformat(),
            "pa_lexuar": unread_count(db, user)}


def pinned(db: Session):
    rows = db.scalars(select(BisedaMesazh).where(BisedaMesazh.ngulur_at.is_not(None), BisedaMesazh.fshire_at.is_(None))
                      .order_by(BisedaMesazh.ngulur_at.desc())).all()
    return serialize(db, rows)


def search(db: Session, text):
    """Messages whose text (or file name) contains `text` (case and accents ignored), newest first."""
    text = (text or "").strip()
    if len(text) < 2:
        return []
    pattern = "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    rows = db.scalars(select(BisedaMesazh).where(
        BisedaMesazh.fshire_at.is_(None),
        or_(BisedaMesazh.teksti.like(pattern, escape="\\"), BisedaMesazh.skedari_emri.like(pattern, escape="\\")),
    ).order_by(BisedaMesazh.id.desc()).limit(SEARCH_LIMIT)).all()
    return serialize(db, rows)


def mark_read(db: Session, user, message_id):
    """The person has read up to `message_id` (never backwards, never past the last message)."""
    latest = db.scalar(select(func.max(BisedaMesazh.id))) or 0
    target = max(0, min(int(message_id or 0), latest))
    for _ in range(2):
        row = db.get(BisedaLexuar, user.id)
        if row is None:
            db.add(BisedaLexuar(perdoruesi_id=user.id, mesazhi_fundit_id=target))
        elif target > row.mesazhi_fundit_id:
            row.mesazhi_fundit_id = target
        try:
            db.commit()
            break
        except IntegrityError:  # another tab of the same person at the same moment
            db.rollback()
    return {"pa_lexuar": unread_count(db, user)}


# --- writing -------------------------------------------------------------------------------------

def parse_mentions(value):
    """The ids the client sent (a JSON list or "1,2"); anything else is ignored."""
    if value is None or value == "":
        return []
    if isinstance(value, (list, tuple)):
        items = value
    else:
        try:
            items = json.loads(value)
        except ValueError:
            items = str(value).split(",")
        if not isinstance(items, list):
            items = [items]
    ids = []
    for item in items:
        try:
            ids.append(int(item))
        except (TypeError, ValueError):
            continue
    return list(dict.fromkeys(ids))


def valid_mentions(db: Session, author, text, ids):
    """Kept only when the person is a member, is not the author and "@Emri Mbiemri" is in the text."""
    if not ids or not text:
        return []
    lowered = text.lower()
    people = db.scalars(select(Perdorues).where(Perdorues.id.in_(ids))).all()
    found = {p.id for p in people if is_member(p) and p.id != author.id and f"@{_full_name(p)}".lower() in lowered}
    return [i for i in ids if i in found]


def _notify_mentions(db, author, message, ids):
    for person_id in ids:
        db.add(Njoftim(perdoruesi_id=person_id, kerkesa_id=None, lloji="biseda", kodi="biseda_permendje",
                       teksti=MENTION_TEXT.format(emri=_full_name(author))[:255],
                       parametrat={"emri": _full_name(author), "mesazhi_id": message.id}))


def _audit(db, user, veprimi, message, old=None, new=None):
    db.add(AuditLog(perdoruesi_id=user.id, veprimi=veprimi, entiteti="biseda_mesazh", entitet_id=message.id,
                    vlera_vjeter=old, vlera_re=new, eshte_ai=False))


def _clean_text(text):
    text = (text or "").strip()
    if len(text) > MAX_TEXT:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "chat_too_long", TOO_LONG)
    return text or None


def _file_size(upload):
    handle = upload.file
    handle.seek(0, 2)
    size = handle.tell()
    handle.seek(0)
    return size


def send(db: Session, user, text, mention_ids=None, upload=None):
    text = _clean_text(text)
    has_file = skedaret.has_file(upload)
    if not text and not has_file:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "chat_empty", EMPTY)
    attachment, name = None, None
    if has_file:
        if _file_size(upload) > max_file_bytes():
            raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "chat_file_too_big",
                           f"Skedari është më i madh se {config.BISEDA_MAX_MB:g} MB", extra={"max_mb": config.BISEDA_MAX_MB})
        attachment = skedaret.save_file(db, upload, user, FOLDER, "chat_empty", EMPTY, max_bytes=max_file_bytes())
        name = (PurePath((upload.filename or "").replace("\\", "/")).name or f"skedar.{attachment.path.rsplit('.', 1)[-1]}")[:255]
    mentions = valid_mentions(db, user, text, mention_ids or [])
    message = BisedaMesazh(autori_id=user.id, teksti=text, attachment_id=attachment.id if attachment else None,
                           skedari_emri=name, permendjet=mentions or None, created_at=now())
    db.add(message)
    db.flush()
    _notify_mentions(db, user, message, mentions)
    row = db.get(BisedaLexuar, user.id)  # one's own message is read
    if row is None:
        db.add(BisedaLexuar(perdoruesi_id=user.id, mesazhi_fundit_id=message.id))
    else:
        row.mesazhi_fundit_id = max(row.mesazhi_fundit_id, message.id)
    db.commit()
    db.refresh(message)
    data = serialize(db, [message])[0]
    hub.publish({"lloji": "i_ri", "mesazhi": data})
    return data


def _get(db, message_id):
    message = db.get(BisedaMesazh, message_id)
    if message is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "chat_message_not_found", NOT_FOUND)
    return message


def _own_and_recent(db, user, message_id):
    message = _get(db, message_id)
    if message.autori_id != user.id:
        raise ApiError(status.HTTP_403_FORBIDDEN, "chat_not_author", NOT_AUTHOR)
    if message.fshire_at is not None:
        raise ApiError(status.HTTP_409_CONFLICT, "chat_message_deleted", DELETED)
    if now() - message.created_at > EDIT_WINDOW:
        raise ApiError(status.HTTP_409_CONFLICT, "chat_edit_window", TOO_LATE)
    return message


def _changed(db, message, event):
    db.commit()
    db.refresh(message)
    data = serialize(db, [message])[0]
    hub.publish({"lloji": event, "mesazhi": data})
    return data


def edit(db: Session, user, message_id, text, mention_ids=None):
    message = _own_and_recent(db, user, message_id)
    text = _clean_text(text)
    if not text and not message.attachment_id:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "chat_empty", EMPTY)
    if text == message.teksti:
        return serialize(db, [message])[0]
    before = set(message.permendjet or [])
    # the mentions still in the text are kept; the new ones chosen now are added and notified
    mentions = valid_mentions(db, user, text, list(dict.fromkeys([*(message.permendjet or []), *(mention_ids or [])])))
    old = message.teksti
    moment = now()
    message.teksti, message.permendjet = text, mentions or None
    message.ndryshuar_at = message.perditesuar_at = moment
    _notify_mentions(db, user, message, [i for i in mentions if i not in before])
    _audit(db, user, "biseda_ndryshuar", message, old={"teksti": old}, new={"teksti": text})
    return _changed(db, message, "ndryshuar")


def delete(db: Session, user, message_id):
    """The row stays ("Mesazhi u fshi"); the text and the file go (the audit keeps what it said)."""
    message = _own_and_recent(db, user, message_id)
    old = {"teksti": message.teksti, "skedari": message.skedari_emri}
    attachment_id = message.attachment_id
    moment = now()
    message.teksti = message.permendjet = message.skedari_emri = message.attachment_id = None
    message.ngulur_nga = message.ngulur_at = None
    message.fshire_at = message.perditesuar_at = moment
    db.flush()
    skedaret.remove_file(db, attachment_id)
    _audit(db, user, "biseda_fshire", message, old=old)
    return _changed(db, message, "fshire")


def set_pinned(db: Session, director, message_id, on):
    message = _get(db, message_id)
    if message.fshire_at is not None:
        raise ApiError(status.HTTP_409_CONFLICT, "chat_message_deleted", DELETED)
    if (message.ngulur_at is not None) == on:
        return serialize(db, [message])[0]
    moment = now()
    message.ngulur_nga, message.ngulur_at = (director.id, moment) if on else (None, None)
    message.perditesuar_at = moment
    _audit(db, director, "biseda_ngulur" if on else "biseda_ngulja_hequr", message,
           new={"teksti": (message.teksti or message.skedari_emri or "")[:500]})
    return _changed(db, message, "ngulur")


def in_chat(db: Session, attachment):
    """Was this file sent in the team chat?"""
    return db.scalar(select(BisedaMesazh.id).where(BisedaMesazh.attachment_id == attachment.id)) is not None


def can_download(db: Session, attachment, user):
    """A chat file is for the group only."""
    return not in_chat(db, attachment) or is_member(user)


# --- real time -----------------------------------------------------------------------------------

CLOSE = object()
CLOSE_BAD_TOKEN = 4401  # an invalid or expired access token: the client refreshes it and connects again
CLOSE_NOT_ALLOWED = 4403  # not in the group (admin, deactivated, another role): the client stops trying
CLOSE_BAD_ORIGIN = 4408  # a page from an address not in FRONTEND_ORIGIN (STEP 36): the client stops trying


class Hub:
    """The open chat sockets of this process: user id → {queue: loop}. Each socket has its own
    queue, drained in order by its sender task, so events can be published from any thread."""

    def __init__(self):
        self.lock = threading.Lock()
        self.sockets = {}
        self.polled = {}

    def add(self, user_id, queue, loop):
        with self.lock:
            first = not self.sockets.get(user_id)
            self.sockets.setdefault(user_id, {})[queue] = loop
        return first

    def remove(self, user_id, queue):
        with self.lock:
            sockets = self.sockets.get(user_id, {})
            sockets.pop(queue, None)
            if not sockets:
                self.sockets.pop(user_id, None)
                return True
        return False

    def seen(self, user_id):
        with self.lock:
            self.polled[user_id] = time.monotonic()

    def online_ids(self):
        with self.lock:
            moment = time.monotonic()
            return set(self.sockets) | {u for u, at in self.polled.items() if moment - at < ONLINE_AFTER_POLL_SECONDS}

    @staticmethod
    def _put(queue, loop, item):
        try:
            loop.call_soon_threadsafe(queue.put_nowait, item)
        except RuntimeError:  # that socket's loop is gone
            pass

    def publish(self, event):
        with self.lock:
            targets = [(q, loop) for sockets in self.sockets.values() for q, loop in sockets.items()]
        for queue, loop in targets:
            self._put(queue, loop, event)

    def disconnect(self, user_id):
        """Close the person's sockets at once (deactivated, or no longer an inspector / director)."""
        with self.lock:
            targets = list(self.sockets.get(user_id, {}).items())
            self.polled.pop(user_id, None)
        for queue, loop in targets:
            self._put(queue, loop, CLOSE)


hub = Hub()
TYPING_EVERY_S = 2.5  # "po shkruan…": one event per socket at most this often (STEP 37)


def drop_if_not_member(user):
    """After a user is changed: out of the group → their sockets are closed."""
    if not is_member(user):
        hub.disconnect(user.id)


async def pump(websocket, queue):
    """Send the socket's events in order; CLOSE ends it."""
    while True:
        item = await queue.get()
        if item is CLOSE:
            await websocket.close(code=CLOSE_NOT_ALLOWED)
            return
        await websocket.send_json(item)


def new_queue():
    return asyncio.Queue(), asyncio.get_running_loop()
