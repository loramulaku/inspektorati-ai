"""AI categorization of a complaint and the staff's correction of it.

After the AI step (answered, failed or crashed) the complaint goes to the
director's assignment queue (status 'per_caktim', app/services/assignment.py):
the subcategory is kept for statistics and never blocks assignment. Staff may
still correct subcategory / urgency until the complaint is assigned. Every
step is written to audit_log: the AI step with eshte_ai=true, the human
decision with eshte_ai=false.
"""

import logging

from fastapi import status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai import gemini
from app.ai.prompt import FALLBACK_SUBCATEGORY
from app.core import config
from app.core.errors import ApiError
from app.db.models import AuditLog, Kategori, Kerkese, KerkeseAI, LlojParashtrese, Lokacion
from app.db.session import SessionLocal

log = logging.getLogger(__name__)

SECTOR_NAME = "Shërbime Publike"
OPEN_STATUSES = ("e_re", "per_caktim")  # categorization may still change until assigned

NOT_OPEN = "Kjo kërkesë është kategorizuar tashmë dhe nuk mund të ndryshohet këtu"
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


def analyze(db: Session, kerkese, user=None):
    """Run the AI on one complaint and store its proposal. Never raises for AI problems:
    on failure the proposal is marked failed (categorize manually). Either way the
    complaint goes to the assignment queue."""
    ensure_open(kerkese)
    model_name = config.GEMINI_MODEL
    lokacion = db.get(Lokacion, kerkese.lokacion_id) if kerkese.lokacion_id else None
    types = active_types(db)
    choices = [dict(emri=t.emri, pershkrimi=t.pershkrimi, afati_dite=t.afati_dite, baza_ligjore=t.baza_ligjore)
               for t in types]
    try:
        result = gemini.classify(kerkese.teksti_origjinal, lokacion.pershkrimi if lokacion else None, types=choices)
        error = None
    except gemini.AIError as failure:
        result, error = None, str(failure)

    row = ai_row(db, kerkese) or KerkeseAI(kerkesa_id=kerkese.id)
    db.add(row)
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

    if result:
        kerkese.kategori_id = subcategory_id(db, result["kategoria_propozuar"])
        kerkese.urgjenca = result["urgjenca_propozuar"]
        _audit(db, kerkese, "ai_kategorizim", user, new={**result, "model": model_name}, ai=True)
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
    return kerkese


def run_in_background(kerkesa_id):
    """After intake: categorize with its own database session; never raises. Even if
    it crashes, the complaint still reaches the assignment queue."""
    try:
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
    is (or stays) in the assignment queue."""
    ensure_open(kerkese)
    chosen = db.get(Kategori, data.kategori_id)
    parent = sector(db)
    if chosen is None or parent is None or chosen.parent_id != parent.id:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "unknown_subcategory", UNKNOWN_SUBCATEGORY)

    proposal = ai_row(db, kerkese)
    has_proposal = proposal is not None and proposal.kategoria_propozuar is not None
    if not has_proposal:
        veprimi = "kategorizim_manual"
    elif proposal.kategoria_propozuar == chosen.emri and proposal.urgjenca_propozuar == data.urgjenca:
        veprimi = "kategorizim_konfirmuar"
    else:
        veprimi = "kategorizim_korrigjuar"

    old = {
        "kategoria_ai": proposal.kategoria_propozuar if has_proposal else None,
        "urgjenca_ai": proposal.urgjenca_propozuar if has_proposal else None,
        "status": kerkese.status,
    }
    kerkese.kategori_id = chosen.id
    kerkese.urgjenca = data.urgjenca
    kerkese.shkallezim_nivel = data.shkallezim_nivel
    to_queue(db, kerkese)
    new = {
        "kategoria": chosen.emri,
        "kategori_id": chosen.id,
        "urgjenca": data.urgjenca,
        "shkallezim_nivel": data.shkallezim_nivel,
        "status": kerkese.status,
    }
    _audit(db, kerkese, veprimi, user, old=old, new=new, ai=False)
    db.commit()
    db.refresh(kerkese)
    return kerkese
