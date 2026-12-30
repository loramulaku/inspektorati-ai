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
    # STEP 45: Gemini could not answer; the local bge-m3 match until it does ("Kategorizuar lokalisht")
    lokal: bool = False
    # confidence below AI_MIN_CONFIDENCE: the screen asks to verify the subcategory
    besueshmeri_e_ulet: bool = False


class Bashkangjitje(BaseModel):
    """A file the citizen sent with the request (STEP 42: shown as a gallery; never a procesverbal's or a chat's)."""
    id: int
    lloji: str  # foto / dokument
    emri: str  # "Foto 1.jpg", "Dokument 1.pdf": the stored name is random, the citizen's own is not kept
    madhesia: int | None = None  # bytes (None: the file is missing on the disk)
    created_at: datetime | None = None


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
    # STEP 41: the escalation step and whether the team inspector has chosen it ("Kompetenca & shkallëzimi")
    shkallezim_nivel: int | None = None
    kompetenca_zgjedhur: bool = False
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


class Propozimi(BaseModel):
    """The system's suggestion for "Kompetenca & shkallëzimi" and its reasons (codes the screen translates)."""

    urgjenca: Urgjenca
    shkallezim_nivel: int
    arsyeja_urgjences: dict
    arsyeja_nivelit: dict


class Kompetenca(BaseModel):
    """STEP 41: the team inspector's choice of urgency + escalation step on the assigned request."""

    urgjenca: Urgjenca | None
    shkallezim_nivel: int | None
    zgjedhur: bool
    zgjedhur_nga: PersonRef | None
    zgjedhur_at: datetime | None
    mund_ta_ndryshoje: bool
    propozimi: Propozimi


class KerkesaDetail(KerkesaListItem, CaseFields):
    teksti_origjinal: str
    kategori_id: int | None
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
    # STEP 41: "Kompetenca & shkallëzimi" (the team inspector chooses; read-only for everyone else)
    kompetenca: Kompetenca | None = None
    # STEP 41: is "Gjej nenin" this user's (the assigned request's team; the page says when they are locked)
    mund_te_zgjedhe_nenet: bool = False


class KategorizimIn(BaseModel):
    """The categorization: the final subcategory. STEP 41: urgency and escalation step are the assigned
    inspector's choice (PATCH /kerkesa/{id}/kompetenca); an inspector may still send them before assignment,
    the director may not."""

    kategori_id: int
    urgjenca: Urgjenca | None = None
    shkallezim_nivel: int | None = Field(None, ge=1, le=4)


class KompetencaIn(BaseModel):
    """STEP 41: the team inspector's urgency + escalation step (1 Vërejtje · 2 Afat · 3 Riinspektim · 4 Gjobë)."""

    urgjenca: Urgjenca
    shkallezim_nivel: int = Field(ge=1, le=4)
