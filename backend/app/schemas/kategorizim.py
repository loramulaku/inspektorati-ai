"""Schemas for the staff side of a complaint: the AI result and the
inspector's confirmation / correction."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Urgjenca = Literal["e_ulet", "mesme", "e_larte"]


class Nenkategori(BaseModel):
    id: int
    emri: str
    pershkrimi: str | None


class KategoriteOut(BaseModel):
    sektori: Nenkategori
    nenkategorite: list[Nenkategori]


class AIRezultat(BaseModel):
    kategoria_propozuar: str | None
    kategori_id_propozuar: int | None
    lokacioni_nxjerre: str | None
    subjekti_nxjerre: str | None
    kohezgjatja: str | None
    urgjenca_propozuar: str | None
    info_mungon: list[str]
    besueshmeria: float | None
    permbledhja: str | None
    model_perdorur: str | None
    # True = the AI could not answer; the inspector categorizes by hand
    deshtoi: bool
    # True = the gateway sent nothing today (free budget / quota): "Në pritje të analizës AI",
    # analyzed automatically after the reset (STEP 31); deshtoi is also True meanwhile
    ne_pritje: bool = False
    # confidence below AI_MIN_CONFIDENCE: the screen asks to verify the subcategory
    besueshmeri_e_ulet: bool = False


class Bashkangjitje(BaseModel):
    id: int
    lloji: str


class Vendndodhja(BaseModel):
    """The case's point on the map (STEP 32); perafert = found from the location text."""

    lat: float
    lng: float
    perafert: bool
    vendbanimi: str | None
    # STEP 33: where the point came from: qytetari, ai, mesuar, drejtori, inspektori, tekst
    burimi: str | None = None


class KerkesaListItem(BaseModel):
    id: int
    numri_gjurmimit: str
    lloji: str
    status: str
    created_at: datetime | None
    kategoria: str | None
    urgjenca: str | None
    lokacioni: str | None


class PersonRef(BaseModel):
    id: int
    emri: str
    mbiemri: str


class AnulimKerkuar(BaseModel):
    """An inspector's cancellation request, waiting for the director."""

    nga: PersonRef | None
    arsyeja: str | None
    at: datetime | None


class Anulimi(BaseModel):
    """The director's cancellation."""

    nga: PersonRef | None
    arsyeja: str | None
    at: datetime | None


class AnetarEkipi(PersonRef):
    """An inspector on the case's team (STEP 20)."""

    kryesor: bool
    nr_karteles: str | None = None


class CaseFields(BaseModel):
    """Assignment / cancellation state of a case (staff only; never shown to the citizen)."""

    inspektori: PersonRef | None = None
    ekipi: list[AnetarEkipi] = []  # the primary first
    procesverbal_id: int | None = None
    procesverbal_status: str | None = None
    # the fine decision of the procesverbal (STEP 35): {vendim_id, statusi, numri, mungon}
    vendim_gjobe: dict | None = None
    # STEP 40: the articles confirmed on the request ("Gjej nenin"; 0 = "Krijo procesverbal" reminds first)
    nenet_numri: int = 0
    caktuar_at: datetime | None = None
    anulim_kerkuar: AnulimKerkuar | None = None
    anulimi: Anulimi | None = None


class RastItem(KerkesaListItem, CaseFields):
    """A case in the director's / inspector's lists."""

    teksti: str
    permbledhja: str | None
    # STEP 40, "Kërkesat e mia": the legal deadline {afati_efektiv, dite_mbetur, gjendja_afatit}
    afati: dict | None = None


class NenKonfirmuar(BaseModel):
    """A legal article confirmed for the request (who + when)."""

    nr_katalogut: int
    neni: str
    shkelja: str | None
    konfirmuar_nga: PersonRef | None
    konfirmuar_at: datetime


class KerkesaDetail(KerkesaListItem, CaseFields):
    teksti_origjinal: str
    kategori_id: int | None
    shkallezim_nivel: int | None
    aplikuesi: str
    aplikuesi_telefoni: str
    aplikuesi_email: str | None
    bashkangjitjet: list[Bashkangjitje]
    ai: AIRezultat | None
    # the confirmed articles: the request page lists them and its step indicator counts them
    nenet_konfirmuara: list[NenKonfirmuar] = []
    # the case page's mini-map (STEP 32); None = no point
    vendndodhja: Vendndodhja | None = None
    # STEP 33: may this user place / correct the point (the director, the case's primary inspector)
    mund_korrigjoj_vendin: bool = False


class KategorizimIn(BaseModel):
    """The inspector's decision: final subcategory, urgency and first escalation step."""

    kategori_id: int
    urgjenca: Urgjenca
    shkallezim_nivel: int = Field(ge=1, le=4)
