"""Tests for hyperparameter handling (ml.features.make_model, ml.train.load_hyperparameters)
and for the consistency of the tuned artifacts (ml/tune.py -> best_params.json -> ml.train)."""
from __future__ import annotations

import json

import joblib
import pytest

from ml import config as C
from ml import train as T
from ml.features import DEFAULT_PARAMS, make_model


def test_make_model_defaults_and_override():
    m = make_model("xgboost")
    assert m.get_params()["n_estimators"] == DEFAULT_PARAMS["xgboost"]["n_estimators"]
    m = make_model("xgboost", {"max_depth": 4, "gamma": 0.01})
    p = m.get_params()
    assert p["max_depth"] == 4 and p["gamma"] == 0.01
    assert p["learning_rate"] == DEFAULT_PARAMS["xgboost"]["learning_rate"]   # untouched default
    assert p["n_jobs"] == C.N_JOBS and p["random_state"] == C.RANDOM_STATE
    rf = make_model("random_forest", {"min_samples_leaf": 5}).get_params()
    assert rf["min_samples_leaf"] == 5 and rf["n_estimators"] == DEFAULT_PARAMS["random_forest"]["n_estimators"]
    with pytest.raises(ValueError):
        make_model("svm")


def test_hyperparameters_fallback_and_merge(tmp_path, monkeypatch):
    monkeypatch.setattr(T, "BEST_PARAMS_PATH", tmp_path / "missing.json")
    hp = T.load_hyperparameters()
    assert hp["xgboost"]["full"] == DEFAULT_PARAMS["xgboost"]          # no file -> defaults
    f = tmp_path / "best_params.json"
    f.write_text(json.dumps({"studies": {"xgboost": {"stats_only": {"best_params": {"max_depth": 4}}}}}))
    monkeypatch.setattr(T, "BEST_PARAMS_PATH", f)
    hp = T.load_hyperparameters()
    assert hp["xgboost"]["stats_only"]["max_depth"] == 4
    assert hp["xgboost"]["stats_only"]["n_estimators"] == DEFAULT_PARAMS["xgboost"]["n_estimators"]
    assert hp["xgboost"]["full"] == DEFAULT_PARAMS["xgboost"]           # variant without a study
    assert T.load_hyperparameters(use_tuned=False)["xgboost"]["stats_only"] == DEFAULT_PARAMS["xgboost"]


BEST = C.ARTIFACTS_DIR / "best_params.json"


@pytest.mark.skipif(not (BEST.exists() and (C.ARTIFACTS_DIR / "model_full.joblib").exists()),
                    reason="tuned artifacts not built (run ml.tune and ml.train)")
@pytest.mark.parametrize("variant", list(C.VARIANTS))
def test_saved_models_use_tuned_params(variant):
    """model_<variant>.joblib and its fold models were trained with best_params.json."""
    best = json.loads(BEST.read_text(encoding="utf-8"))["studies"]
    meta = json.loads((C.ARTIFACTS_DIR / "metrics.json").read_text(encoding="utf-8"))
    model = meta["best_model"]
    if model not in best:
        pytest.skip(f"winner {model} was not tuned")
    if variant not in best[model] or not best[model][variant].get("applied", True):
        pytest.skip(f"{model}/{variant}: tuned params not applied (defaults used)")
    want = best[model][variant]["best_params"]
    pipes = [joblib.load(C.ARTIFACTS_DIR / f"model_{variant}.joblib")]
    pipes += joblib.load(C.ARTIFACTS_DIR / f"model_{variant}_folds.joblib")["pipelines"]
    for pipe in pipes:
        got = pipe.named_steps["model"].get_params()
        for k, v in want.items():
            assert got[k] == pytest.approx(v) if isinstance(v, float) else got[k] == v, k
    assert meta["hyperparameters"]["params"][model][variant] == {**DEFAULT_PARAMS[model], **want}


@pytest.mark.skipif(not BEST.exists(), reason="ml.tune not run")
def test_tuning_summary_is_complete():
    s = json.loads(BEST.read_text(encoding="utf-8"))
    for model in ["xgboost", "random_forest"]:
        for variant in C.VARIANTS:
            st = s["studies"][model].get(variant)
            if st is None:      # study not run (search stopped early) -> ml.train uses defaults
                continue
            assert st["best_cv_r2_log"] >= st["default_cv_r2_log"]       # defaults are trial 0
            assert st["n_trials"] >= 2 and st["default_params"] == DEFAULT_PARAMS[model]
    # the 20 % hold-out was never used for tuning
    assert s["data"]["rows"] < s["data"]["of_training_rows"]
