"""Schemas for the inspectors' work reports (STEP 30). Answers are plain dicts (app/services/raportet.out)."""

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints

Lloji = Literal["javor", "gjashtemujor", "vjetor"]
Text = Annotated[str, StringConstraints(max_length=4000)]
ShortText = Annotated[str, StringConstraints(max_length=1000)]


class GjeneroIn(BaseModel):
    """The period that contains `data` (today when omitted)."""

    lloji: Lloji
    data: date | None = None


class Aktivitet(BaseModel):
    grupi: Annotated[str, StringConstraints(max_length=120)]
    teksti: Text = ""


class RaportNdryshoIn(BaseModel):
    """Autosave of the text parts: only the fields sent change."""

    permbledhja: Text | None = None
    sfidat: Text | None = None
    shenime: Text | None = None
    aktivitetet: list[Aktivitet] | None = None


class RreshtIn(BaseModel):
    """"Shto aktivitet" / "Punë administrative": empty texts get the defaults of the activity type."""

    data: date
    aktiviteti_lloji: Literal["inspektim", "monitorim", "percjellje", "administrative", "tjeter"]
    subjekti_vendi: ShortText | None = None
    aktiviteti: ShortText | None = None
    veprimi: ShortText | None = None
    hapi_pasues: ShortText | None = None


class RreshtNdryshoIn(BaseModel):
    data: date | None = None
    subjekti_vendi: ShortText | None = None
    aktiviteti: ShortText | None = None
    veprimi: ShortText | None = None
    hapi_pasues: ShortText | None = None


class KtheIn(BaseModel):
    koment: Annotated[str, StringConstraints(max_length=2000)] = ""
