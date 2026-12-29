""""Kompetenca & shkallëzimi" of a request (STEP 41): the assigned inspector's choice, not the director's.

The team inspector of an assigned request chooses its urgency and the escalation step (1 Vërejtje · 2 Afat ·
3 Riinspektim · 4 Gjobë) on the request, before or while writing the procesverbal. The system only SUGGESTS
(the AI's urgency; step 1 for a first case, or the step after the subject's last measure) and the suggestion is
preselected; the inspector may change it. The choice is saved with who and when, audited, and the step's standard
measure is prefilled into the procesverbal (a draft's measure follows the new step unless the inspector already
picked another one there) — Gjobë then leads to "Krijo vendim".

"I dërgohet" is the competent directorate: the app serves one (Drejtoria e Shërbimeve Publike), so it is shown,
not chosen. The director sees all of it read-only; the API refuses the director's changes.
"""

from datetime import datetime

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.db.models import AuditLog, Kerkese, KerkeseAI, MaseShkallezimi, Perdorues, Procesverbal
from app.services import ekipi

UNASSIGNED_STATUSES = ("e_re", "per_caktim")
CLOSED_STATUSES = ("anuluar", "mbyllur")
DEFAULT_URGENCY = "mesme"

ONLY_INSPECTOR = "Kompetencën, urgjencën dhe shkallëzimin i zgjedh inspektori i caktuar, jo drejtori"
NOT_IN_TEAM = "Vetëm inspektorët e ekipit të kërkesës së caktuar mund ta zgjedhin kompetencën dhe shkallëzimin"
CASE_CLOSED = "Kërkesa është mbyllur ose anuluar: kompetenca nuk ndryshohet"
LOCKED = "Procesverbali është konfirmuar: kompetenca dhe shkallëzimi nuk ndryshohen (inspektori i ekipit mund ta rihapë)"


def _procesverbal(db, kerkese):
    return db.scalar(select(Procesverbal).where(Procesverbal.kerkesa_id == kerkese.id))


def refusal(db: Session, kerkese, user):
    """Why this user may not choose now (an ApiError), or None."""
    if user.role == "drejtor":
        return ApiError(status.HTTP_403_FORBIDDEN, "kompetenca_vetem_inspektori", ONLY_INSPECTOR)
    if user.role != "inspektor" or kerkese.status in UNASSIGNED_STATUSES or not ekipi.is_member(db, kerkese, user.id):
        return ApiError(status.HTTP_403_FORBIDDEN, "kompetenca_jo_ne_ekip", NOT_IN_TEAM)
    if kerkese.status in CLOSED_STATUSES:
        return ApiError(status.HTTP_409_CONFLICT, "kompetenca_case_closed", CASE_CLOSED)
    pv = _procesverbal(db, kerkese)
    if pv is not None and pv.status == "perfunduar":
        return ApiError(status.HTTP_409_CONFLICT, "kompetenca_locked", LOCKED)
    return None


def can_choose(db: Session, kerkese, user):
    return refusal(db, kerkese, user) is None


def _previous_step(db, kerkese):
    """The highest escalation step of the subject's confirmed procesverbale on OTHER requests (None = none)."""
    if not kerkese.subjekt_id:
        return None
    return db.scalar(
        select(func.max(MaseShkallezimi.rendi))
        .select_from(Procesverbal)
        .join(Kerkese, Kerkese.id == Procesverbal.kerkesa_id)
        .join(MaseShkallezimi, MaseShkallezimi.id == Procesverbal.masa_id)
        .where(Kerkese.subjekt_id == kerkese.subjekt_id, Kerkese.id != kerkese.id,
               Procesverbal.status == "perfunduar"))


def suggest(db: Session, kerkese):
    """The preselected default and its reasons, as codes the screen translates:
    urgency: {"kodi": "ai", "besueshmeria"} (the AI's urgency) or {"kodi": "parazgjedhur"} (no AI answer: mesme);
    step: {"kodi": "hera_pare"} (1 Vërejtje) or {"kodi": "perseritje", "masa_para"} (the step after the subject's
    last measure, at most 4 Gjobë)."""
    ai = db.scalar(select(KerkeseAI).where(KerkeseAI.kerkesa_id == kerkese.id))
    if ai is not None and ai.urgjenca_propozuar:
        urgjenca, arsyeja_urgjences = ai.urgjenca_propozuar, {"kodi": "ai", "besueshmeria": ai.besueshmeria}
    else:
        urgjenca, arsyeja_urgjences = kerkese.urgjenca or DEFAULT_URGENCY, {"kodi": "parazgjedhur"}
    before = _previous_step(db, kerkese)
    if before:
        nivel, arsyeja_nivelit = min(before + 1, 4), {"kodi": "perseritje", "masa_para": before}
    else:
        nivel, arsyeja_nivelit = 1, {"kodi": "hera_pare"}
    return dict(urgjenca=urgjenca, shkallezim_nivel=nivel, arsyeja_urgjences=arsyeja_urgjences,
                arsyeja_nivelit=arsyeja_nivelit)


def out(db: Session, kerkese, user):
    """The card's state for this user."""
    chooser = db.get(Perdorues, kerkese.kompetenca_zgjedhur_nga) if kerkese.kompetenca_zgjedhur_nga else None
    return dict(
        urgjenca=kerkese.urgjenca,
        shkallezim_nivel=kerkese.shkallezim_nivel,
        zgjedhur=kerkese.kompetenca_zgjedhur_at is not None,
        zgjedhur_nga=dict(id=chooser.id, emri=chooser.emri, mbiemri=chooser.mbiemri) if chooser else None,
        zgjedhur_at=kerkese.kompetenca_zgjedhur_at,
        mund_ta_ndryshoje=can_choose(db, kerkese, user),
        propozimi=suggest(db, kerkese),
    )


def _measure(db, level):
    from app.services.procesverbal import measure_for_level  # procesverbal imports the case services

    return measure_for_level(db, level)


def _follow_in_draft(db, kerkese, old_level, new_level):
    """A draft procesverbal's measure follows the new step, unless the inspector picked another one there.
    Returns the procesverbal changed, or None."""
    pv = _procesverbal(db, kerkese)
    if pv is None or pv.status != "draft":
        return None
    old = _measure(db, old_level)
    if pv.masa_id is not None and (old is None or pv.masa_id != old.id):
        return None
    new = _measure(db, new_level)
    if new is None or pv.masa_id == new.id:
        return None
    pv.masa_id = new.id
    if new.kerkon_date:
        pv.masa_emri_dates = new.emri_dates
    else:
        pv.masa_data, pv.masa_emri_dates = None, None
    return pv


def choose(db: Session, kerkese, user, data):
    """Save the team inspector's choice: urgency + step, who and when. Audited ("kompetenca_zgjedhur",
    old -> new values); a draft procesverbal's measure follows."""
    problem = refusal(db, kerkese, user)
    if problem is not None:
        raise problem
    old = {"urgjenca": kerkese.urgjenca, "shkallezim_nivel": kerkese.shkallezim_nivel,
           "zgjedhur_nga": kerkese.kompetenca_zgjedhur_nga}
    proposal = suggest(db, kerkese)
    kerkese.urgjenca = data.urgjenca
    kerkese.shkallezim_nivel = data.shkallezim_nivel
    kerkese.kompetenca_zgjedhur_nga = user.id
    kerkese.kompetenca_zgjedhur_at = datetime.now()
    pv = _follow_in_draft(db, kerkese, old["shkallezim_nivel"], data.shkallezim_nivel)
    new = {"urgjenca": data.urgjenca, "shkallezim_nivel": data.shkallezim_nivel, "zgjedhur_nga": user.id,
           "si_propozimi": proposal["urgjenca"] == data.urgjenca and proposal["shkallezim_nivel"] == data.shkallezim_nivel}
    if pv is not None:
        new["procesverbal_masa_id"] = pv.masa_id
    db.add(AuditLog(perdoruesi_id=user.id, veprimi="kompetenca_zgjedhur", entiteti="kerkesa", entitet_id=kerkese.id,
                    kerkesa_id=kerkese.id, vlera_vjeter=old, vlera_re=new, eshte_ai=False))
    db.commit()
    db.refresh(kerkese)
    return kerkese
