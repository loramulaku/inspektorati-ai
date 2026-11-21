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

The AI suggestions reuse what is already saved (the AI summary / extracted
subject and location) plus the local legal search (no Gemini call, no quota).
"""

import logging
import re
import uuid
from datetime import date, datetime

from fastapi import status
from sqlalchemy import Integer, cast, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai import rag
from app.ai.prompt import SUBCATEGORY_NAMES
from app.core import config
from app.core.errors import ApiError
from app.db.models import (
    Attachment,
    AuditLog,
    BazaLigjore,
    Kategori,
    Kerkese,
    Lokacion,
    MaseShkallezimi,
    Perdorues,
    Procesverbal,
    ProcesverbalBaza,
    ProcesverbalInspektor,
    Subjekt,
)
from app.services import ekipi
from app.services.kategorizim import ai_row, sector
from app.services.procesverbal_pdf import build_pdf

log = logging.getLogger(__name__)

SERIAL_PATTERN = re.compile(r"^PV-(\d{4})-(\d{4,})$")
EDITABLE_CASE_STATUS = "caktuar"

NOT_FOUND = "Procesverbali nuk u gjet"
EXISTS = "Kjo kërkesë ka tashmë një procesverbal"
NOT_IN_TEAM = "Vetëm inspektorët e ekipit të kërkesës mund ta plotësojnë procesverbalin"
CASE_NOT_ACTIVE = "Procesverbali mund të plotësohet vetëm për një kërkesë të caktuar"
FINAL = "Procesverbali është konfirmuar dhe nuk mund të ndryshohet"
NOT_FINAL = "Procesverbali nuk është konfirmuar ende"
INCOMPLETE = "Plotësoni fushat e detyrueshme para konfirmimit"
MEASURE_NOT_FOUND = "Masa e zgjedhur nuk ekziston"
BAZA_INVALID = "Baza ligjore e zgjedhur nuk ekziston ose është joaktive"
INSPECTOR_INVALID = "Inspektori i zgjedhur nuk ekziston"
FORBIDDEN = "Nuk keni qasje në këtë procesverbal"

# The fields checked by "Konfirmo përfundimin" (the rest may stay empty).
REQUIRED = ["data_fillimit", "ora_fillimit", "subjekti", "adresa", "inspektoret", "lloji_inspektimit", "gjetjet",
            "ora_perfundimit"]
# The fields an AI suggestion may fill (the UI marks them until they are edited).
AI_FIELDS = ["objekti_inspektuar", "gjetjet", "vendimi_nr_katalogut", "vendimi_neni", "vendimi_gjoba",
             "vendimi_duhet_verifikuar"]
BOOL_FIELDS = {"me_miratim", "pranimi_refuzuar", "munguar_perfaqesuesi", "miratimi_fizikisht",
               "vendimi_duhet_verifikuar"}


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

def top_article(query, nenkategoria):
    """The closest catalog article (local RAG, scoped to the subcategory), or None if the
    index is not available. Never raises: a missing suggestion must not block the draft."""
    if not query:
        return None
    try:
        results = rag.search(query, 1, nenkategoria=nenkategoria if nenkategoria in SUBCATEGORY_NAMES else None)
    except Exception as error:  # index missing, model not downloaded, …
        log.warning("procesverbal: no article suggestion (%s)", error)
        return None
    return results[0] if results else None


def suggestions(db: Session, kerkese):
    """{field: value} the AI suggests, plus the matched article (or {} without AI data)."""
    ai = ai_row(db, kerkese)
    kategori = db.get(Kategori, kerkese.kategori_id) if kerkese.kategori_id else None
    summary = ai.permbledhja if ai else None
    fields = {}
    objekt = ", ".join(v for v in ((ai.subjekti_nxjerre, ai.lokacioni_nxjerre) if ai else ()) if v)
    if objekt:
        fields["objekti_inspektuar"] = objekt
    article = top_article(summary or kerkese.teksti_origjinal, kategori.emri if kategori else None)
    findings = [summary] if summary else []
    if article:
        findings.append(f'Shkelja e mundshme: {article["shkelja"]} ({article["neni"]}).')
        fields.update(
            vendimi_nr_katalogut=article["nr"],
            vendimi_neni=article["neni"][:255],
            vendimi_gjoba=f'{article["gjoba"]} — {article["neni_ndeshkues"]}'[:255],
            vendimi_duhet_verifikuar=bool(article["denimi_i_pasigurt"]),
        )
    if findings:
        fields["gjetjet"] = "\n".join(findings)
    if not fields:
        return None
    return {
        "fushat": fields,
        "neni": {k: article[k] for k in ("nr", "neni", "ngjashmeria", "perputhje_e_dobet", "denimi_i_pasigurt")}
        if article else None,
    }


def measure_for_level(db: Session, level):
    """The standard measure of the escalation step chosen at categorization."""
    if not level:
        return None
    parent = sector(db)
    return db.scalar(select(MaseShkallezimi).where(
        MaseShkallezimi.rendi == level, *( [MaseShkallezimi.kategori_id == parent.id] if parent else [])))


def defaults(db: Session, kerkese):
    """Every field the system can fill from the case (subject, address, team, type, measure)."""
    subjekt = db.get(Subjekt, kerkese.subjekt_id) if kerkese.subjekt_id else None
    lokacion = db.get(Lokacion, kerkese.lokacion_id) if kerkese.lokacion_id else None
    ai = ai_row(db, kerkese)
    masa = measure_for_level(db, kerkese.shkallezim_nivel)
    return dict(
        data_fillimit=date.today(),
        subjekti=(subjekt.emri if subjekt else None) or (ai.subjekti_nxjerre if ai else None),
        udhehequr_nga=subjekt.kontakti if subjekt else None,
        adresa=(subjekt.adresa if subjekt else None) or (lokacion.pershkrimi if lokacion else None)
        or (ai.lokacioni_nxjerre if ai else None),
        lloji_inspektimit="sipas_ankeses" if kerkese.lloji == "ankese" else None,
        me_miratim=True,
        masa_id=masa.id if masa else None,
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
    if user.role in ("drejtor", "admin"):
        return True
    kerkese = db.get(Kerkese, pv.kerkesa_id)
    return (ekipi.is_member(db, kerkese, user.id) or pv.inspektori_id == user.id
            or user.id in acting_ids(db, pv))


def can_edit(db: Session, pv, user):
    kerkese = db.get(Kerkese, pv.kerkesa_id)
    return (user.role == "inspektor" and pv.status == "draft" and kerkese.status == EDITABLE_CASE_STATUS
            and ekipi.is_member(db, kerkese, user.id))


def can_reopen(db: Session, pv, user):
    return user.role == "drejtor" and pv.status == "perfunduar"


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


def _set_inspectors(db, pv, rows):
    ids = [r["inspektori_id"] for r in rows if r.get("inspektori_id")]
    if ids:
        found = set(db.scalars(select(Perdorues.id).where(Perdorues.id.in_(ids), Perdorues.role == "inspektor")))
        if found != set(ids):
            raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "inspector_not_found", INSPECTOR_INVALID)
    for old in db.scalars(select(ProcesverbalInspektor).where(ProcesverbalInspektor.procesverbal_id == pv.id)):
        db.delete(old)
    db.flush()
    for order, row in enumerate(rows):
        db.add(ProcesverbalInspektor(procesverbal_id=pv.id, renditja=order, **row))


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


def update(db: Session, pv, changes, user):
    """Autosave: apply only the fields sent. Audited when something actually changed."""
    _check_edit(db, pv, user)
    changed = []
    if "inspektoret" in changes:
        rows = changes.pop("inspektoret") or []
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
    if changes.get("masa_id") is not None and db.get(MaseShkallezimi, changes["masa_id"]) is None:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "measure_not_found", MEASURE_NOT_FOUND)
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
    return missing


def confirm(db: Session, pv, user):
    """'Konfirmo përfundimin': check, lock, move the case on, generate the PDF."""
    _check_edit(db, pv, user)
    missing = missing_fields(db, pv)
    if missing:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "procesverbal_incomplete", INCOMPLETE,
                       extra={"mungojne": missing})
    if pv.data_perfundimit is None:
        pv.data_perfundimit = date.today()  # an edited date is kept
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
    """The director reopens a confirmed procesverbal (back to draft; the case to 'caktuar')."""
    if not can_reopen(db, pv, user):
        raise ApiError(status.HTTP_409_CONFLICT, "procesverbal_not_final", NOT_FINAL)
    kerkese = db.get(Kerkese, pv.kerkesa_id)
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
    data = {c.name: getattr(pv, c.name) for c in Procesverbal.__table__.columns}
    data["masa"] = masa.emri if masa else None
    data["inspektoret"] = [dict(emri_plote=r.emri_plote, nr_karteles=r.nr_karteles, email=r.email,
                                telefoni=r.telefoni) for r in inspectors_of(db, pv)]
    data["bazat"] = [b.titulli for b in bazat_of(db, pv)]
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
    """The procesverbals the user may see: all for director / admin; the inspector's
    team cases, the ones they created and the ones they are listed on."""
    query = select(Procesverbal).join(Kerkese, Kerkese.id == Procesverbal.kerkesa_id)
    if user.role == "inspektor":
        listed = select(ProcesverbalInspektor.procesverbal_id).where(ProcesverbalInspektor.inspektori_id == user.id)
        query = query.where(or_(Kerkese.inspektori_id == user.id, Kerkese.id.in_(ekipi.member_case_ids(user.id)),
                                Procesverbal.inspektori_id == user.id, Procesverbal.id.in_(listed)))
    return query
