"""Prediction intervals (ml/intervals.py -> intervals.parquet -> predictions table -> API).

The fixtures carry a synthetic intervals.parquet (tests/fixtures/make_fixtures.py), the
fake model a fixed log-space band, so these tests need neither PostgreSQL nor artifacts.
"""
from __future__ import annotations

import shutil

import pandas as pd
import pytest

from app.schemas import outside_interval
from load_db import build_frames

API = "/api/v1"
VALID = {"age": 23, "position": "Attack", "league_id": "GB1",
         "minutes": 2400, "appearances": 30, "goals": 12, "assists": 7}


def all_players(client) -> list[dict]:
    items, page = [], 1
    while True:
        body = client.get(f"{API}/players", params={"page": page, "page_size": 100}).json()
        items += body["items"]
        if len(items) >= body["total"]:
            return items
        page += 1


def test_outside_interval_rule():
    assert outside_interval(5, 6, 10) is True
    assert outside_interval(11, 6, 10) is True
    assert outside_interval(6, 6, 10) is False and outside_interval(10, 6, 10) is False
    assert outside_interval(None, 6, 10) is None and outside_interval(5, None, None) is None


def test_list_exposes_interval(client):
    items = all_players(client)
    assert items
    for i in items:
        assert i["interval_level"] == 0.8
        assert i["predicted_low_eur"] < i["predicted_value_eur"] < i["predicted_high_eur"]
        actual = i["market_value_eur"]
        assert i["outside_interval"] == (actual < i["predicted_low_eur"] or actual > i["predicted_high_eur"])
    # the ±20 % status rule is unchanged and independent of the interval
    assert any(i["status"] == "undervalued" and not i["outside_interval"] for i in items)


def test_detail_and_explain_expose_interval(client, features):
    pid = int(features.player_id.iloc[0])
    d = client.get(f"{API}/players/{pid}").json()
    assert d["predicted_low_eur"] < d["predicted_value_eur"] < d["predicted_high_eur"]
    e = client.get(f"{API}/players/{pid}/explain").json()
    assert (e["predicted_low_eur"], e["predicted_high_eur"], e["interval_level"]) == \
        (d["predicted_low_eur"], d["predicted_high_eur"], 0.8)


def test_undervalued_strong_only(client):
    params = {"value_min": 0, "include_low_minutes": True, "limit": 200}
    normal = client.get(f"{API}/undervalued", params=params).json()
    strong = client.get(f"{API}/undervalued", params={**params, "strong_only": True}).json()
    assert strong, "fixture must contain players below their range"
    assert len(strong) < len(normal)
    assert {i["player_id"] for i in strong} <= {i["player_id"] for i in normal}
    for i in strong:
        assert i["status"] == "undervalued" and i["outside_interval"] is True
        assert i["market_value_eur"] < i["predicted_low_eur"]
    diffs = [i["diff_pct"] for i in strong]
    assert diffs == sorted(diffs, reverse=True)
    assert client.get(f"{API}/undervalued", params={"strong_only": "maybe"}).status_code == 422


def test_predict_returns_interval(client):
    body = client.post(f"{API}/predict", json=VALID).json()
    assert body["predicted_low_eur"] < body["predicted_value_eur"] < body["predicted_high_eur"]
    assert body["interval_level"] == 0.8 and body["outside_interval"] is None
    # an actual value far below the range is flagged, one inside it is not
    low = client.post(f"{API}/predict", json={**VALID, "market_value_eur": body["predicted_low_eur"] / 2}).json()
    assert low["outside_interval"] is True
    mid = client.post(f"{API}/predict", json={**VALID, "market_value_eur": body["predicted_value_eur"]}).json()
    assert mid["outside_interval"] is False and mid["status"] == "fair"


def test_predict_low_minutes_has_wider_interval(client):
    regular = client.post(f"{API}/predict", json=VALID).json()
    few = client.post(f"{API}/predict", json={**VALID, "minutes": 200, "appearances": 4,
                                              "goals": 0, "assists": 0}).json()
    rel = lambda b: (b["predicted_high_eur"] - b["predicted_low_eur"]) / b["predicted_value_eur"]  # noqa: E731
    assert rel(few) > rel(regular)


def test_meta_exposes_interval_summary(client):
    meta = client.get(f"{API}/meta").json()
    assert meta["intervals"]["level"] == 0.8
    assert meta["intervals"]["variants"]["full"]["coverage_80"] == pytest.approx(0.8)


# ----------------------------------------------------------------- loader
def _copy_fixtures(src, dst):
    for f in ("players_features.parquet", "predictions.parquet", "valuation_history.parquet",
              "intervals.parquet"):
        shutil.copy(src / f, dst / f)


def test_loader_without_intervals_file(tmp_path):
    from conftest import FIXTURES
    _copy_fixtures(FIXTURES, tmp_path)
    (tmp_path / "intervals.parquet").unlink()
    preds = build_frames(tmp_path)["predictions"]
    assert preds["pred_low_eur"].isna().all() and preds["interval_level"].isna().all()


def test_loader_drops_stale_intervals(tmp_path):
    """After retraining (new predictions) without re-running ml.intervals, a range computed
    for an old prediction must not be shown."""
    from conftest import FIXTURES
    _copy_fixtures(FIXTURES, tmp_path)
    preds = pd.read_parquet(tmp_path / "predictions.parquet")
    preds.loc[:9, "predicted_value_eur"] *= 1.5          # "retrained" for 10 players
    preds.to_parquet(tmp_path / "predictions.parquet", index=False)
    out = build_frames(tmp_path)["predictions"].set_index("player_id")
    stale = preds.player_id.iloc[:10]
    assert out.loc[stale, "pred_low_eur"].isna().all()
    assert out.drop(index=stale)["pred_low_eur"].notna().all()
