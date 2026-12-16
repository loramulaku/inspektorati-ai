"""Schemas for the legal search (RAG) and the articles confirmed on a request (STEP 24)."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from app.core import config
from app.schemas.kategorizim import NenKonfirmuar


class NenRezultat(BaseModel):
    nr: int
    neni: str
    shkelja: str
    pershkrimi: str
    kategoria: str
    subjekti: str
    neni_ndeshkues: str
    gjoba: str
    # True = the penalty is not clearly defined: the inspector must verify it
    denimi_i_pasigurt: bool
    ngjashmeria: float = Field(ge=0, le=1)
    # similarity below RAG_MIN_SIMILARITY: shown as a suggestion to verify, never as final
    perputhje_e_dobet: bool = False
    # the row's subcategory (from the enrichment), None if not labelled yet
    nenkategoria: str | None = None
    burimi: str


class LigjiKerkoIn(BaseModel):
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1000)]
    k: int = Field(default=config.RAG_TOP_K, ge=1, le=10)
    # optional: search only this subcategory's articles (one of the 13)
    nenkategoria: str | None = None


class LigjiKerkoOut(BaseModel):
    query: str
    # the subcategory actually searched (None = the whole catalog)
    fusha: str | None = None
    rezultatet: list[NenRezultat]


class KerkesaNenetOut(BaseModel):
    kerkesa_id: int
    numri_gjurmimit: str
    # for the next step: the case's status and its procesverbal, if any
    status: str
    procesverbal_id: int | None = None
    # which text was searched: the AI's formal summary or the citizen's own text
    burimi_i_pyetjes: Literal["permbledhja_ai", "teksti_qytetarit"]
    pyetja: str
    # the complaint's subcategory, and the one actually searched (None = the whole
    # catalog, e.g. no subcategory yet or no labelled rows for it)
    nenkategoria: str | None = None
    fusha: str | None = None
    rezultatet: list[NenRezultat]
    # STEP 24: what was confirmed (the AI only suggests), and whether this user may change it
    konfirmuara: list[NenKonfirmuar] = []
    mund_te_konfirmoje: bool = False
    bllokuar: bool = False  # the procesverbal is confirmed: the articles are locked


class NenetKonfirmuaraOut(BaseModel):
    kerkesa_id: int
    konfirmuara: list[NenKonfirmuar]

