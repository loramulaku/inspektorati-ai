"""The procesverbal (inspection minutes) of a case: draft -> confirmed -> PDF.

- An inspector on the case team creates the draft. Every field the system or
  the AI can fill is filled as a default (see defaults()); only the narrative
  fields are left as free text. Everything stays editable.
- The draft is autosaved (partial updates) and stays open across days.
- "Konfirmo përfundimin" checks the minimum, sets data_perfundimit (today, unless
  the inspector already set one), locks it (read-only), moves the case to status
  'procesverbal' and generates the PDF (stored as an attachment).
- The director may reopen a confirmed procesverbal (audited); the case goes back
  to 'caktuar'.

The AI suggestion reuses what is already saved (the subject and location the AI
extracted; no Gemini call, no quota). The findings ("Gjetjet") are written by the
inspector, never prefilled (STEP 24). The legal article(s) are the ones confirmed on
the request (services/nenet.py): the procesverbal shows them and the PDF prints them.
"""

import re
import uuid
from datetime import date, datetime

from fastapi import status
from sqlalchemy import Integer, cast, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import config
from app.core.errors import ApiError
from app.db.models import (
    ArsyeDevijimi,
    Attachment,
    AuditLog,
    BazaLigjore,
    Kerkese,
    LlojInspektimi,
    LlojMostre,
    Lokacion,
    MaseShkallezimi,
    Perdorues,
    Procesverbal,
    ProcesverbalBaza,
    ProcesverbalInspektor,
    ProcesverbalMoster,
    Subjekt,
)
from app.services import ekipi, nenet
from app.services.kategorizim import ai_row, sector
from app.services.procesverbal_pdf import build_pdf

SERIAL_PATTERN = re.compile(r"^PV-(\d{4})-(\d{4,})$")
EDITABLE_CASE_STATUS = "caktuar"

NOT_FOUND = "Procesverbali nuk u gjet"
EXISTS = "Kjo kërkesë ka tashmë një procesverbal"
NOT_IN_TEAM = "Vetëm inspektorët e ekipit të kërkesës mund ta plotësojnë procesverbalin"
CASE_NOT_ACTIVE = "Procesverbali mund të plotësohet vetëm për një kërkesë të caktuar"
FINAL = "Procesverbali është konfirmuar dhe nuk mund të ndryshohet"
NOT_FINAL = "Procesverbali nuk është konfirmuar ende"
CASE_DECIDED = ("Kërkesa është vendosur ose anuluar: procesverbali nuk rihapet (rihapni më parë vendimin "
                "në Evidencën e lëndëve)")
CLOSED_CASE_STATUSES = ("mbyllur", "anuluar")
INCOMPLETE = "Plotësoni fushat e detyrueshme para konfirmimit"
MEASURE_NOT_FOUND = "Masa e zgjedhur nuk ekziston"
BAZA_INVALID = "Baza ligjore e zgjedhur nuk ekziston ose është joaktive"
INSPECTOR_INVALID = "Inspektori i zgjedhur nuk ekziston"
FORBIDDEN = "Nuk keni qasje në këtë procesverbal"
TYPE_INVALID = "Lloji i inspektimit i zgjedhur nuk ekziston ose është joaktiv"
DEVIATION_INVALID = "Arsyeja e zgjedhur nuk ekziston ose është joaktive"
DEVIATION_BOTH = "Zgjidhni një arsye nga lista ose shkruani një tjetër, jo të dyja"
SAMPLE_INVALID = "Lloji i mostrës i zgjedhur nuk ekziston ose është joaktiv"
MEASURE_NO_DATE = "Masa e zgjedhur nuk kërkon datë"
REFUSAL_TEXT_ALONE = "Përshkrimi i refuzimit plotësohet vetëm kur pranimi i inspektimit është refuzuar"
# new kërkesa of type ankesë get this inspection type (seeded by migration 0011), if it is active
COMPLAINT_TYPE = "Inspektim sipas ankesës/parashtresës"

# The fields checked by "Konfirmo përfundimin" (the rest may stay empty).
REQUIRED = ["data_fillimit", "ora_fillimit", "subjekti", "adresa", "inspektoret", "lloji_inspektimit_id", "gjetjet",
            "ora_perfundimit"]
# The fields an AI suggestion may fill (the UI marks them until they are edited).
AI_FIELDS = ["objekti_inspektuar"]
BOOL_FIELDS = {"me_miratim", "pranimi_refuzuar", "munguar_perfaqesuesi", "miratimi_fizikisht"}


# --- serial number ----------------------------------------------------------------------------

def format_serial(year, sequence):
    return f"PV-{year}-{sequence:04d}"


def next_serial(db: Session, year):
    """The year's highest sequence + 1 (PV-2026-0001, PV-2026-0002, …)."""
    prefix = f"PV-{year}-"
    sequence = cast(func.substring(Procesverbal.numri_serik, len(prefix) + 1), Integer)
    highest = db.scalar(select(func.max(sequence)).where(Procesverbal.numri_serik.like(prefix + "%")))
    return format_serial(year, (highest or 0) + 1)


# --- defaults -------------------------------------------------------------------------------------

DESCRIPTION_LIMIT = 400


def request_description(kerkese, ai=None):
    """What the request is about, for "Është inspektuar" (STEP 40): the AI's formal summary, else the citizen's
    own words; at most DESCRIPTION_LIMIT characters, cut at a word."""
    text = " ".join(((ai.permbledhja if ai else None) or kerkese.teksti_origjinal or "").split())
    if len(text) <= DESCRIPTION_LIMIT:
        return text
    return text[:DESCRIPTION_LIMIT].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def suggestions(db: Session, kerkese):
    """{"fushat": {field: value}} the AI suggests, or None without AI data. Only the inspected
    object (the subject + location the AI extracted, then what the request is about — STEP 40): the
    findings are the inspector's own text and the legal article is confirmed on the request (STEP 24)."""
    ai = ai_row(db, kerkese)
    if ai is None:
        return None
    objekt = ", ".join(v for v in (ai.subjekti_nxjerre, ai.lokacioni_nxjerre) if v)
    text = " — ".join(v for v in (objekt, request_description(kerkese, ai) if ai.permbledhja else "") if v)
    return {"fushat": {"objekti_inspektuar": text}} if text else None


def measure_for_level(db: Session, level):
    """The standard measure of the escalation step chosen at categorization."""
    if not level:
        return None
    parent = sector(db)
    return db.scalar(select(MaseShkallezimi).where(
        MaseShkallezimi.rendi == level, *( [MaseShkallezimi.kategori_id == parent.id] if parent else [])))


def complaint_type(db: Session):
    """The active inspection type for complaints (matched by its seeded title), or None."""
    return db.scalar(select(LlojInspektimi).where(LlojInspektimi.titulli == COMPLAINT_TYPE,
                                                  LlojInspektimi.aktiv.is_(True)).order_by(LlojInspektimi.id).limit(1))


def suggested_type(db: Session, kerkese):
    """STEP 42: the inspection type the system suggests for the case, with the reason's code — a citizen's
    complaint → "Inspektim sipas ankesës/parashtresës" (Law 08/L-067, art. 25); the same one defaults() fills in.
    None when there is no suggestion (a request for a service, or the type is inactive / missing)."""
    kind = complaint_type(db) if kerkese.lloji == "ankese" else None
    return {"id": kind.id, "arsyeja": "ankese"} if kind else None


def defaults(db: Session, kerkese):
    """Every field the system can fill from the case (subject, address, team, type, measure)."""
    subjekt = db.get(Subjekt, kerkese.subjekt_id) if kerkese.subjekt_id else None
    lokacion = db.get(Lokacion, kerkese.lokacion_id) if kerkese.lokacion_id else None
    ai = ai_row(db, kerkese)
    masa = measure_for_level(db, kerkese.shkallezim_nivel)
    kind = complaint_type(db) if kerkese.lloji == "ankese" else None
    return dict(
        data_fillimit=date.today(),
        subjekti=(subjekt.emri if subjekt else None) or (ai.subjekti_nxjerre if ai else None),
        udhehequr_nga=subjekt.kontakti if subjekt else None,
        adresa=(subjekt.adresa if subjekt else None) or (lokacion.pershkrimi if lokacion else None)
        or (ai.lokacioni_nxjerre if ai else None),
        lloji_inspektimit_id=kind.id if kind else None,
        me_miratim=True,
        masa_id=masa.id if masa else None,
        masa_emri_dates=masa.emri_dates if masa and masa.kerkon_date else None,
    )


def team_rows(db: Session, kerkese):
    """The acting inspectors, defaulted from the case team (primary first) and each profile."""
    return [dict(inspektori_id=u.id, emri_plote=f"{u.emri} {u.mbiemri}", nr_karteles=u.nr_karteles,
                 email=u.email, telefoni=u.telefoni) for u, _ in ekipi.members(db, kerkese)]


# --- access -----------------------------------------------------------------------------------------

def get(db: Session, procesverbal_id):
    pv = db.get(Procesverbal, procesverbal_id)
    if pv is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "procesverbal_not_found", NOT_FOUND)
    return pv


def acting_ids(db: Session, pv):
    return set(db.scalars(select(ProcesverbalInspektor.inspektori_id).where(
        ProcesverbalInspektor.procesverbal_id == pv.id, ProcesverbalInspektor.inspektori_id.is_not(None))))


def can_view(db: Session, pv, user):
    """STEP 40: the director sees only finished work — a confirmed procesverbal, never a draft (the inspector's
    work in progress); the admin reads every one."""
    if user.role == "drejtor":
        return pv.status == "perfunduar"
    if user.role == "admin":
        return True
    kerkese = db.get(Kerkese, pv.kerkesa_id)
    return (ekipi.is_member(db, kerkese, user.id) or pv.inspektori_id == user.id
            or user.id in acting_ids(db, pv))


def can_edit(db: Session, pv, user):
    kerkese = db.get(Kerkese, pv.kerkesa_id)
    return (user.role == "inspektor" and pv.status == "draft" and kerkese.status == EDITABLE_CASE_STATUS
            and ekipi.is_member(db, kerkese, user.id))


def can_reopen(db: Session, pv, user):
    """An inspector of the case team (STEP 42: before, the director, who now only reads), a confirmed procesverbal,
    and a case still open: a reopened draft of a decided / cancelled case could never be edited or confirmed again."""
    if user.role != "inspektor" or pv.status != "perfunduar":
        return False
    kerkese = db.get(Kerkese, pv.kerkesa_id)
    return kerkese.status not in CLOSED_CASE_STATUSES and ekipi.is_member(db, kerkese, user.id)


def check_view(db, pv, user):
    if not can_view(db, pv, user):
        raise ApiError(status.HTTP_403_FORBIDDEN, "forbidden", FORBIDDEN)


def _check_edit(db, pv, user):
    check_view(db, pv, user)
    if pv.status != "draft":
        raise ApiError(status.HTTP_409_CONFLICT, "procesverbal_final", FINAL)
    kerkese = db.get(Kerkese, pv.kerkesa_id)
    if kerkese.status != EDITABLE_CASE_STATUS:
        raise ApiError(status.HTTP_409_CONFLICT, "case_not_active", CASE_NOT_ACTIVE)
    if user.role != "inspektor" or not ekipi.is_member(db, kerkese, user.id):
        raise ApiError(status.HTTP_403_FORBIDDEN, "pv_not_in_team", NOT_IN_TEAM)


def _audit(db, pv, veprimi, user, new=None, old=None):
    db.add(AuditLog(perdoruesi_id=user.id, veprimi=veprimi, entiteti="procesverbal", entitet_id=pv.id,
                    kerkesa_id=pv.kerkesa_id, vlera_vjeter=old, vlera_re=new, eshte_ai=False))


# --- the workflow ----------------------------------------------------------------------------------------

def create(db: Session, kerkese, user, attempts=5):
    """A new draft with every default filled. 409 if the case already has one."""
    existing = db.scalar(select(Procesverbal).where(Procesverbal.kerkesa_id == kerkese.id))
    if existing is not None:
        raise ApiError(status.HTTP_409_CONFLICT, "procesverbal_exists", EXISTS, extra={"procesverbal_id": existing.id})
    if kerkese.status != EDITABLE_CASE_STATUS:
        raise ApiError(status.HTTP_409_CONFLICT, "case_not_active", CASE_NOT_ACTIVE)
    if user.role != "inspektor" or not ekipi.is_member(db, kerkese, user.id):
        raise ApiError(status.HTTP_403_FORBIDDEN, "pv_not_in_team", NOT_IN_TEAM)

    values = defaults(db, kerkese)
    ai = suggestions(db, kerkese)
    if ai:
        values.update(ai["fushat"])
    else:  # STEP 40: without the AI, the request's own words (not marked as an AI suggestion)
        values["objekti_inspektuar"] = request_description(kerkese) or None
    team = team_rows(db, kerkese)
    for attempt in range(attempts):
        pv = Procesverbal(kerkesa_id=kerkese.id, inspektori_id=user.id, status="draft", ai_sugjerime=ai,
                          numri_serik=next_serial(db, datetime.now().year), **values)
        db.add(pv)
        try:
            db.flush()
            break
        except IntegrityError:
            # same serial taken at the same moment (or the case got its procesverbal meanwhile)
            db.rollback()
            existing = db.scalar(select(Procesverbal).where(Procesverbal.kerkesa_id == kerkese.id))
            if existing is not None:
                raise ApiError(status.HTTP_409_CONFLICT, "procesverbal_exists", EXISTS,
                               extra={"procesverbal_id": existing.id}) from None
            if attempt == attempts - 1:
                raise
    for order, row in enumerate(team):
        db.add(ProcesverbalInspektor(procesverbal_id=pv.id, renditja=order, **row))
    _audit(db, pv, "procesverbal_krijuar", user, new={
        "numri_serik": pv.numri_serik, "inspektoret": [r["inspektori_id"] for r in team],
        "sugjerime_ai": sorted(ai["fushat"]) if ai else [],
    })
    db.commit()
    db.refresh(pv)
    return pv


def team_ids(db: Session, kerkese):
    """The inspectors on the case team (anyone else on the procesverbal took part voluntarily)."""
    return [u.id for u, _ in ekipi.members(db, kerkese)]


def _set_inspectors(db, pv, rows):
    ids = [r["inspektori_id"] for r in rows if r.get("inspektori_id")]
    if ids:
        found = set(db.scalars(select(Perdorues.id).where(Perdorues.id.in_(ids), Perdorues.role == "inspektor")))
        if found != set(ids):
            raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "inspector_not_found", INSPECTOR_INVALID)
    team = set(team_ids(db, db.get(Kerkese, pv.kerkesa_id)))
    for old in db.scalars(select(ProcesverbalInspektor).where(ProcesverbalInspektor.procesverbal_id == pv.id)):
        db.delete(old)
    db.flush()
    for order, row in enumerate(rows):
        # decided here, never by the client: an inspector outside the case team joined voluntarily
        voluntary = bool(row.get("inspektori_id")) and row["inspektori_id"] not in team
        db.add(ProcesverbalInspektor(procesverbal_id=pv.id, renditja=order, vullnetar=voluntary, **row))


def _check_pick(db, model, value, current, code, message):
    """A dropdown pick: an entry deactivated after it was picked may stay; a new pick must be active."""
    if value is None or value == current:
        return
    entry = db.get(model, value)
    if entry is None or not entry.aktiv:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, code, message)


def _set_mostrat(db, pv, ids):
    ids = list(dict.fromkeys(ids))
    current = set(db.scalars(select(ProcesverbalMoster.lloji_mostres_id)
                             .where(ProcesverbalMoster.procesverbal_id == pv.id)))
    if ids:
        rows = db.scalars(select(LlojMostre).where(LlojMostre.id.in_(ids))).all()
        valid = {m.id for m in rows if m.aktiv or m.id in current}
        if valid != set(ids):
            raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "sample_invalid", SAMPLE_INVALID)
    for sample_id in current - set(ids):
        db.delete(db.get(ProcesverbalMoster, (pv.id, sample_id)))
    for sample_id in ids:
        if sample_id not in current:
            db.add(ProcesverbalMoster(procesverbal_id=pv.id, lloji_mostres_id=sample_id))


def _set_bazat(db, pv, ids):
    ids = list(dict.fromkeys(ids))
    current = set(db.scalars(select(ProcesverbalBaza.baza_id).where(ProcesverbalBaza.procesverbal_id == pv.id)))
    if ids:
        rows = db.scalars(select(BazaLigjore).where(BazaLigjore.id.in_(ids))).all()
        # an entry deactivated after it was picked may stay; a new pick must be active
        valid = {b.id for b in rows if b.aktiv or b.id in current}
        if valid != set(ids):
            raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "baza_invalid", BAZA_INVALID)
    for baza_id in current - set(ids):
        db.delete(db.get(ProcesverbalBaza, (pv.id, baza_id)))
    for baza_id in ids:
        if baza_id not in current:
            db.add(ProcesverbalBaza(procesverbal_id=pv.id, baza_id=baza_id))


def inspectors_of(db, pv):
    return db.scalars(select(ProcesverbalInspektor).where(ProcesverbalInspektor.procesverbal_id == pv.id)
                      .order_by(ProcesverbalInspektor.renditja, ProcesverbalInspektor.id)).all()


def bazat_of(db, pv):
    return db.scalars(select(BazaLigjore).join(ProcesverbalBaza, ProcesverbalBaza.baza_id == BazaLigjore.id)
                      .where(ProcesverbalBaza.procesverbal_id == pv.id).order_by(BazaLigjore.titulli)).all()


def mostrat_of(db, pv):
    return db.scalars(select(LlojMostre).join(ProcesverbalMoster, ProcesverbalMoster.lloji_mostres_id == LlojMostre.id)
                      .where(ProcesverbalMoster.procesverbal_id == pv.id).order_by(LlojMostre.id)).all()


def update(db: Session, pv, changes, user):
    """Autosave: apply only the fields sent. Audited when something actually changed."""
    _check_edit(db, pv, user)
    changed = []
    if "inspektoret" in changes:
        rows = [{k: v for k, v in r.items() if k != "vullnetar"} for r in changes.pop("inspektoret") or []]
        before = [(r.inspektori_id, r.emri_plote, r.nr_karteles, r.email, r.telefoni) for r in inspectors_of(db, pv)]
        after = [(r.get("inspektori_id"), r["emri_plote"], r.get("nr_karteles"), r.get("email"), r.get("telefoni"))
                 for r in rows]
        if before != after:
            _set_inspectors(db, pv, rows)
            changed.append("inspektoret")
    if "bazat" in changes:
        ids = changes.pop("bazat") or []
        before = {b.id for b in bazat_of(db, pv)}
        if before != set(ids):
            _set_bazat(db, pv, ids)
            changed.append("bazat")
    if "mostrat" in changes:
        ids = changes.pop("mostrat") or []
        before = {m.id for m in mostrat_of(db, pv)}
        if before != set(ids):
            _set_mostrat(db, pv, ids)
            changed.append("mostrat")
    if "lloji_inspektimit_id" in changes:
        _check_pick(db, LlojInspektimi, changes["lloji_inspektimit_id"], pv.lloji_inspektimit_id,
                    "inspection_type_invalid", TYPE_INVALID)
    # the deviation: a reason from the list OR "Tjetër" with free text — choosing one clears the other
    if changes.get("devijimi_arsyeja_id") is not None and changes.get("devijimi_tjeter"):
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "deviation_both", DEVIATION_BOTH)
    if "devijimi_arsyeja_id" in changes:
        _check_pick(db, ArsyeDevijimi, changes["devijimi_arsyeja_id"], pv.devijimi_arsyeja_id,
                    "deviation_invalid", DEVIATION_INVALID)
        if changes["devijimi_arsyeja_id"] is not None:
            changes["devijimi_tjeter"] = None
    if changes.get("devijimi_tjeter"):
        changes["devijimi_arsyeja_id"] = None
    # the measure: one that asks for a date keeps the date and its label; any other clears both
    if "masa_id" in changes or "masa_data" in changes:
        masa_id = changes.get("masa_id", pv.masa_id)
        masa = db.get(MaseShkallezimi, masa_id) if masa_id is not None else None
        if masa_id is not None and masa is None:
            raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "measure_not_found", MEASURE_NOT_FOUND)
        if masa is not None and masa.kerkon_date:
            changes["masa_emri_dates"] = masa.emri_dates
        else:
            if changes.get("masa_data") is not None:
                raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "measure_no_date", MEASURE_NO_DATE)
            changes.update(masa_data=None, masa_emri_dates=None)
    # the refusal in words belongs only to a refused inspection: "Jo" clears it
    if "pranimi_refuzuar" in changes or "pranimi_refuzuar_pershkrimi" in changes:
        refused = changes.get("pranimi_refuzuar")
        if refused is None:
            refused = pv.pranimi_refuzuar
        if not refused:
            if changes.get("pranimi_refuzuar_pershkrimi"):
                raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "refusal_text_without_refusal",
                               REFUSAL_TEXT_ALONE)
            changes["pranimi_refuzuar_pershkrimi"] = None
    for field, value in changes.items():
        if value is None and field in BOOL_FIELDS:
            continue  # yes/no fields are never empty
        if getattr(pv, field) != value:
            setattr(pv, field, value)
            changed.append(field)
    if changed:
        _audit(db, pv, "procesverbal_ruajtur", user, new={"fushat": changed})
        pv.updated_at = datetime.now()
    db.commit()
    db.refresh(pv)
    return pv


def missing_fields(db: Session, pv):
    missing = [f for f in REQUIRED if f != "inspektoret" and not getattr(pv, f)]
    if not inspectors_of(db, pv):
        missing.insert(REQUIRED.index("inspektoret"), "inspektoret")
    if not pv.me_miratim and not pv.arsyeja_pa_miratim:
        missing.append("arsyeja_pa_miratim")
    masa = db.get(MaseShkallezimi, pv.masa_id) if pv.masa_id else None
    if masa is not None and masa.kerkon_date and pv.masa_data is None:
        missing.append("masa_data")  # the measure asks for a date (e.g. "Afati për përmirësim")
    return missing


def confirm(db: Session, pv, user):
    """'Konfirmo përfundimin': check, lock, move the case on, generate the PDF."""
    # the row locked and read again: confirmed twice at the same moment (two tabs, two team members), the
    # second waits and is refused as already confirmed — one PDF, one audit (STEP 37)
    db.refresh(pv, with_for_update=True)
    _check_edit(db, pv, user)
    missing = missing_fields(db, pv)
    if missing:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "procesverbal_incomplete", INCOMPLETE,
                       extra={"mungojne": missing})
    if pv.data_perfundimit is None:
        pv.data_perfundimit = date.today()  # an edited date is kept
    # the record follows the case team AT CONFIRMATION (e.g. a volunteer the director has since added)
    team = set(team_ids(db, db.get(Kerkese, pv.kerkesa_id)))
    for row in inspectors_of(db, pv):
        row.vullnetar = bool(row.inspektori_id) and row.inspektori_id not in team
    pv.status = "perfunduar"
    pv.perfunduar_nga = user.id
    pv.perfunduar_at = datetime.now()
    kerkese = db.get(Kerkese, pv.kerkesa_id)
    kerkese.status = "procesverbal"
    db.flush()
    attachment = _store_pdf(db, pv, user)
    _audit(db, pv, "procesverbal_perfunduar", user, old={"status": "draft"}, new={
        "status": "perfunduar", "data_perfundimit": pv.data_perfundimit.isoformat(),
        "pdf_attachment_id": attachment.id, "kerkesa_status": "procesverbal",
    })
    db.commit()
    db.refresh(pv)
    return pv


def reopen(db: Session, pv, user):
    """The case team reopens a confirmed procesverbal (back to draft; the case to 'caktuar')."""
    kerkese = db.get(Kerkese, pv.kerkesa_id)
    if pv.status == "perfunduar" and kerkese.status in CLOSED_CASE_STATUSES:
        raise ApiError(status.HTTP_409_CONFLICT, "procesverbal_case_decided", CASE_DECIDED)
    if not can_reopen(db, pv, user):
        raise ApiError(status.HTTP_409_CONFLICT, "procesverbal_not_final", NOT_FINAL)
    from app.services import vendim_gjobe  # (STEP 35; imported here: it imports this module's neighbours)

    active = vendim_gjobe.active_of(db, pv.id)
    if active is not None and active.statusi == "leshuar":
        raise ApiError(status.HTTP_409_CONFLICT, "procesverbal_has_fine", vendim_gjobe.PV_REOPEN_BLOCKED)
    pv.status = "draft"
    if kerkese.status == "procesverbal":
        kerkese.status = EDITABLE_CASE_STATUS
    _audit(db, pv, "procesverbal_rihapur", user, old={"status": "perfunduar"}, new={"status": "draft"})
    db.commit()
    db.refresh(pv)
    return pv


# --- PDF -------------------------------------------------------------------------------------------------

def pdf_data(db: Session, pv):
    masa = db.get(MaseShkallezimi, pv.masa_id) if pv.masa_id else None
    kind = db.get(LlojInspektimi, pv.lloji_inspektimit_id) if pv.lloji_inspektimit_id else None
    reason = db.get(ArsyeDevijimi, pv.devijimi_arsyeja_id) if pv.devijimi_arsyeja_id else None
    data = {c.name: getattr(pv, c.name) for c in Procesverbal.__table__.columns}
    data["masa"] = masa.emri if masa else None
    data["lloji_inspektimit"] = kind.titulli if kind else None
    data["devijimi_arsyeja"] = reason.emri if reason else None
    data["mostrat"] = [m.emri for m in mostrat_of(db, pv)]
    data["inspektoret"] = [dict(emri_plote=r.emri_plote, nr_karteles=r.nr_karteles, email=r.email,
                                telefoni=r.telefoni, vullnetar=r.vullnetar) for r in inspectors_of(db, pv)]
    data["bazat"] = [b.titulli for b in bazat_of(db, pv)]
    data["nenet"] = [dict(neni=n.neni, shkelja=n.shkelja) for n in nenet.confirmed_of(db, pv.kerkesa_id)]
    return data


def _store_pdf(db, pv, user):
    folder = config.UPLOAD_DIR / "procesverbal" / str(pv.id)
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{pv.numri_serik}-{uuid.uuid4().hex[:8]}.pdf"
    (folder / name).write_bytes(build_pdf(pdf_data(db, pv)))
    attachment = Attachment(lloji="dokument", path=f"procesverbal/{pv.id}/{name}", kerkesa_id=pv.kerkesa_id,
                            procesverbal_id=pv.id, uploaded_by=user.id)
    db.add(attachment)
    db.flush()
    return attachment


def latest_pdf(db: Session, pv):
    return db.scalar(select(Attachment).where(Attachment.procesverbal_id == pv.id)
                     .order_by(Attachment.id.desc()).limit(1))


# --- lists ---------------------------------------------------------------------------------------------------

def visible_query(user):
    """The procesverbals the user may see: the confirmed ones for the director (STEP 40), all for the admin;
    the inspector's team cases, the ones they created and the ones they are listed on."""
    query = select(Procesverbal).join(Kerkese, Kerkese.id == Procesverbal.kerkesa_id)
    if user.role == "drejtor":
        query = query.where(Procesverbal.status == "perfunduar")
    if user.role == "inspektor":
        listed = select(ProcesverbalInspektor.procesverbal_id).where(ProcesverbalInspektor.inspektori_id == user.id)
        query = query.where(or_(Kerkese.inspektori_id == user.id, Kerkese.id.in_(ekipi.member_case_ids(user.id)),
                                Procesverbal.inspektori_id == user.id, Procesverbal.id.in_(listed)))
    return query
