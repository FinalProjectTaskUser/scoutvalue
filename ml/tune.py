"""
Hyperparameter optimisation (Optuna, TPE sampler) for XGBoost and RandomForest.

Objective: mean 5-fold CV R² on the log scale (z = log1p(market value)).

No test leakage: the search runs ONLY on the 80 % training part of the random 80/20
split that ml.train uses (same split, same seed).  Inside it, the folds are a
KFold(5, shuffle=True, random_state=RANDOM_STATE) — the same CV scheme as ml.train.
The 20 % hold-out is never seen during the search, so its metrics are an honest
before/after comparison.  (The 5-fold CV and the temporal test set of ml.train share
rows with the tuning data, so tuned numbers there are slightly optimistic.)

* Searches for both feature variants ("full" and "stats_only").
* The hand-picked defaults are enqueued as trial 0, so every study also reports the
  default-params CV score on exactly the same folds.
* Unpromising trials are pruned (MedianPruner on the running mean over folds).
* Preprocessing (features -> impute -> encode) does not depend on the hyperparameters,
  so it is fitted once per fold and cached; only the regressor is refitted per trial.

Outputs:
    ml/artifacts/best_params.json     best params + study summary (+ default vs tuned XGBoost
                                      on the three validation schemes of ml.train)
    ml/artifacts/optuna_trials.csv    every trial (for the figure / the report)
    reports/figures/optuna_history.png

Run:  python -m ml.tune     (~20 min on 2 cores; then python -m ml.train, python -m ml.figures)
      python -m ml.tune --plot-only     (redraw the figure from the saved files)
"""
from __future__ import annotations

import argparse
import json
import logging
import time
from datetime import datetime, timezone

import numpy as np
import optuna
import pandas as pd
from sklearn.metrics import r2_score
from sklearn.model_selection import KFold

from ml import config as C
from ml import train as T
from ml.features import DEFAULT_PARAMS, build_preprocessor, make_model

log = logging.getLogger("tune")
BEST_PARAMS_PATH = T.BEST_PARAMS_PATH
TRIALS_PATH = C.ARTIFACTS_DIR / "optuna_trials.csv"
FIGURE_NAME = "optuna_history.png"
TUNED_MODELS = ["xgboost", "random_forest"]


# ---------------------------------------------------------------------------
# search spaces
# ---------------------------------------------------------------------------
def space_xgboost(trial: optuna.Trial) -> dict:
    # Upper bounds keep the saved models small: the API holds 2 final + 10 fold
    # XGBoost pipelines in a 512 MB container (checked after tuning).
    return {
        "n_estimators": trial.suggest_int("n_estimators", 200, 1500, step=50),
        "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.2, log=True),
        "max_depth": trial.suggest_int("max_depth", 3, 10),
        "min_child_weight": trial.suggest_float("min_child_weight", 1.0, 30.0, log=True),
        "subsample": trial.suggest_float("subsample", 0.5, 1.0),
        "colsample_bytree": trial.suggest_float("colsample_bytree", 0.3, 1.0),
        "reg_alpha": trial.suggest_float("reg_alpha", 1e-3, 10.0, log=True),
        "reg_lambda": trial.suggest_float("reg_lambda", 1e-2, 30.0, log=True),
        "gamma": trial.suggest_float("gamma", 1e-4, 1.0, log=True),
    }


def space_random_forest(trial: optuna.Trial) -> dict:
    return {
        "n_estimators": trial.suggest_int("n_estimators", 150, 450, step=50),
        "min_samples_leaf": trial.suggest_int("min_samples_leaf", 1, 10),
        "max_features": trial.suggest_float("max_features", 0.15, 0.9),
        "max_samples": trial.suggest_float("max_samples", 0.5, 1.0),
    }


SPACES = {"xgboost": space_xgboost, "random_forest": space_random_forest}
# enqueued as trial 0 (only keys that are part of the search space)
DEFAULT_TRIAL = {
    "xgboost": {**DEFAULT_PARAMS["xgboost"], "reg_alpha": 1e-3, "gamma": 1e-4},  # ~ xgboost's 0 / 0
    "random_forest": {**DEFAULT_PARAMS["random_forest"], "max_samples": 1.0},
}


# ---------------------------------------------------------------------------
def load_data():
    players = pd.read_parquet(C.PLAYERS_FEATURES_PATH)
    panel = pd.read_parquet(C.PANEL_PATH)
    lmap = T.load_league_map()
    max_season = int(players.season.max())
    train = players[~players.low_minutes].reset_index(drop=True)
    return train, panel, lmap, max_season


def cached_folds(inner: pd.DataFrame, variant: str, lmap: dict) -> list[tuple]:
    """(X_tr, y_tr, X_va, y_va) per inner CV fold, preprocessing fitted on the fold's train part."""
    y = np.log1p(inner[C.TARGET].values)
    kf = KFold(n_splits=5, shuffle=True, random_state=C.RANDOM_STATE)
    out = []
    for f_tr, f_va in kf.split(inner):
        pre = build_preprocessor(variant, lmap).fit(inner.iloc[f_tr])
        out.append((pre.transform(inner.iloc[f_tr]).to_numpy(np.float32), y[f_tr],
                    pre.transform(inner.iloc[f_va]).to_numpy(np.float32), y[f_va]))
    return out


def make_objective(model: str, folds: list[tuple]):
    def objective(trial: optuna.Trial) -> float:
        params = SPACES[model](trial)
        scores = []
        for k, (X_tr, y_tr, X_va, y_va) in enumerate(folds):
            est = make_model(model, params).fit(X_tr, y_tr)
            scores.append(r2_score(y_va, est.predict(X_va)))
            trial.report(float(np.mean(scores)), k)       # running mean -> pruning
            if trial.should_prune():
                raise optuna.TrialPruned()
        trial.set_user_attr("fold_r2_log", [round(s, 5) for s in scores])
        if model == "xgboost":   # serialized size of the last fold model (memory budget)
            trial.set_user_attr("model_bytes", len(est.get_booster().save_raw("ubj")))
        return float(np.mean(scores))
    return objective


def run_study(model: str, variant: str, folds: list[tuple], n_trials: int, timeout: float) -> optuna.Study:
    sampler = optuna.samplers.TPESampler(seed=C.RANDOM_STATE, multivariate=True, n_startup_trials=10)
    pruner = optuna.pruners.MedianPruner(n_startup_trials=10, n_warmup_steps=1)
    study = optuna.create_study(direction="maximize", sampler=sampler, pruner=pruner,
                                study_name=f"{model}_{variant}")
    study.enqueue_trial(DEFAULT_TRIAL[model])
    t0 = time.time()
    def progress(st: optuna.Study, t: optuna.trial.FrozenTrial) -> None:
        log.info("  %s #%d %-8s value=%s best=%.4f %.1fs", st.study_name, t.number, t.state.name,
                 "—" if t.value is None else f"{t.value:.4f}", st.best_value, t.duration.total_seconds())

    study.optimize(make_objective(model, folds), n_trials=n_trials, timeout=timeout, callbacks=[progress])
    study.set_user_attr("seconds", round(time.time() - t0, 1))
    return study


def summarise(study: optuna.Study, model: str) -> dict:
    trials = study.trials
    complete = [t for t in trials if t.state == optuna.trial.TrialState.COMPLETE]
    default = trials[0]
    try:
        importance = {k: round(float(v), 4) for k, v in optuna.importance.get_param_importances(study).items()}
    except Exception as exc:  # importance needs enough completed trials
        log.warning("param importance failed for %s: %s", study.study_name, exc)
        importance = {}
    best = dict(study.best_params)
    if model == "random_forest" and best.get("max_samples", 1.0) >= 0.999:
        best["max_samples"] = None
    return {
        "best_params": best,
        "best_cv_r2_log": round(study.best_value, 5),
        "best_trial": study.best_trial.number,
        "best_fold_r2_log": study.best_trial.user_attrs.get("fold_r2_log"),
        "default_params": DEFAULT_PARAMS[model],
        "default_cv_r2_log": round(default.value, 5) if default.value is not None else None,
        "default_fold_r2_log": default.user_attrs.get("fold_r2_log"),
        "gain_cv_r2_log": round(study.best_value - (default.value or np.nan), 5),
        "n_trials": len(trials), "n_complete": len(complete),
        "n_pruned": sum(t.state == optuna.trial.TrialState.PRUNED for t in trials),
        "seconds": study.user_attrs.get("seconds"),
        "param_importance": importance,
    }


def trials_frame(study: optuna.Study, model: str, variant: str) -> pd.DataFrame:
    df = study.trials_dataframe(attrs=("number", "value", "state", "duration", "params", "user_attrs"))
    df.insert(0, "variant", variant)
    df.insert(0, "model", model)
    df["duration"] = df["duration"].dt.total_seconds()
    return df


KEYS = ["r2_log", "r2_eur", "mae_eur", "median_ape_pct"]


def _compact(r: dict) -> dict:
    return {"random_split": {k: r["random_split"][k] for k in KEYS},
            "cv5": {k: r["cv5"][k]["mean"] for k in KEYS} | {"r2_log_std": r["cv5"]["r2_log"]["std"]},
            "temporal": {k: r["temporal"][k] for k in KEYS}}


def compare_xgboost(best: dict, train, panel, lmap, max_season) -> dict:
    """Default vs tuned XGBoost on ml.train's three validation schemes."""
    sp = T.splits(train, panel, max_season)
    out = {}
    for variant in C.VARIANTS:
        tuned = {**DEFAULT_PARAMS["xgboost"], **best["xgboost"][variant]["best_params"]}
        out[variant] = {
            "default": _compact(T.evaluate_model("xgboost", variant, DEFAULT_PARAMS["xgboost"],
                                                 train, sp, lmap, max_season)),
            "tuned": _compact(T.evaluate_model("xgboost", variant, tuned, train, sp, lmap, max_season)),
        }
    return out


# ---------------------------------------------------------------------------
# figure
# ---------------------------------------------------------------------------
def plot(summary: dict | None = None, trials: pd.DataFrame | None = None) -> None:
    from ml import figures as F      # sets the Agg backend + shared style
    plt = F.plt
    summary = summary or json.loads(BEST_PARAMS_PATH.read_text(encoding="utf-8"))
    trials = trials if trials is not None else pd.read_csv(TRIALS_PATH)
    assert F.check_font(), "font lacks Georgian glyphs"
    fig, axes = plt.subplots(2, 2, figsize=(12, 8.2), gridspec_kw={"height_ratios": [1.15, 1]})
    for col, variant in enumerate(C.VARIANTS):
        s = summary["studies"]["xgboost"][variant]
        t = trials[(trials.model == "xgboost") & (trials.variant == variant)].sort_values("number")
        done = t[t.state == "COMPLETE"]
        ax = axes[0, col]
        best_so_far = done.value.cummax()
        lo = min(s["default_cv_r2_log"], float(done.value.quantile(0.25))) - 0.002
        hi = s["best_cv_r2_log"] + 0.002
        shown = done[done.value >= lo]
        ax.scatter(shown.number, shown.value, s=22, color=F.AQUA, alpha=0.75, zorder=3,
                   label=f"ცდა / trial (დასრულებული {len(done)})")
        ax.step(done.number, best_so_far, where="post", color=F.INK, lw=1.6, zorder=4,
                label="საუკეთესო ჯერჯერობით / best so far")
        ax.axhline(s["default_cv_r2_log"], color=F.ORANGE, ls="--", lw=1.4, zorder=2,
                   label=f"საწყისი პარამეტრები / defaults ({s['default_cv_r2_log']:.4f})")
        n_out = int((done.value < lo).sum())
        ax.set_ylim(lo, hi)
        ax.set_title(f"XGBoost · {F.VARIANT_KA[variant]}\n"
                     f"CV R² (log): {s['default_cv_r2_log']:.4f} → {s['best_cv_r2_log']:.4f} "
                     f"({s['gain_cv_r2_log']:+.4f})", loc="left")
        ax.xaxis.set_major_locator(F.mticker.MaxNLocator(integer=True))
        ax.set_xlabel("ცდის ნომერი / trial number")
        ax.set_ylabel("საშუალო 5-fold CV R² (log)")
        note = f"შეწყვეტილი (pruned): {s['n_pruned']}"
        if n_out:
            note += f" · {n_out} ცდა ქვემოთ, გრაფიკს გარეთ"
        ax.text(0.99, 0.03, note, transform=ax.transAxes, ha="right", va="bottom", fontsize=8.5, color=F.INK2)
        ax.legend(loc="lower right", bbox_to_anchor=(1.0, 0.09), fontsize=8.5, frameon=False)

        ax = axes[1, col]
        imp = pd.Series(s["param_importance"]).sort_values()
        ax.barh(imp.index, imp.values, color=F.BLUE, height=0.6)
        for y, v in enumerate(imp.values):
            ax.text(v + 0.005, y, f"{v:.2f}", va="center", fontsize=8.5, color=F.INK2)
        ax.set_xlim(0, max(imp.max() * 1.18, 0.1))
        ax.set_title("ჰიპერპარამეტრების მნიშვნელობა / importance (PED-ANOVA)", loc="left", fontsize=11)
        ax.grid(axis="y", visible=False)
    fig.suptitle("Optuna TPE ოპტიმიზაცია — XGBoost (მხოლოდ 80 % სასწავლო ნაწილზე)", x=0.01, ha="left",
                 fontsize=13, fontweight="bold")
    fig.tight_layout()
    F.save(fig, FIGURE_NAME)


# ---------------------------------------------------------------------------
def run(xgb_trials: int, xgb_timeout: float, rf_trials: int, rf_timeout: float, compare: bool = True) -> dict:
    t_start = time.time()
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    train, panel, lmap, max_season = load_data()
    sp = T.splits(train, panel, max_season)
    inner = train.iloc[sp["idx_tr"]].reset_index(drop=True)      # 80 % part only
    log.info("tuning on %d of %d training players (20 %% hold-out untouched)", len(inner), len(train))

    studies: dict = {m: {} for m in TUNED_MODELS}
    frames = []
    for variant in C.VARIANTS:
        folds = cached_folds(inner, variant, lmap)
        for model in TUNED_MODELS:
            n, to = (xgb_trials, xgb_timeout) if model == "xgboost" else (rf_trials, rf_timeout)
            study = run_study(model, variant, folds, n, to)
            studies[model][variant] = summarise(study, model)
            frames.append(trials_frame(study, model, variant))
            s = studies[model][variant]
            log.info("%-13s %-10s default CV R2log=%.4f  best=%.4f (%+.4f)  trials=%d (pruned %d)  %.0fs",
                     model, variant, s["default_cv_r2_log"], s["best_cv_r2_log"], s["gain_cv_r2_log"],
                     s["n_trials"], s["n_pruned"], s["seconds"])
    trials = pd.concat(frames, ignore_index=True)
    trials.to_csv(TRIALS_PATH, index=False)

    out = {
        "created_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "optuna_version": optuna.__version__,
        "objective": "mean 5-fold CV R² of log1p(market value)",
        "data": {"rows": int(len(inner)), "of_training_rows": int(len(train)),
                 "note": f"80 % part of ml.train's random 80/20 split (random_state={C.RANDOM_STATE}); the "
                         f"20 % hold-out is never used for tuning. Inner CV: KFold(5, shuffle=True, "
                         f"random_state={C.RANDOM_STATE})."},
        "sampler": "TPESampler(multivariate=True, seed=%d, n_startup_trials=10); trial 0 = defaults" % C.RANDOM_STATE,
        "pruner": "MedianPruner(n_startup_trials=10, n_warmup_steps=1) on the running fold mean",
        "budget": {"xgboost": {"n_trials": xgb_trials, "timeout_s": xgb_timeout},
                   "random_forest": {"n_trials": rf_trials, "timeout_s": rf_timeout}},
        "studies": studies,
    }
    tuning_seconds = round(time.time() - t_start, 1)
    if compare:
        out["comparison_xgboost"] = compare_xgboost(studies, train, panel, lmap, max_season)
    out["seconds"] = {"tuning": tuning_seconds, "total": round(time.time() - t_start, 1)}
    BEST_PARAMS_PATH.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    log.info("saved %s (%.0fs)", BEST_PARAMS_PATH, time.time() - t_start)
    plot(out, trials)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Optuna hyperparameter search for ScoutValue")
    ap.add_argument("--xgb-trials", type=int, default=60)
    ap.add_argument("--xgb-timeout", type=float, default=450, help="seconds per XGBoost study")
    ap.add_argument("--rf-trials", type=int, default=20)
    ap.add_argument("--rf-timeout", type=float, default=150, help="seconds per RandomForest study")
    ap.add_argument("--no-compare", action="store_true", help="skip the default-vs-tuned evaluation")
    ap.add_argument("--plot-only", action="store_true", help="only redraw reports/figures/optuna_history.png")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    if a.plot_only:
        plot()
    else:
        run(a.xgb_trials, a.xgb_timeout, a.rf_trials, a.rf_timeout, compare=not a.no_compare)
