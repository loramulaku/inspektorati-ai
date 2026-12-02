"""The submission type + legal deadline of a request: the AI's suggestion and the officer's
confirmation (STEP 26)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.kategorizim import PersonRef


class LlojShort(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    emri: str
    afati_dite: int
    baza_ligjore: str | None
    pershkrimi: str | None


class BazaLigjore(BaseModel):
    """The article behind the legal basis, from the legal knowledge base."""

    ligji_numri: str | None
    ligji_titulli: str
    neni: str | None
    titulli: str | None
    teksti: str
    tekst_zyrtar: bool  # false = a faithful summary: verify it in the official text
    ngjashmeria: float | None  # None for an exact match
    perputhje_e_dobet: bool
    perputhja: Literal["e_sakte", "sipas_kuptimit"]


class LlojiSugjeruar(BaseModel):
    lloji: LlojShort
    afati_dite: int
    besueshmeria: float | None
    verifiko: bool  # low confidence: "Besueshmëri e ulët — verifikoni"
    baza: BazaLigjore | None


class LlojiAktual(BaseModel):
    lloji: LlojShort | None
    afati_dite: int | None
    konfirmuar: bool  # false = the provisional default from the citizen's own choice
    konfirmuar_nga: PersonRef | None
    konfirmuar_at: datetime | None


class KerkesaLlojiOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    kerkesa_id: int
    aktuali: LlojiAktual
    sugjerimi: LlojiSugjeruar | None
    llojet: list[LlojShort]
    mund_te_konfirmoje: bool
    bllokuar: bool


class LlojiKonfirmoIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lloji_parashtreses_id: int
    afati_dite: int = Field(ge=1, le=365)
