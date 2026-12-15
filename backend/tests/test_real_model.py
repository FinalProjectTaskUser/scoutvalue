"""Integration tests with the REAL data and trained model (skipped if not built yet).

They load data/processed/*.parquet into a temporary SQLite DB and use ml/artifacts
through MLService.load(), i.e. exactly the code path of the production server.
"""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app import config
from app.db import get_db, make_engine
from app.main import app
from app.services.ml_service import MLService
from load_db import load_all

API = "/api/v1"
READY = (config.DATA_DIR / "predictions.parquet").exists() and \
    (config.ML_ARTIFACTS_DIR / "model_full.joblib").exists()
pytestmark = pytest.mark.skipif(not READY, reason="real data / ML artifacts not built")


@pytest.fixture(scope="module")
def real_client(tmp_path_factory, client):  # `client` first: restores its overrides afterwards
    engine = make_engine(f"sqlite:///{Path(tmp_path_factory.mktemp('real')) / 'real.db'}")
    load_all(engine, config.DATA_DIR)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def _get_db():
        with Session() as s:
            yield s

    saved_override, saved_ml = app.dependency_overrides.get(get_db), app.state.ml
    app.dependency_overrides[get_db] = _get_db
    app.state.ml = MLService.load()
    yield TestClient(app)
    app.dependency_overrides[get_db] = saved_override
    app.state.ml = saved_ml


def test_health_real(real_client):
    body = real_client.get(f"{API}/health").json()
    assert body["status"] == "ok" and body["players"] > 1000 and body["model"] != "unavailable"


def test_explain_sums_to_prediction(real_client):
    pid = real_client.get(f"{API}/players", params={"page_size": 1}).json()["items"][0]["player_id"]
    exp = real_client.get(f"{API}/players/{pid}/explain", params={"top_k": 30}).json()
    total = exp["base_value_eur"] + sum(c["impact_eur"] for c in exp["contributions"])
    assert total == pytest.approx(exp["predicted_value_eur"], rel=1e-3)


def test_explain_equals_listed_prediction(real_client):
    """BUG (fixed): /explain used to explain the in-sample full model while tables list the
    out-of-fold prediction (Haaland: explanation EUR 196M vs listed EUR 142M).  Training
    players are now explained with the fold model that did not see them, low-minute players
    with the full model - in both cases the explanation must add up to the LISTED value."""
    import pandas as pd

    preds = pd.read_parquet(config.DATA_DIR / "predictions.parquet")
    sample = pd.concat([preds[preds.prediction_type == "out_of_fold"].sample(12, random_state=0),
                        preds[preds.prediction_type != "out_of_fold"].sample(4, random_state=0)])
    for row in sample.itertuples():
        exp = real_client.get(f"{API}/players/{row.player_id}/explain", params={"top_k": 5}).json()
        total = exp["base_value_eur"] + sum(c["impact_eur"] for c in exp["contributions"])
        assert abs(exp["predicted_value_eur"] - exp["listed_predicted_value_eur"]) <= 1.0
        assert abs(total - exp["listed_predicted_value_eur"]) <= 1.0
        assert abs(exp["listed_predicted_value_eur"] - row.predicted_value_eur) <= 1.0
        expected_scope = "out_of_fold" if row.prediction_type == "out_of_fold" else "full_model"
        assert exp["model_scope"] == expected_scope


def test_meta_league_strength_range_matches_training_data(real_client):
    import pandas as pd

    players = pd.read_parquet(config.DATA_DIR / "players_features.parquet")
    train = players[~players.low_minutes]
    meta = real_client.get(f"{API}/meta").json()
    assert meta["league_strength_range"] == [train.league_strength.min(), train.league_strength.max()]
    by_id = {lg["id"]: lg["league_strength"] for lg in meta["league_strengths"]}
    assert by_id == train.groupby("league_id").league_strength.first().to_dict()


def test_similar_real(real_client):
    top = real_client.get(f"{API}/players", params={"position": "Defender", "page_size": 1}).json()
    pid = top["items"][0]["player_id"]
    items = real_client.get(f"{API}/players/{pid}/similar", params={"k": 5}).json()
    assert len(items) == 5
    assert all(i["position"] == "Defender" and i["player_id"] != pid for i in items)


def test_predict_real_variants(real_client):
    base = {"age": 23, "position": "Attack", "league_id": "GB1", "minutes": 2400,
            "appearances": 30, "goals": 12, "assists": 7}
    calc = real_client.post(f"{API}/predict", json=base).json()
    full = real_client.post(f"{API}/predict", json={**base, "prev_value_eur": 3e7}).json()
    assert calc["model_variant"] == "stats_only" and full["model_variant"] == "full"
    assert 1e5 < calc["predicted_value_eur"] < 2e8
    # stronger league -> higher value (sanity check of the model + league lookup)
    weak = real_client.post(f"{API}/predict", json={**base, "league_id": "SC1"}).json()
    assert calc["predicted_value_eur"] > weak["predicted_value_eur"]


def test_real_intervals(real_client):
    """Conformal ranges from ml/intervals.py reach the API (players + calculator)."""
    items = real_client.get(f"{API}/players", params={"page_size": 50}).json()["items"]
    with_range = [i for i in items if i["predicted_low_eur"] is not None]
    if not with_range:
        pytest.skip("intervals.parquet missing or stale - run `python -m ml.intervals`")
    for i in with_range:
        assert i["predicted_low_eur"] <= i["predicted_value_eur"] <= i["predicted_high_eur"]
        assert i["interval_level"] == 0.8
    strong = real_client.get(f"{API}/undervalued", params={"strong_only": True}).json()
    assert all(i["market_value_eur"] < i["predicted_low_eur"] for i in strong)
    base = {"age": 23, "position": "Attack", "league_id": "GB1", "minutes": 2400,
            "appearances": 30, "goals": 12, "assists": 7}
    calc = real_client.post(f"{API}/predict", json=base).json()
    full = real_client.post(f"{API}/predict", json={**base, "prev_value_eur": 3e7}).json()
    for b in (calc, full):
        assert b["predicted_low_eur"] < b["predicted_value_eur"] < b["predicted_high_eur"]
    rel = lambda b: (b["predicted_high_eur"] - b["predicted_low_eur"]) / b["predicted_value_eur"]  # noqa: E731
    assert rel(calc) > rel(full)          # no valuation history -> much wider range
    meta = real_client.get(f"{API}/meta").json()
    assert 0.75 < meta["intervals"]["variants"]["full"]["coverage_80"] < 0.85
