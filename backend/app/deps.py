"""Shared FastAPI dependencies."""
from __future__ import annotations

from fastapi import Request

from .services.ml_service import MLService


def get_ml(request: Request) -> MLService:
    """The MLService loaded once at startup (see main.lifespan)."""
    return request.app.state.ml
