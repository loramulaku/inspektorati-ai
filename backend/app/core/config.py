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
AI_TIMEOUT_SECONDS = int(os.getenv("AI_TIMEOUT_SECONDS", "30"))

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

# Frontend addresses allowed to call the API from the browser (CORS),
# comma-separated. Vite uses 5173, or 5174 when 5173 is already taken.
FRONTEND_ORIGINS = [
    origin.strip()
    for origin in os.getenv("FRONTEND_ORIGIN", "http://localhost:5173,http://localhost:5174").split(",")
    if origin.strip()
]

# Legal deadlines (STEP 22): an open case is "near" its deadline at this many days left or fewer.
AFAT_PARALAJMERIM_DITE = int(os.getenv("AFAT_PARALAJMERIM_DITE", "2"))
# The daily deadline alerts (in-app notifications) run at this hour; false = never (e.g. in tests).
AFAT_NJOFTIM_ORA = int(os.getenv("AFAT_NJOFTIM_ORA", "8"))
AFAT_NJOFTIME_AKTIVE = os.getenv("AFAT_NJOFTIME_AKTIVE", "true").strip().lower() in ("1", "true", "yes", "on")

# Work reports (STEP 30): the in-app reminder on the period's last working day, at this time (HH:MM),
# to each inspector whose report is not sent yet; false = never (e.g. in tests).
RAPORT_KUJTESE_JAVOR = os.getenv("RAPORT_KUJTESE_JAVOR", "12:00")
RAPORT_KUJTESE_GJASHTEMUJOR = os.getenv("RAPORT_KUJTESE_GJASHTEMUJOR", "10:00")
RAPORT_KUJTESE_VJETOR = os.getenv("RAPORT_KUJTESE_VJETOR", "10:00")
RAPORT_KUJTESE_AKTIVE = os.getenv("RAPORT_KUJTESE_AKTIVE", "true").strip().lower() in ("1", "true", "yes", "on")
