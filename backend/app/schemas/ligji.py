"""Schemas for the legal search (RAG)."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from app.core import config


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
    # which text was searched: the AI's formal summary or the citizen's own text
    burimi_i_pyetjes: Literal["permbledhja_ai", "teksti_qytetarit"]
    pyetja: str
    # the complaint's subcategory, and the one actually searched (None = the whole
    # catalog, e.g. no subcategory yet or no labelled rows for it)
    nenkategoria: str | None = None
    fusha: str | None = None
    rezultatet: list[NenRezultat]
