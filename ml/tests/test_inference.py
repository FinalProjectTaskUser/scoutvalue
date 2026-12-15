"""
Tests for ml.inference (run from the project root:  python -m pytest ml/tests -q).

They use the real trained artifacts in ml/artifacts and the processed player table.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from ml import config as C
from ml.inference import InvalidInputError, ValuationModel, find_similar

pytestmark = pytest.mark.skipif(not (C.ARTIFACTS_DIR / "model_full.joblib").exists(),
                                reason="artifacts not built (run ml.etl / ml.train first)")


@pytest.fixture(scope="module")
def players() -> pd.DataFrame:
    return pd.read_parquet(C.PLAYERS_FEATURES_PATH)


@pytest.fixture(scope="module")
def full() -> ValuationModel:
    return ValuationModel(C.ARTIFACTS_DIR, variant="full")


@pytest.fixture(scope="module")
def stats_only() -> ValuationModel:
    return ValuationModel(C.ARTIFACTS_DIR, variant="stats_only")


NEW_PLAYER = {"age": 21, "position": "Attack", "sub_position": "Centre-Forward", "league_id": "NL1",
              "minutes": 2100, "appearances": 28, "goals": 11, "assists": 4, "foot": "right", "height_cm": 184}


def test_predict_shape_and_positive(full, players):
    X = players.head(50)
    p = full.predict(X)
    assert p.shape == (50,)
    assert np.isfinite(p).all() and (p > 0).all()


def test_predict_reasonable_scale(full, players):
    p = full.predict(players)
    ratio = np.median(p / players.market_value_eur.values)
    assert 0.7 < ratio < 1.4          # median prediction close to actual values


def test_stats_only_minimal_input(stats_only):
    p = stats_only.predict(pd.DataFrame([NEW_PLAYER]))
    assert p.shape == (1,) and p[0] > 0
    # league strength matters: same player in the Premier League is worth more
    p_pl = stats_only.predict(pd.DataFrame([{**NEW_PLAYER, "league_id": "GB1"}]))
    assert p_pl[0] > p[0]


def test_feature_names(full, stats_only):
    assert "prev_value_eur" in full.feature_names
    assert "prev_value_eur" not in stats_only.feature_names
    assert {"age", "position", "minutes"} <= set(stats_only.feature_names)


@pytest.mark.parametrize("variant", ["full", "stats_only"])
def test_explain_sums_to_prediction(variant, players):
    m = ValuationModel(C.ARTIFACTS_DIR, variant=variant)
    row = players.iloc[[10]]
    ex = m.explain(row, top_k=8)
    assert set(ex) >= {"base_value_eur", "predicted_value_eur", "contributions"}
    total = ex["base_value_eur"] + sum(c["impact_eur"] for c in ex["contributions"])
    assert total == pytest.approx(ex["predicted_value_eur"], rel=1e-4)
    # log-space additivity and agreement with the XGBoost prediction
    zsum = np.log1p(ex["base_value_eur"]) + sum(c["shap_log"] for c in ex["contributions"])
    assert np.expm1(zsum) == pytest.approx(ex["predicted_value_eur"], rel=1e-3)
    if m.model_name == "xgboost":
        assert ex["predicted_value_eur"] == pytest.approx(float(m.predict(row)[0]), rel=1e-3)
    c0 = ex["contributions"][0]
    assert {"feature", "label_ka", "value", "shap_log", "impact_eur"} <= set(c0)
    assert len(ex["contributions"]) <= 9          # top_k + "_other"
    assert all(np.sign(c["impact_eur"]) == np.sign(c["shap_log"]) for c in ex["contributions"])


def test_explain_new_player(stats_only):
    ex = stats_only.explain(pd.DataFrame([NEW_PLAYER]))
    assert ex["predicted_value_eur"] > 0
    assert all(c["label_ka"] for c in ex["contributions"])


def test_similar_excludes_self(players):
    pid = int(players.player_id.iloc[0])
    res = find_similar(pid, k=5)
    assert len(res) == 5
    assert pid not in [r["player_id"] for r in res]
    sims = [r["similarity"] for r in res]
    assert sims == sorted(sims, reverse=True) and all(-1 <= s <= 1 for s in sims)
    pos = players.set_index("player_id").position
    assert all(pos[r["player_id"]] == pos[pid] for r in res)


def test_similar_any_position(players):
    pid = int(players.player_id.iloc[1])
    res = find_similar(pid, k=10, same_position=False)
    assert len(res) == 10 and pid not in [r["player_id"] for r in res]


def test_similar_unknown_player():
    with pytest.raises(KeyError):
        find_similar(-1)


@pytest.mark.parametrize("bad", [
    {},                                                  # empty
    {"age": 22, "minutes": 100},                         # missing position
    {**NEW_PLAYER, "position": "Striker"},               # invalid position
    {**NEW_PLAYER, "age": 12},                           # age out of range
    {**NEW_PLAYER, "minutes": -5},                       # negative minutes
    {**NEW_PLAYER, "goals": "many"},                     # not a number
])
def test_invalid_input(stats_only, bad):
    with pytest.raises(InvalidInputError):
        stats_only.predict(pd.DataFrame([bad]) if bad else pd.DataFrame())


def test_invalid_variant():
    with pytest.raises(InvalidInputError):
        ValuationModel(C.ARTIFACTS_DIR, variant="nope")


# ---------------------------------------------------------------- QA pass (final data)
@pytest.fixture(scope="module")
def predictions() -> pd.DataFrame:
    return pd.read_parquet(C.PREDICTIONS_PATH)


def test_explain_matches_listed_out_of_fold_prediction(full, players, predictions):
    """A stored player's explanation must add up to the prediction listed in the app:
    the out-of-fold value for training players, the full model for low-minute players."""
    listed = predictions.set_index("player_id")
    sample = pd.concat([players[~players.low_minutes].sample(15, random_state=1),
                        players[players.low_minutes].sample(5, random_state=1)])
    for i in range(len(sample)):
        row = sample.iloc[[i]]
        pid = int(row.player_id.iloc[0])
        ex = full.explain(row, top_k=5, player_id=pid)
        total = ex["base_value_eur"] + sum(c["impact_eur"] for c in ex["contributions"])
        assert ex["predicted_value_eur"] == pytest.approx(listed.loc[pid, "predicted_value_eur"], abs=1.0)
        assert total == pytest.approx(ex["predicted_value_eur"], abs=1.0)
        assert ex["model_scope"] == ("full_model" if row.low_minutes.iloc[0] else "out_of_fold")


def test_every_training_player_has_exactly_one_fold(full, players):
    train_ids = set(players.loc[~players.low_minutes, "player_id"].astype(int))
    folds = {pid: full.fold_of(pid) for pid in train_ids}
    assert all(f is not None for f in folds.values())
    assert set(folds.values()) == {0, 1, 2, 3, 4}
    assert full.fold_of(int(players.loc[players.low_minutes, "player_id"].iloc[0])) is None
    assert full.fold_of(None) is None and full.fold_of(-1) is None


def test_training_ranges_saved(full, players):
    lo, hi = full.training_ranges["league_strength"]
    train = players[~players.low_minutes]
    assert (lo, hi) == (train.league_strength.min(), train.league_strength.max())


@pytest.mark.parametrize("variant", ["full", "stats_only"])
def test_stronger_league_never_lowers_value(variant, players):
    """Sanity: the same player is worth more in the strongest league than in the weakest."""
    m = ValuationModel(C.ARTIFACTS_DIR, variant=variant)
    lo, hi = m.training_ranges["league_strength"]
    s = players[~players.low_minutes].sample(200, random_state=0)
    assert (m.predict(s.assign(league_strength=hi)) > m.predict(s.assign(league_strength=lo))).all()


def test_weaker_league_than_training_range_is_clamped(stats_only):
    """Tree models cannot extrapolate: a league weaker than the weakest training league
    (e.g. Erovnuli Liga) gets exactly the estimate of the weakest one.  This is why the
    calculator only accepts league_strength inside the training range."""
    lo = stats_only.training_ranges["league_strength"]
    p_lo = stats_only.predict(pd.DataFrame([{**NEW_PLAYER, "league_id": None, "league_strength": lo[0]}]))
    p_below = stats_only.predict(pd.DataFrame([{**NEW_PLAYER, "league_id": None, "league_strength": lo[0] / 4}]))
    assert p_below[0] == p_lo[0]


@pytest.mark.parametrize("row", [
    {"age": 15, "position": "Midfield", "minutes": 0, "appearances": 0, "goals": 0, "assists": 0, "league_id": "SC1"},
    {"age": 45, "position": "Goalkeeper", "minutes": 0, "appearances": 0, "goals": 0, "assists": 0, "league_id": "GB1"},
    {"age": 30, "position": "Attack", "minutes": 6000, "appearances": 60, "goals": 80, "assists": 40, "league_id": "GB1"},
    {"age": 22, "position": "Goalkeeper", "minutes": 3000, "appearances": 34, "goals": 5, "assists": 2, "league_id": "NL1"},
])
@pytest.mark.parametrize("variant", ["full", "stats_only"])
def test_extreme_inputs_give_finite_positive_values(variant, row):
    m = ValuationModel(C.ARTIFACTS_DIR, variant=variant)
    p = m.predict(pd.DataFrame([row]))[0]
    assert np.isfinite(p) and 1e4 < p < 3e8
    ex = m.explain(pd.DataFrame([row]))
    assert all(np.isfinite(c["impact_eur"]) for c in ex["contributions"])
