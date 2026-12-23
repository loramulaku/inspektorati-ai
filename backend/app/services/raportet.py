"""The inspectors' work reports (STEP 30): weekly, six-month and annual.

Weekly (the official template, docs/30): one row per procesverbal — draft or confirmed — dated in
the week (Monday–Sunday: weekend work is not lost) where the inspector is on the acting team
(volunteers included), plus the activities the inspector adds by hand. The cells are filled from
the data; Gemini only words "Veprimi" and "Hapi pasues" (app/ai/raporti.py), else template text.
Every cell stays editable until the report is sent; "Rifresko nga sistemi" never changes a cell the
inspector edited.

Six-month / annual: the numbers come from the SYSTEM (procesverbals, measures, Evidenca), per month;
the activities from the period's weekly reports. The director's consolidated report does the same
for all inspectors (inspektori_id NULL).

Workflow: draft → "Dërgo te drejtori" → derguar (locked; the directors are notified) → the director
"Prano" (pranuar) or "Kthe për korrigjim" with a comment (kthyer; the inspector is notified, edits,
sends again). Everything is audited (entiteti "raport").

The complainant's name never appears: only the initials ("pala E.M."), also inside the findings
text before it is written into a row or sent to the AI (complainant confidentiality, Ligji 08/L-067).
"""

import asyncio
import hashlib
import json
import logging
import re
from datetime import date, datetime, time, timedelta

from fastapi import status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai import raporti as ai
from app.core import config
from app.core.errors import ApiError
from app.db.models import (
    AuditLog,
    Kategori,
    Kerkese,
    KerkesaInspektor,
    LlojInspektimi,
    Lokacion,
    MaseShkallezimi,
    Njoftim,
    Perdorues,
    Procesverbal,
    ProcesverbalInspektor,
    Pushim,
    Raport,
    RaportRresht,
    Subjekt,
)
from app.services import afatet
from app.services import raportet_periudha as periudha
from app.services.kategorizim import sector

log = logging.getLogger(__name__)

LLOJET = periudha.LLOJET
PERIOD_TYPES = ("gjashtemujor", "vjetor")
SENT = ("derguar", "pranuar")
EDITABLE = ("draft", "kthyer")
CELLS = ("subjekti_vendi", "aktiviteti", "veprimi", "hapi_pasues")
PHRASED = ("veprimi", "hapi_pasues")
TEXT_PARTS = ("permbledhja", "sfidat", "shenime")
EMPTY = "—"
fmt = periudha.fmt

TITLES = {"javor": "Raporti javor i punës së inspekcionit",
          "gjashtemujor": "Raporti gjashtëmujor i punës së inspekcionit",
          "vjetor": "Raporti vjetor i punës së inspekcionit"}
NAMES = {"javor": "javor", "gjashtemujor": "gjashtëmujor", "vjetor": "vjetor"}

# the seeded inspection types (migration 0011), by title
PLANNED = "Inspektim i planifikuar"
COMPLAINT = "Inspektim sipas ankesës/parashtresës"
REINSPECTION = "Riinspektim"
JOINT = "Inspektim i përbashkët"
FOLLOW_UP = "Përcjellje e zbatimit të urdhëresave"
MONITORING = "Vazhdon monitorimi."

# "Shto aktivitet": the activity types of a manual row
MANUAL_TYPES = {"inspektim": "Inspektim në terren", "monitorim": "Monitorim", "percjellje": FOLLOW_UP,
                "administrative": "Punë administrative", "tjeter": "Tjetër"}
ADMIN_ROW = {"subjekti_vendi": EMPTY, "aktiviteti": "Punë administrative.",
             "veprimi": "Kam kryer punë administrative në zyrë.", "hapi_pasues": ""}
OTHER_GROUP = "Të tjera"

# "Inspektim në terren për …" — the subcategories of migration 0003 in words
SUBCATEGORY_WORDS = {
    "Ujë & Kanalizim": "furnizimin me ujë dhe kanalizimin",
    "Mbeturina & Pastërti": "kontrollin e pastërtisë dhe të hedhjes së mbeturinave",
    "Rrugë & Trotuar / Gërmime": "gjendjen e rrugëve, trotuareve dhe gërmimeve",
    "Gjelbërim & Parqe": "gjelbërimin dhe parqet publike",
    "Kafshë & Qarkullim": "kafshët në hapësirat publike",
    "Parkim": "parkimin e automjeteve",
    "Transport publik": "hapësirat e transportit publik",
    "Reklama & Dekor": "reklamat dhe mbishkrimet",
    "Varreza": "mirëmbajtjen e varrezave",
    "Ngrohje qendrore": "ngrohjen qendrore",
    "Ndriçim publik": "ndriçimin publik",
    "Tregje": "rendin dhe pastërtinë në tregje",
}

NOT_FOUND = "Raporti nuk u gjet"
FORBIDDEN = "Nuk keni qasje në këtë raport"
LOCKED = "Raporti është dërguar te drejtori dhe nuk mund të ndryshohet"
NOT_SENT = "Raporti nuk është dërguar te drejtori"
COMMENT_REQUIRED = "Shkruani arsyen e kthimit për korrigjim"
TYPE_INVALID = "Lloji i raportit nuk është i vlefshëm"
CONSOLIDATED_TYPE = "Raporti i konsoliduar bëhet vetëm për periudhë gjashtëmujore ose vjetore"
CONSOLIDATED_NOT_SENT = "Raporti i konsoliduar nuk dërgohet: e ruan dhe e printon drejtori"
ROWS_WEEKLY_ONLY = "Rreshtat i ka vetëm raporti javor"
ROW_NOT_FOUND = "Rreshti nuk u gjet"
ROW_SYSTEM = "Vetëm aktivitetet e shtuara me dorë mund të fshihen"
ROW_DATE = "Data e aktivitetit duhet të jetë brenda javës së raportit"
ACTIVITY_TYPE = "Zgjidhni llojin e aktivitetit nga lista"


# --- small helpers ------------------------------------------------------------------------------------

def full_name(user):
    return f"{user.emri} {user.mbiemri}" if user else None


def initials(first, last):
    """"Emine Morina" → "E.M." (the first letter of the first name and of the surname)."""
    parts = [p for p in (first or "").split()[:1] + (last or "").split()[:1] if p]
    return "".join(f"{p[0].upper()}." for p in parts) or None


def party(kerkese):
    """The complainant as initials, or None (anonymous / no name)."""
    if kerkese is None or kerkese.anonim:
        return None
    return initials(kerkese.aplikuesi_emri, kerkese.aplikuesi_mbiemri)


def redact(text, kerkese):
    """The complainant's names replaced by the initials (they may appear in the findings)."""
    if not text or kerkese is None:
        return text
    short = party(kerkese) or "pala"
    for name in sorted({kerkese.aplikuesi_emri or "", kerkese.aplikuesi_mbiemri or "",
                        f"{kerkese.aplikuesi_emri or ''} {kerkese.aplikuesi_mbiemri or ''}".strip()}, key=len,
                       reverse=True):
        if len(name) >= 2:
            text = re.sub(rf"\b{re.escape(name)}\b", short, text, flags=re.IGNORECASE)
    return text


def sentence(text):
    text = " ".join((text or "").split())
    return text if not text or text[-1] in ".!?…" else text + "."


def first_sentences(text, count=2, limit=320):
    text = " ".join((text or "").split())
    if not text:
        return ""
    parts = re.split(r"(?<=[.!?])\s+", text)
    short = " ".join(parts[:count])
    return short if len(short) <= limit else short[:limit - 1].rstrip() + "…"


def lower_first(text):
    return text[:1].lower() + text[1:] if text else text


def _audit(db, raport, veprimi, user, new=None, old=None, ai_used=False):
    db.add(AuditLog(perdoruesi_id=user.id if user else None, veprimi=veprimi, entiteti="raport",
                    entitet_id=raport.id, vlera_vjeter=old, vlera_re=new, eshte_ai=ai_used))


def _notify(db, user_id, kodi, teksti, raport, shenim=None, **extra):
    db.add(Njoftim(perdoruesi_id=user_id, kerkesa_id=None, lloji="raport", kodi=kodi, teksti=teksti[:255],
                   shenim=shenim, parametrat={"lloji": raport.lloji, "nga": fmt(raport.periudha_nga),
                                              "deri": fmt(raport.periudha_deri), "raport_id": raport.id, **extra}))


def report_key(lloji, owner_id, start):
    return f"{lloji}:{owner_id or 'drejtoria'}:{start.isoformat()}"


def consolidated(raport):
    return raport.inspektori_id is None


# --- access ----------------------------------------------------------------------------------------------------

def get(db: Session, raport_id):
    raport = db.get(Raport, raport_id)
    if raport is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "report_not_found", NOT_FOUND)
    return raport


def can_view(raport, user):
    return user.role in ("drejtor", "admin") or (user.role == "inspektor" and raport.inspektori_id == user.id)


def check_view(raport, user):
    if not can_view(raport, user):
        raise ApiError(status.HTTP_403_FORBIDDEN, "forbidden", FORBIDDEN)


def can_edit(raport, user):
    if consolidated(raport):
        return user.role == "drejtor"
    return user.role == "inspektor" and raport.inspektori_id == user.id and raport.status in EDITABLE


def check_edit(raport, user):
    check_view(raport, user)
    owner = user.role == "drejtor" if consolidated(raport) else (
        user.role == "inspektor" and raport.inspektori_id == user.id)
    if not owner:
        raise ApiError(status.HTTP_403_FORBIDDEN, "forbidden", FORBIDDEN)
    if not can_edit(raport, user):
        raise ApiError(status.HTTP_409_CONFLICT, "report_locked", LOCKED)


# --- the weekly rows ----------------------------------------------------------------------------------------

def week_procesverbals(db: Session, inspector_id, monday):
    """The procesverbals dated Monday–Sunday of the week with the inspector on the acting team."""
    acting = select(ProcesverbalInspektor.procesverbal_id).where(ProcesverbalInspektor.inspektori_id == inspector_id)
    return db.scalars(select(Procesverbal).where(
        Procesverbal.id.in_(acting), Procesverbal.data_fillimit >= monday,
        Procesverbal.data_fillimit <= periudha.week_end(monday))
        .order_by(Procesverbal.data_fillimit, Procesverbal.id)).all()


def place(db, pv, kerkese):
    """"Subjekti / vendi": the subject and the address of the procesverbal (the case's as a fallback)."""
    subject, address = (pv.subjekti or "").strip(), (pv.adresa or "").strip()
    if not subject and not address and kerkese is not None:
        subjekt = db.get(Subjekt, kerkese.subjekt_id) if kerkese.subjekt_id else None
        lokacion = db.get(Lokacion, kerkese.lokacion_id) if kerkese.lokacion_id else None
        subject = (subjekt.emri if subjekt else "") or ""
        address = (lokacion.pershkrimi if lokacion else "") or ""
    parts = [subject] + ([address] if address and address.lower() != subject.lower() else [])
    return ", ".join(p for p in parts if p) or EMPTY


def activity(kind_title, initials_, kerkese, subcategory):
    """"Aktiviteti / lloji i inspektimit"."""
    if kind_title == REINSPECTION:
        return f"{FOLLOW_UP}."
    if initials_:
        what = "ankesës" if kerkese.lloji == "ankese" else "kërkesës"
        return f"Inspektim në terren sipas {what} së palës {initials_}"
    start = {PLANNED: "Inspektim i planifikuar në terren", JOINT: "Inspektim i përbashkët në terren"}.get(
        kind_title, "Inspektim në terren")
    words = SUBCATEGORY_WORDS.get(subcategory)
    return f"{start} për {words}." if words else f"{start}."


def action_text(findings, masa):
    """"Veprimi i ndërmarrë" from the data: the findings and the measure taken."""
    parts = []
    if findings:
        parts.append(sentence(f"Gjatë inspektimit u konstatua: {findings}"))
    if masa is not None:
        parts.append(sentence(f"Është shqiptuar masa: {lower_first(masa.pershkrimi or masa.emri)}"))
    return " ".join(parts) or "Është kryer inspektimi në terren."


def next_step_text(pv):
    """"Hapi pasues / afati": a measure with a date is followed up; otherwise the suggestion."""
    if pv.masa_data:
        return f"Urdhëresa mbetet në përcjellje; do të verifikohet në terren zbatimi i saj (afati: {fmt(pv.masa_data)})."
    return MONITORING


def fine_line(db: Session, pv):
    """The line of the procesverbal's issued fine decision (STEP 35), or None."""
    from app.services import vendim_gjobe  # imported here: it imports this module

    return vendim_gjobe.weekly_line_for(db, pv.id)


def build_row(db: Session, pv, inspector):
    """Every cell of the row of one procesverbal, the facts the AI may use and their fingerprint."""
    kerkese = db.get(Kerkese, pv.kerkesa_id)
    kind = db.get(LlojInspektimi, pv.lloji_inspektimit_id) if pv.lloji_inspektimit_id else None
    kind_title = kind.titulli if kind else None
    masa = db.get(MaseShkallezimi, pv.masa_id) if pv.masa_id else None
    category = db.get(Kategori, kerkese.kategori_id) if kerkese and kerkese.kategori_id else None
    reinspection = kind_title == REINSPECTION
    who = None if reinspection else party(kerkese)
    findings = redact(first_sentences(pv.gjetjet), kerkese)
    cells = {
        "data": pv.data_fillimit,
        "subjekti_vendi": place(db, pv, kerkese) + (f" – pala {who}" if who else ""),
        "aktiviteti": activity(kind_title, who, kerkese, category.emri if category else None),
        "veprimi": action_text(findings, masa),
        "hapi_pasues": next_step_text(pv),
        "emri_inspektorit": full_name(inspector),
        "nenkategoria": category.emri if category else None,
    }
    facts = {"data": fmt(pv.data_fillimit), "subjekti_vendi": cells["subjekti_vendi"], "aktiviteti": cells["aktiviteti"],
             "lloji_inspektimit": kind_title, "riinspektim": reinspection, "gjetjet": findings or None,
             "masa": (masa.pershkrimi or masa.emri) if masa else None,
             "afati": fmt(pv.masa_data) if pv.masa_data else None}
    fine = fine_line(db, pv)
    if fine:  # STEP 35: "U shqiptua gjobë 150 € me vendimin 13 Nr.45."
        cells["veprimi"] = f"{cells['veprimi']} {fine}"
        facts["gjoba"] = fine
    fingerprint = hashlib.sha1(json.dumps(facts, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    return cells, facts, fingerprint


def _phrase(items):
    """ONE AI call for these rows: [(key, facts)] → {key: {"veprimi", "hapi_pasues"}}."""
    phrased = ai.phrase_weekly([{"id": i, **facts} for i, (_, facts) in enumerate(items)])
    return {items[i][0]: value for i, value in phrased.items()}, bool(phrased)


def _fill_week(db: Session, raport):
    """Adds the week's new procesverbals, updates what the inspector has not edited, removes
    unedited rows whose procesverbal left the week. Returns (counts, ai used)."""
    inspector = db.get(Perdorues, raport.inspektori_id)
    built = {pv.id: build_row(db, pv, inspector) for pv in week_procesverbals(db, inspector.id, raport.periudha_nga)}
    rows = db.scalars(select(RaportRresht).where(RaportRresht.raport_id == raport.id)).all()
    by_pv = {r.procesverbal_id: r for r in rows if r.procesverbal_id is not None and not r.manual}
    stale = [(pv_id, built[pv_id][1]) for pv_id, row in by_pv.items()
             if pv_id in built and (row.sugjeruar or {}).get("gjurma") != built[pv_id][2]
             and set(PHRASED) - set(row.ndryshuar or [])]
    new = [(pv_id, facts) for pv_id, (_, facts, _) in built.items() if pv_id not in by_pv]
    phrased, ai_used = _phrase(new + stale) if new or stale else ({}, False)
    counts = {"shtuar": 0, "perditesuar": 0, "hequr": 0}

    for pv_id, (cells, _, fingerprint) in built.items():
        words = phrased.get(pv_id, {})
        texts = {**cells, **{k: v for k, v in words.items() if v}}
        fine = built[pv_id][1].get("gjoba")
        if fine and fine not in texts["veprimi"]:  # the AI's wording keeps the fine decision's line
            texts["veprimi"] = f"{texts['veprimi']} {fine}"
        row = by_pv.get(pv_id)
        if row is None:
            db.add(RaportRresht(raport_id=raport.id, procesverbal_id=pv_id, manual=False, **texts,
                                sugjeruar={"qelizat": list(PHRASED), "gjurma": fingerprint}, ndryshuar=[]))
            counts["shtuar"] += 1
            continue
        edited = set(row.ndryshuar or [])
        changed = False
        for field in ("data", "subjekti_vendi", "aktiviteti", "emri_inspektorit", "nenkategoria"):
            if field not in edited and getattr(row, field) != cells[field]:
                setattr(row, field, cells[field])
                changed = True
        if (row.sugjeruar or {}).get("gjurma") != fingerprint:
            for field in PHRASED:
                if field not in edited and getattr(row, field) != texts[field]:
                    setattr(row, field, texts[field])
                    changed = True
            row.sugjeruar = {"qelizat": [f for f in PHRASED if f not in edited], "gjurma": fingerprint}
        counts["perditesuar"] += changed
    for row in rows:
        orphan = not row.manual and (row.procesverbal_id is None or row.procesverbal_id not in built)
        if orphan and not row.ndryshuar:
            db.delete(row)
            counts["hequr"] += 1
    return counts, ai_used


def week_rows(db: Session, raport):
    return db.scalars(select(RaportRresht).where(RaportRresht.raport_id == raport.id)
                      .order_by(RaportRresht.data, RaportRresht.id)).all()


def shown_end(raport, rows):
    """The period line ends on Friday, or on the last day with a row when there is weekend work."""
    if raport.lloji != "javor" or not rows:
        return raport.periudha_deri
    return max(raport.periudha_deri, max(r.data for r in rows))


# --- the six-month / annual numbers ---------------------------------------------------------------------------

def _month_index(months, day):
    return months.index((day.year, day.month))


def _acting(inspector_ids):
    query = select(ProcesverbalInspektor.procesverbal_id)
    if inspector_ids is not None:
        query = query.where(ProcesverbalInspektor.inspektori_id.in_(inspector_ids))
    return query


def numbers(db: Session, inspector_ids, start, end):
    """"Pasqyra në shifra": [{kodi, grupi, emri, vlerat (per month), gjithsej}] from the system data.
    inspector_ids None = the whole directorate (every inspection counted once)."""
    months = periudha.months(start, end)
    pvs = db.scalars(select(Procesverbal).where(
        Procesverbal.id.in_(_acting(inspector_ids)), Procesverbal.data_fillimit >= start,
        Procesverbal.data_fillimit <= end)).all()
    kinds = {k.id: k.titulli for k in db.scalars(select(LlojInspektimi))}
    parent = sector(db)
    measures = db.scalars(select(MaseShkallezimi).where(
        *([MaseShkallezimi.kategori_id == parent.id] if parent else [])).order_by(MaseShkallezimi.rendi)).all()
    measure_ids = {m.id for m in measures}
    categories = db.scalars(select(Kategori).where(
        *([Kategori.parent_id == parent.id] if parent else [Kategori.parent_id.is_not(None)])).order_by(Kategori.id)).all()
    cases = {k.id: k for k in db.scalars(select(Kerkese).where(Kerkese.id.in_({pv.kerkesa_id for pv in pvs})))}

    values = {}

    def add(kodi, day, amount=1):
        values.setdefault(kodi, [0] * len(months))[_month_index(months, day)] += amount

    handled = set()
    for pv in pvs:
        day, kind = pv.data_fillimit, kinds.get(pv.lloji_inspektimit_id)
        add("inspektime", day)
        code = {PLANNED: "planifikuara", COMPLAINT: "sipas_ankeses", REINSPECTION: "riinspektime",
                JOINT: "te_perbashketa"}.get(kind)
        if code:
            add(code, day)
        case = cases.get(pv.kerkesa_id)
        if case is not None and (case.id, _month_index(months, day)) not in handled:
            handled.add((case.id, _month_index(months, day)))
            add("kerkesa" if case.lloji == "kerkese" else "ankesa", day)
            if case.kategori_id:
                add(f"nenkategori:{case.kategori_id}", day)
        if pv.status != "perfunduar":
            continue
        add("procesverbale", day)
        if pv.masa_id in measure_ids:
            add(f"masa:{pv.masa_id}", day)
        if pv.masa_data:  # an order with a deadline: complied once its case is decided in Evidenca
            decided = case is not None and (case.rezultati != afatet.OPEN or case.status == "mbyllur")
            add("urdhera_zbatuar" if decided else "urdhera_percjellje", day)

    decided_query = select(Kerkese).where(Kerkese.rezultati != afatet.OPEN, Kerkese.data_perfundimit >= start,
                                          Kerkese.data_perfundimit <= end, Kerkese.status != "anuluar")
    if inspector_ids is not None:
        team = select(KerkesaInspektor.kerkesa_id).where(KerkesaInspektor.inspektori_id.in_(inspector_ids),
                                                         KerkesaInspektor.aktiv.is_(True))
        decided_query = decided_query.where((Kerkese.inspektori_id.in_(inspector_ids)) | Kerkese.id.in_(team))
    for case in db.scalars(decided_query):
        add("lende_vendosura", case.data_perfundimit)
        info = afatet.compute(afatet.start_date(case), afatet.deadline_days(db, case), case.afat_shtyrje_data,
                              case.data_perfundimit, case.rezultati)
        if info["brenda_afatit"]:
            add("brenda_afatit", case.data_perfundimit)

    admin_query = select(Raport.inspektori_id, RaportRresht.data).join(Raport, Raport.id == RaportRresht.raport_id).where(
        Raport.lloji == "javor", RaportRresht.aktiviteti_lloji == "administrative",
        RaportRresht.data >= start, RaportRresht.data <= end)
    if inspector_ids is not None:
        admin_query = admin_query.where(Raport.inspektori_id.in_(inspector_ids))
    for _, day in set(db.execute(admin_query).all()):
        add("dite_administrative", day)

    groups = [
        ("llojet", "Inspektimet sipas llojit", [("inspektime", "Gjithsej inspektime"), ("planifikuara", "Të planifikuara"),
                                      ("sipas_ankeses", "Sipas ankesës/parashtresës"), ("riinspektime", "Riinspektime"),
                                      ("te_perbashketa", "Të përbashkëta")]),
        ("procesverbale", "Procesverbale", [("procesverbale", "Procesverbale të përfunduara")]),
        ("lendet", "Kërkesa dhe ankesa të trajtuara", [("kerkesa", "Kërkesa"), ("ankesa", "Ankesa")]
         + [(f"nenkategori:{c.id}", c.emri) for c in categories if f"nenkategori:{c.id}" in values]),
        ("masat", "Masat e marra", [(f"masa:{m.id}", m.emri) for m in measures]),
        ("urdherat", "Urdhëresat", [("urdhera_zbatuar", "Të zbatuara (lënda e vendosur)"),
                        ("urdhera_percjellje", "Në përcjellje")]),
        ("evidenca", "Lëndët e vendosura (Evidenca)", [("lende_vendosura", "Të vendosura"),
                                           ("brenda_afatit", "Brenda afatit ligjor")]),
        ("administrative", "Puna administrative", [("dite_administrative", "Ditë pune administrative")]),
    ]
    rows = []
    for group_code, group, items in groups:
        for kodi, emri in items:
            month_values = values.get(kodi, [0] * len(months))
            rows.append({"kodi": kodi, "grupi_kodi": group_code, "grupi": group, "emri": emri, "vlerat": month_values,
                         "gjithsej": sum(month_values)})
    return {"muajt": [{"viti": y, "muaji": m} for y, m in months], "rreshtat": rows}


def inspectors_of_period(db: Session, start, end):
    """The inspectors of the consolidated report: the active ones and anyone with a report in the period."""
    with_reports = select(Raport.inspektori_id).where(Raport.periudha_nga <= end, Raport.periudha_deri >= start)
    return db.scalars(select(Perdorues).where(Perdorues.role == "inspektor").where(
        Perdorues.aktiv.is_(True) | Perdorues.id.in_(with_reports)).order_by(Perdorues.emri, Perdorues.mbiemri)).all()


def all_numbers(db: Session, raport):
    if not consolidated(raport):
        return numbers(db, [raport.inspektori_id], raport.periudha_nga, raport.periudha_deri)
    result = numbers(db, None, raport.periudha_nga, raport.periudha_deri)
    people = inspectors_of_period(db, raport.periudha_nga, raport.periudha_deri)
    per = {p.id: {r["kodi"]: r["gjithsej"] for r in numbers(db, [p.id], raport.periudha_nga,
                                                           raport.periudha_deri)["rreshtat"]} for p in people}
    result["sipas_inspektorit"] = {
        "inspektoret": [{"id": p.id, "emri": full_name(p)} for p in people],
        "rreshtat": [{**{k: r[k] for k in ("kodi", "grupi_kodi", "grupi", "emri", "gjithsej")},
                      "vlerat": [per[p.id].get(r["kodi"], 0) for p in people]} for r in result["rreshtat"]],
    }
    return result


def totals(shifrat):
    return {r["kodi"]: r["gjithsej"] for r in shifrat["rreshtat"]}


# --- the six-month / annual text -------------------------------------------------------------------------------

def period_rows(db: Session, inspector_ids, start, end):
    """The rows of the weekly reports in the period (the source of "Aktivitetet kryesore")."""
    query = select(RaportRresht).join(Raport, Raport.id == RaportRresht.raport_id).where(
        Raport.lloji == "javor", RaportRresht.data >= start, RaportRresht.data <= end)
    if inspector_ids is not None:
        query = query.where(Raport.inspektori_id.in_(inspector_ids))
    return db.scalars(query.order_by(RaportRresht.data, RaportRresht.id)).all()


def activity_groups(rows):
    """The weekly rows grouped by subcategory (manual rows by their activity type), biggest first."""
    groups = {}
    for row in rows:
        name = row.nenkategoria or MANUAL_TYPES.get(row.aktiviteti_lloji) or OTHER_GROUP
        groups.setdefault(name, []).append(row)
    return sorted(groups.items(), key=lambda item: (-len(item[1]), item[0]))


def row_line(row):
    what = " ".join(p for p in (row.aktiviteti, row.veprimi) if p)
    where = row.subjekti_vendi if row.subjekti_vendi and row.subjekti_vendi != EMPTY else None
    return f"{fmt(row.data)}{f' – {where}' if where else ''}: {what}".strip()


def group_text(rows, shown=8):
    lines = [f"Gjithsej {len(rows)} aktivitete gjatë periudhës."] + [row_line(r) for r in rows[:shown]]
    if len(rows) > shown:
        lines.append(f"… dhe {len(rows) - shown} të tjera.")
    return "\n".join(lines)


def count(n, one, many):
    """"1 inspektim", "0 inspektime", "14 inspektime"."""
    return f"{n} {one if n == 1 else many}"


def are(n):
    return "është" if n == 1 else "janë"


def summary_text(raport, shifrat, people=None):
    n = totals(shifrat)
    who = (f"Drejtoria e Inspekcionit ({count(people, 'inspektor', 'inspektorë')})" if people is not None
           else "inspektori")
    orders = n["urdhera_zbatuar"] + n["urdhera_percjellje"]
    handled = n["kerkesa"] + n["ankesa"]
    parts = [
        f"Gjatë periudhës {fmt(raport.periudha_nga)} – {fmt(raport.periudha_deri)} {who} ka kryer "
        f"{count(n['inspektime'], 'inspektim', 'inspektime')}: "
        f"{count(n['planifikuara'], 'i planifikuar', 'të planifikuara')}, "
        f"{n['sipas_ankeses']} sipas ankesës/parashtresës, "
        f"{count(n['riinspektime'], 'riinspektim', 'riinspektime')} dhe "
        f"{count(n['te_perbashketa'], 'i përbashkët', 'të përbashkëta')}.",
        f"{are(n['procesverbale']).capitalize()} përfunduar "
        f"{count(n['procesverbale'], 'procesverbal', 'procesverbale')} dhe {are(handled)} trajtuar "
        f"{count(n['kerkesa'], 'kërkesë', 'kërkesa')} e {count(n['ankesa'], 'ankesë', 'ankesa')}.",
    ]
    if orders:
        parts.append(f"Nga {count(orders, 'urdhëresë', 'urdhëresa')} me afat, {n['urdhera_zbatuar']} "
                     f"{are(n['urdhera_zbatuar'])} zbatuar dhe {n['urdhera_percjellje']} "
                     f"{'mbetet' if n['urdhera_percjellje'] == 1 else 'mbeten'} në përcjellje.")
    if n["lende_vendosura"]:
        parts.append(f"{are(n['lende_vendosura']).capitalize()} vendosur {n['lende_vendosura']} lëndë, "
                     f"prej tyre {n['brenda_afatit']} brenda afatit ligjor.")
    return " ".join(parts)


def _fill_period(db: Session, raport):
    """Numbers, summary and grouped activities; a part the user edited is kept. Returns ai used."""
    shifrat = all_numbers(db, raport)
    raport.shifrat = shifrat
    ids = None if consolidated(raport) else [raport.inspektori_id]
    groups = activity_groups(period_rows(db, ids, raport.periudha_nga, raport.periudha_deri))
    people = len(shifrat["sipas_inspektorit"]["inspektoret"]) if consolidated(raport) else None
    edited = set(raport.ndryshuar or [])
    old = {a["grupi"]: a["teksti"] for a in raport.aktivitetet or []}
    need_words = "permbledhja" not in edited or any(f"aktivitetet:{g}" not in edited for g, _ in groups)
    facts = {"lloji": NAMES[raport.lloji], "periudha": periudha.label(raport.periudha_nga, raport.periudha_deri),
             "shifrat": {r["emri"]: r["gjithsej"] for r in shifrat["rreshtat"]},
             "grupet": [{"grupi": g, "rreshtat": [row_line(r) for r in rows]} for g, rows in groups]}
    words = ai.phrase_period(facts) if need_words else {}
    if "permbledhja" not in edited:
        raport.permbledhja = words.get("permbledhja") or summary_text(raport, shifrat, people)
    activities = []
    for group, rows in groups:
        if f"aktivitetet:{group}" in edited and group in old:
            activities.append({"grupi": group, "teksti": old[group]})
        else:
            activities.append({"grupi": group,
                               "teksti": (words.get("aktivitetet") or {}).get(group) or group_text(rows)})
    kept = {a["grupi"] for a in activities}
    activities += [{"grupi": g, "teksti": t} for g, t in old.items() if g not in kept and f"aktivitetet:{g}" in edited]
    raport.aktivitetet = activities
    return bool(words)


# --- missing weekly reports ------------------------------------------------------------------------------------

def _away_all_week(leaves, days):
    def away(day):
        return any(p.data_fillimit <= day < (p.data_reale_kthimit or p.data_parashikuar_kthimit) for p in leaves)
    return all(away(d) for d in days)


def missing_weeks(db: Session, inspector, start, end, today=None):
    """The weeks of the period, up to today, with no weekly report or one not sent. Weeks the
    inspector was away all week, or before the account existed, are not counted."""
    today = today or date.today()
    mondays = periudha.mondays(start, end)
    reports = {r.periudha_nga: r for r in db.scalars(select(Raport).where(
        Raport.inspektori_id == inspector.id, Raport.lloji == "javor", Raport.periudha_nga.in_(mondays)))}
    leaves = db.scalars(select(Pushim).where(Pushim.inspektori_id == inspector.id, Pushim.anuluar_me.is_(None))).all()
    created = inspector.created_at.date() if inspector.created_at else start
    result = []
    for monday in mondays:
        friday = monday + timedelta(days=4)
        days = periudha.working_days(monday, friday)
        if not days or periudha.window_start("javor", monday, friday) > today or friday < created:
            continue
        if _away_all_week(leaves, days):
            continue
        report = reports.get(monday)
        if report is None or report.status not in SENT:
            result.append({"nga": monday, "deri": friday, "raport_id": report.id if report else None,
                           "status": report.status if report else None})
    return result


def missing(db: Session, raport, today=None):
    if raport.lloji == "javor":
        return []
    people = (inspectors_of_period(db, raport.periudha_nga, raport.periudha_deri) if consolidated(raport)
              else [db.get(Perdorues, raport.inspektori_id)])
    result = []
    for person in people:
        for week in missing_weeks(db, person, raport.periudha_nga, raport.periudha_deri, today):
            result.append({**week, "inspektori": {"id": person.id, "emri": full_name(person)}})
    return result


# --- the workflow --------------------------------------------------------------------------------------------------

def generate(db: Session, user, lloji, day, whole_directorate=False):
    """The report of the period containing `day`: a new one filled from the data, or the existing
    one (one per inspector per period). Returns (report, created)."""
    if lloji not in LLOJET:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "report_type_invalid", TYPE_INVALID)
    if whole_directorate and lloji not in PERIOD_TYPES:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "report_consolidated_type", CONSOLIDATED_TYPE)
    start, end = periudha.period(lloji, day)
    owner = None if whole_directorate else user.id
    key = report_key(lloji, owner, start)
    existing = db.scalar(select(Raport).where(Raport.celesi == key))
    if existing is not None:
        return existing, False
    raport = Raport(lloji=lloji, inspektori_id=owner, periudha_nga=start, periudha_deri=end, celesi=key,
                    status="draft", krijuar_nga=user.id, ndryshuar=[])
    db.add(raport)
    try:
        db.flush()
    except IntegrityError:  # generated at the same moment: open that one
        db.rollback()
        return db.scalar(select(Raport).where(Raport.celesi == key)), False
    if lloji == "javor":
        counts, ai_used = _fill_week(db, raport)
    else:
        counts, ai_used = None, _fill_period(db, raport)
    _audit(db, raport, "raport_krijuar", user, ai_used=ai_used, new={
        "lloji": lloji, "nga": start.isoformat(), "deri": end.isoformat(), "rreshta": counts and counts["shtuar"],
        "ai": ai_used})
    db.commit()
    db.refresh(raport)
    return raport, True


def refresh(db: Session, raport, user):
    """"Rifresko nga sistemi": new activities in, nothing the user edited changed."""
    check_edit(raport, user)
    if raport.lloji == "javor":
        counts, ai_used = _fill_week(db, raport)
    else:
        counts, ai_used = None, _fill_period(db, raport)
    _audit(db, raport, "raport_rifreskuar", user, new={"rreshtat": counts, "ai": ai_used}, ai_used=ai_used)
    db.commit()
    db.refresh(raport)
    return counts


def update(db: Session, raport, changes, user):
    """The text parts (Përmbledhje, Aktivitetet kryesore, Sfida dhe rekomandime, Shënime)."""
    check_edit(raport, user)
    edited = list(raport.ndryshuar or [])
    changed = []
    for field in TEXT_PARTS:
        if field in changes and (changes[field] or None) != getattr(raport, field):
            setattr(raport, field, changes[field] or None)
            changed.append(field)
    if changes.get("aktivitetet") is not None:
        old = {a["grupi"]: a["teksti"] for a in raport.aktivitetet or []}
        new = [{"grupi": a["grupi"], "teksti": a["teksti"] or ""} for a in changes["aktivitetet"]]
        for item in new:
            if old.get(item["grupi"]) != item["teksti"]:
                changed.append(f"aktivitetet:{item['grupi']}")
        if [a["grupi"] for a in new] == [a["grupi"] for a in raport.aktivitetet or []]:
            raport.aktivitetet = new
    if changed:
        raport.ndryshuar = edited + [c for c in changed if c not in edited]
        _audit(db, raport, "raport_ruajtur", user, new={"fushat": changed})
    db.commit()
    db.refresh(raport)
    return raport


def _check_weekly(raport):
    if raport.lloji != "javor":
        raise ApiError(status.HTTP_409_CONFLICT, "report_rows_weekly_only", ROWS_WEEKLY_ONLY)


def _check_row_date(raport, day):
    if day is None or not raport.periudha_nga <= day <= periudha.week_end(raport.periudha_nga):
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "report_row_date", ROW_DATE)


def add_row(db: Session, raport, data, user):
    """"Shto aktivitet" / "Punë administrative": an activity without a case."""
    check_edit(raport, user)
    _check_weekly(raport)
    _check_row_date(raport, data.get("data"))
    kind = data.get("aktiviteti_lloji")
    if kind not in MANUAL_TYPES:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "report_activity_type", ACTIVITY_TYPE)
    defaults = ADMIN_ROW if kind == "administrative" else {
        "subjekti_vendi": EMPTY, "aktiviteti": f"{MANUAL_TYPES[kind]}." if kind != "tjeter" else "",
        "veprimi": "", "hapi_pasues": ""}
    texts = {cell: (data.get(cell) or "").strip() or defaults[cell] for cell in CELLS}
    inspector = db.get(Perdorues, raport.inspektori_id)
    row = RaportRresht(raport_id=raport.id, procesverbal_id=None, manual=True, data=data["data"],
                       aktiviteti_lloji=kind, emri_inspektorit=full_name(inspector), sugjeruar={"qelizat": []},
                       ndryshuar=list(CELLS), **texts)
    db.add(row)
    db.flush()
    _audit(db, raport, "raport_rresht_shtuar", user, new={"rreshti": row.id, "data": row.data.isoformat(),
                                                           "aktiviteti_lloji": kind})
    db.commit()
    db.refresh(row)
    return row


def _row(db, raport, row_id):
    row = db.get(RaportRresht, row_id)
    if row is None or row.raport_id != raport.id:
        raise ApiError(status.HTTP_404_NOT_FOUND, "report_row_not_found", ROW_NOT_FOUND)
    return row


def update_row(db: Session, raport, row_id, changes, user):
    """An edited cell is remembered: "Rifresko nga sistemi" never changes it."""
    check_edit(raport, user)
    _check_weekly(raport)
    row = _row(db, raport, row_id)
    changed = []
    if "data" in changes and changes["data"] is not None and changes["data"] != row.data:
        if not row.manual:  # a procesverbal's row keeps the inspection date
            raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "report_row_date", ROW_DATE)
        _check_row_date(raport, changes["data"])
        row.data = changes["data"]
        changed.append("data")
    for cell in CELLS:
        if cell in changes and changes[cell] is not None and changes[cell] != (getattr(row, cell) or ""):
            setattr(row, cell, changes[cell])
            changed.append(cell)
    if changed:
        row.ndryshuar = list(dict.fromkeys((row.ndryshuar or []) + [c for c in changed if c in CELLS]))
        suggested = row.sugjeruar or {}
        row.sugjeruar = {**suggested, "qelizat": [c for c in suggested.get("qelizat", []) if c not in changed]}
        _audit(db, raport, "raport_ruajtur", user, new={"rreshti": row.id, "fushat": changed})
    db.commit()
    db.refresh(row)
    return row


def delete_row(db: Session, raport, row_id, user):
    check_edit(raport, user)
    _check_weekly(raport)
    row = _row(db, raport, row_id)
    if not row.manual:
        raise ApiError(status.HTTP_409_CONFLICT, "report_row_system", ROW_SYSTEM)
    _audit(db, raport, "raport_rresht_hequr", user, old={"rreshti": row.id, "data": row.data.isoformat(),
                                                          "aktiviteti": row.aktiviteti})
    db.delete(row)
    db.commit()


def directors(db: Session):
    return db.scalars(select(Perdorues).where(Perdorues.role == "drejtor", Perdorues.aktiv.is_(True))
                      .order_by(Perdorues.id)).all()


def director_name(db: Session, raport):
    """"Emri i drejtorit": who accepted it, else the active director (the consolidated report: its author)."""
    if consolidated(raport):
        return full_name(db.get(Perdorues, raport.krijuar_nga)) if raport.krijuar_nga else None
    if raport.pranuar_nga:
        return full_name(db.get(Perdorues, raport.pranuar_nga))
    found = directors(db)
    return full_name(found[0]) if found else None


def send(db: Session, raport, user):
    """"Dërgo te drejtori": the numbers are taken once more and frozen; locked; directors notified."""
    if consolidated(raport):
        raise ApiError(status.HTTP_409_CONFLICT, "report_consolidated_not_sent", CONSOLIDATED_NOT_SENT)
    check_edit(raport, user)
    if raport.lloji != "javor":
        raport.shifrat = all_numbers(db, raport)
    old = raport.status
    raport.status = "derguar"
    raport.derguar_at = datetime.now()
    name = full_name(user)
    for director in directors(db):
        _notify(db, director.id, "raport_derguar", f"{name} dërgoi raportin {NAMES[raport.lloji]} "
                f"({fmt(raport.periudha_nga)} – {fmt(raport.periudha_deri)})", raport, emri=name)
    _audit(db, raport, "raport_derguar", user, old={"status": old}, new={"status": "derguar"})
    db.commit()
    db.refresh(raport)
    return raport


def _check_decide(raport, user):
    check_view(raport, user)
    if user.role != "drejtor" or consolidated(raport):
        raise ApiError(status.HTTP_403_FORBIDDEN, "forbidden", FORBIDDEN)
    if raport.status != "derguar":
        raise ApiError(status.HTTP_409_CONFLICT, "report_not_sent", NOT_SENT)


def accept(db: Session, raport, user):
    _check_decide(raport, user)
    raport.status = "pranuar"
    raport.pranuar_nga = user.id
    raport.pranuar_at = datetime.now()
    _notify(db, raport.inspektori_id, "raport_pranuar", f"Raporti {NAMES[raport.lloji]} "
            f"({fmt(raport.periudha_nga)} – {fmt(raport.periudha_deri)}) u pranua", raport)
    _audit(db, raport, "raport_pranuar", user, old={"status": "derguar"}, new={"status": "pranuar"})
    db.commit()
    db.refresh(raport)
    return raport


def send_back(db: Session, raport, comment, user):
    _check_decide(raport, user)
    comment = (comment or "").strip()
    if not comment:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "report_comment_required", COMMENT_REQUIRED)
    raport.status = "kthyer"
    raport.kthyer_nga = user.id
    raport.kthyer_at = datetime.now()
    raport.koment_kthimi = comment
    _notify(db, raport.inspektori_id, "raport_kthyer", f"Raporti {NAMES[raport.lloji]} "
            f"({fmt(raport.periudha_nga)} – {fmt(raport.periudha_deri)}) u kthye për korrigjim", raport,
            shenim=comment)
    _audit(db, raport, "raport_kthyer", user, old={"status": "derguar"}, new={"status": "kthyer", "koment": comment})
    db.commit()
    db.refresh(raport)
    return raport


# --- the buttons, the director's overview, reminders ------------------------------------------------------------

def buttons(db: Session, user, today=None):
    """The three "Gjenero" buttons: the period each one opens and whether it is time ("Është koha").
    It is time from the window's start until that report is sent; then the current period."""
    today = today or date.today()
    result = []
    for lloji in LLOJET:
        start, end = periudha.due_period(lloji, today)
        report = db.scalar(select(Raport).where(Raport.celesi == report_key(lloji, user.id, start)))
        due = report is None or report.status not in SENT
        if not due:
            start, end = periudha.period(lloji, today)
            report = db.scalar(select(Raport).where(Raport.celesi == report_key(lloji, user.id, start)))
        result.append({"lloji": lloji, "periudha_nga": start, "periudha_deri": end, "eshte_koha": due,
                       "ka_perfunduar": periudha.has_ended(end, today),
                       "raport": {"id": report.id, "status": report.status} if report else None})
    return result


def overview(db: Session, lloji, day):
    """The director's page: every inspector's report of the period with its status."""
    if lloji not in LLOJET:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "report_type_invalid", TYPE_INVALID)
    start, end = periudha.period(lloji, day)
    reports = {r.inspektori_id: r for r in db.scalars(select(Raport).where(
        Raport.lloji == lloji, Raport.periudha_nga == start))}
    people = db.scalars(select(Perdorues).where(Perdorues.role == "inspektor").where(
        Perdorues.aktiv.is_(True) | Perdorues.id.in_([i for i in reports if i]))
        .order_by(Perdorues.emri, Perdorues.mbiemri)).all()
    whole = reports.get(None)
    return {
        "lloji": lloji, "periudha_nga": start, "periudha_deri": end,
        "inspektoret": [{"id": p.id, "emri": full_name(p),
                         "raport": ({"id": reports[p.id].id, "status": reports[p.id].status,
                                     "derguar_at": reports[p.id].derguar_at} if p.id in reports else None),
                         "statusi": reports[p.id].status if p.id in reports else "pa_dorezuar"} for p in people],
        "konsoliduar": {"id": whole.id, "status": whole.status} if whole else None,
    }


def reminder_time(lloji):
    value = {"javor": config.RAPORT_KUJTESE_JAVOR, "gjashtemujor": config.RAPORT_KUJTESE_GJASHTEMUJOR,
             "vjetor": config.RAPORT_KUJTESE_VJETOR}[lloji]
    hours, minutes = (int(part) for part in value.strip().split(":"))
    return time(hours, minutes)


def send_report_reminders(db: Session, now=None):
    """On the period's last working day, from the configured time: one reminder to each active
    inspector whose report of that period is not sent; never twice. Returns how many were sent."""
    now = now or datetime.now()
    today = now.date()
    sent = 0
    for lloji in LLOJET:
        start, end = periudha.period(lloji, today)
        if today != periudha.last_working_day(start, end) or now.time() < reminder_time(lloji):
            continue
        kodi = f"raport_kujtese_{lloji}"
        for inspector in db.scalars(select(Perdorues).where(Perdorues.role == "inspektor", Perdorues.aktiv.is_(True))):
            report = db.scalar(select(Raport).where(Raport.celesi == report_key(lloji, inspector.id, start)))
            if report is not None and report.status in SENT:
                continue
            if db.scalar(select(Njoftim.id).where(Njoftim.perdoruesi_id == inspector.id, Njoftim.kodi == kodi,
                                                  Njoftim.parametrat["nga"].as_string() == fmt(start)).limit(1)):
                continue
            db.add(Njoftim(perdoruesi_id=inspector.id, kerkesa_id=None, lloji="raport", kodi=kodi,
                           teksti=f"Sot është afati për raportin {NAMES[lloji]} ({fmt(start)} – {fmt(end)})",
                           parametrat={"lloji": lloji, "nga": fmt(start), "deri": fmt(end),
                                       "raport_id": report.id if report else None}))
            sent += 1
    db.commit()
    return sent


# --- output ----------------------------------------------------------------------------------------------------

def row_out(row, number):
    suggested = (row.sugjeruar or {}).get("qelizat", [])
    return {"id": row.id, "nr": number, "procesverbal_id": row.procesverbal_id, "manual": row.manual, "data": row.data,
            "subjekti_vendi": row.subjekti_vendi, "aktiviteti": row.aktiviteti,
            "aktiviteti_lloji": row.aktiviteti_lloji, "veprimi": row.veprimi, "hapi_pasues": row.hapi_pasues,
            "emri_inspektorit": row.emri_inspektorit, "sugjeruar": suggested, "ndryshuar": row.ndryshuar or []}


def out(db: Session, raport, user, today=None):
    today = today or date.today()
    rows = week_rows(db, raport) if raport.lloji == "javor" else []
    inspector = db.get(Perdorues, raport.inspektori_id) if raport.inspektori_id else None

    def person(user_id):
        found = db.get(Perdorues, user_id) if user_id else None
        return full_name(found)

    return {
        "id": raport.id, "lloji": raport.lloji, "konsoliduar": consolidated(raport),
        "inspektori": {"id": inspector.id, "emri": full_name(inspector)} if inspector else None,
        "periudha_nga": raport.periudha_nga, "periudha_deri": raport.periudha_deri,
        "periudha_deri_shfaqur": shown_end(raport, rows), "ka_perfunduar": periudha.has_ended(raport.periudha_deri, today),
        "status": raport.status, "permbledhja": raport.permbledhja, "aktivitetet": raport.aktivitetet or [],
        "sfidat": raport.sfidat, "shenime": raport.shenime, "shifrat": raport.shifrat, "ndryshuar": raport.ndryshuar or [],
        "mungojne": missing(db, raport, today), "rreshtat": [row_out(r, i + 1) for i, r in enumerate(rows)],
        "koment_kthimi": raport.koment_kthimi, "derguar_at": raport.derguar_at,
        "pranuar_nga": person(raport.pranuar_nga), "pranuar_at": raport.pranuar_at,
        "kthyer_nga": person(raport.kthyer_nga), "kthyer_at": raport.kthyer_at,
        "drejtori": director_name(db, raport),
        "mund_te_ndryshohet": can_edit(raport, user),
        "mund_te_vendoset": user.role == "drejtor" and not consolidated(raport) and raport.status == "derguar",
    }


def my_reports(db: Session, user):
    return db.scalars(select(Raport).where(Raport.inspektori_id == user.id)
                      .order_by(Raport.periudha_nga.desc(), Raport.lloji, Raport.id.desc())).all()


def pdf_data(db: Session, raport, today=None):
    """Plain values for raportet_pdf.build_pdf (the printed report: always in Albanian)."""
    rows = week_rows(db, raport) if raport.lloji == "javor" else []
    inspector = db.get(Perdorues, raport.inspektori_id) if raport.inspektori_id else None
    return {
        "lloji": raport.lloji, "konsoliduar": consolidated(raport), "inspektori": full_name(inspector),
        "periudha_nga": raport.periudha_nga, "periudha_deri_shfaqur": shown_end(raport, rows),
        "rreshtat": [row_out(r, i + 1) for i, r in enumerate(rows)], "permbledhja": raport.permbledhja,
        "aktivitetet": raport.aktivitetet or [], "sfidat": raport.sfidat, "shenime": raport.shenime,
        "shifrat": raport.shifrat, "drejtori": director_name(db, raport),
        "data": raport.derguar_at.date() if raport.derguar_at else (today or date.today()),
    }


# --- the reminder job (started with the app, like the deadline alerts) ----------------------------------------

REMINDER_CHECK_SECONDS = 300


def _remind_once():
    from app.db.session import SessionLocal

    with SessionLocal() as db:
        sent = send_report_reminders(db)
        if sent:
            log.info("report reminders: %s sent", sent)


async def reminders_loop():
    """Every 5 minutes: a reminder is due once its day and time have come (sent once only)."""
    while True:
        try:
            await asyncio.to_thread(_remind_once)
        except Exception:  # noqa: BLE001 — a failed run must not stop the loop
            log.exception("report reminders failed")
        await asyncio.sleep(REMINDER_CHECK_SECONDS)
