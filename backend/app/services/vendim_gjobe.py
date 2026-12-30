"""The fine decision "Vendim për ndëshkim me gjobë" (STEP 35), generated from a confirmed procesverbal.

- "Gjenero vendim për gjobë" is enabled when the procesverbal is confirmed, its measure is "Gjobë" and
  the case has a confirmed article (button_state). One decision per procesverbal: generating again
  returns the existing one. The inspector picks the scenario (A–D) and, with several confirmed articles,
  the one the decision rests on.
- The draft is filled by the system: the fined party ONLY from the procesverbal (subject, the person in
  charge, the address — never from the complainant), the penal article and the amount from the catalog
  row, today's date, the template's account / days / texts, the next invoice number, the photos, the
  previous procesverbal for scenario D; the reasoning by ONE Gemini call (app/ai/vendimi.py) or the
  template text. What the system filled is marked until edited. Autosaved (partial updates).
- "Lësho vendimin": the required fields, the amount within the catalog range; then the number "13 Nr.n"
  (the next of the year, or "13 Nr. ___" filled in by hand after the protocol), locked, audited, the
  directors notified, the case's issued-document reference in Evidenca = the number, the weekly report
  row of the procesverbal gets "U shqiptua gjobë … me vendimin …".
- After issuing: delivered to the party (→ the appeal and payment deadlines), paid (date + amount, the
  50 % rule), the appeals of the decision; unpaid past the payment deadline → the deadline alerts.
  Only the director annuls an issued decision, with a reason (audited).
- STEP 39: every paragraph is the decision's own: the fixed ones too (tekste: the template's wording until
  edited). "Korrigjo vendimin": the author (who issued or created it) or the director corrects an issued
  decision, with a reason; each version is kept (vendimet_gjobe_versionet: what it said, who, when, why),
  viewable and printable; the audit log has the change; the document and the PDF show the current version.
- Access: the case team (create / edit / issue / delivered / paid), the director (sees all, annuls,
  delivered / paid), the admin (read-only); anyone else 403. Personal numbers and VIN are masked in
  lists, in full only inside the decision.
"""

import logging
import re
import threading
from datetime import date, datetime, timedelta
from decimal import Decimal

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai import vendimi as ai
from app.ai.catalog import load_catalog
from app.core.errors import ApiError
from app.core.festat import next_working_day
from fastapi.encoders import jsonable_encoder

from app.db.models import (
    Ankese,
    Attachment,
    AuditLog,
    Kerkese,
    MaseShkallezimi,
    Njoftim,
    Perdorues,
    Procesverbal,
    Raport,
    RaportRresht,
    ShablloniVendimit,
    Vendim,
    VendimGjobe,
    VendimGjobeVersion,
)
from app.services import ekipi, nenet
from app.services import vendim_gjobe_tekst as tekst
from app.services.raportet import EDITABLE as REPORT_EDITABLE
from app.services.raportet import first_sentences, lower_first, redact, sentence

NOT_FOUND = "Vendimi për gjobë nuk u gjet"
FORBIDDEN = "Nuk keni qasje në këtë vendim"
NOT_IN_TEAM = "Vetëm inspektorët e ekipit të kërkesës mund ta përgatisin dhe ta lëshojnë vendimin"
NOT_DRAFT = "Vendimi është lëshuar dhe nuk mund të ndryshohet"
NOT_ISSUED = "Vendimi nuk është lëshuar"
PV_NOT_FINAL = "Konfirmo procesverbalin"
NO_FINE = "Zgjidh masën Gjobë"
NO_ARTICLE = "Konfirmo nenin"
CANNOT_GENERATE = "Vendimi për gjobë nuk mund të gjenerohet ende"
ARTICLE_INVALID = "Neni i zgjedhur nuk është i konfirmuar për këtë rast"
PENAL_INVALID = "Zgjidhni nenin ndëshkues nga rreshti i katalogut"
AMOUNT_RANGE = "Shuma duhet të jetë brenda intervalit të gjobës: {intervalet}"
AMOUNT_INVALID = "Shuma duhet të jetë një numër i plotë më i madh se zero"
DATE_FUTURE = "Data e vendimit nuk mund të jetë në të ardhmen"
INCOMPLETE = "Plotësoni fushat e detyrueshme para lëshimit"
PERSONAL_INVALID = "Numri personal ka 10 shifra"
REASON_REQUIRED = "Shkruani arsyen e anulimit"
ANNUL_TEAM = "Vendimin e anulon vetëm një inspektor i ekipit të kërkesës"
DELIVERY_INVALID = "Data e dorëzimit duhet të jetë ndërmjet datës së vendimit dhe sot"
PAYMENT_DATE_INVALID = "Data e pagesës duhet të jetë ndërmjet datës së vendimit dhe sot"
PAYMENT_TOO_LOW = "Shuma e paguar është më e vogël se shuma e detyruar ({detyruar} €)"
PAYMENT_TOO_HIGH = "Shuma e paguar nuk mund të jetë më e madhe se gjoba"
NUMBER_NOT_MANUAL = "Numri i këtij vendimi është dhënë nga sistemi"
NUMBER_TAKEN = "Ky numër i është dhënë një vendimi tjetër të këtij viti"
PV_REOPEN_BLOCKED = "Procesverbali ka një vendim të lëshuar për gjobë: anulojeni më parë vendimin"
TEMPLATE_PLACEHOLDER = "Teksti ka fusha të panjohura: {fushat} (lejohen {{dite_pagese}} dhe {{dite_ankese}})"
TEMPLATE_EMPTY = "Plotësoni të gjitha fushat e shabllonit"
NO_PHOTOS = "Rasti nuk ka foto: vendimi nuk mund të thotë se i ka bashkëngjitur foto"
CORRECT_FORBIDDEN = "Vendimin e lëshuar mund ta korrigjojë vetëm autori i tij ose një inspektor i ekipit të kërkesës"
CORRECTION_REASON = "Shkruani arsyen e korrigjimit"
NOTHING_CHANGED = "Korrigjimi nuk ndryshon asgjë në vendim"
VERSION_NOT_FOUND = "Ky version i vendimit nuk ekziston"

START_BY_SCENARIO = {"A": "detyre_zyrtare", "B": "detyre_zyrtare", "C": "informacion_foto", "D": "urdhrese"}
PERSONAL = re.compile(r"^\d{10}$")
PENAL_FORMAT = re.compile(r"^\d{1,3}(?:\.\d{1,3}){0,3}$")
EMPTY = "___"
EDITABLE_FIELDS = ("skenari", "fillimi", "nr_katalogut", "neni_ndeshkues", "shuma", "pala", "automjeti", "mpb_data",
                   "d_veprimi", "d_pershkrimi", "pv_meparshem_nr", "pv_meparshem_data", "foto_bashkangjitur",
                   "nr_fatures", "data_vendimit", "arsyetimi", "numri_manual", "tekste")
# the fixed paragraphs a decision may word on its own (the document's block ids; tekst.js TEXT_BLOCKS)
TEXT_KEYS = ("baza", "pika-fuqia", "andaj", "fletepagesa", "foto", "keshilla", "verejtje")
# a correction changes what the document says; never how it is numbered
CORRECTION_FIELDS = tuple(f for f in EDITABLE_FIELDS if f != "numri_manual")
# what a version keeps: everything the document is built from (vendim_gjobe_dokument.build_document)
SNAPSHOT_FIELDS = ("skenari", "fillimi", "nr_katalogut", "neni_shkelur", "neni_ndeshkues", "shuma", "pala", "automjeti",
                   "mpb_data", "d_veprimi", "d_pershkrimi", "pv_meparshem_nr", "pv_meparshem_data",
                   "foto_bashkangjitur", "nr_fatures", "data_vendimit", "arsyetimi", "tekste", "numri", "nr_karteles",
                   "shablloni_versioni", "versioni")


# --- the template ---------------------------------------------------------------------------------------------

def template_row(db: Session):
    return db.scalar(select(ShablloniVendimit).order_by(ShablloniVendimit.versioni.desc()).limit(1))


def template_values(db: Session):
    """(version, values) in effect: the latest version, or the defaults before any is stored."""
    row = template_row(db)
    return (row.versioni, {**tekst.DEFAULT_TEMPLATE, **row.vlerat}) if row else (0, dict(tekst.DEFAULT_TEMPLATE))


def document_template(db: Session, decision):
    """(version, values) the decision's document is built from: a draft follows the template in effect, an
    issued decision keeps the one it was issued with."""
    if decision.statusi == "draft":
        return template_values(db)
    return decision.shablloni_versioni, {**tekst.DEFAULT_TEMPLATE, **(decision.shablloni or {})}


def template_versions(db: Session):
    return db.scalars(select(ShablloniVendimit).order_by(ShablloniVendimit.versioni.desc())).all()


def save_template(db: Session, values, user):
    """A new version of the template (the layout itself is not editable). Audited."""
    clean = {}
    for key in tekst.TEMPLATE_KEYS:
        value = values.get(key)
        if key == "shperndarja":
            value = [" ".join(str(v).split()) for v in value or [] if str(v).strip()]
        elif key in ("dite_pagese", "dite_ankese"):
            value = int(value) if value is not None else None
        else:
            value = " ".join(str(value or "").split())
        if value in (None, "", []):
            raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "template_empty", TEMPLATE_EMPTY,
                           extra={"fusha": key})
        if key in tekst.TEXT_KEYS and tekst.unknown_placeholders(value):
            raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "template_placeholder",
                           TEMPLATE_PLACEHOLDER.format(fushat=", ".join(tekst.unknown_placeholders(value))))
        clean[key] = value
    version, before = template_values(db)
    changed = sorted(k for k in clean if clean[k] != before.get(k))
    if not changed:
        return template_row(db)
    row = ShablloniVendimit(versioni=version + 1, vlerat=clean, krijuar_nga=user.id)
    db.add(row)
    db.add(AuditLog(perdoruesi_id=user.id, veprimi="shablloni_vendimit_ndryshuar", entiteti="shablloni_vendimit",
                    entitet_id=version + 1, vlera_vjeter={k: before.get(k) for k in changed},
                    vlera_re={k: clean[k] for k in changed}))
    try:
        db.commit()
    except IntegrityError:  # two admins saved at the same moment: the other one's version stands
        db.rollback()
        raise ApiError(status.HTTP_409_CONFLICT, "template_conflict", "Shablloni u ndryshua ndërkohë: rifreskoni") \
            from None
    db.refresh(row)
    return row


# --- the button -------------------------------------------------------------------------------------------------

def is_fine(masa):
    folded = tekst._fold(masa.emri if masa else "")
    return "gjob" in folded


def active_of(db: Session, pv_id):
    return db.scalar(select(VendimGjobe).where(VendimGjobe.procesverbal_aktiv == pv_id))


def button_state(db: Session, pv, batch=None, viewer=None):
    """{"vendim_id", "statusi", "numri", "mungon": ["procesverbali" | "masa" | "neni"]} — mungon empty =
    "Gjenero vendim për gjobë" is enabled (or the existing decision opens). batch: a list's preloaded rows
    (anulimi.CaseBatch), so nothing is asked per case. viewer: the director is told a draft exists ("në punim")
    but gets no id to open it (STEP 40: the director sees only finished work)."""
    if batch is not None and pv is not None:
        decision = batch.decisions.get(pv.id)
    else:
        decision = active_of(db, pv.id) if pv else None
    missing = []
    if pv is None or pv.status != "perfunduar":
        missing.append("procesverbali")
    masa = db.get(MaseShkallezimi, pv.masa_id) if pv is not None and pv.masa_id else None
    if not is_fine(masa):
        missing.append("masa")
    has_articles = batch.has_articles(pv.kerkesa_id) if batch is not None and pv is not None else (
        pv is not None and bool(nenet.confirmed_of(db, pv.kerkesa_id)))
    if not has_articles:
        missing.append("neni")
    hidden = decision is not None and decision.statusi == "draft" and getattr(viewer, "role", None) == "drejtor"
    return {"vendim_id": decision.id if decision and not hidden else None, "statusi": decision.statusi if decision else None,
            "numri": decision.numri if decision else None, "mungon": missing,
            "pergatitet": decision is None and pv is not None and is_preparing(pv.id)}


# --- access -----------------------------------------------------------------------------------------------------

def get(db: Session, vendim_id):
    decision = db.get(VendimGjobe, vendim_id)
    if decision is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "vendim_not_found", NOT_FOUND)
    return decision


def on_team(db, decision, user):
    return user.role == "inspektor" and ekipi.is_member(db, db.get(Kerkese, decision.kerkesa_id), user.id)


def can_view(db, decision, user):
    """The case team; the admin; the director once it is issued (STEP 40: never a draft)."""
    if user.role == "drejtor":
        return decision.statusi != "draft"
    return user.role == "admin" or on_team(db, decision, user)


def check_view(db, decision, user):
    if not can_view(db, decision, user):
        raise ApiError(status.HTTP_403_FORBIDDEN, "forbidden", FORBIDDEN)


def can_edit(db, decision, user):
    return decision.statusi == "draft" and on_team(db, decision, user)


def _lock(db, decision):
    """The decision's row locked until the commit, read again: a state change (issue, delivery, payment,
    annulment) pressed twice at the same moment — two tabs, two team members — runs one after the other,
    and the second sees the first's result (STEP 37: both read "draft" and the decision was issued twice:
    two links, two weekly lines, two audits, the directors notified twice)."""
    db.refresh(decision, with_for_update=True)


def _check_edit(db, decision, user):
    check_view(db, decision, user)
    if not on_team(db, decision, user):
        raise ApiError(status.HTTP_403_FORBIDDEN, "vendim_not_in_team", NOT_IN_TEAM)
    if decision.statusi != "draft":
        raise ApiError(status.HTTP_409_CONFLICT, "vendim_not_draft", NOT_DRAFT)


def can_follow_up(db, decision, user):
    """Delivered / paid: the case team, on an issued decision (STEP 42: no longer the director, who only reads)."""
    return decision.statusi == "leshuar" and on_team(db, decision, user)


def _check_follow_up(db, decision, user):
    check_view(db, decision, user)
    if decision.statusi != "leshuar":
        raise ApiError(status.HTTP_409_CONFLICT, "vendim_not_issued", NOT_ISSUED)
    if not can_follow_up(db, decision, user):
        raise ApiError(status.HTTP_403_FORBIDDEN, "forbidden", FORBIDDEN)


def _audit(db, decision, veprimi, user, new=None, old=None, ai_used=False):
    db.add(AuditLog(perdoruesi_id=user.id, veprimi=veprimi, entiteti="vendim_gjobe", entitet_id=decision.id,
                    kerkesa_id=decision.kerkesa_id, vlera_vjeter=old, vlera_re=new, eshte_ai=ai_used))


# --- what the system fills ----------------------------------------------------------------------------------------

STREET_PREFIX = re.compile(r"^(rr\.?|rruga)\s+", re.IGNORECASE)


def _split_name(full):
    words = " ".join((full or "").split()).split(" ")
    return (words[0], " ".join(words[1:])) if len(words) > 1 else (words[0] if words[0] else "", "")


def prefill_party(pv, scenario):
    """The fined party from the PROCESVERBAL only (subjekti, udhehequr_nga, adresa): never the complainant."""
    party = dict.fromkeys(tekst.PARTY_FIELDS, "")
    subject = " ".join((pv.subjekti or "").split())
    person = " ".join((pv.udhehequr_nga or "").split())
    address = " ".join((pv.adresa or "").split())
    street = STREET_PREFIX.sub("", address)  # the texts already say "në rrugën" / "rr."
    if scenario in ("A", "C"):
        party["emri"], party["mbiemri"] = _split_name(person or subject)
        party["rruga"] = street if scenario == "A" else ""
    else:
        party["biznesi"] = subject
        party["pergjegjesi"] = person
        if scenario == "B":
            party["adresa_selise"] = address
        else:
            party["rruga"] = street
    return party


def photo_count(db: Session, kerkesa_id):
    return db.scalar(select(func.count()).select_from(Attachment).where(
        Attachment.kerkesa_id == kerkesa_id, Attachment.lloji == "foto")) or 0


def previous_procesverbal(db: Session, pv):
    """For scenario D: the latest confirmed procesverbal of ANOTHER case for the same subject, before this one."""
    subject = " ".join((pv.subjekti or "").split()).lower()
    if not subject:
        return None
    query = select(Procesverbal).where(Procesverbal.id != pv.id, Procesverbal.status == "perfunduar",
                                       Procesverbal.kerkesa_id != pv.kerkesa_id,
                                       func.lower(func.trim(Procesverbal.subjekti)) == subject)
    if pv.data_fillimit:
        query = query.where(Procesverbal.data_fillimit <= pv.data_fillimit)
    return db.scalar(query.order_by(Procesverbal.data_fillimit.desc(), Procesverbal.id.desc()).limit(1))


def next_invoice(db: Session):
    """The highest numeric invoice number + 1, as a suggestion (None before the first one)."""
    numbers = [int(n) for n in db.scalars(select(VendimGjobe.nr_fatures).where(VendimGjobe.nr_fatures.is_not(None)))
               if n and n.strip().isdigit()]
    return str(max(numbers) + 1) if numbers else None


def article_options(db: Session, kerkesa_id):
    """The case's confirmed articles with the fine each allows (from the catalog row)."""
    catalog = load_catalog()
    result = []
    for row in nenet.confirmed_of(db, kerkesa_id):
        entry = catalog.get(row.nr_katalogut) or {}
        result.append({"nr": row.nr_katalogut, "neni": row.neni, "shkelja": row.shkelja,
                       "neni_ndeshkues_katalog": entry.get("neni_ndeshkues"), "gjoba_katalog": entry.get("gjoba"),
                       **tekst.fine_options(entry)})
    return result


def _option(options, nr):
    return next((o for o in options if o["nr"] == nr), None)


def _penal(option, number):
    return next((p for p in (option or {}).get("opsionet", []) if p["neni"] == number), None)


def ranges_of(db, decision):
    option = _option(article_options(db, decision.kerkesa_id), decision.nr_katalogut)
    penal = _penal(option, decision.neni_ndeshkues)
    return penal["intervalet"] if penal else []


def _defaults_for_article(option):
    first = (option or {}).get("opsionet") or []
    penal = first[0]["neni"] if first else None
    ranges = first[0]["intervalet"] if first else []
    return penal, (ranges[0][0] if ranges else None)


# --- the reasoning ---------------------------------------------------------------------------------------------

def _value(text):
    text = " ".join(str(text or "").split())
    return text or EMPTY


def facts(db: Session, decision, pv):
    """The facts the reasoning may use (the AI gets these, and nothing about the party's identity)."""
    kerkese = db.get(Kerkese, pv.kerkesa_id)
    masa = db.get(MaseShkallezimi, pv.masa_id) if pv.masa_id else None
    party = decision.pala or {}
    vehicle = decision.automjeti or {}
    result = {
        "skenari": decision.skenari,
        "fillimi": {"detyre_zyrtare": "inspektim në terren sipas detyrës zyrtare",
                    "informacion_foto": "informacion me dëshmi fotografike",
                    "urdhrese": "mosrespektim i një urdhërese të mëparshme"}[decision.fillimi],
        "data_procesverbalit": tekst.fmt_date(pv.data_fillimit),
        "numri_procesverbalit": pv.numri_serik,
        "gjetjet": redact(first_sentences(pv.gjetjet, count=4, limit=900), kerkese) or None,
        "masa": masa.emri if masa else None,
        "foto": bool(decision.foto_bashkangjitur),
        "verifikimi_mpb": tekst.fmt_date(decision.mpb_data) or None,
        "baza_ligjore": tekst.basis_text(decision.neni_shkelur, decision.neni_ndeshkues),
    }
    if decision.skenari in tekst.VEHICLE_SCENARIOS:
        result["automjeti"] = {k: vehicle.get(k) or None for k in ("lloji", "marka", "ngjyra")}
    if decision.skenari == "D":
        result["urdhresa_meparshme"] = {
            "procesverbali": decision.pv_meparshem_nr or None, "data": tekst.fmt_date(decision.pv_meparshem_data) or None,
            "urdhresa": party.get("urdhresa") or None, "zbatimi": tekst.D_ACTIONS.get(decision.d_veprimi),
            "pershkrimi": decision.d_pershkrimi or None}
    result["paragrafet_rendi"] = ORDER[decision.skenari]
    return result


ORDER = {
    "A": ["konstatimi në terren, baza ligjore dhe procesverbali", "masa e marrë dhe qëllimi i saj"],
    "B": ["konstatimi në terren", "automjeti i subjektit, baza ligjore dhe procesverbali", "masa e marrë"],
    "C": ["informacioni me dëshmi fotografike", "verifikimi i pronarit në MPB", "baza ligjore dhe procesverbali",
          "masa e marrë"],
    "D": ["urdhëresa e dhënë më parë", "kontrolli i përcjelljes dhe mosrespektimi", "baza ligjore dhe procesverbali",
          "masa e marrë"],
}


def template_paragraphs(f):
    """The reasoning from the fields alone (no AI): 2–4 paragraphs by scenario, past tense, official."""
    day = f["data_procesverbalit"] or EMPTY
    findings = sentence(f["gjetjet"]) if f.get("gjetjet") else ""
    basis = (f"Një veprim i tillë është në kundërshtim me dispozitat e {f['baza_ligjore']}. "
             f"Konstatimi i gjendjes është bërë me procesverbalin e dt. {day}.")
    who = "subjektin" if f["skenari"] in ("B", "D") else "personin"
    measure = (f"Me qëllim të evitimit të kësaj parregullsie, nga ana e inspektoratit komunal janë marrë masa "
               f"administrative duke ndëshkuar {who} e lartcekur me qëllim të vetëdijesimit për respektimin e "
               f"rregullave të përcaktuara me Rregulloren për Shërbimet Publike Komunale.")
    opening = {
        "detyre_zyrtare": ("Inspektorati Komunal për shërbime publike, me rastin e ushtrimit të veprimtarisë "
                           f"mbikëqyrëse në terren, duke vepruar sipas detyrës zyrtare, me datë {day} ka hasur në "
                           "parregullsi."),
        "informacion_foto": (f"Inspektorati Komunal për shërbime publike, me datë {day}, ka pranuar informacion me "
                             "dëshmi fotografike për një parregullsi në territorin e Komunës së Vushtrrisë."),
        "urdhrese": ("Inspektorati Komunal për shërbime publike, me rastin e kontrollit të përcjelljes së zbatimit "
                     f"të urdhëresës, me datë {day} ka hasur në parregullsi."),
    }[{"inspektim në terren sipas detyrës zyrtare": "detyre_zyrtare",
       "informacion me dëshmi fotografike": "informacion_foto"}.get(f["fillimi"], "urdhrese")]
    first = " ".join(p for p in (opening, findings) if p)
    vehicle = f.get("automjeti") or {}
    car = " ".join(p for p in (vehicle.get("lloji"), vehicle.get("marka")) if p) or EMPTY
    color = vehicle.get("ngjyra") or EMPTY
    if f["skenari"] == "A":
        return [f"{first} {basis}", measure]
    if f["skenari"] == "B":
        return [first, f"Automjeti {car} me ngjyrë {color} është në pronësi të subjektit të lartcekur. {basis}", measure]
    if f["skenari"] == "C":
        photos = "Dëshmitë fotografike janë pjesë e shkresave të lëndës." if f.get("foto") else ""
        when = f" me datë {f['verifikimi_mpb']}," if f.get("verifikimi_mpb") else ""
        owner = (f"Pas verifikimit të pronësisë së automjetit {car} me ngjyrë {color} në Ministrinë e Punëve të "
                 f"Brendshme (MPB), përmes Policisë së Kosovës – njësia Vushtrri,{when} është konstatuar se pronar i "
                 f"automjetit është personi i lartcekur.")
        return [" ".join(p for p in (first, photos) if p), owner, basis, measure]
    order = f.get("urdhresa_meparshme") or {}
    earlier = (f"Inspektorati Komunal, me procesverbalin inspektues nr. {order.get('procesverbali') or EMPTY} të dt. "
               f"{order.get('data') or EMPTY}, i kishte dhënë urdhëresë subjektit të lartcekur për "
               f"{order.get('urdhresa') or EMPTY}.")  # "për {urdhëresa}", as in the party text (a noun phrase)
    done = order.get("zbatimi") or "nuk ka vepruar"
    detail = f": {lower_first(order['pershkrimi'])}" if order.get("pershkrimi") else ""
    follow = sentence(f"Gjatë kontrollit të përcjelljes, me datë {day}, është konstatuar se subjekti {done} në "
                      f"zbatimin e urdhëresës{detail}")
    follow = " ".join(p for p in (follow, findings) if p)
    return [earlier, follow, f"Ky veprim paraqet mosrespektim të urdhrit zyrtar të organit kompetent. {basis}",
            measure]


def _write_reasoning(db, decision, pv, use_ai=True):
    f = facts(db, decision, pv)
    template = template_paragraphs(f)
    if use_ai:
        paragraphs, source = ai.write(f, decision.skenari, template)
    else:
        paragraphs, source = template, "shabllon"
    return paragraphs, source


def _suggest_reasoning(decision, paragraphs, source):
    suggested = {k: v for k, v in (decision.sugjeruar or {}).items() if not k.startswith("arsyetimi.")}
    suggested.update({f"arsyetimi.{i}": p for i, p in enumerate(paragraphs)})
    decision.arsyetimi, decision.arsyetimi_burimi, decision.sugjeruar = list(paragraphs), source, suggested


def _refresh_template_reasoning(db, decision, pv):
    """Unedited template paragraphs follow the fields (no AI call): e.g. the MPB date once it is entered."""
    if decision.arsyetimi_burimi != "shabllon":
        return
    suggested = decision.sugjeruar or {}
    current = list(decision.arsyetimi or [])
    unedited = [current[i] == suggested.get(f"arsyetimi.{i}") for i in range(len(current))]
    new = template_paragraphs(facts(db, decision, pv))
    if len(new) != len(current):
        if all(unedited):
            _suggest_reasoning(decision, new, "shabllon")
        return
    merged = [new[i] if unedited[i] else current[i] for i in range(len(current))]
    if merged != current:
        decision.arsyetimi = merged
        decision.sugjeruar = {**suggested, **{f"arsyetimi.{i}": new[i] for i in range(len(new)) if unedited[i]}}


# --- create / autosave ----------------------------------------------------------------------------------------------

def create(db: Session, pv, user, skenari, nr_katalogut=None):
    """The draft (every default filled) → (decision, created). An existing one is returned as it is."""
    existing = active_of(db, pv.id)
    if existing is not None:
        check_view(db, existing, user)
        return existing, False
    kerkese = db.get(Kerkese, pv.kerkesa_id)
    if user.role != "inspektor" or not ekipi.is_member(db, kerkese, user.id):
        raise ApiError(status.HTTP_403_FORBIDDEN, "vendim_not_in_team", NOT_IN_TEAM)
    state = button_state(db, pv)
    if state["mungon"]:
        raise ApiError(status.HTTP_409_CONFLICT, "vendim_cannot_generate", CANNOT_GENERATE,
                       extra={"mungon": state["mungon"]})
    if skenari not in tekst.SCENARIOS:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "scenario_invalid", "Zgjidhni skenarin")
    options = article_options(db, kerkese.id)
    if nr_katalogut is None:
        nr_katalogut = options[0]["nr"]
    option = _option(options, nr_katalogut)
    if option is None:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "article_invalid", ARTICLE_INVALID)
    penal, amount = _defaults_for_article(option)
    party = prefill_party(pv, skenari)
    previous = previous_procesverbal(db, pv) if skenari == "D" else None
    photos = photo_count(db, kerkese.id) > 0
    invoice = next_invoice(db)
    decision = VendimGjobe(
        procesverbal_id=pv.id, procesverbal_aktiv=pv.id, kerkesa_id=kerkese.id, statusi="draft", skenari=skenari,
        fillimi=START_BY_SCENARIO[skenari], nr_katalogut=nr_katalogut, neni_shkelur=option["neni"][:255],
        neni_ndeshkues=penal, shuma=amount, pala=party, automjeti=dict.fromkeys(tekst.VEHICLE_FIELDS, ""),
        pv_meparshem_nr=previous.numri_serik if previous else None,
        pv_meparshem_data=previous.data_fillimit if previous else None,
        foto_bashkangjitur=photos, nr_fatures=invoice, data_vendimit=date.today(), inspektori_id=user.id,
    )
    decision.sugjeruar = {
        **{f"pala.{k}": v for k, v in party.items() if v}, "neni_ndeshkues": penal, "shuma": amount,
        "nr_fatures": invoice, "pv_meparshem_nr": decision.pv_meparshem_nr,
        "pv_meparshem_data": decision.pv_meparshem_data.isoformat() if decision.pv_meparshem_data else None,
    }
    paragraphs, source = _write_reasoning(db, decision, pv)
    _suggest_reasoning(decision, paragraphs, source)
    db.add(decision)
    try:
        db.flush()
    except IntegrityError:  # a colleague generated it at the same moment
        db.rollback()
        existing = active_of(db, pv.id)
        if existing is None:
            raise
        return existing, False
    _audit(db, decision, "vendim_gjobe_krijuar", user, ai_used=source == "ai", new={
        "procesverbal_id": pv.id, "skenari": skenari, "nr_katalogut": nr_katalogut, "arsyetimi": source})
    db.commit()
    db.refresh(decision)
    return decision, True


def _clean_text(value, limit=255):
    return " ".join(str(value or "").split())[:limit]


def update(db: Session, decision, changes, user):
    """Autosave: only the fields sent. A changed article resets the penal article and the amount to the
    catalog's; a changed scenario keeps what was typed. Audited when something changed."""
    _check_edit(db, decision, user)
    pv = db.get(Procesverbal, decision.procesverbal_id)
    changed = _apply(db, decision, changes)
    if "arsyetimi" not in changed:
        _refresh_template_reasoning(db, decision, pv)
    if changed:
        _audit(db, decision, "vendim_gjobe_ruajtur", user, new={"fushat": sorted(set(changed))})
        decision.updated_at = datetime.now()
    db.commit()
    db.refresh(decision)
    return decision


def _own_texts(db, decision, sent):
    """The decision's own wording of the fixed paragraphs: a text sent replaces the template's, an empty one
    (or null), or one that says exactly what the template says, gives the paragraph back to the template.
    Returns the keys that changed."""
    from app.services.vendim_gjobe_dokument import own_texts

    standard = own_texts(document_template(db, decision)[1])
    current = dict(decision.tekste or {})
    changed = []
    for key, value in (sent or {}).items():
        if key not in TEXT_KEYS:
            continue
        text = str(value or "").strip()[:3000]
        if text == (standard.get(key) or "").strip():
            text = ""
        if text and current.get(key) != text:
            current[key] = text
            changed.append(f"tekste.{key}")
        elif not text and key in current:
            del current[key]
            changed.append(f"tekste.{key}")
    if changed:
        decision.tekste = current or None
    return changed


def _apply(db: Session, decision, changes):
    """The fields sent, checked and set (the draft's autosave and the issued decision's correction). Returns
    the changed fields."""
    changed = []
    options = article_options(db, decision.kerkesa_id)

    if "nr_katalogut" in changes and changes["nr_katalogut"] != decision.nr_katalogut:
        option = _option(options, changes["nr_katalogut"])
        if option is None:
            raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "article_invalid", ARTICLE_INVALID)
        penal, amount = _defaults_for_article(option)
        decision.nr_katalogut, decision.neni_shkelur = option["nr"], option["neni"][:255]
        decision.neni_ndeshkues, decision.shuma = penal, amount
        decision.sugjeruar = {**(decision.sugjeruar or {}), "neni_ndeshkues": penal, "shuma": amount}
        changed += ["nr_katalogut", "neni_ndeshkues", "shuma"]
    option = _option(options, decision.nr_katalogut)

    if "neni_ndeshkues" in changes and changes["neni_ndeshkues"] != decision.neni_ndeshkues:
        number = _clean_text(changes["neni_ndeshkues"], 40) or None
        if option and option["opsionet"]:
            if number is not None and _penal(option, number) is None:
                raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "penal_invalid", PENAL_INVALID)
        elif number is not None and not PENAL_FORMAT.match(number):
            raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "penal_invalid", PENAL_INVALID)
        decision.neni_ndeshkues = number
        changed.append("neni_ndeshkues")

    if "shuma" in changes and changes["shuma"] != decision.shuma:
        amount = changes["shuma"]
        if amount is not None:
            _check_amount(amount, (_penal(option, decision.neni_ndeshkues) or {}).get("intervalet", []))
        decision.shuma = amount
        changed.append("shuma")

    for key in ("pala", "automjeti"):
        if changes.get(key) is not None:
            allowed = tekst.PARTY_FIELDS if key == "pala" else tekst.VEHICLE_FIELDS
            current = dict(getattr(decision, key) or {})
            for field, value in changes[key].items():
                if field not in allowed:
                    continue
                value = _clean_text(value, 600 if field == "urdhresa" else 160)
                if field == "nr_personal" and value and not PERSONAL.match(value):
                    raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "personal_invalid", PERSONAL_INVALID)
                if current.get(field, "") != value:
                    current[field] = value
                    changed.append(f"{key}.{field}")
            setattr(decision, key, current)

    if changes.get("foto_bashkangjitur") and not decision.foto_bashkangjitur and not photo_count(db, decision.kerkesa_id):
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "vendim_no_photos", NO_PHOTOS)
    if "data_vendimit" in changes and changes["data_vendimit"] is not None and changes["data_vendimit"] > date.today():
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "date_future", DATE_FUTURE)
    if "arsyetimi" in changes and changes["arsyetimi"] is not None:
        current = list(decision.arsyetimi or [])
        changes["arsyetimi"] = [str(p).strip()[:3000] if p is not None else (current[i] if i < len(current) else "")
                                for i, p in enumerate(changes["arsyetimi"])][:6]
    simple = ("skenari", "fillimi", "mpb_data", "d_veprimi", "d_pershkrimi", "pv_meparshem_nr", "pv_meparshem_data",
              "foto_bashkangjitur", "nr_fatures", "data_vendimit", "arsyetimi", "numri_manual")
    for field in simple:
        if field not in changes:
            continue
        value = changes[field]
        if field in ("d_pershkrimi",):
            value = (str(value).strip()[:2000] or None) if value is not None else None
        elif field in ("pv_meparshem_nr", "nr_fatures"):
            value = _clean_text(value, 40) or None
        if field in ("foto_bashkangjitur", "numri_manual", "skenari", "fillimi") and value is None:
            continue
        if getattr(decision, field) != value:
            setattr(decision, field, value)
            changed.append(field)
    if "tekste" in changes:
        changed += _own_texts(db, decision, changes["tekste"])
    return changed


# --- correcting an issued decision (STEP 39) ----------------------------------------------------------------------

def is_author(decision, user):
    return user.id in {decision.leshuar_nga, decision.inspektori_id} - {None}


def can_correct(db, decision, user):
    """"Korrigjo vendimin": an issued decision, by its author (who issued or created it) or an inspector of the case
    team (STEP 42: the team took the director's place; the director only reads)."""
    return decision.statusi == "leshuar" and user.role == "inspektor" and (
        is_author(decision, user) or on_team(db, decision, user))


def can_annul(db, decision, user):
    """"Anulo vendimin": an issued decision, by an inspector of the case team (STEP 42: before, the director)."""
    return decision.statusi == "leshuar" and on_team(db, decision, user)


def snapshot(decision):
    """What the decision says now: the fields and the template its document is built from (JSON)."""
    values = {**tekst.DEFAULT_TEMPLATE, **(decision.shablloni or {})}
    data = {field: getattr(decision, field) for field in SNAPSHOT_FIELDS}
    data |= {"numri_shfaqur": number_preview(decision, values), "nr_karteles_nenshkrimi": decision.nr_karteles,
             "shablloni": values}
    return jsonable_encoder(data)


def versions(db: Session, decision):
    """The versions of a corrected decision, the first first ([] while never corrected)."""
    return db.scalars(select(VendimGjobeVersion).where(VendimGjobeVersion.vendim_id == decision.id)
                      .order_by(VendimGjobeVersion.versioni)).all()


def version(db: Session, decision, number):
    row = db.scalar(select(VendimGjobeVersion).where(VendimGjobeVersion.vendim_id == decision.id,
                                                     VendimGjobeVersion.versioni == number))
    if row is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "vendim_version_not_found", VERSION_NOT_FOUND)
    return row


def _diff(one, other):
    """The values of `one` that differ in `other` (the version number aside)."""
    return {k: one.get(k) for k in one if one.get(k) != other.get(k) and k != "versioni"}


def correct(db: Session, decision, changes, reason, user):
    """"Korrigjo vendimin": the changes checked as in the draft, the previous version kept (version 1 = as
    issued, written now if this is the first correction), the new one numbered, audited, the weekly report's
    line follows a new amount, the directors told (when the author corrects)."""
    _lock(db, decision)
    check_view(db, decision, user)
    if decision.statusi != "leshuar":
        raise ApiError(status.HTTP_409_CONFLICT, "vendim_not_issued", NOT_ISSUED)
    if not can_correct(db, decision, user):
        raise ApiError(status.HTTP_403_FORBIDDEN, "vendim_correct_forbidden", CORRECT_FORBIDDEN)
    note = " ".join((reason or "").split())[:2000]
    if not note:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "reason_required", CORRECTION_REASON)
    before = snapshot(decision)
    changed = _apply(db, decision, {k: v for k, v in changes.items() if k in CORRECTION_FIELDS})
    if not changed:
        db.rollback()
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "vendim_nothing_changed", NOTHING_CHANGED)
    gaps = missing(decision)
    if gaps:
        db.rollback()
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "vendim_incomplete", INCOMPLETE, extra={"mungojne": gaps})
    now = datetime.now()
    if not versions(db, decision):
        db.add(VendimGjobeVersion(vendim_id=decision.id, versioni=decision.versioni, te_dhenat=before, arsyeja=None,
                                  ndryshuar_nga=decision.leshuar_nga, ndryshuar_at=decision.leshuar_at or now))
    decision.versioni += 1
    decision.updated_at = now
    after = snapshot(decision)
    db.add(VendimGjobeVersion(vendim_id=decision.id, versioni=decision.versioni, te_dhenat=after, arsyeja=note,
                              ndryshuar_nga=user.id, ndryshuar_at=now))
    if "shuma" in changed and decision.numri_rendor is not None:  # a number given: the line names it
        _add_weekly_line(db, decision)
    _audit(db, decision, "vendim_gjobe_korrigjuar", user, old=_diff(before, after), new={
        **_diff(after, before), "versioni": decision.versioni, "fushat": sorted(set(changed)), "arsyeja": note})
    if user.role != "drejtor":
        kerkese = db.get(Kerkese, decision.kerkesa_id)
        for director in db.scalars(select(Perdorues).where(Perdorues.role == "drejtor", Perdorues.aktiv.is_(True))):
            db.add(Njoftim(perdoruesi_id=director.id, kerkesa_id=kerkese.id, lloji="vendim", kodi="vendim_gjobe_korrigjuar",
                           teksti=(f"{user.emri} {user.mbiemri} korrigjoi vendimin për gjobë {decision.numri} "
                                   f"(versioni {decision.versioni}): {note}")[:255],
                           parametrat={"vendimi": decision.numri, "versioni": decision.versioni, "arsyeja": note[:200],
                                       "emri": f"{user.emri} {user.mbiemri}", "vendim_id": decision.id}))
    db.commit()
    db.refresh(decision)
    return decision


def _check_amount(amount, ranges):
    if not isinstance(amount, int) or amount <= 0:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "amount_invalid", AMOUNT_INVALID)
    if not tekst.amount_allowed(amount, ranges):
        words = ", ".join(f"{a} €" if a == b else f"{a}–{b} €" for a, b in ranges)
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "amount_out_of_range",
                       AMOUNT_RANGE.format(intervalet=words), extra={"intervalet": ranges})


def rewrite_reasoning(db: Session, decision, user):
    """"Rishkruaj arsyetimin": ONE more AI call (or the template) from the current fields."""
    _check_edit(db, decision, user)
    pv = db.get(Procesverbal, decision.procesverbal_id)
    paragraphs, source = _write_reasoning(db, decision, pv)
    _suggest_reasoning(decision, paragraphs, source)
    _audit(db, decision, "vendim_gjobe_arsyetimi", user, new={"arsyetimi": source}, ai_used=source == "ai")
    db.commit()
    db.refresh(decision)
    return decision


def missing(decision):
    return tekst.missing_fields({c: getattr(decision, c) for c in EDITABLE_FIELDS} | {
        "nr_katalogut": decision.nr_katalogut})


# --- issuing ---------------------------------------------------------------------------------------------------

def _next_number(db, year):
    highest = db.scalar(select(func.max(VendimGjobe.numri_rendor)).where(VendimGjobe.numri_viti == year))
    return (highest or 0) + 1


def fine_line(decision):
    """The weekly report's line: "U shqiptua gjobë 150 € me vendimin 13 Nr.45."."""
    return f"U shqiptua gjobë {tekst.amount_text(decision.shuma)} € me vendimin {decision.numri}."


def _report_rows(db, pv_id):
    return db.scalars(select(RaportRresht).join(Raport, Raport.id == RaportRresht.raport_id).where(
        RaportRresht.procesverbal_id == pv_id, Raport.status.in_(REPORT_EDITABLE))).all()


def _add_weekly_line(db, decision):
    line = fine_line(decision)
    for row in _report_rows(db, decision.procesverbal_id):
        text = row.veprimi or ""
        cleaned = _without_fine_lines(text)
        if line not in cleaned:
            row.veprimi = " ".join(p for p in (cleaned, line) if p)


FINE_LINE = re.compile(r"\s*U shqiptua gjobë \d+ € me vendimin [^.]*\.")


def _without_fine_lines(text):
    return FINE_LINE.sub("", text or "").strip()


def _remove_weekly_line(db, decision):
    for row in _report_rows(db, decision.procesverbal_id):
        row.veprimi = _without_fine_lines(row.veprimi)


def weekly_line_for(db: Session, pv_id):
    """The line of the issued decision of a procesverbal (for the weekly report rows), or None."""
    decision = db.scalar(select(VendimGjobe).where(VendimGjobe.procesverbal_id == pv_id,
                                                   VendimGjobe.statusi == "leshuar").limit(1))
    return fine_line(decision) if decision else None


def _set_reference(db, decision, kerkese):
    before = kerkese.numri_references_dokumentit
    kerkese.numri_references_dokumentit = decision.numri
    if before != decision.numri:
        db.add(AuditLog(perdoruesi_id=decision.leshuar_nga, veprimi="evidenca_ndryshuar", entiteti="kerkese",
                        entitet_id=kerkese.id, kerkesa_id=kerkese.id,
                        vlera_vjeter={"numri_references_dokumentit": before},
                        vlera_re={"numri_references_dokumentit": decision.numri}))


def issue(db: Session, decision, user, attempts=5):
    """"Lësho vendimin": checks, the number, lock, audit, Evidenca, the weekly report, the directors."""
    _lock(db, decision)
    _check_edit(db, decision, user)
    pv = db.get(Procesverbal, decision.procesverbal_id)
    state = button_state(db, pv)
    if state["mungon"]:
        raise ApiError(status.HTTP_409_CONFLICT, "vendim_cannot_generate", CANNOT_GENERATE,
                       extra={"mungon": state["mungon"]})
    options = article_options(db, decision.kerkesa_id)
    option = _option(options, decision.nr_katalogut)
    if option is None:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "article_invalid", ARTICLE_INVALID)
    gaps = missing(decision)
    if gaps:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "vendim_incomplete", INCOMPLETE,
                       extra={"mungojne": gaps})
    _check_amount(decision.shuma, (_penal(option, decision.neni_ndeshkues) or {}).get("intervalet", []))
    if decision.data_vendimit > date.today():
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "date_future", DATE_FUTURE)

    version, values = template_values(db)
    year = date.today().year
    decision.shablloni_versioni, decision.shablloni = version, values
    decision.nr_karteles = user.nr_karteles
    decision.statusi, decision.leshuar_nga, decision.leshuar_at = "leshuar", user.id, datetime.now()
    decision.numri_viti = year
    for attempt in range(attempts):
        decision.numri_rendor = None if decision.numri_manual else _next_number(db, year)
        decision.numri = tekst.number_text(values["prefiksi"], decision.numri_rendor)
        try:
            db.flush()
            break
        except IntegrityError:  # the same number taken at the same moment: the next one
            db.rollback()
            _lock(db, decision)  # the rollback released the lock
            if decision.statusi != "draft" or attempt == attempts - 1:
                raise ApiError(status.HTTP_409_CONFLICT, "vendim_not_draft", NOT_DRAFT) from None
            decision.shablloni_versioni, decision.shablloni = version, values
            decision.nr_karteles = user.nr_karteles
            decision.statusi, decision.leshuar_nga, decision.leshuar_at = "leshuar", user.id, datetime.now()
            decision.numri_viti = year

    link = Vendim(kerkesa_id=decision.kerkesa_id, procesverbal_id=decision.procesverbal_id, masa="Gjobë",
                  statusi="miratuar", eshte_ai=False, vendosur_nga=user.id, nenshkruar_at=datetime.now())
    db.add(link)
    db.flush()
    decision.vendim_id = link.id
    kerkese = db.get(Kerkese, decision.kerkesa_id)
    if not decision.numri_manual:
        _set_reference(db, decision, kerkese)
        _add_weekly_line(db, decision)
    _notify_directors(db, decision, kerkese, user)
    _audit(db, decision, "vendim_gjobe_leshuar", user, old={"statusi": "draft"}, new={
        "statusi": "leshuar", "numri": decision.numri, "shuma": decision.shuma, "skenari": decision.skenari,
        "shablloni_versioni": version})
    db.commit()
    db.refresh(decision)
    return decision


def _notify_directors(db, decision, kerkese, user):
    directors = db.scalars(select(Perdorues).where(Perdorues.role == "drejtor", Perdorues.aktiv.is_(True))).all()
    for director in directors:
        db.add(Njoftim(perdoruesi_id=director.id, kerkesa_id=kerkese.id, lloji="vendim", kodi="vendim_gjobe_leshuar",
                       teksti=(f"{user.emri} {user.mbiemri} lëshoi vendimin për gjobë {decision.numri} "
                               f"({tekst.amount_text(decision.shuma)} €) për lëndën {kerkese.numri_gjurmimit}")[:255],
                       parametrat={"vendimi": decision.numri, "shuma": decision.shuma,
                                   "emri": f"{user.emri} {user.mbiemri}", "vendim_id": decision.id}))


def set_number(db: Session, decision, number, user):
    """A decision issued as "13 Nr. ___": the number from the protocol, entered once."""
    _check_follow_up(db, decision, user)
    if not decision.numri_manual or decision.numri_rendor is not None:
        raise ApiError(status.HTTP_409_CONFLICT, "number_not_manual", NUMBER_NOT_MANUAL)
    prefix = (decision.shablloni or tekst.DEFAULT_TEMPLATE)["prefiksi"]
    decision.numri_rendor, decision.numri = number, tekst.number_text(prefix, number)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise ApiError(status.HTTP_409_CONFLICT, "number_taken", NUMBER_TAKEN) from None
    decision = db.get(VendimGjobe, decision.id)
    kerkese = db.get(Kerkese, decision.kerkesa_id)
    _set_reference(db, decision, kerkese)
    _add_weekly_line(db, decision)
    _audit(db, decision, "vendim_gjobe_numri", user, old={"numri": tekst.number_text(prefix, None)},
           new={"numri": decision.numri})
    db.commit()
    db.refresh(decision)
    return decision


# --- after issuing -----------------------------------------------------------------------------------------------

def _days(decision, key):
    return int((decision.shablloni or tekst.DEFAULT_TEMPLATE)[key])


def term_end(start, days):
    """The last day of a term of `days` days from `start` (the day itself not counted). A term that ends on a
    weekend or an official holiday ends on the next working day (STEP 37: LPPA's rule for every deadline,
    also the appeal and the 50 % payment term of a fine; before, they could end on a Saturday)."""
    return next_working_day(start + timedelta(days=days))


def deadlines(decision):
    """{afati_ankeses, afati_pageses} from the delivery date (+ appeal days, + payment days)."""
    if not decision.dorezuar_data:
        return {"afati_ankeses": None, "afati_pageses": None}
    return {"afati_ankeses": term_end(decision.dorezuar_data, _days(decision, "dite_ankese")),
            "afati_pageses": term_end(decision.dorezuar_data, _days(decision, "dite_pagese"))}


def deliver(db: Session, decision, day, user):
    _lock(db, decision)
    _check_follow_up(db, decision, user)
    if day is None or day < decision.data_vendimit or day > date.today():
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "delivery_invalid", DELIVERY_INVALID)
    before = decision.dorezuar_data
    decision.dorezuar_data = day
    _audit(db, decision, "vendim_gjobe_dorezuar", user, old={"dorezuar_data": before.isoformat() if before else None},
           new={"dorezuar_data": day.isoformat()})
    db.commit()
    db.refresh(decision)
    return decision


def pay(db: Session, decision, day, amount, user):
    """"Paguar": within the payment term half the fine is enough (the 50 % rule); after it, the whole fine."""
    _lock(db, decision)
    _check_follow_up(db, decision, user)
    if day is None or day < decision.data_vendimit or day > date.today():
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "payment_date_invalid", PAYMENT_DATE_INVALID)
    amount = Decimal(str(amount))
    full = Decimal(decision.shuma)
    start = decision.dorezuar_data or decision.data_vendimit
    in_term = day <= term_end(start, _days(decision, "dite_pagese"))
    required = (full / 2) if in_term else full
    if amount > full:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "payment_too_high", PAYMENT_TOO_HIGH)
    if amount < required:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "payment_too_low",
                       PAYMENT_TOO_LOW.format(detyruar=f"{required.normalize():f}"), extra={"detyruar": str(required)})
    decision.paguar_data, decision.paguar_shuma = day, amount
    decision.paguar_50 = in_term and amount < full
    _audit(db, decision, "vendim_gjobe_paguar", user, new={
        "paguar_data": day.isoformat(), "paguar_shuma": str(amount), "rregulli_50": decision.paguar_50})
    db.commit()
    db.refresh(decision)
    return decision


def annul(db: Session, decision, reason, user):
    """"Anulo vendimin" — an inspector of the case team (STEP 42: before, the director), an issued decision, with
    a reason."""
    _lock(db, decision)
    check_view(db, decision, user)
    if not on_team(db, decision, user):
        raise ApiError(status.HTTP_403_FORBIDDEN, "annul_team_only", ANNUL_TEAM)
    if decision.statusi != "leshuar":
        raise ApiError(status.HTTP_409_CONFLICT, "vendim_not_issued", NOT_ISSUED)
    reason = " ".join((reason or "").split())
    if not reason:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "reason_required", REASON_REQUIRED)
    decision.statusi, decision.procesverbal_aktiv = "anuluar", None
    decision.anuluar_nga, decision.anuluar_at, decision.arsyeja_anulimit = user.id, datetime.now(), reason[:2000]
    kerkese = db.get(Kerkese, decision.kerkesa_id)
    if decision.numri and kerkese.numri_references_dokumentit == decision.numri:
        kerkese.numri_references_dokumentit = None
        db.add(AuditLog(perdoruesi_id=user.id, veprimi="evidenca_ndryshuar", entiteti="kerkese", entitet_id=kerkese.id,
                        kerkesa_id=kerkese.id, vlera_vjeter={"numri_references_dokumentit": decision.numri},
                        vlera_re={"numri_references_dokumentit": None}))
    if decision.vendim_id:
        link = db.get(Vendim, decision.vendim_id)
        if link is not None:
            link.statusi = "refuzuar"
    _remove_weekly_line(db, decision)
    _audit(db, decision, "vendim_gjobe_anuluar", user, old={"statusi": "leshuar"},
           new={"statusi": "anuluar", "arsyeja": decision.arsyeja_anulimit})
    db.commit()
    db.refresh(decision)
    return decision


def appeals(db: Session, decision):
    if not decision.vendim_id:
        return []
    return db.scalars(select(Ankese).where(Ankese.vendim_id == decision.vendim_id).order_by(Ankese.id)).all()


def unpaid_overdue(db: Session, today=None):
    """Issued, delivered, unpaid decisions past their payment deadline (the deadline alerts)."""
    today = today or date.today()
    found = []
    rows = db.scalars(select(VendimGjobe).where(VendimGjobe.statusi == "leshuar", VendimGjobe.paguar_data.is_(None),
                                                VendimGjobe.dorezuar_data.is_not(None)))
    for decision in rows:
        due = deadlines(decision)["afati_pageses"]
        if due and due < today:
            found.append((decision, due, (today - due).days))
    return sorted(found, key=lambda item: -item[2])


# --- what the screens get ------------------------------------------------------------------------------------------

def party_name(decision):
    party = decision.pala or {}
    if decision.skenari in ("A", "C"):
        return " ".join(p for p in (party.get("emri"), party.get("mbiemri")) if p) or None
    return party.get("biznesi") or None


def lists_visible(db: Session, user):
    """The team's decisions for an inspector; the issued (and annulled) ones for the director; all for the admin."""
    query = select(VendimGjobe)
    if user.role == "drejtor":
        query = query.where(VendimGjobe.statusi != "draft")
    if user.role == "inspektor":
        query = query.join(Kerkese, Kerkese.id == VendimGjobe.kerkesa_id).where(
            (Kerkese.inspektori_id == user.id) | Kerkese.id.in_(ekipi.member_case_ids(user.id)))
    return db.scalars(query.order_by(VendimGjobe.updated_at.desc(), VendimGjobe.id.desc())).all()


def signature_card(db, decision, user):
    """The card number on the signature line: the issuer's (issued), else the viewing team inspector's
    (who would issue it), else the creator's."""
    if decision.statusi != "draft":
        return decision.nr_karteles
    if user.role == "inspektor":
        return user.nr_karteles
    creator = db.get(Perdorues, decision.inspektori_id) if decision.inspektori_id else None
    return creator.nr_karteles if creator else None


def number_preview(decision, values):
    """The number as printed: the given one, else "13 Nr. ___" (a draft gets its number at issue)."""
    return decision.numri or tekst.number_text(values["prefiksi"], None)


# --- STEP 44: the draft generated in the background once the procesverbal is confirmed --------------------------------

log = logging.getLogger(__name__)
_preparing: set[int] = set()
_preparing_lock = threading.Lock()


def is_preparing(pv_id):
    with _preparing_lock:
        return pv_id in _preparing


def auto_scenario(db: Session, pv):
    """The scenario of an automatic draft: D when the subject already had a procesverbal (an order not respected),
    otherwise A. The inspector changes it in the editor if another one fits."""
    return "D" if previous_procesverbal(db, pv) is not None else "A"


def schedule_draft(db: Session, pv, user, background):
    """Right after "Konfirmo përfundimin": a procesverbal that can have a decision (measure Gjobë, a confirmed
    article) and has none yet → its draft is generated after the response (the AI writes the reasoning, or the
    template text when the AI is unavailable). Returns True when one was scheduled."""
    from app.core import config  # read at call time: the tests switch it
    if not config.VENDIM_AUTO or active_of(db, pv.id) is not None or button_state(db, pv)["mungon"]:
        return False
    with _preparing_lock:
        if pv.id in _preparing:
            return False
        _preparing.add(pv.id)
    background.add_task(generate_draft, pv.id, user.id)
    return True


def generate_draft(pv_id, user_id):
    """The background job: the same create() as "Gjenero vendim" (the same logic, templates and checks), in its
    own session. A failure leaves no draft: the button then generates it by hand as before."""
    from app.db.models import Perdorues, Procesverbal
    from app.db.session import SessionLocal
    try:
        with SessionLocal() as db:
            pv, user = db.get(Procesverbal, pv_id), db.get(Perdorues, user_id)
            if pv is None or user is None or pv.status != "perfunduar" or active_of(db, pv_id) is not None:
                return
            create(db, pv, user, auto_scenario(db, pv))
    except Exception:  # noqa: BLE001 — never break the confirmation; the manual button still works
        log.exception("automatic decision draft failed for procesverbal %s", pv_id)
    finally:
        with _preparing_lock:
            _preparing.discard(pv_id)
