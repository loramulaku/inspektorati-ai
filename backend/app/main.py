"""FastAPI application entrypoint.

Creates the app, allows the frontend to call it from the browser (CORS) and
registers the routers.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (
    admin, admin_users, anulimi, attachments, auth, bazat, caktimi, kategorizim, kerkesa, ligji, procesverbal, pushimet,
    roles, tituj,
)
from app.core import config
from app.core.errors import ApiError, api_error_handler

app = FastAPI(title="inspektorati-ai")
app.add_exception_handler(ApiError, api_error_handler)  # adds a translatable "code"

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
app.include_router(pushimet.router)  # director: inspectors' leave
app.include_router(tituj.router)  # admin: job titles (the director may read them)
app.include_router(admin.router)  # admin: users, categories, statistics, audit
app.include_router(bazat.router)  # director / admin: legal-basis library; staff read it
app.include_router(procesverbal.router)  # inspection minutes: draft -> confirmed -> PDF
