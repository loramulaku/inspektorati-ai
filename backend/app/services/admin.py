"""Admin helpers: "is anything still pointing to this row?", statistics, audit log.

The reference check reads every foreign key from the models, so a table added
later is covered automatically: rows are never deleted while something links
to them (and nothing is cascaded).
"""

from datetime import datetime, time

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.prompt import SUBCATEGORY_NAMES
from app.db.models import AuditLog, Base, Kategori, Kerkese, Perdorues
from app.schemas.admin import AuditFilters, AuditOut, AuditRow, InspektorStat, KategoriStat, StatistikaOut
from app.schemas.kategorizim import PersonRef
from app.services.kategorizim import SECTOR_NAME

# The seeded rows the code and the AI rely on by name (migration 0003).
PROTECTED_CATEGORIES = {SECTOR_NAME, *SUBCATEGORY_NAMES}
CLOSED_STATUSES = ("anuluar", "mbyllur")


def references(db: Session, table_name, row_id, exclude=()):
    """{"table.column": count} of every row whose foreign key points to table_name.id = row_id."""
    found = {}
    for table in Base.metadata.sorted_tables:
        if table.name in exclude:
            continue
        for fk in table.foreign_keys:
            if fk.column.table.name == table_name and fk.column.name == "id":
                count = db.scalar(select(func.count()).select_from(table).where(fk.parent == row_id))
                if count:
                    found[f"{table.name}.{fk.parent.name}"] = count
    return found


def reference_totals(db: Session, table_name, exclude=()):
    """{row id: how many rows point to it} for every row of table_name at once: one GROUP BY per foreign key
    column (STEP 37: references() per row made one query per column per row, 87 for the category list)."""
    totals = {}
    for table in Base.metadata.sorted_tables:
        if table.name in exclude:
            continue
        for fk in table.foreign_keys:
            if fk.column.table.name == table_name and fk.column.name == "id":
                for row_id, count in db.execute(select(fk.parent, func.count()).where(fk.parent.is_not(None))
                                                .group_by(fk.parent)):
                    totals[row_id] = totals.get(row_id, 0) + count
    return totals


def _person(user):
    return PersonRef(id=user.id, emri=user.emri, mbiemri=user.mbiemri) if user else None


# --- statistics -------------------------------------------------------------------------------------

def statistics(db: Session):
    by_status = dict(db.execute(select(Kerkese.status, func.count()).group_by(Kerkese.status)).all())

    # the counts of every inspector in two grouped queries (STEP 37: two per inspector before)
    totals = dict(db.execute(select(Kerkese.inspektori_id, func.count()).group_by(Kerkese.inspektori_id)).all())
    actives = dict(db.execute(select(Kerkese.inspektori_id, func.count())
                              .where(Kerkese.status.not_in(CLOSED_STATUSES)).group_by(Kerkese.inspektori_id)).all())
    per_inspector = []
    for inspector in db.scalars(select(Perdorues).where(Perdorues.role == "inspektor").order_by(Perdorues.id)):
        per_inspector.append(InspektorStat(id=inspector.id, emri=inspector.emri, mbiemri=inspector.mbiemri,
                                           aktiv=inspector.aktiv, gjithsej=totals.get(inspector.id, 0),
                                           aktive=actives.get(inspector.id, 0)))

    per_category = []
    categories = {k.id: k for k in db.scalars(select(Kategori))}  # one query, not two per category
    for kategori_id, count in db.execute(select(Kerkese.kategori_id, func.count()).group_by(Kerkese.kategori_id)):
        kategori = categories.get(kategori_id)
        parent = categories.get(kategori.parent_id) if kategori and kategori.parent_id else None
        per_category.append(KategoriStat(
            sektori=parent.emri if parent else (kategori.emri if kategori else None),
            nenkategoria=kategori.emri if parent else None,
            numri=count,
        ))
    per_category.sort(key=lambda row: -row.numri)

    return StatistikaOut(
        gjithsej=sum(by_status.values()),
        sipas_statusit=by_status,
        sipas_inspektorit=per_inspector,
        sipas_kategorise=per_category,
        inspektore_aktive=db.scalar(select(func.count()).select_from(Perdorues).where(
            Perdorues.role == "inspektor", Perdorues.aktiv.is_(True))),
        te_anuluara=by_status.get("anuluar", 0),
    )


# --- audit log ------------------------------------------------------------------------------------------

def audit(db: Session, entiteti=None, veprimi=None, perdoruesi_id=None, nga=None, deri=None, page=1, per_page=25):
    conditions = []
    if entiteti:
        conditions.append(AuditLog.entiteti == entiteti)
    if veprimi:
        conditions.append(AuditLog.veprimi == veprimi)
    if perdoruesi_id:
        conditions.append(AuditLog.perdoruesi_id == perdoruesi_id)
    if nga:
        conditions.append(AuditLog.created_at >= datetime.combine(nga, time.min))
    if deri:
        conditions.append(AuditLog.created_at <= datetime.combine(deri, time.max))

    total = db.scalar(select(func.count()).select_from(AuditLog).where(*conditions))
    rows = db.scalars(select(AuditLog).where(*conditions).order_by(AuditLog.id.desc())
                      .offset((page - 1) * per_page).limit(per_page)).all()
    # the page's cases and people in two queries, kept referenced: the db.get below asks nothing (STEP 37)
    loaded = [db.scalars(select(model).where(model.id.in_(wanted))).all()
              for model, wanted in ((Kerkese, {r.kerkesa_id for r in rows} - {None}),
                                    (Perdorues, {r.perdoruesi_id for r in rows} - {None})) if wanted]
    result = []
    for row in rows:
        kerkese = db.get(Kerkese, row.kerkesa_id) if row.kerkesa_id else None
        result.append(AuditRow(
            id=row.id, created_at=row.created_at,
            perdoruesi=_person(db.get(Perdorues, row.perdoruesi_id) if row.perdoruesi_id else None),
            veprimi=row.veprimi, entiteti=row.entiteti, entitet_id=row.entitet_id, kerkesa_id=row.kerkesa_id,
            numri_gjurmimit=kerkese.numri_gjurmimit if kerkese else None, eshte_ai=row.eshte_ai,
            vlera_vjeter=row.vlera_vjeter, vlera_re=row.vlera_re,
        ))
    del loaded

    user_ids = db.scalars(select(AuditLog.perdoruesi_id).where(AuditLog.perdoruesi_id.is_not(None)).distinct()).all()
    users = db.scalars(select(Perdorues).where(Perdorues.id.in_(user_ids)).order_by(Perdorues.emri)).all() if user_ids else []
    filters = AuditFilters(
        veprimet=sorted(db.scalars(select(AuditLog.veprimi).distinct()).all()),
        entitetet=sorted(e for e in db.scalars(select(AuditLog.entiteti).distinct()).all() if e),
        perdoruesit=[_person(u) for u in users],
    )
    return AuditOut(total=total, page=page, per_page=per_page, rreshtat=result, filtrat=filters)
