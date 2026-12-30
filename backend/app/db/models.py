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
    # a planned leave the director cancelled before it began (STEP 36, migration 0020): kept, counts nowhere
    anuluar_me = mapped_column(DateTime)
    anuluar_nga = fk_column("perdoruesit.id", "SET NULL")
    arsyeja_anulimit = mapped_column(Text)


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
    # the procesverbal then asks for a date with this label (e.g. "Afati për përmirësim"; migration 0011)
    kerkon_date = mapped_column(Boolean, nullable=False, server_default=text("FALSE"))
    emri_dates = mapped_column(String(80))
    # STEP 44: an added measure can be deactivated (not offered in a new procesverbal; migration 0025)
    aktiv = mapped_column(Boolean, nullable=False, server_default=text("TRUE"))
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
    # STEP 32 (migration 0017): how exact the point is (NULL = not located yet) and the town / village
    # it lies in. e_sakte = a pin by the citizen or the director; e_perafert = found from the text.
    saktesia = mapped_column(Enum("e_sakte", "e_perafert", "pa_vendndodhje"), index=True)
    vendbanimi = mapped_column(String(120), index=True)
    # STEP 33 (migration 0018): where the point came from: the citizen's pin, the AI's extraction
    # resolved offline, a learned alias, staff (director / inspector), or the STEP 32 text match
    burimi = mapped_column(Enum("qytetari", "ai", "mesuar", "drejtori", "inspektori", "tekst"), index=True)
    created_at = created_at_column()


class VendMesuar(Base):
    """A learned alias (STEP 33, migration 0018): a location phrase from a complaint → the place a
    director or the case's primary inspector chose for it. A later complaint with the same or a very
    similar phrase is placed there. Only staff corrections create one."""

    __tablename__ = "vendet_e_mesuara"
    __table_args__ = TABLE_OPTIONS

    id = id_column()
    fraza = mapped_column(String(300), nullable=False)
    fraza_norm = mapped_column(String(300), nullable=False, unique=True)
    latitude = mapped_column(Numeric(9, 6), nullable=False)
    longitude = mapped_column(Numeric(9, 6), nullable=False)
    vendbanimi = mapped_column(String(120))
    kerkesa_id = fk_column("kerkesat.id", "SET NULL")
    krijuar_nga_id = fk_column("perdoruesit.id", "SET NULL")
    ndryshuar_nga_id = fk_column("perdoruesit.id", "SET NULL")
    created_at = created_at_column()
    updated_at = updated_at_column()


class LlojParashtrese(Base):
    """A submission type and its legal deadline in days (migration 0010). The single source
    of "how many days does this kind of case have" (LPPA Art. 98: 45 days unless a special
    law sets another; Art. 127: an appeal within 30 days)."""

    __tablename__ = "llojet_parashtreses"
    __table_args__ = TABLE_OPTIONS

    id = id_column()
    emri = mapped_column(String(120), nullable=False)
    afati_dite = mapped_column(Integer, nullable=False)
    baza_ligjore = mapped_column(Text)
    # what the type is: the AI reads it to suggest a type (migration 0014)
    pershkrimi = mapped_column(Text)
    aktiv = mapped_column(Boolean, nullable=False, server_default=text("TRUE"))
    # the type new kërkesa / ankesa get automatically (NULL = none)
    parazgjedhur_per = mapped_column(Enum("kerkese", "ankese"), unique=True)
    created_at = created_at_column()


REZULTATET = ("ne_proces", "miratuar", "refuzuar", "hedhur_poshte", "pezulluar")


class AfatFields:
    """The register fields of a case, on kerkesat AND ankesat (migration 0010)."""

    # the official protocol number, e.g. "13/31551/26"
    numri_protokollit = mapped_column(String(40), unique=True)
    lloji_parashtreses_id = fk_column("llojet_parashtreses.id", "SET NULL")
    # defaulted from the type, editable per case
    afati_dite = mapped_column(Integer)
    # the deadline clock starts here (the protocol / registration date)
    data_fillimit = mapped_column(Date)
    # set when the case is decided / closed
    data_perfundimit = mapped_column(Date)
    rezultati = mapped_column(Enum(*REZULTATET), nullable=False, server_default="ne_proces")
    # the one extension allowed by LPPA Art. 99
    afat_shtyrje_data = mapped_column(Date)
    afat_shtyrje_arsye = mapped_column(Text)
    numri_references_dokumentit = mapped_column(String(60))
    zyrtari_vendosi_id = fk_column("perdoruesit.id", "SET NULL")


class Kerkese(AfatFields, Base):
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
    # STEP 41: the team inspector who chose the urgency + escalation step ("Kompetenca & shkallëzimi"), and when
    kompetenca_zgjedhur_nga = fk_column("perdoruesit.id", "SET NULL")
    kompetenca_zgjedhur_at = mapped_column(DATETIME(fsp=6))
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
    # who confirmed the type / deadline and when (migration 0014); NULL = the provisional default
    lloji_konfirmuar_nga = fk_column("perdoruesit.id", "SET NULL")
    lloji_konfirmuar_at = mapped_column(DateTime)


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
    # the submission type the AI suggests and how sure it is (only a suggestion: migration 0014)
    lloji_propozuar_id = fk_column("llojet_parashtreses.id", "SET NULL")
    besueshmeria_llojit = mapped_column(Float)
    # the place the complaint names, as the AI extracted it (only what the text says; migration 0018)
    vendi_fshati = mapped_column(String(120))
    vendi_rruga = mapped_column(String(160))
    vendi_numri = mapped_column(String(20))
    vendi_pika = mapped_column(String(160))
    model_perdorur = mapped_column(String(40))
    # the AI was skipped (daily budget / quota): "Në pritje të analizës AI", analyzed after the
    # reset (STEP 31, migration 0016); False after an answer or a real failure
    ne_pritje = mapped_column(Boolean, nullable=False, server_default=text("FALSE"), index=True)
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
    lloji_inspektimit_id = fk_column("llojet_inspektimit.id", "RESTRICT")
    me_miratim = mapped_column(Boolean, nullable=False, server_default=text("TRUE"))
    arsyeja_pa_miratim = mapped_column(Text)
    pranimi_refuzuar = mapped_column(Boolean, nullable=False, server_default=text("FALSE"))
    pranimi_refuzuar_pershkrimi = mapped_column(Text)  # the refusal in words (only with pranimi_refuzuar)
    munguar_perfaqesuesi = mapped_column(Boolean, nullable=False, server_default=text("FALSE"))
    miratimi_fizikisht = mapped_column(Boolean, nullable=False, server_default=text("FALSE"))
    devijimi_arsyeja_id = fk_column("arsyet_devijimit.id", "RESTRICT")
    devijimi_tjeter = mapped_column(Text)  # "Tjetër": a reason outside the admin's list
    objekti_inspektuar = mapped_column(Text)
    gjetjet = mapped_column(Text)
    pretendimet_subjektit = mapped_column(Text)
    verejtjet_subjektit = mapped_column(Text)
    masa_id = fk_column("masat_shkallezimi.id", "SET NULL")
    # the date the chosen measure asks for (kerkon_date) and its label at the time it was set
    masa_data = mapped_column(Date)
    masa_emri_dates = mapped_column(String(80))
    vendimi_detaje = mapped_column(Text)
    # the legal article(s): the ones confirmed on the request (kerkesa_nenet, migration 0012)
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
    # took part voluntarily: not on the case team (set by the server on save)
    vullnetar = mapped_column(Boolean, nullable=False, server_default=text("FALSE"))


class ProcesverbalBaza(Base):
    """A legal basis picked for a procesverbal."""

    __tablename__ = "procesverbal_bazat"
    __table_args__ = TABLE_OPTIONS

    procesverbal_id = mapped_column(Integer, ForeignKey("procesverbalet.id", ondelete="CASCADE"), primary_key=True)
    baza_id = mapped_column(Integer, ForeignKey("bazat_ligjore.id", ondelete="RESTRICT"), primary_key=True, index=True)


class KerkeseNen(Base):
    """A catalog article (shp_catalog.json, by nr) the inspector confirmed for a request: the AI
    only suggests it, the inspector decides (migration 0012). neni / shkelja = a snapshot."""

    __tablename__ = "kerkesa_nenet"
    __table_args__ = (UniqueConstraint("kerkesa_id", "nr_katalogut"), TABLE_OPTIONS)

    id = id_column()
    kerkesa_id = mapped_column(Integer, ForeignKey("kerkesat.id", ondelete="CASCADE"), nullable=False)
    nr_katalogut = mapped_column(Integer, nullable=False)
    neni = mapped_column(String(255), nullable=False)
    shkelja = mapped_column(Text)
    konfirmuar_nga = fk_column("perdoruesit.id", "SET NULL")
    konfirmuar_at = mapped_column(DateTime, nullable=False)


class ProcesverbalMoster(Base):
    """A sample type picked for a procesverbal ("Me rastin e inspektimit janë marrë")."""

    __tablename__ = "procesverbal_mostrat"
    __table_args__ = TABLE_OPTIONS

    procesverbal_id = mapped_column(Integer, ForeignKey("procesverbalet.id", ondelete="CASCADE"), primary_key=True)
    lloji_mostres_id = mapped_column(Integer, ForeignKey("llojet_mostrave.id", ondelete="RESTRICT"), primary_key=True,
                                     index=True)


class ArsyeDevijimi(Base):
    """A reason for deviating from the checklist (admin list, migration 0011)."""

    __tablename__ = "arsyet_devijimit"
    __table_args__ = TABLE_OPTIONS

    id = id_column()
    emri = mapped_column(String(160), nullable=False)
    aktiv = mapped_column(Boolean, nullable=False, server_default=text("TRUE"))
    created_at = created_at_column()


class LlojMostre(Base):
    """A kind of sample taken during an inspection (admin list, migration 0011)."""

    __tablename__ = "llojet_mostrave"
    __table_args__ = TABLE_OPTIONS

    id = id_column()
    emri = mapped_column(String(160), nullable=False)
    aktiv = mapped_column(Boolean, nullable=False, server_default=text("TRUE"))


class LlojInspektimi(Base):
    """An inspection type: title, description and the optional source PDF (migration 0011)."""

    __tablename__ = "llojet_inspektimit"
    __table_args__ = TABLE_OPTIONS

    id = id_column()
    titulli = mapped_column(String(160), nullable=False)
    pershkrimi = mapped_column(Text)
    # use_alter: attachments → procesverbalet → llojet_inspektimit → attachments is a cycle
    attachment_id = mapped_column(Integer, ForeignKey("attachments.id", ondelete="SET NULL", use_alter=True),
                                  index=True)
    aktiv = mapped_column(Boolean, nullable=False, server_default=text("TRUE"))
    created_at = created_at_column()


class DokumentLigjor(Base):
    __tablename__ = "dokumentet_ligjore"
    __table_args__ = TABLE_OPTIONS

    id = id_column()
    titulli = mapped_column(String(200), nullable=False)
    # the law's number, e.g. "05/L-031" (migration 0014)
    numri = mapped_column(String(30))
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
    # true = the exact official wording; false = a faithful summary (migration 0014)
    tekst_zyrtar = mapped_column(Boolean, nullable=False, server_default=text("FALSE"))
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


class Ankese(AfatFields, Base):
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


class ShablloniVendimit(Base):
    """A version of the fine decision's template "Shablloni i vendimit për gjobë" (STEP 35, migration
    0019): the account, the archive prefix, the payment / appeal days and the fixed texts. Every save is a
    new version (the highest is in effect); an issued decision keeps a copy of the one it was issued with."""

    __tablename__ = "shabllonet_vendimit"
    __table_args__ = TABLE_OPTIONS

    id = id_column()
    versioni = mapped_column(Integer, nullable=False, unique=True)
    vlerat = mapped_column(JSON, nullable=False)
    krijuar_nga = fk_column("perdoruesit.id", "SET NULL")
    created_at = created_at_column()


class VendimGjobe(Base):
    """A fine decision "Vendim për ndëshkim me gjobë" generated from a confirmed procesverbal (STEP 35,
    migration 0019). draft (autosaved) → leshuar (numbered, locked) → anuluar by the director (with a
    reason). One decision per procesverbal: procesverbal_aktiv = the procesverbal while the decision is
    not annulled (UNIQUE; NULL once annulled, so a new one may be generated)."""

    __tablename__ = "vendimet_gjobe"
    __table_args__ = (UniqueConstraint("numri_viti", "numri_rendor"), TABLE_OPTIONS)

    id = id_column()
    procesverbal_id = fk_column("procesverbalet.id", "CASCADE", nullable=False)
    procesverbal_aktiv = mapped_column(Integer, unique=True)
    kerkesa_id = fk_column("kerkesat.id", "CASCADE", nullable=False)
    # the row in `vendimet` made when it is issued: the existing appeals (ankesat.vendim_id) point to it
    vendim_id = fk_column("vendimet.id", "SET NULL")
    statusi = mapped_column(Enum("draft", "leshuar", "anuluar"), nullable=False, server_default="draft", index=True)
    skenari = mapped_column(Enum("A", "B", "C", "D"), nullable=False)
    # how the case started: field inspection ex officio / information with photo evidence / an earlier order
    fillimi = mapped_column(Enum("detyre_zyrtare", "informacion_foto", "urdhrese"), nullable=False)
    # the confirmed catalog article the decision rests on, and the penal article chosen from it
    nr_katalogut = mapped_column(Integer, nullable=False)
    neni_shkelur = mapped_column(String(255), nullable=False)
    neni_ndeshkues = mapped_column(String(40))
    shuma = mapped_column(Integer)
    pala = mapped_column(JSON)  # the fined party: never prefilled from the complainant
    automjeti = mapped_column(JSON)  # scenarios B and C
    mpb_data = mapped_column(Date)  # the owner verified in MPB (Policia e Kosovës – njësia Vushtrri)
    d_veprimi = mapped_column(Enum("nuk_ka_vepruar", "pjeserisht"))  # scenario D
    d_pershkrimi = mapped_column(Text)
    pv_meparshem_nr = mapped_column(String(40))
    pv_meparshem_data = mapped_column(Date)
    foto_bashkangjitur = mapped_column(Boolean, nullable=False, server_default=text("FALSE"))
    nr_fatures = mapped_column(String(40))
    data_vendimit = mapped_column(Date)
    arsyetimi = mapped_column(JSON)  # the reasoning paragraphs
    arsyetimi_burimi = mapped_column(Enum("ai", "shabllon"), nullable=False, server_default="shabllon")
    # what the system / AI filled ({field: value}): the editor marks a field until it is edited
    sugjeruar = mapped_column(JSON)
    # "Plotëso me dorë pas protokollit": issued as "13 Nr. ___"; the number may be entered later
    numri_manual = mapped_column(Boolean, nullable=False, server_default=text("FALSE"))
    numri_viti = mapped_column(Integer)
    numri_rendor = mapped_column(Integer)
    numri = mapped_column(String(40))  # "13 Nr.45" as printed
    shablloni_versioni = mapped_column(Integer)
    shablloni = mapped_column(JSON)  # the template values it was issued with
    nr_karteles = mapped_column(String(40))  # the issuing inspector's card number (the signature line)
    inspektori_id = fk_column("perdoruesit.id", "SET NULL")
    leshuar_nga = fk_column("perdoruesit.id", "SET NULL")
    leshuar_at = mapped_column(DATETIME(fsp=6))
    dorezuar_data = mapped_column(Date)
    paguar_data = mapped_column(Date)
    paguar_shuma = mapped_column(Numeric(10, 2))
    paguar_50 = mapped_column(Boolean)  # paid within the payment term, half the amount (Ligji 05/L-087)
    anuluar_nga = fk_column("perdoruesit.id", "SET NULL")
    anuluar_at = mapped_column(DATETIME(fsp=6))
    arsyeja_anulimit = mapped_column(Text)
    # STEP 39 (migration 0023): the decision's own wording of the fixed paragraphs ({"baza": "...", ...});
    # a paragraph not in it keeps the template's text
    tekste = mapped_column(JSON)
    versioni = mapped_column(Integer, nullable=False, server_default="1")  # +1 with each correction
    created_at = created_at_column()
    updated_at = updated_at_column()


class VendimGjobeVersion(Base):
    """A version of a corrected fine decision (STEP 39, migration 0023): what it said (te_dhenat: the fields and
    the template its document is built from), who made it, when and why ("Korrigjo vendimin"). Version 1 is
    the decision as it was issued, written on its first correction."""

    __tablename__ = "vendimet_gjobe_versionet"
    __table_args__ = (UniqueConstraint("vendim_id", "versioni"), TABLE_OPTIONS)

    id = id_column()
    vendim_id = fk_column("vendimet_gjobe.id", "CASCADE", nullable=False, index=False)  # the UNIQUE's first column
    versioni = mapped_column(Integer, nullable=False)
    te_dhenat = mapped_column(JSON, nullable=False)
    arsyeja = mapped_column(Text)  # NULL for version 1 (the issue)
    ndryshuar_nga = fk_column("perdoruesit.id", "SET NULL")
    ndryshuar_at = mapped_column(DATETIME(fsp=6), nullable=False)


class Njoftim(Base):
    __tablename__ = "njoftimet"
    __table_args__ = TABLE_OPTIONS

    id = id_column()
    perdoruesi_id = fk_column("perdoruesit.id", "CASCADE")
    kerkesa_id = fk_column("kerkesat.id", "CASCADE")
    lloji = mapped_column(
        Enum("caktim", "afat", "ndryshim_statusi", "aprovim", "ankese", "mesazh", "anulim", "raport", "biseda",
             "vendim", "pushim"),
        nullable=False,
    )
    teksti = mapped_column(String(255), nullable=False)
    # stable code the frontend translates (migration 0006); NULL = show teksti
    kodi = mapped_column(String(40))
    # free-text note shown as written (e.g. why a cancellation request was refused)
    shenim = mapped_column(Text)
    # values for the translated text of `kodi`, e.g. {"afer": 2, "kaluar": 1} (migration 0010)
    parametrat = mapped_column(JSON)
    lexuar = mapped_column(Boolean, nullable=False, server_default=text("FALSE"))
    created_at = created_at_column()


class Raport(Base):
    """An inspector's work report for a period (STEP 30, migration 0015): weekly (Monday–Friday),
    six-month or annual; inspektori_id NULL = the directorate's consolidated report. One per
    inspector per period (celesi). draft → derguar (locked) → pranuar, or kthyer → derguar again."""

    __tablename__ = "raportet"
    __table_args__ = TABLE_OPTIONS

    id = id_column()
    lloji = mapped_column(Enum("javor", "gjashtemujor", "vjetor"), nullable=False)
    inspektori_id = fk_column("perdoruesit.id", "CASCADE")
    periudha_nga = mapped_column(Date, nullable=False)
    periudha_deri = mapped_column(Date, nullable=False)
    celesi = mapped_column(String(60), nullable=False, unique=True)
    status = mapped_column(Enum("draft", "derguar", "pranuar", "kthyer"), nullable=False, server_default="draft",
                           index=True)
    # the six-month / annual text parts (sections 1, 3, 4 and the footer note)
    permbledhja = mapped_column(Text)
    aktivitetet = mapped_column(JSON)  # [{"grupi": ..., "teksti": ...}]
    sfidat = mapped_column(Text)
    shenime = mapped_column(Text)
    # the numbers from the system (a snapshot; frozen when sent) and the text parts the user edited
    shifrat = mapped_column(JSON)
    ndryshuar = mapped_column(JSON)
    derguar_at = mapped_column(DATETIME(fsp=6))
    pranuar_nga = fk_column("perdoruesit.id", "SET NULL")
    pranuar_at = mapped_column(DATETIME(fsp=6))
    kthyer_nga = fk_column("perdoruesit.id", "SET NULL")
    kthyer_at = mapped_column(DATETIME(fsp=6))
    koment_kthimi = mapped_column(Text)
    krijuar_nga = fk_column("perdoruesit.id", "SET NULL")
    created_at = created_at_column()
    updated_at = updated_at_column()


class RaportRresht(Base):
    """A row of a weekly report: one procesverbal, or an activity the inspector added (manual)."""

    __tablename__ = "raport_rreshtat"
    __table_args__ = TABLE_OPTIONS

    id = id_column()
    raport_id = fk_column("raportet.id", "CASCADE", nullable=False)
    procesverbal_id = fk_column("procesverbalet.id", "SET NULL")
    manual = mapped_column(Boolean, nullable=False, server_default=text("FALSE"))
    data = mapped_column(Date, nullable=False)
    subjekti_vendi = mapped_column(Text)
    aktiviteti = mapped_column(Text)
    aktiviteti_lloji = mapped_column(String(40))  # a manual row: the dropdown value
    nenkategoria = mapped_column(String(100))  # the case's subcategory: groups the six-month activities
    veprimi = mapped_column(Text)
    hapi_pasues = mapped_column(Text)
    emri_inspektorit = mapped_column(String(160))
    sugjeruar = mapped_column(JSON)  # cells filled by the system / AI
    ndryshuar = mapped_column(JSON)  # cells the inspector edited: a refresh never touches them
    created_at = created_at_column()


class AIKuotaDitore(Base):
    """Gemini usage of one Google quota day (STEP 31, migration 0016): the day is the Pacific date,
    because the free daily quota resets at midnight Pacific time. A new day = a new row."""

    __tablename__ = "ai_kuota_ditore"
    __table_args__ = TABLE_OPTIONS

    dita = mapped_column(Date, primary_key=True)
    thirrje = mapped_column(Integer, nullable=False, server_default=text("0"))  # requests sent
    sipas_vecorise = mapped_column(JSON)  # {"kategorizim": n, "raport": n, "tjeter": n}
    cache_goditje = mapped_column(Integer, nullable=False, server_default=text("0"))  # answers from the cache
    shteruar_at = mapped_column(DATETIME(fsp=6))  # Google refused the daily quota: no call until the reset
    arsyeja = mapped_column(String(255))
    updated_at = updated_at_column()


class AICache(Base):
    """Gemini answers by the hash of their input (feature, model, instructions, schema, request):
    the same input is never sent twice."""

    __tablename__ = "ai_cache"
    __table_args__ = TABLE_OPTIONS

    celesi = mapped_column(String(64), primary_key=True)
    vecoria = mapped_column(String(20), nullable=False)
    pergjigja = mapped_column(JSON, nullable=False)
    created_at = created_at_column()


class BisedaMesazh(Base):
    """A message of the team chat "Drejtoria e Inspekcionit" (STEP 31). The group is every active
    inspector and director (not stored). A deleted message keeps its row (fshire_at)."""

    __tablename__ = "biseda_mesazhet"
    __table_args__ = TABLE_OPTIONS

    id = id_column()
    autori_id = fk_column("perdoruesit.id", "CASCADE", nullable=False)
    teksti = mapped_column(Text)
    attachment_id = fk_column("attachments.id", "SET NULL")
    skedari_emri = mapped_column(String(255))  # the attachment's name as uploaded (shown in the chat)
    permendjet = mapped_column(JSON)  # the ids of the people @mentioned
    ndryshuar_at = mapped_column(DATETIME(fsp=6))
    fshire_at = mapped_column(DATETIME(fsp=6))
    ngulur_nga = fk_column("perdoruesit.id", "SET NULL")  # pinned by the director
    ngulur_at = mapped_column(DATETIME(fsp=6), index=True)
    # the last edit / delete / pin / unpin: what a polling client fetches again
    perditesuar_at = mapped_column(DATETIME(fsp=6), index=True)
    created_at = mapped_column(DATETIME(fsp=6), nullable=False, server_default=text("CURRENT_TIMESTAMP(6)"))


class BisedaLexuar(Base):
    """The last chat message a person has read: the unread count and "Mesazhet e reja"."""

    __tablename__ = "biseda_lexuar"
    __table_args__ = TABLE_OPTIONS

    perdoruesi_id = mapped_column(Integer, ForeignKey("perdoruesit.id", ondelete="CASCADE"), primary_key=True)
    mesazhi_fundit_id = mapped_column(Integer, nullable=False, server_default=text("0"))
    updated_at = updated_at_column()


class DemoRresht(Base):
    """A row made by scripts/seed_demo.py (STEP 36, migration 0021): `--remove` deletes exactly these."""

    __tablename__ = "demo_te_dhena"
    __table_args__ = (UniqueConstraint("tabela", "rresht_id"), TABLE_OPTIONS)

    id = id_column()
    tabela = mapped_column(String(64), nullable=False)
    rresht_id = mapped_column(Integer, nullable=False)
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
