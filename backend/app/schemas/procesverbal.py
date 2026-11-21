"""Schemas for the procesverbal (inspection minutes) and the legal-basis library (STEP 20)."""

from datetime import date, datetime, time
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.kategorizim import PersonRef
from app.schemas.users import CardNumber, Phone


def _text(max_length):
    """Free text: trimmed; empty = cleared (None)."""
    return Annotated[str, StringConstraints(strip_whitespace=True, max_length=max_length),
                     AfterValidator(lambda v: v or None)]


Short60 = _text(60)
Short160 = _text(160)
Short255 = _text(255)
Long = _text(10000)

InspectionType = Literal["e_rregullt", "sipas_ankeses", "rikontroll", "e_jashtezakonshme"]
Deviation = Literal["interesi_publik", "shendeti_publik", "siguria_publike", "mjedisi"]


# --- legal-basis library ------------------------------------------------------------------------

class BazaShort(BaseModel):
    id: int
    titulli: str
    attachment_id: int | None
    aktiv: bool = True


class BazaOut(BazaShort):
    pershkrimi: str | None
    kategori_id: int | None
    kategoria: str | None
    krijuar_nga: PersonRef | None
    created_at: datetime | None
    ne_perdorim: int  # how many procesverbals use it (a used one is deactivated, not deleted)


# --- procesverbal -------------------------------------------------------------------------------------

class PVInspektorIn(BaseModel):
    """An inspector who carried out the inspection (as printed on the form)."""

    model_config = ConfigDict(extra="forbid")

    inspektori_id: int | None = None
    emri_plote: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
    nr_karteles: CardNumber | None = None
    email: Short160 | None = None
    telefoni: Phone | None = None


class PVInspektorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    inspektori_id: int | None
    emri_plote: str
    nr_karteles: str | None
    email: str | None
    telefoni: str | None


class ProcesverbalUpdate(BaseModel):
    """Autosave: only the fields sent are changed (partial)."""

    model_config = ConfigDict(extra="forbid")

    numri_references: Short60 | None = None
    data_fillimit: date | None = None
    ora_fillimit: time | None = None
    subjekti: Short160 | None = None
    udhehequr_nga: Short160 | None = None
    adresa: Short255 | None = None
    inspektoret: Annotated[list[PVInspektorIn], Field(max_length=10)] | None = None
    bazat: Annotated[list[int], Field(max_length=50)] | None = None
    lloji_inspektimit: InspectionType | None = None
    me_miratim: bool | None = None
    arsyeja_pa_miratim: Long | None = None
    pranimi_refuzuar: bool | None = None
    munguar_perfaqesuesi: bool | None = None
    miratimi_fizikisht: bool | None = None
    devijimi_arsyeja: Deviation | None = None
    devijimi_shenim: Long | None = None
    objekti_inspektuar: Long | None = None
    mostrat: Long | None = None
    gjetjet: Long | None = None
    pretendimet_subjektit: Long | None = None
    verejtjet_subjektit: Long | None = None
    masa_id: int | None = None
    vendimi_detaje: Long | None = None
    vendimi_nr_katalogut: int | None = None
    vendimi_neni: Short255 | None = None
    vendimi_gjoba: Short255 | None = None
    vendimi_duhet_verifikuar: bool | None = None
    data_perfundimit: date | None = None
    ora_perfundimit: time | None = None


class MasaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    rendi: int
    emri: str
    pershkrimi: str | None


class ProcesverbalOut(BaseModel):
    id: int
    kerkesa_id: int
    numri_gjurmimit: str
    numri_serik: str
    status: str
    numri_references: str | None
    data_fillimit: date | None
    ora_fillimit: time | None
    subjekti: str | None
    udhehequr_nga: str | None
    adresa: str | None
    inspektoret: list[PVInspektorOut]
    bazat: list[BazaShort]
    lloji_inspektimit: str | None
    me_miratim: bool
    arsyeja_pa_miratim: str | None
    pranimi_refuzuar: bool
    munguar_perfaqesuesi: bool
    miratimi_fizikisht: bool
    devijimi_arsyeja: str | None
    devijimi_shenim: str | None
    objekti_inspektuar: str | None
    mostrat: str | None
    gjetjet: str | None
    pretendimet_subjektit: str | None
    verejtjet_subjektit: str | None
    masa_id: int | None
    masa: str | None
    vendimi_detaje: str | None
    vendimi_nr_katalogut: int | None
    vendimi_neni: str | None
    vendimi_gjoba: str | None
    vendimi_duhet_verifikuar: bool
    data_perfundimit: date | None
    ora_perfundimit: time | None
    ai_sugjerime: dict | None
    pdf_attachment_id: int | None
    krijuar_nga: PersonRef | None
    perfunduar_nga: PersonRef | None
    perfunduar_at: datetime | None
    created_at: datetime | None
    updated_at: datetime | None
    mund_ta_ndryshoje: bool  # the current user may edit it now (a team inspector, draft)
    mund_ta_rihape: bool  # the current user may reopen it (director, finalized)


class ProcesverbalListItem(BaseModel):
    id: int
    kerkesa_id: int
    numri_gjurmimit: str
    numri_serik: str
    status: str
    subjekti: str | None
    data_fillimit: date | None
    inspektoret: list[str]
    updated_at: datetime | None
    perfunduar_at: datetime | None


class InspektorOpsion(BaseModel):
    id: int
    emri: str
    mbiemri: str
    nr_karteles: str | None
    email: str
    telefoni: str | None


class ProcesverbalOpsionet(BaseModel):
    """What the editor's dropdowns offer."""

    masat: list[MasaOut]
    bazat: list[BazaShort]
    inspektoret: list[InspektorOpsion]
