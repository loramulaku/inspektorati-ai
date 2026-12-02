"""The case register ("Evidenca e lëndëve") and the statistical report ("Raporti statistikor").

Rows are every kërkesë / ankesë in `kerkesat` (except cancelled ones) and every appeal in
`ankesat`; the period filter applies to the deadline start (data_fillimit). The report is
computed from the very same rows, so its numbers always match the register's.
"""

from datetime import date, datetime

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.db.models import (
    Ankese,
    AuditLog,
    Kerkese,
    KerkeseAI,
    LlojParashtrese,
    Perdorues,
    Procesverbal,
    Vendim,
)
from app.services import afatet

CLOSING_RESULTS = ("miratuar", "refuzuar", "hedhur_poshte")
DESCRIPTION_CHARS = 120

NOT_FOUND = "Lënda nuk u gjet"
CANCELLED = "Një lëndë e anuluar nuk ndryshohet në evidencë"
PROTOCOL_TAKEN = "Ky numër protokolli i është dhënë një lënde tjetër"
TYPE_INVALID = "Lloji i parashtresës nuk ekziston ose është joaktiv"
END_REQUIRED = "Shënoni datën e përfundimit për lëndën e vendosur"
END_INVALID = "Data e përfundimit duhet të jetë ndërmjet datës së fillimit dhe sot"
START_INVALID = "Data e fillimit nuk mund të jetë në të ardhmen ose pas datës së përfundimit"
OFFICER_INVALID = "Zyrtari që vendosi nuk ekziston"


def _short(text):
    text = " ".join((text or "").split())
    return text if len(text) <= DESCRIPTION_CHARS else text[:DESCRIPTION_CHARS - 1].rstrip() + "…"


def _person(user):
    return {"id": user.id, "emri": user.emri, "mbiemri": user.mbiemri} if user else None


def _row(db, case, burimi, lloji, numri_gjurmimit, parashtruesi, pershkrimi, today, types, users):
    start = afatet.start_date(case)
    days = afatet.deadline_days(db, case)
    info = afatet.compute(start, days, case.afat_shtyrje_data, case.data_perfundimit, case.rezultati, today=today)
    kind = types.get(case.lloji_parashtreses_id)
    return {
        "id": case.id, "burimi": burimi, "lloji": lloji, "numri_gjurmimit": numri_gjurmimit,
        "numri_protokollit": case.numri_protokollit, "parashtruesi": parashtruesi, "pershkrimi": pershkrimi,
        "afati_dite": days, "lloji_parashtreses": {"id": kind.id, "emri": kind.emri} if kind else None,
        # a kërkesë's type / deadline confirmed by an officer (false = the provisional default)
        "lloji_konfirmuar": getattr(case, "lloji_konfirmuar_at", None) is not None if burimi == "kerkese" else True,
        "rezultati": case.rezultati, "status": getattr(case, "status", None), "data_fillimit": start,
        "data_perfundimit": case.data_perfundimit, "afat_shtyrje_data": case.afat_shtyrje_data,
        "afat_shtyrje_arsye": case.afat_shtyrje_arsye,
        "zyrtari": _person(users.get(case.zyrtari_vendosi_id)) if case.zyrtari_vendosi_id else None,
        "numri_references_dokumentit": case.numri_references_dokumentit, **info,
    }


def all_rows(db: Session, today=None):
    today = today or date.today()
    types = {t.id: t for t in db.scalars(select(LlojParashtrese))}
    users = {u.id: u for u in db.scalars(select(Perdorues))}
    summaries = dict(db.execute(select(KerkeseAI.kerkesa_id, KerkeseAI.permbledhja)).all())
    rows = []
    for case in db.scalars(select(Kerkese).where(Kerkese.status != "anuluar")):
        rows.append(_row(db, case, "kerkese", case.lloji, case.numri_gjurmimit,
                         f"{case.aplikuesi_emri} {case.aplikuesi_mbiemri}",
                         _short(summaries.get(case.id) or case.teksti_origjinal), today, types, users))
    for appeal in db.scalars(select(Ankese)):
        vendim = db.get(Vendim, appeal.vendim_id)
        kerkese = db.get(Kerkese, vendim.kerkesa_id) if vendim else None
        rows.append(_row(db, appeal, "ankese", "ankese", kerkese.numri_gjurmimit if kerkese else None,
                         f"{kerkese.aplikuesi_emri} {kerkese.aplikuesi_mbiemri}" if kerkese else "",
                         _short(appeal.arsyeja), today, types, users))
    return sorted(rows, key=lambda r: (r["data_fillimit"], r["burimi"], r["id"]))


def register(db: Session, nga=None, deri=None, lloji=None, statusi=None, brenda_afatit=None, today=None):
    """{rreshtat, permbledhje} for the filters (brenda_afatit = 'po' / 'jo', decided cases only)."""
    rows = [r for r in all_rows(db, today)
            if (nga is None or r["data_fillimit"] >= nga) and (deri is None or r["data_fillimit"] <= deri)]
    if lloji is not None:
        rows = [r for r in rows if r["lloji_parashtreses"] and r["lloji_parashtreses"]["id"] == lloji]
    if statusi:
        rows = [r for r in rows if r["rezultati"] == statusi]
    if brenda_afatit in ("po", "jo"):
        rows = [r for r in rows if r["brenda_afatit"] is (brenda_afatit == "po")]
    return {"rreshtat": rows, "permbledhje": afatet.summarize(rows)}


def report(db: Session, nga=None, deri=None, today=None):
    """The statistical report of the period: the register's numbers, laid out like the official sheet."""
    summary = register(db, nga, deri, today=today)["permbledhje"]
    return {
        "periudha": {"nga": nga, "deri": deri},
        "te_drejtuara": summary["totali"]["lende"],
        "te_shqyrtuara": summary["totali"]["te_shqyrtuara"],
        "brenda_afatit": summary["brenda_afatit"],
        "sipas_afatit": summary["sipas_afatit"],
        "totali": summary["totali"],
    }


# --- editing a case's register fields ----------------------------------------------------------------------

def get_case(db: Session, burimi, case_id):
    case = db.get(Kerkese if burimi == "kerkese" else Ankese, case_id)
    if case is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "lenda_not_found", NOT_FOUND)
    if burimi == "kerkese" and case.status == "anuluar":
        raise ApiError(status.HTTP_409_CONFLICT, "lenda_cancelled", CANCELLED)
    return case


def _reopen_status(db, kerkese):
    confirmed = db.scalar(select(func.count()).select_from(Procesverbal).where(
        Procesverbal.kerkesa_id == kerkese.id, Procesverbal.status == "perfunduar"))
    if confirmed:
        return "procesverbal"
    return "caktuar" if kerkese.inspektori_id else "per_caktim"


def _value(v):
    return v.isoformat() if isinstance(v, date) else v


def update_case(db: Session, burimi, case, data, user, today=None):
    """Apply the fields sent in `data` (EvidencaPatch); validates, closes / reopens, audits."""
    today = today or date.today()
    changes = data.model_dump(exclude_unset=True)
    tracked = ("numri_protokollit", "lloji_parashtreses_id", "afati_dite", "data_fillimit", "afat_shtyrje_data",
               "afat_shtyrje_arsye", "rezultati", "data_perfundimit", "numri_references_dokumentit",
               "zyrtari_vendosi_id", "status")
    before = {k: _value(getattr(case, k, None)) for k in tracked}

    if "numri_protokollit" in changes:
        case.numri_protokollit = (changes["numri_protokollit"] or "").strip() or None
    if "lloji_parashtreses_id" in changes:
        kind = db.get(LlojParashtrese, changes["lloji_parashtreses_id"]) if changes["lloji_parashtreses_id"] else None
        if kind is None or not kind.aktiv:
            raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "lloji_invalid", TYPE_INVALID)
        case.lloji_parashtreses_id = kind.id
        if changes.get("afati_dite") is None:
            case.afati_dite = kind.afati_dite  # the type's days, unless edited in the same request
    if changes.get("afati_dite") is not None:
        case.afati_dite = changes["afati_dite"]
    if burimi == "kerkese" and (changes.get("lloji_parashtreses_id") is not None
                                or changes.get("afati_dite") is not None):
        # the director set the type / deadline: a human confirmation (STEP 26)
        case.lloji_konfirmuar_nga = user.id
        case.lloji_konfirmuar_at = datetime.now().replace(microsecond=0)
    if changes.get("data_fillimit") is not None:
        case.data_fillimit = changes["data_fillimit"]
    if "numri_references_dokumentit" in changes:
        case.numri_references_dokumentit = (changes["numri_references_dokumentit"] or "").strip() or None

    # the decision
    result = changes.get("rezultati") or case.rezultati
    if "rezultati" in changes or "data_perfundimit" in changes or "zyrtari_vendosi_id" in changes:
        if result == afatet.OPEN:
            case.rezultati, case.data_perfundimit, case.zyrtari_vendosi_id = afatet.OPEN, None, None
        else:
            end = changes.get("data_perfundimit") or case.data_perfundimit
            if end is None:
                raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "end_required", END_REQUIRED)
            officer_id = changes.get("zyrtari_vendosi_id") or case.zyrtari_vendosi_id or user.id
            if db.get(Perdorues, officer_id) is None:
                raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "officer_invalid", OFFICER_INVALID)
            case.rezultati, case.data_perfundimit, case.zyrtari_vendosi_id = result, end, officer_id

    start = afatet.start_date(case)
    if start > today or (case.data_perfundimit and case.data_perfundimit < start):
        if "data_fillimit" in changes:
            raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "start_invalid", START_INVALID)
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "end_invalid", END_INVALID)
    if case.data_perfundimit and case.data_perfundimit > today:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "end_invalid", END_INVALID)

    # the one-time extension (LPPA Art. 99)
    if changes.get("afat_shtyrje_data") is not None:
        afatet.check_extension(start, afatet.deadline_days(db, case), changes["afat_shtyrje_data"],
                               changes.get("afat_shtyrje_arsye"), already=case.afat_shtyrje_data is not None,
                               decided=case.rezultati != afatet.OPEN, today=today)
        case.afat_shtyrje_data = changes["afat_shtyrje_data"]
        case.afat_shtyrje_arsye = changes["afat_shtyrje_arsye"].strip()

    # the workflow status follows the decision (kerkesat only)
    if burimi == "kerkese":
        if case.rezultati in CLOSING_RESULTS:
            case.status = "mbyllur"
        elif case.status == "mbyllur":
            case.status = _reopen_status(db, case)

    after = {k: _value(getattr(case, k, None)) for k in tracked}
    old = {k: v for k, v in before.items() if after[k] != v}
    new = {k: after[k] for k in old}
    if old:
        kerkesa_id = case.id if burimi == "kerkese" else (db.get(Vendim, case.vendim_id).kerkesa_id)
        db.add(AuditLog(perdoruesi_id=user.id, veprimi="evidenca_ndryshuar", entiteti=burimi, entitet_id=case.id,
                        kerkesa_id=kerkesa_id, vlera_vjeter=old, vlera_re=new))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ApiError(status.HTTP_409_CONFLICT, "protocol_taken", PROTOCOL_TAKEN) from None
    return case
