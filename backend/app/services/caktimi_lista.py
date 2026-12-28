"""The director's page "Caktimi i rasteve" (STEP 39): which tab a case belongs to, and the search.

Every case is in exactly ONE tab (test_caktimi_tabs walks a case through all of them):

- waiting    new / categorized / waiting for assignment, and an assigned case on which no work started
             whose inspector is on leave today (it needs another inspector: "Ricakto");
- requests   an inspector asked to cancel it (until the director confirms or refuses);
- assigned   every assigned, still open case: from "caktuar" through the procesverbal, the decision and
             the measures to an appeal (before STEP 39 only "caktuar": a case vanished from every tab once its
             procesverbal was confirmed);
- cancelled  cancelled by the director;
- closed     decided and closed in the register.

The search (q) is done here, on the server: every word must be found in one of the case's number, protocol
number, complainant, address / place / village / neighbourhood, subcategory, inspector (or team member) or
the party of its procesverbal / fine decision. The comparison uses utf8mb4_unicode_ci: "ë" = "e", "ç" = "c",
capitals do not matter.
"""

import re

from sqlalchemy import String, and_, cast, exists, func, not_, or_, select
from sqlalchemy.orm import Session, aliased

from app.db.models import (
    Kategori, KerkesaInspektor, Kerkese, LlojParashtrese, Lokacion, Perdorues, Procesverbal, Pushim, VendimGjobe,
)
from app.services import afatet, assignment

TABS = ("waiting", "assigned", "requests", "cancelled", "closed")
WAITING_STATUSES = ("e_re", "kategorizuar", "per_caktim")
ASSIGNED_STATUSES = ("caktuar", "ne_terren", "procesverbal", "vendim_propozuar", "vendim_miratuar", "mase_aktive",
                     "riinspektim", "ankese")
CLOSED_STATUSES = ("anuluar", "mbyllur")
COLLATION = "utf8mb4_unicode_ci"
LIMIT = 500  # a page shows at most this many; the count says how many there are (refine the search)
MAX_WORDS = 6


def inspector_on_leave(today=None):
    """SQL: the case's primary inspector is on a leave that covers today."""
    return exists().where(Pushim.inspektori_id == Kerkese.inspektori_id, *assignment.leave_covers(today)).correlate(Kerkese)


def tab_condition(tab, today=None):
    pending = Kerkese.anulim_kerkuar_nga.is_not(None)
    # assigned, nothing started, and its inspector away: it waits for another inspector
    stranded = and_(Kerkese.status == "caktuar", inspector_on_leave(today))
    if tab == "waiting":
        return and_(not_(pending), or_(Kerkese.status.in_(WAITING_STATUSES), stranded))
    if tab == "requests":
        return and_(pending, Kerkese.status.not_in(CLOSED_STATUSES))
    if tab == "assigned":
        return and_(not_(pending), Kerkese.status.in_(ASSIGNED_STATUSES), not_(stranded))
    if tab == "cancelled":
        return Kerkese.status == "anuluar"
    if tab == "closed":
        return Kerkese.status == "mbyllur"
    raise ValueError(tab)


ORDER = {
    "waiting": (Kerkese.created_at, Kerkese.id),  # the oldest first, as the queue
    "requests": (Kerkese.anulim_kerkuar_at, Kerkese.id),
    "assigned": (Kerkese.caktuar_at.desc(), Kerkese.id.desc()),
    "cancelled": (Kerkese.anuluar_at.desc(), Kerkese.id.desc()),
    "closed": (Kerkese.data_perfundimit.desc(), Kerkese.id.desc()),
}


# --- the search -------------------------------------------------------------------------------------

def words(q):
    """The search words: at most 6, each at most 60 characters."""
    return [word[:60] for word in re.split(r"\s+", (q or "").strip()) if word][:MAX_WORDS]


def _like(column, word):
    escaped = word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return column.collate(COLLATION).like(f"%{escaped}%", escape="\\")


def _inside(*conditions):
    """EXISTS over the case's own rows: correlated to kerkesat only, so it works the same inside a query that
    already joins lokacionet / kategorite / perdoruesit (the map)."""
    return exists().where(*conditions).correlate(Kerkese)


def _word_matches(word):
    member = aliased(Perdorues)
    return or_(
        _like(Kerkese.numri_gjurmimit, word),
        _like(Kerkese.numri_protokollit, word),
        _like(Kerkese.aplikuesi_emri, word),
        _like(Kerkese.aplikuesi_mbiemri, word),
        _like(Kerkese.aplikuesi_adresa, word),
        _inside(Lokacion.id == Kerkese.lokacion_id, or_(
            _like(Lokacion.pershkrimi, word), _like(Lokacion.vendbanimi, word), _like(Lokacion.lagjja, word))),
        _inside(Kategori.id == Kerkese.kategori_id, _like(Kategori.emri, word)),
        _inside(Perdorues.id == Kerkese.inspektori_id, or_(_like(Perdorues.emri, word), _like(Perdorues.mbiemri, word))),
        exists(select(KerkesaInspektor.id).join(member, member.id == KerkesaInspektor.inspektori_id).where(
            KerkesaInspektor.kerkesa_id == Kerkese.id, KerkesaInspektor.aktiv.is_(True),
            or_(_like(member.emri, word), _like(member.mbiemri, word)))).correlate(Kerkese),
        _inside(Procesverbal.kerkesa_id == Kerkese.id, _like(Procesverbal.subjekti, word)),
        # the fined party (a JSON object: its text, the names / business in it)
        _inside(VendimGjobe.kerkesa_id == Kerkese.id, _like(cast(VendimGjobe.pala, String(2000)), word)),
    )


def search_condition(q):
    """Every word somewhere in the case (None: no search)."""
    found = [_word_matches(word) for word in words(q)]
    return and_(*found) if found else None


# --- the page ----------------------------------------------------------------------------------------

def counts(db: Session, q=None, today=None):
    """{tab: how many cases} (with the search, when there is one)."""
    search = search_condition(q)
    extra = [search] if search is not None else []
    return {tab: db.scalar(select(func.count()).select_from(Kerkese).where(tab_condition(tab, today), *extra)) or 0
            for tab in TABS}


def rows(db: Session, tab, q=None, today=None, limit=LIMIT):
    search = search_condition(q)
    query = select(Kerkese).where(tab_condition(tab, today))
    if search is not None:
        query = query.where(search)
    return db.scalars(query.order_by(*ORDER[tab]).limit(limit)).all()


def on_leave_ids(db: Session, today=None):
    return set(db.scalars(assignment.on_leave_today(today)))


class Deadlines:
    """The legal deadline of the cases of a page, the submission types loaded once."""

    def __init__(self, db: Session):
        self.days = {t.id: t.afati_dite for t in db.scalars(select(LlojParashtrese))}

    def of(self, case, today=None):
        days = case.afati_dite or self.days.get(case.lloji_parashtreses_id) or afatet.GENERAL_DEADLINE_DAYS
        info = afatet.compute(afatet.start_date(case), days, case.afat_shtyrje_data, case.data_perfundimit,
                              case.rezultati, today=today)
        return {"afati_efektiv": info["afati_efektiv"], "dite_mbetur": info["dite_mbetur"],
                "gjendja_afatit": info["gjendja_afatit"]}
