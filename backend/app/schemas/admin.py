"""Schemas for the admin dashboard: users, categories, statistics, audit."""

from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, EmailStr, StringConstraints, field_validator

from app.schemas.kategorizim import PersonRef
from app.schemas.users import CardNumber, Name, Phone, Role, UserOut, _check_password

CategoryName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
Text255 = Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)]


# --- users --------------------------------------------------------------------------------

class AdminUserOut(UserOut):
    titulli: str | None = None


class AdminUserCreate(BaseModel):
    """A user of any role; an inspector needs a job title (it decides their category)."""

    emri: Name
    mbiemri: Name
    email: EmailStr
    password: str
    role: Role
    titull_id: int | None = None
    telefoni: Phone | None = None
    nr_karteles: CardNumber | None = None

    check_password = field_validator("password")(_check_password)

    @field_validator("email")
    @classmethod
    def _lower_email(cls, value):
        return value.lower()


class AdminUserUpdate(BaseModel):
    emri: Name | None = None
    mbiemri: Name | None = None
    email: EmailStr | None = None
    role: Role | None = None
    titull_id: int | None = None
    telefoni: Phone | None = None
    nr_karteles: CardNumber | None = None
    aktiv: bool | None = None

    @field_validator("email")
    @classmethod
    def _lower_email(cls, value):
        return value.lower() if value else value


# --- categories ----------------------------------------------------------------------------------

class KategoriIn(BaseModel):
    emri: CategoryName
    pershkrimi: Text255 | None = None


class NenkategoriIn(KategoriIn):
    parent_id: int


class KategoriUpdate(BaseModel):
    emri: CategoryName | None = None
    pershkrimi: Text255 | None = None


class NenkategoriUpdate(KategoriUpdate):
    parent_id: int | None = None


class NenkategoriOut(BaseModel):
    id: int
    emri: str
    pershkrimi: str | None
    parent_id: int | None
    # seeded rows the code / AI rely on: may not be renamed, moved or deleted
    mbrojtur: bool
    # how many rows point to it (complaints, titles, users, …): > 0 = cannot be deleted
    ne_perdorim: int


class KategoriOut(NenkategoriOut):
    nenkategorite: list[NenkategoriOut]


# --- statistics ------------------------------------------------------------------------------------

class InspektorStat(BaseModel):
    id: int
    emri: str
    mbiemri: str
    aktiv: bool
    gjithsej: int  # every case ever assigned to them
    aktive: int  # still open (not cancelled / closed)


class KategoriStat(BaseModel):
    sektori: str | None
    nenkategoria: str | None  # None = not categorized yet
    numri: int


class StatistikaOut(BaseModel):
    gjithsej: int
    sipas_statusit: dict[str, int]
    sipas_inspektorit: list[InspektorStat]
    sipas_kategorise: list[KategoriStat]
    inspektore_aktive: int
    te_anuluara: int


# --- audit -------------------------------------------------------------------------------------------

class AuditRow(BaseModel):
    id: int
    created_at: datetime | None
    perdoruesi: PersonRef | None  # None = the system / AI
    veprimi: str
    entiteti: str | None
    entitet_id: int | None
    kerkesa_id: int | None
    numri_gjurmimit: str | None
    eshte_ai: bool
    vlera_vjeter: Any = None
    vlera_re: Any = None


class AuditFilters(BaseModel):
    veprimet: list[str]
    entitetet: list[str]
    perdoruesit: list[PersonRef]


class AuditOut(BaseModel):
    total: int
    page: int
    per_page: int
    rreshtat: list[AuditRow]
    filtrat: AuditFilters
