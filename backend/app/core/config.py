"""Application configuration.

Loads settings from the backend/.env file via python-dotenv and exposes them
as simple module-level values used by the rest of the app.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

# Load the .env that sits in the backend/ folder (two levels up from this file).
BACKEND_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BACKEND_DIR / ".env")

# Gemini (AI categorization)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.6-flash")
# false = never call Gemini automatically (e.g. in tests); staff can still run it by hand
AI_ENABLED = os.getenv("AI_ENABLED", "true").strip().lower() in ("1", "true", "yes", "on")
# STEP 37: 60, not 30: the free tier's answers take 13–25 s and at times more; at 30 s a slow answer was cut
# off and asked again, and each abandoned request still counted against the free day (3 of 5 on 2026-12-24).
AI_TIMEOUT_SECONDS = int(os.getenv("AI_TIMEOUT_SECONDS", "60"))

# RAG: local embedding model + local Chroma index (no Gemini, works offline)
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "BAAI/bge-m3")
CHROMA_DIR = Path(os.getenv("CHROMA_DIR", str(BACKEND_DIR / "data" / "chroma"))).resolve()
RAG_TOP_K = int(os.getenv("RAG_TOP_K", "5"))
# Load the embedding model when the backend starts, not on the first search; false = e.g. in tests
RAG_WARMUP = os.getenv("RAG_WARMUP", "true").strip().lower() in ("1", "true", "yes", "on")
# Human in the loop: below these the screen asks the inspector to verify.
AI_MIN_CONFIDENCE = float(os.getenv("AI_MIN_CONFIDENCE", "0.70"))  # the AI's subcategory
# below this the suggested submission type shows "Besueshmëri e ulët — verifikoni" (STEP 26)
LLOJI_MIN_CONFIDENCE = float(os.getenv("LLOJI_MIN_CONFIDENCE", "0.70"))
RAG_MIN_SIMILARITY = float(os.getenv("RAG_MIN_SIMILARITY", "0.45"))  # an article match (calibrated, docs/19)

# Email to inspectors on assignment. Disabled by default: messages are only captured (app/services/email.py).
EMAIL_ENABLED = os.getenv("EMAIL_ENABLED", "false").strip().lower() in ("1", "true", "yes", "on")
SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_FROM = os.getenv("SMTP_FROM", "Inspektorati Vushtrri <no-reply@vushtrri.rks-gov.net>")

# MySQL database
DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
DB_PORT = int(os.getenv("DB_PORT", "3306"))
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "inspektorati")

# Authentication (JWT)
JWT_SECRET = os.getenv("JWT_SECRET", "")
ACCESS_TOKEN_MINUTES = int(os.getenv("ACCESS_TOKEN_MINUTES", "15"))
REFRESH_TOKEN_DAYS = int(os.getenv("REFRESH_TOKEN_DAYS", "7"))

# The refresh token travels ONLY as an httpOnly cookie (never in JSON, never readable by JS).
# Development (http://localhost): COOKIE_SECURE=false. Production (HTTPS): COOKIE_SECURE=true.
REFRESH_COOKIE_NAME = os.getenv("REFRESH_COOKIE_NAME", "refresh_token")
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").strip().lower() in ("1", "true", "yes")
COOKIE_SAMESITE = os.getenv("COOKIE_SAMESITE", "lax").strip().lower()  # "lax" or "strict"

# Folder for files citizens upload with a kërkesë (never inside the code).
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", str(BACKEND_DIR / "uploads"))).resolve()

# "development" (the default) or "production".
APP_ENV = os.getenv("APP_ENV", "development").strip().lower()
DEV = APP_ENV != "production"


def allowed_origins(value: str, dev: bool) -> list[str]:
    """The frontend addresses the browser may call the API from: CORS AND the chat's WebSocket (STEP 36).
    From FRONTEND_ORIGIN, comma-separated. In development each localhost address also allows the same
    port on 127.0.0.1 and the other way round (the same computer, typed either way)."""
    origins = []
    for origin in (o.strip().rstrip("/") for o in value.split(",")):
        if not origin:
            continue
        twins = [origin]
        if dev:
            for a, b in (("//localhost", "//127.0.0.1"), ("//127.0.0.1", "//localhost")):
                if a + ":" in origin or origin.endswith(a):
                    twins.append(origin.replace(a, b, 1))
        origins += [o for o in twins if o not in origins]
    return origins


# Vite runs on 5173 only (strictPort, STEP 36): it stops with an error instead of moving to 5174.
FRONTEND_ORIGINS = allowed_origins(os.getenv("FRONTEND_ORIGIN", "http://localhost:5173"), DEV)

# Legal deadlines (STEP 22): an open case is "near" its deadline at this many days left or fewer.
AFAT_PARALAJMERIM_DITE = int(os.getenv("AFAT_PARALAJMERIM_DITE", "2"))

# STEP 44: a confirmed procesverbal with the measure Gjobë gets its decision draft generated in the background
VENDIM_AUTO = os.getenv("VENDIM_AUTO", "true").strip().lower() in ("1", "true", "yes", "on")
# STEP 45: when Gemini cannot answer, the local bge-m3 model categorizes the complaint at once (app/ai/lokal.py)
AI_LOKAL = os.getenv("AI_LOKAL", "true").strip().lower() in ("1", "true", "yes", "on")
# STEP 46: the hard limit of one categorization by Gemini; past it the local model answers and Gemini tries later
AI_KATEGORIZIM_LIMIT_SEK = float(os.getenv("AI_KATEGORIZIM_LIMIT_SEK", "20"))
# The daily deadline alerts (in-app notifications) run at this hour; false = never (e.g. in tests).
AFAT_NJOFTIM_ORA = int(os.getenv("AFAT_NJOFTIM_ORA", "8"))
AFAT_NJOFTIME_AKTIVE = os.getenv("AFAT_NJOFTIME_AKTIVE", "true").strip().lower() in ("1", "true", "yes", "on")

# Work reports (STEP 30): the in-app reminder on the period's last working day, at this time (HH:MM),
# to each inspector whose report is not sent yet; false = never (e.g. in tests).
RAPORT_KUJTESE_JAVOR = os.getenv("RAPORT_KUJTESE_JAVOR", "12:00")
RAPORT_KUJTESE_GJASHTEMUJOR = os.getenv("RAPORT_KUJTESE_GJASHTEMUJOR", "10:00")
RAPORT_KUJTESE_VJETOR = os.getenv("RAPORT_KUJTESE_VJETOR", "10:00")
RAPORT_KUJTESE_AKTIVE = os.getenv("RAPORT_KUJTESE_AKTIVE", "true").strip().lower() in ("1", "true", "yes", "on")

# Gemini only within the FREE tier (STEP 31): every call goes through app/ai/gateway.py.
# The limits of the free tier for GEMINI_MODEL (Google's 429 reported 20 requests per day; the live
# numbers are on the AI Studio rate-limit page, see docs/31). Never a paid key, never billing.
GEMINI_LIMITI_DITOR = int(os.getenv("GEMINI_LIMITI_DITOR", "20"))
GEMINI_LIMITI_MINUTE = int(os.getenv("GEMINI_LIMITI_MINUTE", "5"))
# kept for manual runs (the case screen's "Analizo", the evaluation scripts): automatic work never uses it
GEMINI_REZERVA = int(os.getenv("GEMINI_REZERVA", "3"))
# report wording stops while fewer than this many automatic calls are left for categorization
# ("everything else" at twice this number)
GEMINI_RUAJ_KATEGORIZIMIN = int(os.getenv("GEMINI_RUAJ_KATEGORIZIMIN", "5"))
# the longest a call waits for a free slot in the per-minute limit; then the template / later
GEMINI_PRITJA_MAX_SEK = float(os.getenv("GEMINI_PRITJA_MAX_SEK", "20"))
# complaints that waited for the budget are analyzed again after the reset; false = never (tests)
AI_RIANALIZA_AKTIVE = os.getenv("AI_RIANALIZA_AKTIVE", "true").strip().lower() in ("1", "true", "yes", "on")

# The team chat (STEP 31): the largest file (jpg / png / pdf) in MB
BISEDA_MAX_MB = float(os.getenv("BISEDA_MAX_MB", "10"))

# Rate limits (STEP 37, app/core/limits.py): wrong passwords per account + address and per address in 15
# minutes; complaints of the public form per address in an hour.
KUFIRI_KYCJE = int(os.getenv("KUFIRI_KYCJE", "5"))
KUFIRI_KYCJE_IP = int(os.getenv("KUFIRI_KYCJE_IP", "20"))
KUFIRI_KERKESA_ORE = int(os.getenv("KUFIRI_KERKESA_ORE", "20"))
