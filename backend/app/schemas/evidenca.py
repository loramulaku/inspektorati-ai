"""Schemas for STEP 22: submission types, the register edit."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

LlojiKerkeses = Literal["kerkese", "ankese"]
Rezultati = Literal["ne_proces", "miratuar", "refuzuar", "hedhur_poshte", "pezulluar"]


class LlojIn(BaseModel):
    emri: str = Field(min_length=2, max_length=120)
    afati_dite: int = Field(ge=1, le=365)
    baza_ligjore: str | None = None
    pershkrimi: str | None = Field(default=None, max_length=2000)  # what the type is (the AI reads it)
    parazgjedhur_per: LlojiKerkeses | None = None


class LlojPatch(BaseModel):
    emri: str | None = Field(default=None, min_length=2, max_length=120)
    afati_dite: int | None = Field(default=None, ge=1, le=365)
    baza_ligjore: str | None = None
    pershkrimi: str | None = Field(default=None, max_length=2000)
    parazgjedhur_per: LlojiKerkeses | None = None
    aktiv: bool | None = None


class LlojOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    emri: str
    afati_dite: int
    baza_ligjore: str | None
    pershkrimi: str | None = None
    aktiv: bool
    parazgjedhur_per: str | None
    ne_perdorim: int = 0


class EvidencaPatch(BaseModel):
    """Any subset of a case's register fields (only the fields sent are changed)."""

    numri_protokollit: str | None = Field(default=None, max_length=40)
    lloji_parashtreses_id: int | None = None
    afati_dite: int | None = Field(default=None, ge=1, le=365)
    data_fillimit: date | None = None
    afat_shtyrje_data: date | None = None
    afat_shtyrje_arsye: str | None = None
    rezultati: Rezultati | None = None
    data_perfundimit: date | None = None
    numri_references_dokumentit: str | None = Field(default=None, max_length=60)
    zyrtari_vendosi_id: int | None = None
