"""SQLAlchemy models for the `inspektorati` database.

One class per table. These describe the schema in Python; the tables themselves
are created by the Alembic migrations in backend/migrations/versions/.
"""

from sqlalchemy import (
    JSON,
    TIMESTAMP,
    Boolean,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    MetaData,
    Numeric,
    String,
    Text,
    Time,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.mysql import DATETIME
from sqlalchemy.orm import DeclarativeBase, mapped_column

# Predictable names for indexes and constraints, so migrations can refer to them.
NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

# Every table is InnoDB with utf8mb4 / utf8mb4_unicode_ci.
TABLE_OPTIONS = {
    "mysql_engine": "InnoDB",
    "mysql_charset": "utf8mb4",
    "mysql_collate": "utf8mb4_unicode_ci",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def id_column():
    return mapped_column(Integer, primary_key=True, autoincrement=True)


def created_at_column():
    return mapped_column(TIMESTAMP, server_default=text("CURRENT_TIMESTAMP"))


def updated_at_column():
    return mapped_column(
        TIMESTAMP, server_default=text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP")
    )


def fk_column(target, ondelete, nullable=True, **kwargs):
    """Foreign key column (INT), indexed unless it is already UNIQUE."""
    kwargs.setdefault("index", not kwargs.get("unique", False))
    return mapped_column(
        Integer, ForeignKey(target, ondelete=ondelete), nullable=nullable, **kwargs
    )


class Kategori(Base):
    __tablename__ = "kategorite"
    __table_args__ = TABLE_OPTIONS

    id = id_column()
    emri = mapped_column(String(100), nullable=False)
    # NULL parent = sector
    parent_id = fk_column("kategorite.id", "SET NULL")
    pershkrimi = mapped_column(String(255))
    created_at = created_at_column()


class Perdorues(Base):
    __tablename__ = "perdoruesit"
    __table_args__ = TABLE_OPTIONS

    id = id_column()
    emri = mapped_column(String(80), nullable=False)
    mbiemri = mapped_column(String(80), nullable=False)
    email = mapped_column(String(120), nullable=False, unique=True)
    password_hash = mapped_column(String(255), nullable=False)
    role = mapped_column(Enum("inspektor", "drejtor", "admin"), nullable=False)
    sektori_id = fk_column("kategorite.id", "SET NULL")
    telefoni = mapped_column(String(30))
    aktiv = mapped_column(Boolean, nullable=False, server_default=text("TRUE"))
    created_at = created_at_column()
    updated_at = updated_at_column()
    # Job title -> its category decides which complaints the inspector may get (migration 0005)
    titull_id = fk_column("titujt_pozites.id", "SET NULL")
    # the inspector's identification card number; defaults into the procesverbal (migration 0007)
    nr_karteles = mapped_column(String(40))


class TitullPozite(Base):
    """A job title, mapped to the category its holders work on (for per-category routing)."""

    __tablename__ = "titujt_pozites"
    __table_args__ = TABLE_OPTIONS

    id = id_column()
    emri = mapped_column(String(120), nullable=False)
    kategori_id = fk_column("kategorite.id", "SET NULL")
    pershkrimi = mapped_column(String(255))
    created_at = created_at_column()


class Pushim(Base):
    """An inspector's leave. While it covers today the inspector is not proposed or pickable."""

    __tablename__ = "pushimet"
    __table_args__ = TABLE_OPTIONS

    id = id_column()
    inspektori_id = fk_column("perdoruesit.id", "CASCADE", nullable=False)
    lloji = mapped_column(Enum("vjetor", "mjekesor", "tjeter"), nullable=False)
    data_fillimit = mapped_column(Date, nullable=False)
    data_parashikuar_kthimit = mapped_column(Date, nullable=False)
    # NULL = not back yet
    data_reale_kthimit = mapped_column(Date)
    # True = back on time (tick), False = late (warning), NULL = not back yet
    ne_kohe = mapped_column(Boolean)
    verejtje = mapped_column(Text)
    krijuar_nga = fk_column("perdoruesit.id", "SET NULL")
    created_at = created_at_column()


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    __table_args__ = TABLE_OPTIONS

    id = id_column()
    perdoruesi_id = fk_column("perdoruesit.id", "CASCADE", nullable=False)
    token = mapped_column(String(255), nullable=False)
    expires_at = mapped_column(DateTime, nullable=False)
    revoked = mapped_column(Boolean, nullable=False, server_default=text("FALSE"))
    created_at = created_at_column()
    # rotation (migration 0009): when it was revoked, and the token that replaced it
    # (NULL = revoked by logout / deactivation, not by a refresh)
    revoked_at = mapped_column(DateTime)
    replaced_by_id = fk_column("refresh_tokens.id", "SET NULL")


class MaseShkallezimi(Base):
    __tablename__ = "masat_shkallezimi"
    __table_args__ = TABLE_OPTIONS

    id = id_column()
    kategori_id = fk_column("kategorite.id", "CASCADE", nullable=False)
    rendi = mapped_column(Integer, nullable=False)
    emri = mapped_column(String(80), nullable=False)
    pershkrimi = mapped_column(String(255))
    created_at = created_at_column()


class Subjekt(Base):
    __tablename__ = "subjektet"
    __table_args__ = TABLE_OPTIONS

    id = id_column()
    emri = mapped_column(String(160), nullable=False)
    lloji = mapped_column(Enum("biznes", "person", "firme"), nullable=False)
    nui = mapped_column(String(20), unique=True)
    adresa = mapped_column(String(255))
    kontakti = mapped_column(String(80))
    created_at = created_at_column()
    updated_at = updated_at_column()


class Lokacion(Base):
    __tablename__ = "lokacionet"
    __table_args__ = TABLE_OPTIONS

    id = id_column()
    pershkrimi = mapped_column(String(255))
    lagjja = mapped_column(String(120))
    latitude = mapped_column(Numeric(9, 6))
    longitude = mapped_column(Numeric(9, 6))
    created_at = created_at_column()


class Kerkese(Base):
    __tablename__ = "kerkesat"
    __table_args__ = TABLE_OPTIONS

    id = id_column()
    numri_gjurmimit = mapped_column(String(20), nullable=False, unique=True)
    teksti_origjinal = mapped_column(Text, nullable=False)
    kanali = mapped_column(
        Enum("portal", "telefon", "fizik", "email"),
        nullable=False,
        server_default="portal",
    )
    raportuesi_emri = mapped_column(String(120))
    raportuesi_kontakti = mapped_column(String(80))
    anonim = mapped_column(Boolean, nullable=False, server_default=text("FALSE"))
    kategori_id = fk_column("kategorite.id", "SET NULL")
    subjekt_id = fk_column("subjektet.id", "SET NULL")
    lokacion_id = fk_column("lokacionet.id", "SET NULL")
    urgjenca = mapped_column(Enum("e_ulet", "mesme", "e_larte"))
    status = mapped_column(
        Enum(
            "e_re",
            "kategorizuar",
            "per_caktim",
            "caktuar",
            "ne_terren",
            "procesverbal",
            "vendim_propozuar",
            "vendim_miratuar",
            "mase_aktive",
            "riinspektim",
            "mbyllur",
            "ankese",
            "anuluar",
        ),
        nullable=False,
        server_default="e_re",
        index=True,
    )
    shkallezim_nivel = mapped_column(Integer)
    inspektori_id = fk_column("perdoruesit.id", "SET NULL")
    caktuar_nga = fk_column("perdoruesit.id", "SET NULL")
    # when the director assigned it (microseconds: the round-robin orders by it)
    caktuar_at = mapped_column(DATETIME(fsp=6))
    # Cancellation by the director (migration 0006)
    arsyeja_anulimit = mapped_column(Text)
    anuluar_nga = fk_column("perdoruesit.id", "SET NULL")
    anuluar_at = mapped_column(DATETIME(fsp=6))
    # An inspector's cancellation request, waiting for the director (NULL = none)
    anulim_kerkuar_nga = fk_column("perdoruesit.id", "SET NULL")
    anulim_kerkuar_arsyeja = mapped_column(Text)
    anulim_kerkuar_at = mapped_column(DATETIME(fsp=6))
    created_at = created_at_column()
    updated_at = updated_at_column()
    # Citizen portal intake (migration 0002)
    lloji = mapped_column(Enum("kerkese", "ankese"), nullable=False)
    aplikuesi_emri = mapped_column(String(80), nullable=False)
    aplikuesi_mbiemri = mapped_column(String(80), nullable=False)
    aplikuesi_numri_personal = mapped_column(String(10), nullable=False)
    aplikuesi_email = mapped_column(String(120))
    aplikuesi_telefoni = mapped_column(String(30), nullable=False)
    aplikuesi_adresa = mapped_column(String(255))
    deklarata_pranuar = mapped_column(Boolean, nullable=False, server_default=text("FALSE"))
    # the exact name shown in the declaration, kept for the record
    deklarata_emri = mapped_column(String(160), nullable=False)


class KerkeseAI(Base):
    __tablename__ = "kerkesa_ai"
    __table_args__ = TABLE_OPTIONS

    id = id_column()
    # UNIQUE makes this 1:1 with kerkesat
    kerkesa_id = fk_column("kerkesat.id", "CASCADE", nullable=False, unique=True)
    kategoria_propozuar = mapped_column(String(100))
    lokacioni_nxjerre = mapped_column(String(160))
    subjekti_nxjerre = mapped_column(String(160))
    kohezgjatja = mapped_column(String(80))
    urgjenca_propozuar = mapped_column(String(20))
    info_mungon = mapped_column(JSON)
    besueshmeria = mapped_column(Float)
    # one formal sentence about the violation; the RAG search embeds it (migration 0004)
    permbledhja = mapped_column(String(500))
    model_perdorur = mapped_column(String(40))
    created_at = created_at_column()


class KerkesaInspektor(Base):
    """An inspector on a case's team (migration 0007). kryesor = the primary one
    (kerkesat.inspektori_id points to the same person); aktiv = false once removed."""

    __tablename__ = "kerkesa_inspektoret"
    __table_args__ = (UniqueConstraint("kerkesa_id", "inspektori_id"), TABLE_OPTIONS)

    id = id_column()
    kerkesa_id = fk_column("kerkesat.id", "CASCADE", nullable=False, index=False)
    inspektori_id = fk_column("perdoruesit.id", "CASCADE", nullable=False)
    kryesor = mapped_column(Boolean, nullable=False, server_default=text("FALSE"))
    caktuar_nga = fk_column("perdoruesit.id", "SET NULL")
    caktuar_at = mapped_column(DATETIME(fsp=6))
    aktiv = mapped_column(Boolean, nullable=False, server_default=text("TRUE"))


class BazaLigjore(Base):
    """A legal basis of an inspection: a title + an uploaded file (migration 0007)."""

    __tablename__ = "bazat_ligjore"
    __table_args__ = TABLE_OPTIONS

    id = id_column()
    titulli = mapped_column(String(255), nullable=False)
    attachment_id = fk_column("attachments.id", "SET NULL")
    pershkrimi = mapped_column(Text)
    kategori_id = fk_column("kategorite.id", "SET NULL")
    krijuar_nga = fk_column("perdoruesit.id", "SET NULL")
    aktiv = mapped_column(Boolean, nullable=False, server_default=text("TRUE"))
    created_at = created_at_column()


class Procesverbal(Base):
    """The inspection minutes of one kërkesë (the official two-page template, migration 0008).
    'draft' = open, autosaved, may span days; 'perfunduar' = confirmed, read-only."""

    __tablename__ = "procesverbalet"
    __table_args__ = TABLE_OPTIONS

    id = id_column()
    kerkesa_id = fk_column("kerkesat.id", "CASCADE", nullable=False, unique=True)
    # the inspector who created the draft
    inspektori_id = fk_column("perdoruesit.id", "SET NULL")
    numri_serik = mapped_column(String(20), nullable=False, unique=True)
    numri_references = mapped_column(String(60))
    status = mapped_column(Enum("draft", "perfunduar"), nullable=False, server_default="draft")
    data_fillimit = mapped_column(Date)
    ora_fillimit = mapped_column(Time)
    subjekti = mapped_column(String(160))
    udhehequr_nga = mapped_column(String(160))
    adresa = mapped_column(String(255))
    lloji_inspektimit = mapped_column(Enum("e_rregullt", "sipas_ankeses", "rikontroll", "e_jashtezakonshme"))
    me_miratim = mapped_column(Boolean, nullable=False, server_default=text("TRUE"))
    arsyeja_pa_miratim = mapped_column(Text)
    pranimi_refuzuar = mapped_column(Boolean, nullable=False, server_default=text("FALSE"))
    munguar_perfaqesuesi = mapped_column(Boolean, nullable=False, server_default=text("FALSE"))
    miratimi_fizikisht = mapped_column(Boolean, nullable=False, server_default=text("FALSE"))
    devijimi_arsyeja = mapped_column(Enum("interesi_publik", "shendeti_publik", "siguria_publike", "mjedisi"))
    devijimi_shenim = mapped_column(Text)
    objekti_inspektuar = mapped_column(Text)
    mostrat = mapped_column(Text)
    gjetjet = mapped_column(Text)
    pretendimet_subjektit = mapped_column(Text)
    verejtjet_subjektit = mapped_column(Text)
    masa_id = fk_column("masat_shkallezimi.id", "SET NULL")
    vendimi_detaje = mapped_column(Text)
    vendimi_nr_katalogut = mapped_column(Integer)
    vendimi_neni = mapped_column(String(255))
    vendimi_gjoba = mapped_column(String(255))
    # the AI-matched penalty is one of the ~47% the catalog marks as uncertain
    vendimi_duhet_verifikuar = mapped_column(Boolean, nullable=False, server_default=text("FALSE"))
    data_perfundimit = mapped_column(Date)
    ora_perfundimit = mapped_column(Time)
    # what the AI / system suggested at creation ({field: value}); the UI marks a field until it is edited
    ai_sugjerime = mapped_column(JSON)
    perfunduar_nga = fk_column("perdoruesit.id", "SET NULL")
    perfunduar_at = mapped_column(DATETIME(fsp=6))
    created_at = created_at_column()
    updated_at = updated_at_column()


class ProcesverbalInspektor(Base):
    """An inspector who carried out the inspection, as printed on the form (a snapshot)."""

    __tablename__ = "procesverbal_inspektoret"
    __table_args__ = TABLE_OPTIONS

    id = id_column()
    procesverbal_id = fk_column("procesverbalet.id", "CASCADE", nullable=False)
    inspektori_id = fk_column("perdoruesit.id", "SET NULL")
    emri_plote = mapped_column(String(160), nullable=False)
    nr_karteles = mapped_column(String(40))
    email = mapped_column(String(120))
    telefoni = mapped_column(String(30))
    renditja = mapped_column(Integer, nullable=False, server_default=text("0"))


class ProcesverbalBaza(Base):
    """A legal basis picked for a procesverbal."""

    __tablename__ = "procesverbal_bazat"
    __table_args__ = TABLE_OPTIONS

    procesverbal_id = mapped_column(Integer, ForeignKey("procesverbalet.id", ondelete="CASCADE"), primary_key=True)
    baza_id = mapped_column(Integer, ForeignKey("bazat_ligjore.id", ondelete="RESTRICT"), primary_key=True, index=True)


class DokumentLigjor(Base):
    __tablename__ = "dokumentet_ligjore"
    __table_args__ = TABLE_OPTIONS

    id = id_column()
    titulli = mapped_column(String(200), nullable=False)
    skedari_path = mapped_column(String(255))
    versioni = mapped_column(String(20))
    statusi = mapped_column(
        Enum("aktive", "ne_perpunim", "arkivuar"),
        nullable=False,
        server_default="ne_perpunim",
    )
    nr_neneve = mapped_column(Integer)
    uploaded_by = fk_column("perdoruesit.id", "SET NULL")
    created_at = created_at_column()
    updated_at = updated_at_column()


class NenLigjor(Base):
    __tablename__ = "nenet_ligjore"
    __table_args__ = TABLE_OPTIONS

    id = id_column()
    dokument_id = fk_column("dokumentet_ligjore.id", "CASCADE", nullable=False)
    numri_nenit = mapped_column(String(20))
    titulli = mapped_column(String(200))
    teksti = mapped_column(Text, nullable=False)
    faqja = mapped_column(Integer)
    # id of this article's embedding in Chroma
    vector_ref = mapped_column(String(80))
    created_at = created_at_column()


class Attachment(Base):
    __tablename__ = "attachments"
    __table_args__ = TABLE_OPTIONS

    id = id_column()
    lloji = mapped_column(Enum("foto", "dokument"), nullable=False)
    path = mapped_column(String(255), nullable=False)
    kerkesa_id = fk_column("kerkesat.id", "CASCADE")
    procesverbal_id = fk_column("procesverbalet.id", "CASCADE")
    uploaded_by = fk_column("perdoruesit.id", "SET NULL")
    created_at = created_at_column()


class Vendim(Base):
    __tablename__ = "vendimet"
    __table_args__ = TABLE_OPTIONS

    id = id_column()
    kerkesa_id = fk_column("kerkesat.id", "CASCADE", nullable=False)
    procesverbal_id = fk_column("procesverbalet.id", "SET NULL")
    nen_id = fk_column("nenet_ligjore.id", "SET NULL")
    masa = mapped_column(Text)
    shkallezim_nivel = mapped_column(Integer)
    draft_tekst = mapped_column(Text)
    pdf_path = mapped_column(String(255))
    statusi = mapped_column(
        Enum("propozuar", "miratuar", "modifikuar", "refuzuar"),
        nullable=False,
        server_default="propozuar",
    )
    eshte_ai = mapped_column(Boolean, nullable=False, server_default=text("TRUE"))
    vendosur_nga = fk_column("perdoruesit.id", "SET NULL")
    aprovuar_nga = fk_column("perdoruesit.id", "SET NULL")
    afati = mapped_column(DateTime)
    nenshkruar_at = mapped_column(DateTime)
    created_at = created_at_column()
    updated_at = updated_at_column()


class Ankese(Base):
    __tablename__ = "ankesat"
    __table_args__ = TABLE_OPTIONS

    id = id_column()
    vendim_id = fk_column("vendimet.id", "CASCADE", nullable=False)
    arsyeja = mapped_column(Text)
    statusi = mapped_column(
        Enum("e_re", "ne_shqyrtim", "pranuar", "refuzuar"),
        nullable=False,
        server_default="e_re",
    )
    shqyrtuar_nga = fk_column("perdoruesit.id", "SET NULL")
    vendim_i_ri_id = fk_column("vendimet.id", "SET NULL")
    created_at = created_at_column()
    updated_at = updated_at_column()


class Njoftim(Base):
    __tablename__ = "njoftimet"
    __table_args__ = TABLE_OPTIONS

    id = id_column()
    perdoruesi_id = fk_column("perdoruesit.id", "CASCADE")
    kerkesa_id = fk_column("kerkesat.id", "CASCADE")
    lloji = mapped_column(
        Enum("caktim", "afat", "ndryshim_statusi", "aprovim", "ankese", "mesazh", "anulim"),
        nullable=False,
    )
    teksti = mapped_column(String(255), nullable=False)
    # stable code the frontend translates (migration 0006); NULL = show teksti
    kodi = mapped_column(String(40))
    # free-text note shown as written (e.g. why a cancellation request was refused)
    shenim = mapped_column(Text)
    lexuar = mapped_column(Boolean, nullable=False, server_default=text("FALSE"))
    created_at = created_at_column()


class AuditLog(Base):
    __tablename__ = "audit_log"
    __table_args__ = TABLE_OPTIONS

    id = id_column()
    # NULL = system / AI
    perdoruesi_id = fk_column("perdoruesit.id", "SET NULL")
    veprimi = mapped_column(String(120), nullable=False)
    entiteti = mapped_column(String(60))
    entitet_id = mapped_column(Integer)
    kerkesa_id = fk_column("kerkesat.id", "SET NULL")
    vlera_vjeter = mapped_column(JSON)
    vlera_re = mapped_column(JSON)
    eshte_ai = mapped_column(Boolean, nullable=False, server_default=text("FALSE"))
    created_at = created_at_column()
