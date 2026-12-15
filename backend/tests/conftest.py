"""Pytest fixtures: SQLite database loaded from the synthetic parquet fixtures + fake model.

The same loader (scripts/load_db.py) and ORM models are used as in production, so
these tests also exercise the ETL into the database.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1]
FIXTURES = BACKEND_DIR / "tests" / "fixtures"
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(BACKEND_DIR / "scripts"))
sys.path.insert(0, str(BACKEND_DIR / "tests"))

from app.db import get_db, make_engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services.ml_service import MLService  # noqa: E402
from fake_model import FakeValuationModel, make_find_similar  # noqa: E402
from load_db import load_all  # noqa: E402


@pytest.fixture(scope="session")
def features() -> pd.DataFrame:
    if not (FIXTURES / "players_features.parquet").exists():
        from fixtures.make_fixtures import main as make_fixtures  # type: ignore

        make_fixtures([])
    return pd.read_parquet(FIXTURES / "players_features.parquet")


@pytest.fixture(scope="session")
def engine(tmp_path_factory, features):
    db_file = tmp_path_factory.mktemp("db") / "test.db"
    eng = make_engine(f"sqlite:///{db_file}")
    load_all(eng, FIXTURES, model_name="fake")
    return eng


@pytest.fixture(scope="session")
def client(engine, features):
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def _get_db():
        with Session() as s:
            yield s

    app.dependency_overrides[get_db] = _get_db
    app.state.ml = MLService(
        FakeValuationModel(),
        make_find_similar(features),
        metrics={"best_model": "fake", "test": {"r2": 0.8}},
    )
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    app.state.ml = None


@pytest.fixture()
def no_model_client(client):
    """Same client, but the model is 'not loaded' (to test 503 handling)."""
    saved = app.state.ml
    app.state.ml = MLService(None, model_name="unavailable")
    yield client
    app.state.ml = saved
