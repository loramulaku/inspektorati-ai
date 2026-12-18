"""The inspectors' work reports (STEP 30): weekly, six-month and annual.

Inspector (own reports only):
    GET    /raportet/statusi                   the three "Gjenero" buttons (period, "Është koha")
    GET    /raportet/te-mia                    the inspector's reports
    POST   /raportet                           generate {lloji, data} — or open the existing one
    POST   /raportet/{id}/rreshtat             "Shto aktivitet" / "Punë administrative"
    PATCH  /raportet/{id}/rreshtat/{row}       edit a cell (remembered: a refresh keeps it)
    DELETE /raportet/{id}/rreshtat/{row}       remove an activity added by hand
    POST   /raportet/{id}/dergo                "Dërgo te drejtori" (locked)
Director:
    GET    /raportet?lloji=&data=              every inspector's status for the period (also admin)
    POST   /raportet/drejtoria                 the consolidated six-month / annual report
    POST   /raportet/{id}/prano                accept
    POST   /raportet/{id}/kthe                 return for correction {koment}
Inspector (own) and director (the consolidated report):
    PATCH  /raportet/{id}                      the text parts
    POST   /raportet/{id}/rifresko             "Rifresko nga sistemi"
Inspector (own), director and admin (all):
    GET    /raportet/{id}                      the report
    GET    /raportet/{id}/pdf                  the A4 PDF, shown and printed inside the app (no download)
"""

from datetime import date

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.db.models import Perdorues
from app.db.session import get_db
from app.schemas.raportet import GjeneroIn, KtheIn, Lloji, RaportNdryshoIn, RreshtIn, RreshtNdryshoIn
from app.services import raportet as service
from app.services.raportet_pdf import build_pdf

router = APIRouter(tags=["raportet"])

inspector = require_role("inspektor")
director = require_role("drejtor")
authors = require_role("inspektor", "drejtor")
readers = require_role("inspektor", "drejtor", "admin")


def _summary(raport):
    return {"id": raport.id, "lloji": raport.lloji, "periudha_nga": raport.periudha_nga,
            "periudha_deri": raport.periudha_deri, "status": raport.status, "derguar_at": raport.derguar_at}


def _visible(db, raport_id, user):
    raport = service.get(db, raport_id)
    service.check_view(raport, user)
    return raport


# static paths first: "/raportet/statusi" is not a report id

@router.get("/raportet/statusi")
def buttons(db: Session = Depends(get_db), user: Perdorues = Depends(inspector)):
    return service.buttons(db, user)


@router.get("/raportet/te-mia")
def my_reports(db: Session = Depends(get_db), user: Perdorues = Depends(inspector)):
    return [_summary(r) for r in service.my_reports(db, user)]


@router.post("/raportet")
def generate(data: GjeneroIn, response: Response, db: Session = Depends(get_db),
             user: Perdorues = Depends(inspector)):
    raport, created = service.generate(db, user, data.lloji, data.data or date.today())
    response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    return {"krijuar": created, "raport": service.out(db, raport, user)}


@router.post("/raportet/drejtoria")
def generate_consolidated(data: GjeneroIn, response: Response, db: Session = Depends(get_db),
                          user: Perdorues = Depends(director)):
    raport, created = service.generate(db, user, data.lloji, data.data or date.today(), whole_directorate=True)
    response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    return {"krijuar": created, "raport": service.out(db, raport, user)}


@router.get("/raportet")
def overview(lloji: Lloji = Query(...), data: date | None = None, db: Session = Depends(get_db),
             user: Perdorues = Depends(require_role("drejtor", "admin"))):
    return service.overview(db, lloji, data or date.today())


@router.get("/raportet/{raport_id}")
def read(raport_id: int, db: Session = Depends(get_db), user: Perdorues = Depends(readers)):
    return service.out(db, _visible(db, raport_id, user), user)


@router.patch("/raportet/{raport_id}")
def update(raport_id: int, data: RaportNdryshoIn, db: Session = Depends(get_db), user: Perdorues = Depends(authors)):
    raport = service.update(db, _visible(db, raport_id, user), data.model_dump(exclude_unset=True), user)
    return service.out(db, raport, user)


@router.post("/raportet/{raport_id}/rifresko")
def refresh(raport_id: int, db: Session = Depends(get_db), user: Perdorues = Depends(authors)):
    raport = _visible(db, raport_id, user)
    counts = service.refresh(db, raport, user)
    return {"rreshtat": counts, "raport": service.out(db, raport, user)}


@router.post("/raportet/{raport_id}/rreshtat", status_code=status.HTTP_201_CREATED)
def add_row(raport_id: int, data: RreshtIn, db: Session = Depends(get_db), user: Perdorues = Depends(inspector)):
    raport = _visible(db, raport_id, user)
    service.add_row(db, raport, data.model_dump(), user)
    return service.out(db, raport, user)


@router.patch("/raportet/{raport_id}/rreshtat/{row_id}")
def update_row(raport_id: int, row_id: int, data: RreshtNdryshoIn, db: Session = Depends(get_db),
               user: Perdorues = Depends(inspector)):
    raport = _visible(db, raport_id, user)
    service.update_row(db, raport, row_id, data.model_dump(exclude_unset=True), user)
    return service.out(db, raport, user)


@router.delete("/raportet/{raport_id}/rreshtat/{row_id}")
def delete_row(raport_id: int, row_id: int, db: Session = Depends(get_db), user: Perdorues = Depends(inspector)):
    raport = _visible(db, raport_id, user)
    service.delete_row(db, raport, row_id, user)
    return service.out(db, raport, user)


@router.post("/raportet/{raport_id}/dergo")
def send(raport_id: int, db: Session = Depends(get_db), user: Perdorues = Depends(inspector)):
    return service.out(db, service.send(db, _visible(db, raport_id, user), user), user)


@router.post("/raportet/{raport_id}/prano")
def accept(raport_id: int, db: Session = Depends(get_db), user: Perdorues = Depends(director)):
    return service.out(db, service.accept(db, _visible(db, raport_id, user), user), user)


@router.post("/raportet/{raport_id}/kthe")
def send_back(raport_id: int, data: KtheIn, db: Session = Depends(get_db), user: Perdorues = Depends(director)):
    return service.out(db, service.send_back(db, _visible(db, raport_id, user), data.koment, user), user)


@router.get("/raportet/{raport_id}/pdf")
def pdf(raport_id: int, db: Session = Depends(get_db), user: Perdorues = Depends(readers)):
    raport = _visible(db, raport_id, user)
    # shown and printed inside the app, like the procesverbal: inline, never as a download
    name = f"raporti-{raport.lloji}-{raport.periudha_nga.isoformat()}.pdf"
    return Response(build_pdf(service.pdf_data(db, raport)), media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{name}"'})
