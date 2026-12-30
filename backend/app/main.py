"""FastAPI application entrypoint.

Creates the app, allows the frontend to call it from the browser (CORS),
registers the routers, loads the legal search's embedding model in the background
and starts the daily deadline alerts (STEP 22).
"""

import asyncio
import contextlib
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

from app.ai import rag
from app.api.routes import (
    admin, admin_users, anulimi, attachments, auth, bazat, biseda, caktimi, evidenca, harta, kategorizim, kerkesa,
    konfigurimi, ligji, lloji, llojet, procesverbal, pushimet, raportet, roles, tituj, vendim_gjobe,
)
from app.core import config
from app.core.errors import ApiError, api_error_handler, unexpected_errors
from app.services import afatet
from app.services import kategorizim as categorization
from app.services import raportet as reports


@asynccontextmanager
async def lifespan(app):
    """Startup jobs: the legal search's model is loaded before anyone searches (RAG_WARMUP=false
    turns it off) and the daily deadline alerts run inside the backend (AFAT_NJOFTIME_AKTIVE=false)."""
    warm_up = rag.start_warm_up() if config.RAG_WARMUP else None
    tasks = []
    if config.AFAT_NJOFTIME_AKTIVE:
        tasks.append(asyncio.create_task(afatet.daily_alerts_loop()))
    if config.RAPORT_KUJTESE_AKTIVE:  # the work-report reminders (STEP 30)
        tasks.append(asyncio.create_task(reports.reminders_loop()))
    # complaints that waited for the Gemini budget (STEP 31) and, even with the AI off, lost categorizations (STEP 46)
    if config.AI_RIANALIZA_AKTIVE:
        tasks.append(asyncio.create_task(categorization.reanalysis_loop(after=warm_up)))
    yield
    for task in tasks:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="inspektorati-ai", lifespan=lifespan)
app.add_exception_handler(ApiError, api_error_handler)  # adds a translatable "code"

# added BEFORE the CORS middleware, so it runs inside it: an unexpected error still carries the CORS headers
app.add_middleware(BaseHTTPMiddleware, dispatch=unexpected_errors)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.FRONTEND_ORIGINS,  # explicit origins (never "*" with credentials)
    allow_credentials=True,  # the browser may send / receive the httpOnly refresh cookie
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(roles.router)
app.include_router(admin_users.router)
app.include_router(kerkesa.router)  # public citizen portal (no login)
app.include_router(attachments.router)
# before kategorizim, so /kerkesa/per-caktim is not read as /kerkesa/{id}
app.include_router(caktimi.router)  # director: case assignment + inspectors; staff: notifications
app.include_router(anulimi.router)  # cancellation + the staff case lists
app.include_router(kategorizim.router)  # staff: AI categorization (inspektor, drejtor)
app.include_router(ligji.router)  # staff: legal search with local RAG (inspektor, drejtor)
app.include_router(lloji.router)  # staff: the AI's submission type + deadline, confirmed by an officer
app.include_router(pushimet.router)  # director: inspectors' leave
app.include_router(tituj.router)  # admin: job titles (the director may read them)
app.include_router(admin.router)  # admin: users, categories, statistics, audit
app.include_router(bazat.router)  # director / admin: legal-basis library; staff read it
app.include_router(procesverbal.router)  # inspection minutes: draft -> confirmed -> PDF
app.include_router(konfigurimi.router)  # admin: the procesverbal lists (deviation reasons, samples, types, measures)
app.include_router(llojet.router)  # submission types + legal deadline days (admin; the director reads them)
app.include_router(evidenca.router)  # director / admin: case register, statistical report, deadline alerts
app.include_router(raportet.router)  # the inspectors' work reports: weekly, six-month, annual (STEP 30)
app.include_router(biseda.router)  # the team chat of directors + inspectors, REST + WebSocket (STEP 31)
app.include_router(harta.router)  # the offline map of complaints in Vushtrri (STEP 32)
app.include_router(vendim_gjobe.router)  # the fine decision from a procesverbal + its template (STEP 35)
