"""Schemas for case assignment, inspectors, leave, job titles and notifications."""

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, StringConstraints, field_validator, model_validator

from app.schemas.kategorizim import AnetarEkipi, RastItem
from app.schemas.users import CardNumber, Name, Phone, _check_password

LEAVE_DATES_INVALID = "Data e parashikuar e kthimit duhet të jetë pas datës së fillimit"


class InspektorShort(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    emri: str
    mbiemri: str


# --- the director's queue -------------------------------------------------------------------

class QueueItem(BaseModel):
    id: int
    numri_gjurmimit: str
    lloji: str
    created_at: datetime | None
    kategoria: str | None  # the detected subcategory (for statistics)
    urgjenca: str | None
    lokacioni: str | None
    permbledhja: str | None  # the AI's formal summary, if any
    teksti: str  # the citizen's text (shortened)
    ai_deshtoi: bool
    ai_ne_pritje: bool = False  # waits for the Gemini budget (STEP 31)
    besueshmeri_e_ulet: bool = False  # the AI is unsure of the subcategory: verify it


class QueueOut(BaseModel):
    # the next inspector in turn (None = nobody available); the same for every waiting complaint
    propozuar: InspektorShort | None
    te_lire: list[InspektorShort]  # who the director may pick ("Zgjidh tjetër")
    kerkesat: list[QueueItem]


class AfatiShkurt(BaseModel):
    afati_efektiv: date
    dite_mbetur: int | None  # None once decided
    gjendja_afatit: str | None  # ne_kohe / afer / kaluar


class CaktimItem(RastItem):
    """A case on the director's page "Caktimi i rasteve" (STEP 39), in any of its five tabs."""

    numri_protokollit: str | None = None
    aplikuesi: str | None = None  # the complainant (staff only)
    afati: AfatiShkurt | None = None
    data_perfundimit: date | None = None
    ne_pushim: bool = False  # the primary inspector is on leave today
    gati: bool = False  # may be assigned now (waiting for the director, not for the AI)
    mund_hiqet: bool = False  # "Kthe në pritje": assigned, no procesverbal started
    ai_deshtoi: bool = False
    ai_ne_pritje: bool = False
    besueshmeri_e_ulet: bool = False


class CaktimiOut(BaseModel):
    """One tab of the page, the counts of all five (the same search), and who may be picked."""

    tab: str
    q: str
    numrat: dict[str, int]
    rastet: list[CaktimItem]  # at most 500; numrat[tab] says how many there are
    propozuar: InspektorShort | None
    te_lire: list[InspektorShort]


class CaktoIn(BaseModel):
    inspektori_id: int


class EkipiOut(BaseModel):
    """The team of a case and who may still be added (STEP 20)."""

    kerkesa_id: int
    ekipi: list[AnetarEkipi]  # the primary first
    te_lire: list[InspektorShort]  # available inspectors not on the team yet


class ArsyejaIn(BaseModel):
    """A free-text reason / note (cancellation, request, refusal)."""

    arsyeja: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] | None = None


class CaktoOut(BaseModel):
    kerkesa_id: int
    numri_gjurmimit: str
    status: str
    inspektori: InspektorShort
    caktuar_nga: int
    caktuar_at: datetime
    override: bool  # True = the director chose someone other than the proposal


# --- inspectors ---------------------------------------------------------------------------------

class InspektorRegister(BaseModel):
    """A new inspector registered by the director (role is always 'inspektor')."""

    emri: Name
    mbiemri: Name
    email: EmailStr
    password: str
    titull_id: int
    telefoni: Phone | None = None
    nr_karteles: CardNumber | None = None

    check_password = field_validator("password")(_check_password)

    @field_validator("email")
    @classmethod
    def _lower_email(cls, value):
        return value.lower()


class PushimOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    inspektori_id: int
    inspektori: str | None = None
    lloji: str
    data_fillimit: date
    data_parashikuar_kthimit: date
    data_reale_kthimit: date | None
    ne_kohe: bool | None
    verejtje: str | None
    regjistruar_nga: str | None = None  # who registered the leave
    created_at: datetime | None
    anuluar_me: datetime | None = None  # cancelled before it began (STEP 36)
    arsyeja_anulimit: str | None = None


class InspektorOut(BaseModel):
    id: int
    emri: str
    mbiemri: str
    email: str
    nr_karteles: str | None = None
    aktiv: bool
    titull_id: int | None
    titulli: str | None
    pushimi: PushimOut | None  # the leave covering today, if any
    i_lire: bool  # may be proposed / picked now


# --- leave ------------------------------------------------------------------------------------------

Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]


class PushimIn(BaseModel):
    lloji: Literal["vjetor", "mjekesor", "tjeter"]
    data_fillimit: date
    data_parashikuar_kthimit: date
    verejtje: Note | None = None

    @model_validator(mode="after")
    def _dates_in_order(self):
        # the return day is the first day back: a leave covers at least one day (STEP 36)
        if self.data_parashikuar_kthimit <= self.data_fillimit:
            raise ValueError(LEAVE_DATES_INVALID)
        return self


class AnulimPushimiIn(BaseModel):
    arsyeja: Note | None = None


class KthimIn(BaseModel):
    data_reale_kthimit: date
    verejtje: Note | None = None


# --- job titles ------------------------------------------------------------------------------------

class TitullIn(BaseModel):
    emri: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
    kategori_id: int | None = None
    pershkrimi: Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)] | None = None


class TitullUpdate(BaseModel):
    emri: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)] | None = None
    kategori_id: int | None = None
    pershkrimi: Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)] | None = None


class TitullOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    emri: str
    kategori_id: int | None
    pershkrimi: str | None
    created_at: datetime | None


# --- notifications -----------------------------------------------------------------------------------

class NjoftimOut(BaseModel):
    id: int
    kerkesa_id: int | None
    numri_gjurmimit: str | None
    lloji: str
    # stable code for the frontend's translation (None = show `teksti` as it is)
    kodi: str | None
    teksti: str
    shenim: str | None = None  # free-text note, shown as written
    parametrat: dict | None = None  # values for the translated text of `kodi` (STEP 22)
    lexuar: bool
    created_at: datetime | None
