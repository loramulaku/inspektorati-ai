"""The fine decision "Vendim për ndëshkim me gjobë" (STEP 35): app/services/vendim_gjobe.py.

    GET   /procesverbal/{id}/vendim-gjobe        the button's state (enabled / what is missing / the existing one)
    POST  /procesverbal/{id}/vendim-gjobe        team inspector: generate the draft {skenari, nr_katalogut}, or
                                                 open the existing one (200)
    GET   /vendim-gjobe/{id}                     team / director (issued only) / admin: the whole decision (in full)
    GET   /vendim-gjobe/{id}/pdf                 the same people: the decision as a PDF (STEP 37), from the
                                                 server's record; a draft / an annulled one is stamped so
    PATCH /vendim-gjobe/{id}                     team inspector: autosave (drafts)
    POST  /vendim-gjobe/{id}/arsyetimi           team inspector: "Rishkruaj arsyetimin" (one AI call, or the template)
    POST  /vendim-gjobe/{id}/lesho               team inspector: "Lësho vendimin"
    POST  /vendim-gjobe/{id}/numri               team inspector: the protocol number of a "13 Nr. ___" decision
    POST  /vendim-gjobe/{id}/dorezimi            team inspector: delivered to the party on {data}
    POST  /vendim-gjobe/{id}/pagesa              team inspector: paid {data, shuma}
    POST  /vendim-gjobe/{id}/anulo               team inspector: annul an issued decision {arsyeja}
    POST  /vendim-gjobe/{id}/korrigjo            the author / the team: correct an issued decision
                                                 {arsyeja, ndryshimet} (STEP 39) — a new version
    GET   /vendim-gjobe/{id}/versionet           who may see it: the versions (who, when, why, what changed)
    GET   /vendim-gjobe/{id}/versionet/{n}       one version as it read (its fields and template)
    GET   /vendim-gjobe/{id}/versionet/{n}/pdf   one version as a PDF (an older one stamped "zëvendësuar")
    GET   /vendimet-gjobe                        the list (personal numbers / VIN masked)
    GET   /shablloni-vendimit                    staff: the template in effect (the editor's preview)
    GET   /admin/shablloni-vendimit              admin: the template + its versions
    PUT   /admin/shablloni-vendimit              admin: save a new version

STEP 42: every change is a team inspector's; the director and the admin read, print and download (403 on any
write: the `writer` dependency).
"""

import re

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.db.models import Kategori, Kerkese, Perdorues, Procesverbal
from app.db.session import get_db
from app.schemas.vendim_gjobe import (
    AnulimiIn, DataIn, KorrigjimIn, NumriIn, PagesaIn, ShablloniIn, VendimKrijo, VendimPatch,
)
from app.services import procesverbal as minutes
from app.services import vendim_gjobe as service
from app.services import vendim_gjobe_dokument as dokument
from app.services import vendim_gjobe_pdf as pdf
from app.services import vendim_gjobe_tekst as tekst

router = APIRouter(tags=["vendimi për gjobë"])
staff = require_role("inspektor", "drejtor", "admin")
# STEP 42: the decisions are the inspector's work: every change (generate, edit, issue, number, delivery, payment,
# correction, annulment) is an inspector's of the case team; the director and the admin only read and print
writer = require_role("inspektor")
admin = require_role("admin")


def _person(db, user_id):
    user = db.get(Perdorues, user_id) if user_id else None
    return {"id": user.id, "emri": user.emri, "mbiemri": user.mbiemri} if user else None


def decision_out(db, decision, user):
    """Everything the editor / the document needs, in full (only the team, the director and the admin)."""
    pv = db.get(Procesverbal, decision.procesverbal_id)
    kerkese = db.get(Kerkese, decision.kerkesa_id)
    version, values = service.document_template(db, decision)
    options = service.article_options(db, decision.kerkesa_id)
    option = next((o for o in options if o["nr"] == decision.nr_katalogut), None)
    penal = next((p for p in (option or {}).get("opsionet", []) if p["neni"] == decision.neni_ndeshkues), None)
    fields = {c.name: getattr(decision, c.name) for c in decision.__table__.columns
              if c.name not in ("procesverbal_aktiv", "shablloni")}
    return {
        **fields,
        "numri_shfaqur": service.number_preview(decision, values),
        "shuma_fjale": tekst.number_words(decision.shuma) if decision.shuma else None,
        "neni_ndeshkues_teksti": tekst.penal_text(decision.neni_ndeshkues),
        "baza_teksti": tekst.basis_text(decision.neni_shkelur, decision.neni_ndeshkues),
        "intervalet": penal["intervalet"] if penal else [],
        "verifiko_shumen": bool(penal["verifiko"]) if penal else bool((option or {}).get("verifiko", True)),
        "nenet": options,
        "mungojne": service.missing(decision),
        "shablloni": values, "shablloni_versioni_aktual": version,
        "nr_karteles_nenshkrimi": service.signature_card(db, decision, user),
        "procesverbali": {"id": pv.id, "numri_serik": pv.numri_serik, "data_fillimit": pv.data_fillimit,
                          "status": pv.status, "subjekti": pv.subjekti},
        "numri_gjurmimit": kerkese.numri_gjurmimit,
        "foto_numri": service.photo_count(db, decision.kerkesa_id),
        **service.deadlines(decision),
        "ankesat": [{"id": a.id, "statusi": a.statusi, "numri_protokollit": a.numri_protokollit,
                     "data_fillimit": a.data_fillimit} for a in service.appeals(db, decision)],
        "krijuar_nga": _person(db, decision.inspektori_id),
        "leshuar_nga_person": _person(db, decision.leshuar_nga),
        "anuluar_nga_person": _person(db, decision.anuluar_nga),
        "mund_ta_ndryshoje": service.can_edit(db, decision, user),
        "mund_ta_ndjeke": service.can_follow_up(db, decision, user),
        "mund_ta_anuloje": service.can_annul(db, decision, user),
        "mund_ta_korrigjoje": service.can_correct(db, decision, user),
        "tekste_standarde": dokument.own_texts(values),  # what a paragraph says until the decision words it itself
    }


def list_item(db, decision):
    """A row of a list: the personal number and the VIN masked."""
    party = decision.pala or {}
    vehicle = decision.automjeti or {}
    pv = db.get(Procesverbal, decision.procesverbal_id)
    kerkese = db.get(Kerkese, decision.kerkesa_id)
    return {
        "id": decision.id, "numri": decision.numri, "statusi": decision.statusi, "skenari": decision.skenari,
        "pala": service.party_name(decision), "nr_personal": tekst.mask(party.get("nr_personal")) or None,
        "vin": tekst.mask(vehicle.get("vin")) or None, "shuma": decision.shuma, "data_vendimit": decision.data_vendimit,
        "procesverbal_id": pv.id, "numri_serik": pv.numri_serik, "kerkesa_id": kerkese.id,
        "numri_gjurmimit": kerkese.numri_gjurmimit, "dorezuar_data": decision.dorezuar_data,
        "paguar_data": decision.paguar_data, **service.deadlines(decision), "updated_at": decision.updated_at,
        # STEP 40: the lists' filters — the case's subcategory, who wrote and who issued the decision
        "kategoria": _category_name(db, kerkese.kategori_id),
        "inspektoret": _names(db, decision.inspektori_id, decision.leshuar_nga),
        "leshuar_at": decision.leshuar_at,
    }


def _category_name(db, kategori_id):
    kategori = db.get(Kategori, kategori_id) if kategori_id else None
    return kategori.emri if kategori else None


def _names(db, *user_ids):
    names = []
    for user_id in user_ids:
        user = db.get(Perdorues, user_id) if user_id else None
        name = f"{user.emri} {user.mbiemri}" if user else None
        if name and name not in names:
            names.append(name)
    return names


def _pv(db, procesverbal_id, user):
    pv = minutes.get(db, procesverbal_id)
    minutes.check_view(db, pv, user)
    return pv


def _visible(db, vendim_id, user):
    decision = service.get(db, vendim_id)
    service.check_view(db, decision, user)
    return decision


@router.get("/procesverbal/{procesverbal_id}/vendim-gjobe")
def button(procesverbal_id: int, db: Session = Depends(get_db), user: Perdorues = Depends(staff)):
    return service.button_state(db, _pv(db, procesverbal_id, user), viewer=user)


@router.post("/procesverbal/{procesverbal_id}/vendim-gjobe")
def generate(procesverbal_id: int, data: VendimKrijo, response: Response, db: Session = Depends(get_db),
             user: Perdorues = Depends(writer)):
    pv = _pv(db, procesverbal_id, user)
    decision, created = service.create(db, pv, user, data.skenari, data.nr_katalogut)
    response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    return decision_out(db, decision, user)


@router.get("/vendim-gjobe/{vendim_id}")
def read(vendim_id: int, db: Session = Depends(get_db), user: Perdorues = Depends(staff)):
    return decision_out(db, _visible(db, vendim_id, user), user)


@router.get("/vendim-gjobe/{vendim_id}/pdf")
def download(vendim_id: int, db: Session = Depends(get_db), user: Perdorues = Depends(staff)):
    decision = _visible(db, vendim_id, user)
    v = decision_out(db, decision, user)
    content = pdf.render(dokument.build_document(v, v["shablloni"]), decision.statusi)
    suffix = {"draft": "-draft", "anuluar": "-anuluar"}.get(decision.statusi, "")
    return _pdf_response(content, v["numri_shfaqur"], decision.id, suffix)


def _pdf_response(content, number, decision_id, suffix):
    name = re.sub(r"[^A-Za-z0-9]+", "-", number or "").strip("-") or str(decision_id)
    return Response(content, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="Vendim-gjobe-{name}{suffix}.pdf"', "Cache-Control": "no-store"})


@router.post("/vendim-gjobe/{vendim_id}/korrigjo")
def correct(vendim_id: int, data: KorrigjimIn, db: Session = Depends(get_db), user: Perdorues = Depends(writer)):
    decision = service.correct(db, service.get(db, vendim_id), data.ndryshimet.changes(), data.arsyeja, user)
    return decision_out(db, decision, user)


FIELD_GROUPS = ("pala", "automjeti", "tekste")


def _changed_fields(before, after):
    """The fields a version changed ("shuma", "pala.emri", "tekste.baza", "arsyetimi", …)."""
    fields = []
    for key in service.SNAPSHOT_FIELDS:
        if key in ("versioni", "numri", "nr_karteles", "shablloni_versioni"):
            continue
        old, new = before.get(key), after.get(key)
        if key in FIELD_GROUPS:
            old, new = old or {}, new or {}
            fields += [f"{key}.{k}" for k in sorted(set(old) | set(new)) if (old.get(k) or "") != (new.get(k) or "")]
        elif old != new:
            fields.append(key)
    return fields


def version_out(db, row, previous, current):
    return {"versioni": row.versioni, "arsyeja": row.arsyeja, "ndryshuar_nga": _person(db, row.ndryshuar_nga),
            "ndryshuar_at": row.ndryshuar_at, "aktual": row.versioni == current,
            "fushat": _changed_fields(previous.te_dhenat, row.te_dhenat) if previous else []}


@router.get("/vendim-gjobe/{vendim_id}/versionet")
def version_list(vendim_id: int, db: Session = Depends(get_db), user: Perdorues = Depends(staff)):
    decision = _visible(db, vendim_id, user)
    rows = service.versions(db, decision)
    return [version_out(db, row, rows[i - 1] if i else None, decision.versioni) for i, row in enumerate(rows)]


@router.get("/vendim-gjobe/{vendim_id}/versionet/{versioni}")
def version_detail(vendim_id: int, versioni: int, db: Session = Depends(get_db), user: Perdorues = Depends(staff)):
    decision = _visible(db, vendim_id, user)
    row = service.version(db, decision, versioni)
    previous = service.version(db, decision, versioni - 1) if versioni > 1 else None
    return {**version_out(db, row, previous, decision.versioni), "te_dhenat": row.te_dhenat}


@router.get("/vendim-gjobe/{vendim_id}/versionet/{versioni}/pdf")
def version_pdf(vendim_id: int, versioni: int, db: Session = Depends(get_db), user: Perdorues = Depends(staff)):
    decision = _visible(db, vendim_id, user)
    row = service.version(db, decision, versioni)
    data = row.te_dhenat
    # an older version is stamped as replaced; the current one as the decision is now (annulled: "I ANULUAR")
    mark = None if versioni == decision.versioni else pdf.replaced_mark(versioni)
    content = pdf.render(dokument.build_document(data, data["shablloni"]), decision.statusi, mark=mark)
    return _pdf_response(content, data.get("numri_shfaqur"), decision.id, f"-v{versioni}")


@router.patch("/vendim-gjobe/{vendim_id}")
def autosave(vendim_id: int, data: VendimPatch, db: Session = Depends(get_db), user: Perdorues = Depends(writer)):
    decision = service.get(db, vendim_id)
    return decision_out(db, service.update(db, decision, data.changes(), user), user)


@router.post("/vendim-gjobe/{vendim_id}/arsyetimi")
def rewrite(vendim_id: int, db: Session = Depends(get_db), user: Perdorues = Depends(writer)):
    return decision_out(db, service.rewrite_reasoning(db, service.get(db, vendim_id), user), user)


@router.post("/vendim-gjobe/{vendim_id}/lesho")
def issue(vendim_id: int, db: Session = Depends(get_db), user: Perdorues = Depends(writer)):
    return decision_out(db, service.issue(db, service.get(db, vendim_id), user), user)


@router.post("/vendim-gjobe/{vendim_id}/numri")
def number(vendim_id: int, data: NumriIn, db: Session = Depends(get_db), user: Perdorues = Depends(writer)):
    return decision_out(db, service.set_number(db, service.get(db, vendim_id), data.numri, user), user)


@router.post("/vendim-gjobe/{vendim_id}/dorezimi")
def delivered(vendim_id: int, data: DataIn, db: Session = Depends(get_db), user: Perdorues = Depends(writer)):
    return decision_out(db, service.deliver(db, service.get(db, vendim_id), data.data, user), user)


@router.post("/vendim-gjobe/{vendim_id}/pagesa")
def paid(vendim_id: int, data: PagesaIn, db: Session = Depends(get_db), user: Perdorues = Depends(writer)):
    return decision_out(db, service.pay(db, service.get(db, vendim_id), data.data, data.shuma, user), user)


@router.post("/vendim-gjobe/{vendim_id}/anulo")
def annul(vendim_id: int, data: AnulimiIn, db: Session = Depends(get_db), user: Perdorues = Depends(writer)):
    return decision_out(db, service.annul(db, service.get(db, vendim_id), data.arsyeja, user), user)


@router.get("/vendimet-gjobe")
def list_all(db: Session = Depends(get_db), user: Perdorues = Depends(staff)):
    decisions = service.lists_visible(db, user)
    # their procesverbals and cases in two queries, kept referenced: list_item's db.get asks nothing (STEP 37)
    loaded = [db.scalars(select(model).where(model.id.in_(ids))).all()
              for model, ids in ((Procesverbal, {d.procesverbal_id for d in decisions}),
                                 (Kerkese, {d.kerkesa_id for d in decisions})) if ids]
    # their subcategories and people too (STEP 40: the filters), still a fixed number of queries
    categories = {k.kategori_id for k in (loaded[1] if len(loaded) > 1 else [])} - {None}
    people = {d.inspektori_id for d in decisions} | {d.leshuar_nga for d in decisions}
    people.discard(None)
    loaded += [db.scalars(select(model).where(model.id.in_(ids))).all()
               for model, ids in ((Kategori, categories), (Perdorues, people)) if ids]
    rows = [list_item(db, d) for d in decisions]
    del loaded
    return rows


def template_out(db):
    version, values = service.template_values(db)
    versions = [{"versioni": r.versioni, "created_at": r.created_at, "krijuar_nga": _person(db, r.krijuar_nga)}
                for r in service.template_versions(db)]
    return {"versioni": version, "vlerat": values, "parazgjedhur": tekst.DEFAULT_TEMPLATE, "versionet": versions}


@router.get("/shablloni-vendimit")
def template_in_effect(db: Session = Depends(get_db), user: Perdorues = Depends(staff)):
    version, values = service.template_values(db)
    return {"versioni": version, "vlerat": values}


@router.get("/admin/shablloni-vendimit")
def template_admin(db: Session = Depends(get_db), user: Perdorues = Depends(admin)):
    return template_out(db)


@router.put("/admin/shablloni-vendimit")
def template_save(data: ShablloniIn, db: Session = Depends(get_db), user: Perdorues = Depends(admin)):
    service.save_template(db, data.model_dump(), user)
    return template_out(db)

