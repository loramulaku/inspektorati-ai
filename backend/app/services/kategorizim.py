"""AI categorization of a complaint and the staff's correction of it.

After the AI step (answered, failed or crashed) the complaint goes to the
director's assignment queue (status 'per_caktim', app/services/assignment.py):
the subcategory is kept for statistics and never blocks assignment. Staff may
still correct subcategory / urgency until the complaint is assigned. Every
step is written to audit_log: the AI step with eshte_ai=true, the human
decision with eshte_ai=false.

STEP 31: when the Gemini gateway sends no request (the day's free budget / quota),
the complaint still joins the queue at once, marked "Në pritje të analizës AI"
(kerkesa_ai.ne_pritje), and reanalyze_pending() analyzes it after the reset.
"""

import asyncio
import logging
import threading
from datetime import timedelta

from fastapi import status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai import gateway, gemini, lokal
from app.ai.prompt import FALLBACK_SUBCATEGORY
from app.core import config
from app.core.errors import ApiError
from app.db.models import AuditLog, Kategori, Kerkese, KerkeseAI, LlojParashtrese, Lokacion
from app.db.session import SessionLocal
from app.services import harta

log = logging.getLogger(__name__)

SECTOR_NAME = "Shërbime Publike"
OPEN_STATUSES = ("e_re", "per_caktim")  # categorization may still change until assigned

NOT_OPEN = "Kjo kërkesë është kategorizuar tashmë dhe nuk mund të ndryshohet këtu"
ONLY_INSPECTOR = "Urgjencën dhe shkallëzimin i zgjedh inspektori i caktuar, jo drejtori"
UNKNOWN_SUBCATEGORY = "Nënkategoria e zgjedhur nuk ekziston"


# --- categories ------------------------------------------------------------------

def sector(db: Session):
    return db.scalar(select(Kategori).where(Kategori.emri == SECTOR_NAME, Kategori.parent_id.is_(None)))


def subcategories(db: Session):
    """The children of "Shërbime Publike" (the only valid kerkesat.kategori_id values)."""
    parent = sector(db)
    if parent is None:
        return []
    return db.scalars(select(Kategori).where(Kategori.parent_id == parent.id).order_by(Kategori.id)).all()


def subcategory_id(db: Session, name):
    """The id for an AI subcategory name; unknown names fall back to "Të tjera"."""
    by_name = {row.emri: row.id for row in subcategories(db)}
    return by_name.get(name, by_name.get(FALLBACK_SUBCATEGORY))


def _audit(db, kerkese, veprimi, user=None, old=None, new=None, ai=False):
    db.add(AuditLog(
        perdoruesi_id=user.id if user else None,
        veprimi=veprimi,
        entiteti="kerkesa",
        entitet_id=kerkese.id,
        kerkesa_id=kerkese.id,
        vlera_vjeter=old,
        vlera_re=new,
        eshte_ai=ai,
    ))


def ai_row(db: Session, kerkese):
    return db.scalar(select(KerkeseAI).where(KerkeseAI.kerkesa_id == kerkese.id))


def low_confidence(row):
    """True when the AI answered but is unsure of the subcategory (human in the loop)."""
    return bool(row and row.kategoria_propozuar is not None and row.besueshmeria is not None
                and row.besueshmeria < config.AI_MIN_CONFIDENCE)


def to_queue(db: Session, kerkese):
    """A new complaint joins the director's queue (once). The caller commits."""
    if kerkese.status == "e_re":
        from app.services.assignment import enter_queue  # assignment imports this module

        enter_queue(db, kerkese)


def ensure_open(kerkese):
    if kerkese.status not in OPEN_STATUSES:
        raise ApiError(status.HTTP_409_CONFLICT, "kerkesa_closed", NOT_OPEN)


# --- the AI step -------------------------------------------------------------------

def active_types(db: Session):
    """The admin's active submission types: the AI chooses among them (STEP 26)."""
    return db.scalars(select(LlojParashtrese).where(LlojParashtrese.aktiv.is_(True))
                      .order_by(LlojParashtrese.afati_dite, LlojParashtrese.emri)).all()


def analyze(db: Session, kerkese, user=None, manual=False):
    """Run the AI on one complaint and store its proposal. Never raises for AI problems:
    on failure the proposal is marked failed (categorize manually); when the gateway sends
    nothing today it is marked pending (analyzed after the reset). Either way the complaint
    goes to the assignment queue. manual=True: a person pressed "Analizo" (may use the reserve)."""
    ensure_open(kerkese)
    _analyze(db, kerkese, user, manual)
    return kerkese


def _analyze(db: Session, kerkese, user=None, manual=False, deferred=False):
    """deferred=True: the re-analysis after the reset; a case assigned meanwhile keeps its status
    and only an empty category / urgency is filled. Returns False when the AI was not reachable."""
    model_name = config.GEMINI_MODEL
    lokacion = db.get(Lokacion, kerkese.lokacion_id) if kerkese.lokacion_id else None
    types = active_types(db)
    choices = [dict(emri=t.emri, pershkrimi=t.pershkrimi, afati_dite=t.afati_dite, baza_ligjore=t.baza_ligjore)
               for t in types]
    pending, local = False, False
    try:
        result = within_limit(lambda: gemini.classify(kerkese.teksti_origjinal, lokacion.pershkrimi if lokacion else None,
                                                      types=choices, manual=manual))
        error = None
    except gemini.AIUnavailable as refusal:
        result, error, pending = None, str(refusal), True
    except gemini.AIError as failure:
        # STEP 45: a timeout / server error (Gemini's 504) is temporary: the complaint waits and is
        # analyzed again, instead of staying "failed" forever
        result, error, pending = None, str(failure), isinstance(failure.__cause__, gateway.TEMPORARY_ERRORS)

    row = ai_row(db, kerkese) or KerkeseAI(kerkesa_id=kerkese.id)
    db.add(row)
    was_local = row.model_perdorur == lokal.MODEL_NAME
    if result is None and (deferred or (row.kategoria_propozuar is not None and not was_local)):
        # an earlier answer stays (e.g. "Analizo përsëri" when the budget is used up), and a re-analysis
        # that is still refused leaves the waiting complaint as it was: nothing changes, nothing audited
        db.rollback()
        db.refresh(kerkese)
        return False
    # STEP 45: what a person chose stays when Gemini's answer replaces the local one
    own_category = deferred and kerkese.kategori_id is not None and not (
        was_local and kerkese.kategori_id == subcategory_id(db, row.kategoria_propozuar))
    own_urgency = deferred and kerkese.urgjenca is not None and not (
        was_local and kerkese.urgjenca == row.urgjenca_propozuar)
    if result is None and config.AI_LOKAL:
        # STEP 45: never left without a category: the local bge-m3 match, until Gemini answers
        try:
            result, local = lokal.classify(kerkese.teksti_origjinal), True
            model_name = lokal.MODEL_NAME
        except Exception:
            log.exception("Local categorization failed for kerkesa %s", kerkese.id)
    fields = dict.fromkeys(
        ["kategoria_propozuar", "lokacioni_nxjerre", "subjekti_nxjerre", "kohezgjatja",
         "urgjenca_propozuar", "info_mungon", "besueshmeria", "permbledhja"]
    )
    fields.update({k: v for k, v in (result or {}).items() if k in fields})
    for field, value in fields.items():
        setattr(row, field, value)
    # the submission type: ONLY a suggestion (the case's type / deadline change when an officer
    # confirms it, app/services/lloji.py); an unknown name is no suggestion
    by_name = {t.emri: t.id for t in types}
    suggested = (result or {}).get("lloji_parashtreses_propozuar")
    row.lloji_propozuar_id = by_name.get(suggested)
    row.besueshmeria_llojit = (result or {}).get("besueshmeria_llojit") if row.lloji_propozuar_id else None
    row.model_perdorur = model_name
    row.ne_pritje = pending
    # STEP 33: the place the same answer extracted, then the complaint's point from it (offline; a
    # citizen's pin or a staff placement is never replaced: harta.locate_case)
    place = (result or {}).get("vendi") or {}
    row.vendi_fshati, row.vendi_rruga = place.get("fshati"), place.get("rruga")
    row.vendi_numri, row.vendi_pika = place.get("numri"), place.get("pika_referimit")
    if result and not local and lokacion is not None:
        harta.locate_case(db, lokacion, row)

    if result:
        if not own_category:
            kerkese.kategori_id = subcategory_id(db, result["kategoria_propozuar"])
        if not own_urgency:
            kerkese.urgjenca = result["urgjenca_propozuar"]
        if local:
            log.warning("Kerkesa %s categorized locally (Gemini: %s)", kerkese.id, error)
            _audit(db, kerkese, "ai_kategorizim_lokal", user,
                   new={**result, "model": model_name, "arsyeja": (error or "")[:500], "ne_pritje": pending}, ai=True)
        else:
            _audit(db, kerkese, "ai_kategorizim", user, new={**result, "model": model_name}, ai=True)
    elif pending:
        log.info("AI categorization of kerkesa %s waits for the Gemini budget: %s", kerkese.id, error)
        _audit(db, kerkese, "ai_kategorizim_ne_pritje", user, new={"arsyeja": error[:500], "model": model_name},
               ai=True)
    else:
        log.warning("AI categorization failed for kerkesa %s: %s", kerkese.id, error)
        _audit(db, kerkese, "ai_kategorizim_deshtoi", user, new={"gabimi": error[:500], "model": model_name}, ai=True)
    to_queue(db, kerkese)

    try:
        db.commit()
    except IntegrityError:
        # The background run and a manual run saved at the same moment: keep the other one.
        db.rollback()
    db.refresh(kerkese)
    return not (pending and result is None) and not local


class TimeLimit(gemini.AIError):
    """Gemini did not answer within AI_KATEGORIZIM_LIMIT_SEK (STEP 46): a temporary failure."""


def within_limit(work, seconds=None):
    """work() with a hard time limit (STEP 46: VU-2026-0236 waited 26 minutes for a Gemini call that never
    returned). Past the limit it raises TimeLimit as a temporary error, so the local model answers at once;
    the call itself goes on in its daemon thread, and an answer that still arrives is kept in the gateway's
    cache, so the later re-analysis costs no new request."""
    seconds = config.AI_KATEGORIZIM_LIMIT_SEK if seconds is None else seconds
    box = {}

    def run():
        try:
            box["result"] = work()
        except BaseException as error:  # noqa: BLE001 — handed to the caller
            box["error"] = error

    thread = threading.Thread(target=run, name="ai-kategorizim", daemon=True)
    thread.start()
    thread.join(seconds)
    if thread.is_alive():
        try:
            raise TimeoutError(f"Gemini nuk u përgjigj brenda {seconds:g} s")
        except TimeoutError as cause:
            raise TimeLimit(f"TimeLimit: Gemini nuk u përgjigj brenda {seconds:g} s") from cause
    if "error" in box:
        raise box["error"]
    return box["result"]


STUCK_AFTER = timedelta(minutes=1)  # a new complaint without any AI row after this: its job was lost


def stuck(db: Session, now=None):
    """New complaints whose categorization never finished (the backend stopped while it ran, or a call
    hung before STEP 46): still 'e_re', no AI row, older than STUCK_AFTER. The demo data's are left alone."""
    from sqlalchemy import func

    from app.db.models import DemoRresht

    now = now or db.scalar(select(func.now()))
    demo = select(DemoRresht.rresht_id).where(DemoRresht.tabela == "kerkesat")
    has_ai = select(KerkeseAI.kerkesa_id)
    return db.scalars(select(Kerkese.id).where(Kerkese.status == "e_re", Kerkese.id.not_in(has_ai),
                                              Kerkese.id.not_in(demo), Kerkese.created_at < now - STUCK_AFTER)
                      .order_by(Kerkese.id)).all()


def recover_stuck():
    """Categorize the stuck complaints again (at start-up and every minute). Returns their ids."""
    with SessionLocal() as db:
        ids = stuck(db)
    for kerkesa_id in ids:
        log.warning("Kerkesa %s was left without categorization: analyzed again", kerkesa_id)
        run_in_background(kerkesa_id)
    return ids


def _waiting():
    """The complaints that wait for the budget, the demo data's excluded (STEP 37: the demo shows the waiting
    state, but its complaints never spend the free daily quota — before, the job sent them all after the reset)."""
    from app.db.models import DemoRresht

    demo = select(DemoRresht.rresht_id).where(DemoRresht.tabela == "kerkesat")
    return [KerkeseAI.ne_pritje.is_(True), KerkeseAI.kerkesa_id.not_in(demo)]


def reanalyze_pending(db: Session):
    """After the reset: analyze the complaints that waited for the budget, oldest first, while the
    gateway sends requests. A case staff categorized by hand, or a cancelled one, just stops waiting.
    Returns how many were analyzed."""
    done = 0
    rows = db.scalars(select(KerkeseAI).where(*_waiting()).order_by(KerkeseAI.id)).all()
    for row in rows:
        kerkese = db.get(Kerkese, row.kerkesa_id)
        if kerkese is not None:
            db.refresh(kerkese)  # as it is now (sessions keep objects after commit): a person may have decided
        local = row.model_perdorur == lokal.MODEL_NAME
        if kerkese is None or kerkese.status == "anuluar" or (kerkese.kategori_id is not None and not local):
            row.ne_pritje = False
            db.commit()
            continue
        if not _analyze(db, kerkese, deferred=True):
            break  # still no budget: the rest waits too
        done += 1
    return done


def pending_count(db: Session):
    from sqlalchemy import func

    return db.scalar(select(func.count()).select_from(KerkeseAI).where(*_waiting())) or 0


async def reanalysis_loop(every_seconds=600, stuck_every_seconds=60, after=None):
    """Started with the app (AI_RIANALIZA_AKTIVE): every minute the stuck complaints (STEP 46), every
    10 minutes the pending ones. `after`: the model's warm-up thread. The first round waits for it: a
    categorization started while the warm-up was still loading torch hung for good (VU-2026-0236 at the
    10:16 start-up: two threads importing at once); then the local model's subcategories are embedded,
    so a fallback answers at once."""
    if after is not None:
        await asyncio.to_thread(after.join, 300)
    if config.AI_LOKAL:
        try:
            await asyncio.to_thread(lokal.prototypes)
        except Exception:
            log.exception("The local categorization model could not be prepared")
    ticks = 0
    while True:
        try:
            await asyncio.to_thread(recover_stuck)
        except Exception:
            log.exception("Recovery of stuck complaints failed")
        if ticks % max(1, round(every_seconds / stuck_every_seconds)) == 0:
            try:
                with SessionLocal() as db:
                    if pending_count(db):
                        await asyncio.to_thread(_reanalyze_in_thread)
            except Exception:
                log.exception("Re-analysis of pending complaints failed")
        ticks += 1
        await asyncio.sleep(stuck_every_seconds)


def _reanalyze_in_thread():
    with SessionLocal() as db:
        count = reanalyze_pending(db)
        if count:
            log.info("Re-analyzed %s complaint(s) after the Gemini budget reset", count)


def run_in_background(kerkesa_id):
    """After intake: categorize with its own database session; never raises. Even if
    it crashes, the complaint still reaches the assignment queue."""
    try:
        from app.ai import rag

        rag.wait_for_warm_up()  # STEP 46: never while the model's start-up import runs
        with SessionLocal() as db:
            kerkese = db.get(Kerkese, kerkesa_id)
            if kerkese is not None and kerkese.status == "e_re":
                analyze(db, kerkese)
    except Exception:
        log.exception("Background AI categorization failed for kerkesa %s", kerkesa_id)
        try:
            with SessionLocal() as db:
                kerkese = db.get(Kerkese, kerkesa_id)
                if kerkese is not None:
                    to_queue(db, kerkese)
                    db.commit()
        except Exception:
            log.exception("Could not queue kerkesa %s", kerkesa_id)


# --- the human step ----------------------------------------------------------------

def confirm(db: Session, kerkese, user, data):
    """Staff's categorization: final values, audited (eshte_ai=false); the complaint
    is (or stays) in the assignment queue. STEP 41: urgency and escalation step belong to the inspector
    ("Kompetenca & shkallëzimi", app/services/kompetenca.py): the director may not send them; an inspector
    may still preset them before assignment; left out, they stay as they are."""
    if user.role == "drejtor" and (data.urgjenca is not None or data.shkallezim_nivel is not None):
        raise ApiError(status.HTTP_403_FORBIDDEN, "kompetenca_vetem_inspektori", ONLY_INSPECTOR)
    ensure_open(kerkese)
    urgjenca = data.urgjenca if data.urgjenca is not None else kerkese.urgjenca
    nivel = data.shkallezim_nivel if data.shkallezim_nivel is not None else kerkese.shkallezim_nivel
    chosen = db.get(Kategori, data.kategori_id)
    parent = sector(db)
    if chosen is None or parent is None or chosen.parent_id != parent.id:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "unknown_subcategory", UNKNOWN_SUBCATEGORY)

    proposal = ai_row(db, kerkese)
    has_proposal = proposal is not None and proposal.kategoria_propozuar is not None
    if not has_proposal:
        veprimi = "kategorizim_manual"
    elif proposal.kategoria_propozuar == chosen.emri and proposal.urgjenca_propozuar == urgjenca:
        veprimi = "kategorizim_konfirmuar"
    else:
        veprimi = "kategorizim_korrigjuar"

    old = {
        "kategoria_ai": proposal.kategoria_propozuar if has_proposal else None,
        "urgjenca_ai": proposal.urgjenca_propozuar if has_proposal else None,
        "status": kerkese.status,
    }
    kerkese.kategori_id = chosen.id
    kerkese.urgjenca = urgjenca
    kerkese.shkallezim_nivel = nivel
    to_queue(db, kerkese)
    new = {
        "kategoria": chosen.emri,
        "kategori_id": chosen.id,
        "urgjenca": urgjenca,
        "shkallezim_nivel": nivel,
        "status": kerkese.status,
    }
    _audit(db, kerkese, veprimi, user, old=old, new=new, ai=False)
    if proposal is not None and proposal.model_perdorur == lokal.MODEL_NAME:
        proposal.ne_pritje = False  # STEP 45: a person decided; Gemini's later answer would not change it
    db.commit()
    db.refresh(kerkese)
    return kerkese
