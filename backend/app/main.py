"""FastAPI application entry point.

Run (from backend/):  uvicorn app.main:app --reload
Docs:                 http://localhost:8000/docs
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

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


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse("/docs")
