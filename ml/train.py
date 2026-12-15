"""
Model training & evaluation.

For both feature variants ("full" = with valuation history, "stats_only" = without)
three regressors are trained on z = log1p(market value):
    LinearRegression (baseline) · RandomForest · XGBoost
and evaluated with three protocols:
    random_split  80/20 hold-out on the latest-season dataset
    cv5           5-fold cross-validation on the latest-season dataset (mean ± std)
    temporal      train on all season snapshots <= S-1, test on season S (latest)
Metrics: MAE, RMSE, R² on the EUR scale and R² on the log scale; per-position and
per-league MAE for the random split.

The best model (highest mean CV R² on the log scale, "full" variant) is refitted on
all training rows and saved as a full sklearn Pipeline.  App predictions for players in
the training set are OUT-OF-FOLD (5-fold), so under/overvalued labels are not simply
memorised training targets.  The 5 fold models are saved too (model_<variant>_folds.joblib)
so that SHAP explanations of training players match their listed out-of-fold prediction.

Hyperparameters: tuned values from ml/artifacts/best_params.json (written by ml/tune.py,
Optuna) are used when that file exists; otherwise the hand-picked DEFAULT_PARAMS of
ml/features.py.  `--default-params` ignores the tuned file.

Run:  python -m ml.train        (after python -m ml.etl; optionally python -m ml.tune first)
"""
from __future__ import annotations

import argparse
import json
import logging
import time

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import KFold, train_test_split

from ml import config as C
from ml.features import DEFAULT_PARAMS, build_pipeline, engineered_numeric, transformed_to_feature

log = logging.getLogger("train")
MODELS = ["linear", "random_forest", "xgboost"]
MODEL_TITLES = {"linear": "LinearRegression", "random_forest": "RandomForest", "xgboost": "XGBoost"}
BEST_PARAMS_PATH = C.ARTIFACTS_DIR / "best_params.json"


def load_hyperparameters(use_tuned: bool = True) -> dict:
    """{model: {variant: params}} — tuned params from best_params.json where available,
    else DEFAULT_PARAMS (identical for both variants)."""
    hp = {m: {v: dict(DEFAULT_PARAMS[m]) for v in C.VARIANTS} for m in MODELS}
    if use_tuned and BEST_PARAMS_PATH.exists():
        tuned = json.loads(BEST_PARAMS_PATH.read_text(encoding="utf-8"))
        for m in MODELS:
            for v in C.VARIANTS:
                st = tuned.get("studies", {}).get(m, {}).get(v, {})
                p = st.get("best_params")
                if p and st.get("applied", True):     # applied=false: study kept for the record only
                    hp[m][v] = {**DEFAULT_PARAMS[m], **p}
    return hp


# ---------------------------------------------------------------------------
def metrics(y_true_eur, y_pred_eur) -> dict:
    y_true_eur, y_pred_eur = np.asarray(y_true_eur, float), np.asarray(y_pred_eur, float)
    return {
        "mae_eur": float(mean_absolute_error(y_true_eur, y_pred_eur)),
        "rmse_eur": float(np.sqrt(mean_squared_error(y_true_eur, y_pred_eur))),
        "r2_eur": float(r2_score(y_true_eur, y_pred_eur)),
        "r2_log": float(r2_score(np.log1p(y_true_eur), np.log1p(np.clip(y_pred_eur, 0, None)))),
        "median_ape_pct": float(np.median(np.abs(y_pred_eur - y_true_eur) / y_true_eur) * 100),
        "n": int(len(y_true_eur)),
    }


def group_mae(df: pd.DataFrame, y_true, y_pred, col: str) -> dict:
    t = pd.DataFrame({"g": df[col].values, "err": np.abs(np.asarray(y_true) - np.asarray(y_pred))})
    return {str(k): {"mae_eur": float(v.err.mean()), "n": int(len(v))} for k, v in t.groupby("g")}


def fit_predict(model: str, variant: str, lmap: dict, X_tr, y_tr, X_te, params: dict | None = None) -> np.ndarray:
    pipe = build_pipeline(model, variant, lmap, params).fit(X_tr, np.log1p(y_tr))
    return np.expm1(pipe.predict(X_te)).clip(min=0)


def load_league_map() -> dict:
    lm = json.loads((C.ARTIFACTS_DIR / "league_strength.json").read_text(encoding="utf-8"))
    return {k: v["league_strength"] for k, v in lm.items()}


# ---------------------------------------------------------------------------
def splits(train: pd.DataFrame, panel: pd.DataFrame, max_season: int) -> dict:
    """The three validation schemes (identical in ml.train and ml.tune)."""
    idx_tr, idx_te = train_test_split(np.arange(len(train)), test_size=0.2, random_state=C.RANDOM_STATE)
    kf = KFold(n_splits=5, shuffle=True, random_state=C.RANDOM_STATE)
    # temporal split: snapshots of earlier seasons vs. latest season (>= 300 minutes)
    pan = panel[panel.minutes >= C.MIN_MINUTES_TRAIN]
    return {"idx_tr": idx_tr, "idx_te": idx_te, "cv": list(kf.split(train)),
            "tmp_tr": pan[pan.season <= max_season - 1], "tmp_te": pan[pan.season == max_season]}


def evaluate_model(model: str, variant: str, params: dict | None, train: pd.DataFrame, sp: dict,
                   lmap: dict, max_season: int) -> dict:
    """random 80/20 split, 5-fold CV and temporal split for one model + variant."""
    y = train[C.TARGET].values
    idx_tr, idx_te, tmp_tr, tmp_te = sp["idx_tr"], sp["idx_te"], sp["tmp_tr"], sp["tmp_te"]
    t0 = time.time()
    r: dict = {}
    # --- random 80/20 split
    p = fit_predict(model, variant, lmap, train.iloc[idx_tr], y[idx_tr], train.iloc[idx_te], params)
    te = train.iloc[idx_te]
    r["random_split"] = metrics(y[idx_te], p)
    r["random_split"]["by_position"] = group_mae(te, y[idx_te], p, "position")
    r["random_split"]["by_league"] = group_mae(te, y[idx_te], p, "league_name")
    # --- 5-fold CV
    folds = []
    for f_tr, f_te in sp["cv"]:
        pf = fit_predict(model, variant, lmap, train.iloc[f_tr], y[f_tr], train.iloc[f_te], params)
        folds.append(metrics(y[f_te], pf))
    r["cv5"] = {k: {"mean": float(np.mean([f[k] for f in folds])),
                    "std": float(np.std([f[k] for f in folds]))}
                for k in ["r2_log", "r2_eur", "mae_eur", "rmse_eur", "median_ape_pct"]}
    # --- temporal split
    pt = fit_predict(model, variant, lmap, tmp_tr, tmp_tr[C.TARGET].values, tmp_te, params)
    r["temporal"] = metrics(tmp_te[C.TARGET].values, pt)
    r["temporal"].update(train_seasons=[int(tmp_tr.season.min()), int(tmp_tr.season.max())],
                         test_season=int(max_season), n_train=int(len(tmp_tr)))
    r["fit_seconds_total"] = round(time.time() - t0, 1)
    log.info("%-10s %-13s random R2log=%.3f R2=%.3f MAE=%.0f | cv R2log=%.3f±%.3f | temporal R2log=%.3f (%.0fs)",
             variant, model, r["random_split"]["r2_log"], r["random_split"]["r2_eur"],
             r["random_split"]["mae_eur"], r["cv5"]["r2_log"]["mean"], r["cv5"]["r2_log"]["std"],
             r["temporal"]["r2_log"], r["fit_seconds_total"])
    return r


def evaluate_all(train: pd.DataFrame, panel: pd.DataFrame, lmap: dict, max_season: int,
                 hp: dict | None = None) -> dict:
    hp = hp or load_hyperparameters(use_tuned=False)
    sp = splits(train, panel, max_season)
    results: dict = {}
    for variant in C.VARIANTS:
        results[variant] = {model: evaluate_model(model, variant, hp[model][variant], train, sp, lmap, max_season)
                            for model in MODELS}

    # naive reference: "the value stays what it was >= 6 months ago" (random-split test rows)
    te = train.iloc[sp["idx_te"]]
    has_prev = te.prev_value_eur.notna().values
    results["naive_prev_value"] = {
        "random_split": metrics(te[C.TARGET].values[has_prev], te.prev_value_eur.values[has_prev]),
        "note": "prediction = previous market value (>= 182 days before snapshot); rows with history only",
    }
    return results


def xgb_importance(pipe) -> dict:
    """XGBoost gain importance aggregated from transformed columns to engineered features."""
    booster = pipe.named_steps["model"].get_booster()
    names = list(pipe.named_steps["encode"].get_feature_names_out())
    gain = booster.get_score(importance_type="gain")
    agg: dict[str, float] = {}
    for i, n in enumerate(names):
        f = transformed_to_feature(n)
        agg[f] = agg.get(f, 0.0) + gain.get(f"f{i}", gain.get(n, 0.0))
    tot = sum(agg.values()) or 1.0
    return dict(sorted(((k, v / tot) for k, v in agg.items()), key=lambda kv: -kv[1]))


# ---------------------------------------------------------------------------
def run(use_tuned: bool = True) -> dict:
    t_start = time.time()
    C.ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    players = pd.read_parquet(C.PLAYERS_FEATURES_PATH)
    panel = pd.read_parquet(C.PANEL_PATH)
    lmap = load_league_map()
    max_season = int(players.season.max())

    train = players[~players.low_minutes].reset_index(drop=True)
    log.info("training rows (>= %d min): %d of %d app players", C.MIN_MINUTES_TRAIN, len(train), len(players))

    hp = load_hyperparameters(use_tuned)
    tuned_used = use_tuned and BEST_PARAMS_PATH.exists()
    log.info("hyperparameters: %s", "tuned (best_params.json)" if tuned_used else "defaults")
    results = evaluate_all(train, panel, lmap, max_season, hp)

    best = max(MODELS, key=lambda m: results["full"][m]["cv5"]["r2_log"]["mean"])
    log.info("best model (CV R2 log, full variant): %s", best)

    # ---- final models + out-of-fold app predictions ------------------------
    # Training players get OUT-OF-FOLD predictions: the 5 fold models of a KFold are fitted
    # by hand (equivalent to cross_val_predict) and SAVED together with each player's fold,
    # so ml.inference can explain a training player with exactly the fold model that did
    # not see him -> the SHAP explanation sums to the listed (out-of-fold) prediction.
    # Low-minute players (< 300 min) were never trained on and get the full model.
    y_log = np.log1p(train[C.TARGET].values)
    kf = KFold(n_splits=5, shuffle=True, random_state=C.RANDOM_STATE)
    folds = list(kf.split(train))
    fold_by_player = {int(train.player_id.iloc[i]): k for k, (_, te_idx) in enumerate(folds) for i in te_idx}
    preds = players[["player_id", C.TARGET, "low_minutes"]].copy()
    importance = {}
    for variant in C.VARIANTS:
        pipe = build_pipeline(best, variant, lmap, hp[best][variant]).fit(train, y_log)
        joblib.dump(pipe, C.ARTIFACTS_DIR / f"model_{variant}.joblib", compress=3)
        if best != "xgboost":   # SHAP explanations always use the XGBoost pipeline
            joblib.dump(build_pipeline("xgboost", variant, lmap, hp["xgboost"][variant]).fit(train, y_log),
                        C.ARTIFACTS_DIR / f"xgb_{variant}.joblib", compress=3)
        oof = np.empty(len(train))
        fold_pipes = []
        for f_tr, f_te in folds:
            fp = build_pipeline(best, variant, lmap, hp[best][variant]).fit(train.iloc[f_tr], y_log[f_tr])
            oof[f_te] = np.expm1(fp.predict(train.iloc[f_te]))
            fold_pipes.append(fp)
        joblib.dump({"model": best, "pipelines": fold_pipes, "fold_by_player": fold_by_player},
                    C.ARTIFACTS_DIR / f"model_{variant}_folds.joblib", compress=3)
        p_all = np.expm1(pipe.predict(players))             # low-minute players: never trained on
        p_all[~players.low_minutes.values] = oof            # training players: out-of-fold
        col = "predicted_value_eur" if variant == "full" else "predicted_value_stats_only_eur"
        preds[col] = p_all.clip(min=0)
        if best == "xgboost":
            importance[variant] = xgb_importance(pipe)
        results[variant][best]["oof_all_train"] = metrics(train[C.TARGET].values, oof)

    joblib.dump(joblib.load(C.ARTIFACTS_DIR / "model_full.joblib"), C.ARTIFACTS_DIR / "model.joblib", compress=3)

    preds["prediction_type"] = np.where(preds.low_minutes, "model_low_minutes", "out_of_fold")
    preds["diff_pct"] = (preds.predicted_value_eur - preds[C.TARGET]) / preds[C.TARGET] * 100
    th = C.STATUS_THRESHOLD_PCT
    preds["status"] = np.select([preds.diff_pct > th, preds.diff_pct < -th],
                                ["undervalued", "overvalued"], "fair")
    preds = preds[["player_id", "predicted_value_eur", "diff_pct", "status",
                   "predicted_value_stats_only_eur", "prediction_type", "low_minutes"]]
    preds.to_parquet(C.PREDICTIONS_PATH, index=False)

    # background sample for SHAP plots
    joblib.dump(train.sample(min(500, len(train)), random_state=C.RANDOM_STATE),
                C.ARTIFACTS_DIR / "shap_background.joblib", compress=3)

    # ---- metadata ---------------------------------------------------------
    feature_list = {
        "target": "log1p(market_value_eur); predictions = expm1(model output)",
        "best_model": best,
        "variants": {
            v: {"raw_inputs": C.VARIANTS[v] + C.CATEGORICAL_INPUTS + ["league_id"],
                "engineered_numeric": engineered_numeric(v),
                "categorical": C.CATEGORICAL_INPUTS,
                "transformed": list(joblib.load(C.ARTIFACTS_DIR / f"model_{v}.joblib")
                                    .named_steps["encode"].get_feature_names_out())}
            for v in C.VARIANTS},
        "required_inputs": C.REQUIRED_INPUTS,
        # observed range of numeric inputs in the final training set; the calculator only
        # accepts league_strength inside it (tree models cannot extrapolate beyond it)
        "training_ranges": {c: [float(train[c].min()), float(train[c].max())]
                            for c in ["league_strength", "age", "minutes"]},
        "positions": C.POSITIONS,
        "labels_ka": C.FEATURE_LABELS_KA,
    }
    (C.ARTIFACTS_DIR / "feature_list.json").write_text(json.dumps(feature_list, indent=2, ensure_ascii=False), encoding="utf-8")

    bf = results["full"][best]
    out = {
        "summary": {
            "model": best, "model_title": MODEL_TITLES[best], "variant": "full",
            "r2": bf["random_split"]["r2_eur"], "r2_log": bf["random_split"]["r2_log"],
            "mae_eur": bf["random_split"]["mae_eur"], "rmse_eur": bf["random_split"]["rmse_eur"],
            "cv_r2_log_mean": bf["cv5"]["r2_log"]["mean"], "cv_r2_log_std": bf["cv5"]["r2_log"]["std"],
            "temporal_r2_log": bf["temporal"]["r2_log"],
            "stats_only_r2_log": results["stats_only"][best]["random_split"]["r2_log"],
            "n_train": int(len(train)), "n_players": int(len(players)),
            "status_counts": preds.status.value_counts().to_dict(),
        },
        "best_model": best,
        "selection_rule": "highest mean 5-fold CV R² (log scale), full variant",
        "hyperparameters": {"source": "best_params.json (ml/tune.py, Optuna)" if tuned_used else "defaults",
                            "params": hp},
        "dataset": {"n_train": int(len(train)), "n_players_app": int(len(players)),
                    "min_minutes": C.MIN_MINUTES_TRAIN, "latest_season": max_season},
        "results": results,
        "feature_importance_gain": importance,
        "train_seconds": round(time.time() - t_start, 1),
    }
    (C.ARTIFACTS_DIR / "metrics.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    log.info("training finished in %.0fs", time.time() - t_start)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--default-params", action="store_true",
                    help="ignore ml/artifacts/best_params.json and use the hand-picked defaults")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    run(use_tuned=not args.default_params)
