"""The case register, the statistical report and the deadline alerts (director / admin).

    GET   /evidenca?nga=&deri=&lloji=&statusi=&brenda_afatit=     rows + summary
    GET   /evidenca/eksport.pdf | /evidenca/eksport.xlsx          the same, as a file
    GET   /evidenca/zyrtaret                                       who may be recorded as the deciding officer
    PATCH /evidenca/{burimi}/{id}                                  burimi = kerkese | ankese: edit the register fields
    GET   /raporti?nga=&deri=                                      the statistical report of the period
    GET   /raporti/eksport.pdf | /raporti/eksport.xlsx
    GET   /afatet/paralajmerime                                    open cases near their deadline / overdue, and the
                                                                   issued fines unpaid past their payment deadline
"""

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.core import config
from app.db.models import Perdorues
from app.db.session import get_db
from app.schemas.evidenca import EvidencaPatch, Rezultati
from app.services import afatet, evidenca, evidenca_eksport, vendim_gjobe

router = APIRouter(tags=["evidenca e lëndëve"])
managers = require_role("drejtor", "admin")

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
Burimi = Literal["kerkese", "ankese"]
YesNo = Literal["po", "jo"]


def _file(content, media_type, name, nga, deri):
    period = f"_{nga or 'fillimi'}_{deri or 'sot'}" if nga or deri else ""
    extension = "pdf" if media_type == "application/pdf" else "xlsx"
    return Response(content, media_type=media_type,
                    headers={"Content-Disposition": f'attachment; filename="{name}{period}.{extension}"'})


@router.get("/evidenca")
def register(nga: date | None = None, deri: date | None = None, lloji: int | None = None,
             statusi: Rezultati | None = None, brenda_afatit: YesNo | None = None,
             db: Session = Depends(get_db), user=Depends(managers)):
    return evidenca.register(db, nga, deri, lloji, statusi, brenda_afatit)


@router.get("/evidenca/eksport.pdf")
def register_pdf(nga: date | None = None, deri: date | None = None, lloji: int | None = None,
                 statusi: Rezultati | None = None, brenda_afatit: YesNo | None = None,
                 db: Session = Depends(get_db), user=Depends(managers)):
    data = evidenca.register(db, nga, deri, lloji, statusi, brenda_afatit)
    return _file(evidenca_eksport.register_pdf(data, nga, deri), "application/pdf", "evidenca", nga, deri)


@router.get("/evidenca/eksport.xlsx")
def register_xlsx(nga: date | None = None, deri: date | None = None, lloji: int | None = None,
                  statusi: Rezultati | None = None, brenda_afatit: YesNo | None = None,
                  db: Session = Depends(get_db), user=Depends(managers)):
    data = evidenca.register(db, nga, deri, lloji, statusi, brenda_afatit)
    return _file(evidenca_eksport.register_xlsx(data, nga, deri), XLSX, "evidenca", nga, deri)


@router.get("/evidenca/zyrtaret")
def officers(db: Session = Depends(get_db), user=Depends(managers)):
    rows = db.scalars(select(Perdorues).where(Perdorues.role.in_(("drejtor", "admin")), Perdorues.aktiv.is_(True))
                      .order_by(Perdorues.emri, Perdorues.mbiemri))
    return [{"id": u.id, "emri": u.emri, "mbiemri": u.mbiemri, "role": u.role} for u in rows]


@router.patch("/evidenca/{burimi}/{case_id}")
def edit(burimi: Burimi, case_id: int, data: EvidencaPatch, db: Session = Depends(get_db), user=Depends(managers)):
    case = evidenca.get_case(db, burimi, case_id)
    evidenca.update_case(db, burimi, case, data, user)
    return next(r for r in evidenca.all_rows(db) if r["burimi"] == burimi and r["id"] == case_id)


@router.get("/raporti")
def report(nga: date | None = None, deri: date | None = None, db: Session = Depends(get_db),
           user=Depends(managers)):
    return evidenca.report(db, nga, deri)


@router.get("/raporti/eksport.pdf")
def report_pdf(nga: date | None = None, deri: date | None = None, db: Session = Depends(get_db),
               user=Depends(managers)):
    return _file(evidenca_eksport.report_pdf(evidenca.report(db, nga, deri)), "application/pdf", "raporti", nga,
                 deri)


@router.get("/raporti/eksport.xlsx")
def report_xlsx(nga: date | None = None, deri: date | None = None, db: Session = Depends(get_db),
                user=Depends(managers)):
    return _file(evidenca_eksport.report_xlsx(evidenca.report(db, nga, deri)), XLSX, "raporti", nga, deri)


@router.get("/afatet/paralajmerime")
def deadline_alerts(db: Session = Depends(get_db), user=Depends(managers)):
    users = {u.id: u for u in db.scalars(select(Perdorues))}
    result = {afatet.NEAR: [], afatet.OVERDUE: []}
    for case, info in afatet.alerts(db):
        inspector = users.get(case.inspektori_id)
        result[info["gjendja_afatit"]].append({
            "id": case.id, "numri_gjurmimit": case.numri_gjurmimit, "numri_protokollit": case.numri_protokollit,
            "parashtruesi": f"{case.aplikuesi_emri} {case.aplikuesi_mbiemri}",
            "afati_efektiv": info["afati_efektiv"], "dite_mbetur": info["dite_mbetur"],
            "inspektori": {"id": inspector.id, "emri": inspector.emri, "mbiemri": inspector.mbiemri} if inspector
            else None,
        })
    # STEP 35: an issued fine decision, delivered, unpaid past its payment deadline (no personal number here)
    unpaid = [{"id": d.id, "numri": d.numri, "pala": vendim_gjobe.party_name(d), "shuma": d.shuma,
               "afati_pageses": due, "dite_vonese": late, "kerkesa_id": d.kerkesa_id}
              for d, due, late in vendim_gjobe.unpaid_overdue(db)]
    return {"prag_dite": config.AFAT_PARALAJMERIM_DITE, **result, "gjoba_pa_paguar": unpaid}
