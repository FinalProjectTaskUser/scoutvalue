"""
Tests for ml.intervals (conformal prediction intervals) and the interval helpers of
ml.inference.  Run from the project root:  python -m pytest ml/tests -q

The first group uses synthetic data only; the second checks the real artifacts built by
`python -m ml.intervals` (skipped if they do not exist).  If a test fails with "stale",
the model was retrained after the intervals were computed: re-run `python -m ml.intervals`.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from ml import config as C
from ml import intervals as I


# ------------------------------------------------------------------ synthetic
def _synthetic(n: int, rng: np.random.Generator) -> pd.DataFrame:
    """Residuals whose spread depends on age (young = noisier) and on the stratum."""
    pos = rng.choice(["Goalkeeper", "Defender", "Midfield", "Attack"], n, p=[0.1, 0.3, 0.3, 0.3])
    age = rng.uniform(17, 36, n)
    low = rng.random(n) < 0.2
    sigma = np.where(age < 22, 0.6, 0.25) * np.where(low, 2.0, 1.0)
    log_pred = rng.normal(14, 1.2, n)
    return pd.DataFrame({"stratum": np.where(low, "low_minutes", "train"), "position": pos, "age": age,
                         "log_pred": log_pred, "pred_eur": np.expm1(log_pred),
                         "resid": rng.normal(0, 1, n) * sigma})


def test_conformal_bounds_finite_sample_ranks():
    r = np.arange(1, 100)                 # n = 99
    lo, hi = I.conformal_bounds(r, 0.8)   # ranks floor(100*0.1)=10 and ceil(100*0.9)=90
    assert (lo, hi) == (10.0, 90.0)
    lo, hi = I.conformal_bounds(np.arange(5), 0.99)   # too few residuals -> infinite bounds
    assert lo == -np.inf and hi == np.inf


def test_marginal_and_group_coverage_on_synthetic_data():
    rng = np.random.default_rng(0)
    cal, test = _synthetic(6000, rng), _synthetic(20000, rng)
    for level in (0.8, 0.9):
        spec = I.fit_spec(cal, levels=[level])
        lo, hi, _ = I.assign(spec, test, level)
        inside = (test.resid >= lo) & (test.resid <= hi)
        assert abs(inside.mean() - level) < 0.02
        # Mondrian: coverage also holds for young / old and low-minute / regular players
        for mask in (test.age < 22, test.age >= 22, test.stratum == "low_minutes", test.stratum == "train"):
            assert abs(inside[mask].mean() - level) < 0.04


def test_global_quantile_would_fail_group_coverage():
    """Sanity check of the motivation: one pooled quantile under-covers the noisy group."""
    rng = np.random.default_rng(1)
    cal, test = _synthetic(6000, rng), _synthetic(20000, rng)
    lo, hi = I.conformal_bounds(cal.resid, 0.8)
    young = test.age < 22
    assert ((test.resid >= lo) & (test.resid <= hi))[young].mean() < 0.7


def test_groups_respect_min_size_and_fall_back():
    rng = np.random.default_rng(2)
    d = _synthetic(3000, rng)
    d = d[d.position != "Goalkeeper"]
    d = pd.concat([d, _synthetic(40, rng).assign(position="Goalkeeper", stratum="train")])
    spec = I.fit_spec(d, levels=[0.8])
    assert spec["strata"]["train"]["layout"] == "position_age"
    assert spec["strata"]["low_minutes"]["layout"] == "age"           # ~150 per position: pooled
    assert all(b["n"] >= I.MIN_GROUP for b in spec["strata"]["low_minutes"]["bins"])
    for st in spec["strata"].values():
        for cell in st["positions"].values():
            assert cell["n"] >= I.MIN_GROUP
            assert all(b["n"] >= I.MIN_GROUP for b in cell["bins"])
            assert len(cell["bins"]) <= 4
    assert "Goalkeeper" not in spec["strata"]["train"]["positions"]       # only 40 residuals
    _, _, group = I.lookup(spec, "Goalkeeper", age=25, level=0.8)
    assert group == "train"                                                # stratum fallback
    _, _, group = I.lookup(spec, "Attack", age=None, level=0.8)
    assert group == "train|Attack"                                         # no age -> position
    _, _, group = I.lookup(spec, "Attack", age=19, low_minutes=True, level=0.8)
    assert group.startswith("low_minutes|age")


def test_interval_is_asymmetric_in_eur():
    spec = I.fit_spec(_synthetic(3000, np.random.default_rng(3)), levels=[0.8])
    iv = I.interval_from_spec(spec, 10e6, "Attack", age=27)
    assert 0 < iv["low_eur"] < 10e6 < iv["high_eur"]
    assert iv["high_eur"] - 10e6 > 10e6 - iv["low_eur"]     # multiplicative error: longer upper tail
    assert iv["level"] == 0.8


# ------------------------------------------------------------------ real artifacts
BUILT = I.INTERVALS_JSON.exists() and I.INTERVALS_PARQUET.exists() and C.PREDICTIONS_PATH.exists()
real = pytest.mark.skipif(not BUILT, reason="run `python -m ml.intervals` first")


@pytest.fixture(scope="module")
def spec() -> dict:
    return I.load_spec()


@real
def test_intervals_not_stale(spec):
    preds = pd.read_parquet(C.PREDICTIONS_PATH)
    assert spec["predictions_fingerprint"] == I.fingerprint(preds), \
        "intervals.json is stale (model retrained) - run `python -m ml.intervals`"
    iv = pd.read_parquet(I.INTERVALS_PARQUET)
    merged = iv.merge(preds[["player_id", "predicted_value_eur"]], on="player_id", suffixes=("", "_p"))
    assert len(merged) == len(preds)
    assert np.allclose(merged.predicted_value_eur, merged.predicted_value_eur_p, rtol=1e-5)


@real
def test_nested_cv_coverage_close_to_nominal(spec):
    for variant in ("full", "stats_only"):
        val = spec["variants"][variant]["validation"]
        assert abs(val["0.8"]["coverage"] - 0.8) < 0.03, variant
        assert abs(val["0.9"]["coverage"] - 0.9) < 0.03, variant
        for st in val["0.8"]["by_stratum"].values():
            assert abs(st["coverage"] - 0.8) < 0.04
        # equal tails: about 10 % of the players below and 10 % above the range
        assert abs(val["0.8"]["below_low"] - 0.1) < 0.03 and abs(val["0.8"]["above_high"] - 0.1) < 0.03


@real
def test_stats_only_intervals_are_wider(spec):
    w = {v: spec["variants"][v]["validation"]["0.8"]["median_relative_width"] for v in ("full", "stats_only")}
    assert w["stats_only"] > w["full"] > 0


@real
def test_parquet_bounds_bracket_prediction(spec):
    iv = pd.read_parquet(I.INTERVALS_PARQUET)
    assert set(["player_id", "pred_low_eur", "pred_high_eur", "level"]) <= set(iv.columns)
    assert (iv.level == 0.8).all()
    assert (iv.pred_low_eur >= 0).all() and (iv.pred_low_eur < iv.pred_high_eur).all()
    assert ((iv.pred_low_eur <= iv.predicted_value_eur) & (iv.predicted_value_eur <= iv.pred_high_eur)).all()
    # the 90 % range contains the 80 % range
    assert (iv.pred_low_90_eur <= iv.pred_low_eur + 1e-6).all()
    assert (iv.pred_high_90_eur >= iv.pred_high_eur - 1e-6).all()


@real
def test_inference_interval_helpers():
    from ml.inference import ValuationModel, interval

    full = ValuationModel(C.ARTIFACTS_DIR, variant="full")
    iv = full.interval(10e6, "Midfield", age=25, minutes=2000)
    assert iv["low_eur"] < 10e6 < iv["high_eur"] and iv["level"] == 0.8
    low_min = full.interval(10e6, "Midfield", age=25, minutes=120)
    assert low_min["group"].startswith("low_minutes")
    assert low_min["high_eur"] - low_min["low_eur"] > iv["high_eur"] - iv["low_eur"]
    assert full.interval(10e6, "Midfield", age=25, minutes=2000, level=0.9)["low_eur"] < iv["low_eur"]
    assert interval(10e6, "Midfield", "full", age=25, minutes=2000) == iv
    calc = ValuationModel(C.ARTIFACTS_DIR, variant="stats_only")
    wide = calc.interval(10e6, "Midfield", age=25, minutes=2000)
    assert wide["high_eur"] - wide["low_eur"] > iv["high_eur"] - iv["low_eur"]
    df = pd.read_parquet(C.PLAYERS_FEATURES_PATH).head(5)
    out = full.predict_interval(df)
    assert (out.low_eur <= out.predicted_value_eur).all() and (out.predicted_value_eur <= out.high_eur).all()
