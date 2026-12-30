"""Schemas for the procesverbal (inspection minutes) and the legal-basis library (STEP 20)."""

from datetime import date, datetime, time
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.kategorizim import PersonRef, Vendndodhja
from app.schemas.ligji import NenKonfirmuar
from app.schemas.users import CardNumber, Phone


def _text(max_length):
    """Free text: trimmed; empty = cleared (None)."""
    return Annotated[str, StringConstraints(strip_whitespace=True, max_length=max_length),
                     AfterValidator(lambda v: v or None)]


Short60 = _text(60)
Short160 = _text(160)
Short255 = _text(255)
Long = _text(10000)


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


# --- the admin's procesverbal lists (STEP 23) --------------------------------------------------------

Name160 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=160)]


class EmerIn(BaseModel):
    """A deviation reason / a sample type: just a name."""

    model_config = ConfigDict(extra="forbid")

    emri: Name160


class EmerPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    emri: Name160 | None = None
    aktiv: bool | None = None


class EmerOut(BaseModel):
    id: int
    emri: str
    aktiv: bool
    ne_perdorim: int = 0  # how many procesverbals use it (a used one is deactivated, not deleted)


class EmerShort(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    emri: str
    aktiv: bool = True


class LlojInspektimiShort(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    titulli: str
    pershkrimi: str | None
    attachment_id: int | None
    aktiv: bool = True


class LlojInspektimiOut(LlojInspektimiShort):
    created_at: datetime | None
    ne_perdorim: int = 0


class MasaPatch(BaseModel):
    """The admin edits a measure (STEP 44: also deactivates an added one; the 4 escalation steps stay active)."""

    model_config = ConfigDict(extra="forbid")

    emri: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)] | None = None
    pershkrimi: Short255 | None = None
    kerkon_date: bool | None = None
    emri_dates: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] | None = None
    aktiv: bool | None = None


class MasaIn(BaseModel):
    """STEP 44: the admin adds a measure (after the 4 escalation steps)."""

    model_config = ConfigDict(extra="forbid")

    emri: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)]
    pershkrimi: Short255 | None = None
    kerkon_date: bool = False
    emri_dates: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] | None = None


# --- procesverbal -------------------------------------------------------------------------------------

class PVInspektorIn(BaseModel):
    """An inspector who carried out the inspection (as printed on the form)."""

    model_config = ConfigDict(extra="forbid")

    inspektori_id: int | None = None
    emri_plote: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
    nr_karteles: CardNumber | None = None
    email: Short160 | None = None
    telefoni: Phone | None = None
    vullnetar: bool | None = None  # ignored: the server decides it (an inspector outside the case team)


class PVInspektorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    inspektori_id: int | None
    emri_plote: str
    nr_karteles: str | None
    email: str | None
    telefoni: str | None
    vullnetar: bool = False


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
    lloji_inspektimit_id: int | None = None
    me_miratim: bool | None = None
    arsyeja_pa_miratim: Long | None = None
    pranimi_refuzuar: bool | None = None
    pranimi_refuzuar_pershkrimi: Long | None = None  # the refusal in words; only when pranimi_refuzuar
    munguar_perfaqesuesi: bool | None = None
    miratimi_fizikisht: bool | None = None
    devijimi_arsyeja_id: int | None = None
    devijimi_tjeter: Long | None = None  # "Tjetër": a reason outside the list (clears devijimi_arsyeja_id)
    objekti_inspektuar: Long | None = None
    mostrat: Annotated[list[int], Field(max_length=50)] | None = None
    gjetjet: Long | None = None
    pretendimet_subjektit: Long | None = None
    verejtjet_subjektit: Long | None = None
    masa_id: int | None = None
    masa_data: date | None = None
    vendimi_detaje: Long | None = None
    data_perfundimit: date | None = None
    ora_perfundimit: time | None = None


class MasaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    rendi: int
    emri: str
    pershkrimi: str | None
    kerkon_date: bool = False
    emri_dates: str | None = None
    aktiv: bool = True
    # STEP 44: one of the 4 escalation steps (the competence & escalation step relies on them: never deleted)
    baze: bool = False
    ne_perdorim: bool = False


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
    lloji_inspektimit_id: int | None
    lloji_inspektimit: LlojInspektimiShort | None
    # STEP 42: the type the system suggests and why ({id, arsyeja}: a code the screen words), shown on
    # "Lloji dhe miratimi"; None when it has no suggestion
    lloji_sugjeruar: dict | None = None
    me_miratim: bool
    arsyeja_pa_miratim: str | None
    pranimi_refuzuar: bool
    pranimi_refuzuar_pershkrimi: str | None
    munguar_perfaqesuesi: bool
    miratimi_fizikisht: bool
    devijimi_arsyeja_id: int | None
    devijimi_arsyeja: EmerShort | None
    devijimi_tjeter: str | None
    objekti_inspektuar: str | None
    mostrat: list[EmerShort]
    gjetjet: str | None
    pretendimet_subjektit: str | None
    verejtjet_subjektit: str | None
    masa_id: int | None
    masa: str | None
    masa_data: date | None
    masa_emri_dates: str | None
    vendimi_detaje: str | None
    # the legal article(s): the ones confirmed on the request (read-only here)
    nenet: list[NenKonfirmuar]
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
    mund_ta_rihape: bool  # the current user may reopen it (a team inspector, finalized; STEP 42: not the director)
    # the fine decision (STEP 35): {vendim_id, statusi, numri, mungon: procesverbali | masa | neni}
    vendim_gjobe: dict | None = None
    # STEP 37: the case's point on the map, for "Hap në Google Maps" (None: the case has no location)
    vendndodhja: Vendndodhja | None = None
    # where the route starts: the municipality building (harta.komuna, the OSM townhall)
    komuna: dict | None = None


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
    # STEP 40: what the lists filter and show — the case's subcategory and status, the measure, and the fine
    # decision's state (vendim_gjobe.button_state: "Krijo vendim" / "Hap vendimin")
    kategoria: str | None = None
    status_rastit: str | None = None
    masa: str | None = None
    vendim_gjobe: dict | None = None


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
    ekipi_ids: list[int]  # the case team: an inspector outside it takes part voluntarily
    llojet_inspektimit: list[LlojInspektimiShort]
    arsyet: list[EmerShort]
    mostrat: list[EmerShort]
