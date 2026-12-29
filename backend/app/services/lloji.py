"""The submission type and legal deadline of a request (STEP 26) — human in the loop.

The AI only SUGGESTS a type (kerkesa_ai.lloji_propozuar_id, with a confidence) when it
categorizes the request; the deadline comes from the type (LPPA Art. 98: the special law's
deadline, else 45 days; Art. 127: an appeal within 30 days) and the legal basis is grounded in
the legal knowledge base (app/ai/ligjet.py). Until an officer confirms, the case keeps the
provisional default from the citizen's own choice (kerkese / ankese) and the deadline runs from
submission. Confirming (or choosing another type, with an editable number of days) is the only
way the case's type / deadline change here; who and when is stored and audited.

Who confirms: an inspector (any one before the request is assigned, then only the case team)
or the director. Locked once the case is closed or cancelled.
"""

from datetime import datetime

from fastapi import status
from sqlalchemy.orm import Session

from app.ai import ligjet, rag
from app.core import config
from app.core.errors import ApiError
from app.db.models import AuditLog, LlojParashtrese, Perdorues
from app.services import ekipi
from app.services.kategorizim import active_types, ai_row

CLOSED_STATUSES = ("anuluar", "mbyllur")
NOT_ALLOWED = "Llojin dhe afatin i konfirmon inspektori i kërkesës (ose drejtori)"
CASE_CLOSED = "Kërkesa është mbyllur ose anuluar: lloji dhe afati nuk ndryshohen"
TYPE_INVALID = "Lloji i zgjedhur nuk ekziston ose është joaktiv"


def may_confirm(db: Session, kerkese, user):
    return user.role == "drejtor" or (user.role == "inspektor" and (
        kerkese.status in ekipi.UNASSIGNED_STATUSES or ekipi.is_member(db, kerkese, user.id)))


def locked(kerkese):
    return kerkese.status in CLOSED_STATUSES


def confirmed(kerkese):
    return kerkese.lloji_konfirmuar_at is not None


def grounded_basis(db: Session, kind):
    """The article behind a type's legal basis: the exact article when the basis names a law and
    an article stored in the knowledge base, otherwise the closest article by meaning. None when
    the knowledge base is not built (the UI then shows the type's own basis text)."""
    numri, neni = ligjet.parse_reference(kind.baza_ligjore)
    exact = ligjet.find_article(db, numri, neni)
    if exact:
        article, doc = exact
        return {**ligjet.article_out(doc.numri, doc.titulli, article.numri_nenit, article.titulli, article.teksti,
                                     article.tekst_zyrtar), "perputhja": "e_sakte"}
    query = " ".join(filter(None, [kind.emri, kind.pershkrimi, kind.baza_ligjore]))
    try:
        found = ligjet.search(query, k=1)
    except rag.RagUnavailable:
        return None
    return {**found[0], "perputhja": "sipas_kuptimit"} if found else None


def suggestion(db: Session, kerkese):
    proposal = ai_row(db, kerkese)
    kind = db.get(LlojParashtrese, proposal.lloji_propozuar_id) if proposal and proposal.lloji_propozuar_id else None
    if kind is None:
        return None
    confidence = proposal.besueshmeria_llojit
    return {
        "lloji": kind,
        "afati_dite": kind.afati_dite,
        "besueshmeria": confidence,
        "verifiko": confidence is None or confidence < config.LLOJI_MIN_CONFIDENCE,
        "baza": grounded_basis(db, kind),
    }


def view(db: Session, kerkese, user):
    current = db.get(LlojParashtrese, kerkese.lloji_parashtreses_id) if kerkese.lloji_parashtreses_id else None
    who = db.get(Perdorues, kerkese.lloji_konfirmuar_nga) if kerkese.lloji_konfirmuar_nga else None
    return {
        "kerkesa_id": kerkese.id,
        "aktuali": {
            "lloji": current,
            "afati_dite": kerkese.afati_dite or (current.afati_dite if current else None),
            "konfirmuar": confirmed(kerkese),
            "konfirmuar_nga": who,
            "konfirmuar_at": kerkese.lloji_konfirmuar_at,
        },
        "sugjerimi": suggestion(db, kerkese),
        "llojet": active_types(db),
        "mund_te_konfirmoje": not locked(kerkese) and may_confirm(db, kerkese, user),
        "bllokuar": locked(kerkese),
    }


def confirm(db: Session, kerkese, user, lloji_id, afati_dite):
    """The officer's decision: the type (the AI's suggestion or another) and the number of days
    (the type's, or edited). Recorded with who / when and audited (eshte_ai=false)."""
    if not may_confirm(db, kerkese, user):
        raise ApiError(status.HTTP_403_FORBIDDEN, "lloji_not_allowed", NOT_ALLOWED)
    if locked(kerkese):
        raise ApiError(status.HTTP_409_CONFLICT, "lloji_case_closed", CASE_CLOSED)
    kind = db.get(LlojParashtrese, lloji_id)
    if kind is None or not kind.aktiv:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "lloji_invalid", TYPE_INVALID)
    proposal = ai_row(db, kerkese)
    suggested_id = proposal.lloji_propozuar_id if proposal else None
    if suggested_id is None:
        veprimi = "lloji_manual"
    elif suggested_id == kind.id and afati_dite == kind.afati_dite:
        veprimi = "lloji_konfirmuar"
    else:
        veprimi = "lloji_korrigjuar"
    old = {"lloji_parashtreses_id": kerkese.lloji_parashtreses_id, "afati_dite": kerkese.afati_dite,
           "konfirmuar": confirmed(kerkese), "lloji_ai": suggested_id,
           "besueshmeria_ai": proposal.besueshmeria_llojit if proposal else None}
    kerkese.lloji_parashtreses_id = kind.id
    kerkese.afati_dite = afati_dite
    kerkese.lloji_konfirmuar_nga = user.id
    kerkese.lloji_konfirmuar_at = datetime.now().replace(microsecond=0)
    db.add(AuditLog(perdoruesi_id=user.id, veprimi=veprimi, entiteti="kerkesa", entitet_id=kerkese.id,
                    kerkesa_id=kerkese.id, vlera_vjeter=old, eshte_ai=False,
                    vlera_re={"lloji_parashtreses_id": kind.id, "lloji": kind.emri, "afati_dite": afati_dite}))
    db.commit()
    db.refresh(kerkese)
    return kerkese
