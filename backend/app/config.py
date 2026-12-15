"""Application settings, read from environment variables.

Kept dependency-free on purpose (no pydantic-settings) so the backend runs with a
minimal requirements.txt on the reviewers' machines.
"""
from __future__ import annotations

import os
from pathlib import Path

# backend/app/config.py -> repo root is two levels above backend/
BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent

def _normalize_db_url(url: str) -> str:
    """Hosting providers such as Render hand out 'postgres://' or 'postgresql://' URLs;
    SQLAlchemy needs the explicit psycopg2 driver prefix."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg2://" + url[len(prefix):]
    return url


DATABASE_URL: str = _normalize_db_url(
    os.getenv("DATABASE_URL", "postgresql+psycopg2://scout:scout@localhost:5432/scoutvalue")
)

# Where ml/train.py stores model.joblib, metrics.json, ... (see PLAN.md)
ML_ARTIFACTS_DIR: Path = Path(os.getenv("ML_ARTIFACTS_DIR", REPO_ROOT / "ml" / "artifacts"))

# Directory with players_features.parquet / predictions.parquet / valuation_history.parquet
DATA_DIR: Path = Path(os.getenv("DATA_DIR", REPO_ROOT / "data" / "processed"))

# Comma separated list of allowed browser origins (Vite dev server by default)
CORS_ORIGINS: list[str] = [
    o.strip()
    for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
    if o.strip()
]

# Set SKIP_ML=1 to start the API without loading the model (read-only endpoints still work)
SKIP_ML: bool = os.getenv("SKIP_ML", "0") == "1"

API_PREFIX = "/api/v1"

# Built React app (frontend/dist). When it exists, the API also serves the UI
# (single-service deployment, see Dockerfile at the repository root).
FRONTEND_DIST: Path = Path(os.getenv("FRONTEND_DIST", REPO_ROOT / "frontend" / "dist"))
