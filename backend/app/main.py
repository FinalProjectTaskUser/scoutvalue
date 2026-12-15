"""FastAPI application entry point.

Run (from backend/):  uvicorn app.main:app --reload
Docs:                 http://localhost:8000/docs
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse

from . import config
from .errors import install_error_handlers
from .routers import ALL_ROUTERS
from .services.ml_service import MLService

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Load the ML model exactly once per process. Tests pre-set app.state.ml with a fake.
    if getattr(app.state, "ml", None) is None:
        app.state.ml = MLService(None, model_name="disabled") if config.SKIP_ML else MLService.load()
    yield


app = FastAPI(
    title="ScoutValue API",
    description="ფეხბურთელის საბაზრო ღირებულების შეფასება და სკაუტინგი (REST API)",
    version="1.0.0",
    lifespan=lifespan,
)
app.state.ml = None

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)
install_error_handlers(app)
for router in ALL_ROUTERS:
    app.include_router(router, prefix=config.API_PREFIX)


if config.FRONTEND_DIST.is_dir():
    # Single-service deployment (e.g. Render): the built React app is served by the API
    # itself, so the UI and /api/v1 share one origin. Any non-API path falls back to
    # index.html so client-side routes such as /player/123 survive a page refresh.
    _dist = config.FRONTEND_DIST.resolve()

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str) -> FileResponse:
        if full_path.startswith(("api/", "docs", "redoc", "openapi.json")):
            raise HTTPException(status_code=404)
        candidate = (_dist / full_path).resolve()
        if full_path and candidate.is_file() and _dist in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(_dist / "index.html")

else:

    @app.get("/", include_in_schema=False)
    def root() -> RedirectResponse:
        return RedirectResponse("/docs")
