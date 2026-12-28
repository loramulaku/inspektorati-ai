"""Schemas of the fine decision "Vendim për ndëshkim me gjobë" and its template (STEP 35)."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

Skenari = Literal["A", "B", "C", "D"]
Fillimi = Literal["detyre_zyrtare", "informacion_foto", "urdhrese"]
DVeprimi = Literal["nuk_ka_vepruar", "pjeserisht"]
# the fixed paragraphs a decision may word on its own (STEP 39; services.vendim_gjobe.TEXT_KEYS)
TekstKey = Literal["baza", "pika-fuqia", "andaj", "fletepagesa", "foto", "keshilla", "verejtje"]


class Pala(BaseModel):
    """The fined party (any subset: autosave). Never filled from the complainant."""

    model_config = ConfigDict(extra="forbid")

    emri: str | None = Field(None, max_length=160)
    mbiemri: str | None = Field(None, max_length=160)
    nr_personal: str | None = Field(None, max_length=20)
    vendbanimi: str | None = Field(None, max_length=160)
    rruga: str | None = Field(None, max_length=160)
    biznesi: str | None = Field(None, max_length=160)
    forma: str | None = Field(None, max_length=60)
    nrb: str | None = Field(None, max_length=40)
    adresa_selise: str | None = Field(None, max_length=160)
    seli: str | None = Field(None, max_length=160)
    pergjegjesi: str | None = Field(None, max_length=160)
    urdhresa: str | None = Field(None, max_length=600)


class Automjeti(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lloji: str | None = Field(None, max_length=80)
    marka: str | None = Field(None, max_length=80)
    ngjyra: str | None = Field(None, max_length=60)
    targat: str | None = Field(None, max_length=30)
    vin: str | None = Field(None, max_length=30)
    regjistrim_deri: str | None = Field(None, max_length=20)


class VendimKrijo(BaseModel):
    skenari: Skenari
    nr_katalogut: int | None = None


class VendimPatch(BaseModel):
    """Autosave: only the fields sent change."""

    model_config = ConfigDict(extra="forbid")

    skenari: Skenari | None = None
    fillimi: Fillimi | None = None
    nr_katalogut: int | None = None
    neni_ndeshkues: str | None = Field(None, max_length=40)
    shuma: int | None = None
    pala: Pala | None = None
    automjeti: Automjeti | None = None
    mpb_data: date | None = None
    d_veprimi: DVeprimi | None = None
    d_pershkrimi: str | None = Field(None, max_length=2000)
    pv_meparshem_nr: str | None = Field(None, max_length=40)
    pv_meparshem_data: date | None = None
    foto_bashkangjitur: bool | None = None
    nr_fatures: str | None = Field(None, max_length=40)
    data_vendimit: date | None = None
    # a paragraph sent as null is left as it is (the editor sends only the paragraphs typed)
    arsyetimi: list[Annotated[str, Field(max_length=3000)] | None] | None = Field(None, max_length=6)
    numri_manual: bool | None = None
    # the decision's own wording of a fixed paragraph; "" or null gives it back to the template
    tekste: dict[TekstKey, Annotated[str, Field(max_length=3000)] | None] | None = None

    def changes(self):
        data = self.model_dump(exclude_unset=True)
        for key in ("pala", "automjeti"):
            if data.get(key) is not None:
                data[key] = getattr(self, key).model_dump(exclude_unset=True)
        return data


class DataIn(BaseModel):
    data: date


class PagesaIn(BaseModel):
    data: date
    shuma: Decimal = Field(gt=0, max_digits=10, decimal_places=2)


class AnulimiIn(BaseModel):
    arsyeja: str = Field(min_length=1, max_length=2000)


class KorrigjimIn(BaseModel):
    """"Korrigjo vendimin" (STEP 39): why, and what changes (the fields of the draft's autosave)."""

    model_config = ConfigDict(extra="forbid")

    arsyeja: str = Field(max_length=2000)
    ndryshimet: VendimPatch


class NumriIn(BaseModel):
    numri: int = Field(ge=1, le=999999)


class ShablloniIn(BaseModel):
    """A new version of the template (every field: the layout itself is not editable)."""

    model_config = ConfigDict(extra="forbid")

    prefiksi: str = Field(min_length=1, max_length=10)
    llogaria: str = Field(min_length=1, max_length=40)
    dite_pagese: int = Field(ge=1, le=90)
    dite_ankese: int = Field(ge=1, le=90)
    baza_ligjore: str = Field(min_length=1, max_length=2000)
    keshilla_juridike: str = Field(min_length=1, max_length=2000)
    verejtja: str = Field(min_length=1, max_length=2000)
    shperndarja: list[Annotated[str, Field(min_length=1, max_length=60)]] = Field(min_length=1, max_length=4)
