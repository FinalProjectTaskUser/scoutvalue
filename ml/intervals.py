"""
Prediction intervals ("სანდოობის დიაპაზონი") for every valuation — a POST-TRAINING step.

    python -m ml.intervals                 # after every `python -m ml.train` (~1-2 min)
    python -m ml.intervals --no-temporal   # skip the temporal check (~5 s)

Method: Mondrian split-conformal prediction on OUT-OF-FOLD residuals (CV+-style).
------------------------------------------------------------------------------
* ml/train.py lists an out-of-fold (OOF) prediction for every training player (>= 300
  minutes): it comes from the CV fold model that did not see him.  The log residual
  r = log1p(actual) - log1p(predicted) of an OOF prediction is therefore an honest
  out-of-sample error, exactly what split-conformal calibration needs.
* For a nominal level 1-a the interval is  [expm1(z + q_lo), expm1(z + q_hi)],  z = log1p(pred),
  with q_lo / q_hi the finite-sample conformal quantiles of the signed residuals
  (ranks floor((n+1)·a/2) and ceil((n+1)·(1-a/2)): equal tails, a/2 below and a/2 above).
  It is symmetric in log space around the residual distribution and asymmetric in EUR
  (e.g. -30 % / +45 %), which is what a multiplicative error looks like.
* Mondrian (group-conditional) conformal: the quantiles are computed separately per group
  so that coverage holds inside every group, not only on average.  Groups:
      stratum (training player | low-minutes player)  x  position  x  age band,
  where the age bands are within-position age quantiles (as many as keep >= MIN_GROUP=150
  residuals per band, at most 4; goalkeepers get 2).  In the low-minute stratum the
  positions are too small for that (~300 players each), so there positions are pooled
  and the stratum is split by age alone (4 bands).  Lookups fall back group -> position
  -> stratum -> global.  The age bands were chosen over the obvious "position x predicted-
  value tercile" taxonomy because the error spread depends on age far more than on value
  (young players' prices are most uncertain); the nested CV below shows that the value-
  tercile taxonomy under-covers players <= 21 (~72 % instead of 80 %).  All three
  taxonomies (position only, position x value tercile, position x age band) are evaluated and stored in intervals.json ("taxonomy_comparison").
* Low-minute players (< 300 min) were never trained on; their listed value comes from the
  final model, so their residuals are also out-of-sample.  Their errors are much larger
  and biased (the model over-values them), so they form a separate stratum calibrated on
  their own residuals - calibrating them with the training players' residuals would cover
  only about half of them.
* Variants: "full" (players in the DB, predictions.parquet:predicted_value_eur) and
  "stats_only" (the /predict calculator, predicted_value_stats_only_eur, which is OOF too).

Validation (stored in intervals.json, printed to the log):
* nested CV - quantiles fitted on 4 folds of the residuals, coverage measured on the 5th
  (training players use the same KFold as ml/train.py; low-minute players their own KFold);
  coverage overall, per stratum / position / age band / value tercile, plus the median
  relative width (high - low) / prediction.
* temporal - the whole procedure one season back: the final model's hyperparameters
  (sklearn.clone of model_<variant>.joblib) are fitted on season S-1 (5-fold OOF ->
  conformal quantiles, then a final fit), and the intervals are checked on season S.

Outputs
* ml/artifacts/intervals.json         quantiles per group, method, levels, validation
* data/processed/intervals.parquet    player_id, predicted_value_eur, pred_low_eur,
                                      pred_high_eur, level, pred_low_90_eur,
                                      pred_high_90_eur, interval_group   (variant "full")
predictions.parquet is never modified.  Both outputs carry a fingerprint of the
predictions they were computed for, so a stale file is detected (ml/tests, load_db.py).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import time
from pathlib import Path

import numpy as np
import pandas as pd

from ml import config as C

log = logging.getLogger("ml.intervals")

LEVELS = (0.8, 0.9)
DEFAULT_LEVEL = 0.8
MIN_GROUP = 150            # minimum residuals per Mondrian group
N_FOLDS = 5
TAXONOMY = "position_age"  # chosen taxonomy (see module docstring)
TAXONOMIES = {             # name -> (bin feature, max bins per position)
    "position": (None, 0),
    "position_value": ("log_pred", 3),
    "position_age": ("age", 4),
}
PRED_COL = {"full": "predicted_value_eur", "stats_only": "predicted_value_stats_only_eur"}
REPORT_AGE_BANDS = [21.5, 24.5, 28.5]            # <=21, 22-24, 25-28, 29+ (reporting only)
REPORT_AGE_LABELS = ["<=21", "22-24", "25-28", "29+"]

INTERVALS_JSON = C.ARTIFACTS_DIR / "intervals.json"
INTERVALS_PARQUET = C.PROCESSED_DIR / "intervals.parquet"


# --------------------------------------------------------------------------- core
def conformal_bounds(residuals, level: float) -> tuple[float, float]:
    """Equal-tailed split-conformal quantiles (finite-sample corrected) of signed residuals."""
    r = np.sort(np.asarray(residuals, dtype=float))
    n = len(r)
    if n == 0:
        raise ValueError("no residuals")
    a = 1.0 - level
    k_lo = int(np.floor((n + 1) * a / 2 + 1e-9))        # 1e-9: 1-0.8 is 0.19999… in floats
    k_hi = int(np.ceil((n + 1) * (1 - a / 2) - 1e-9))
    lo = r[k_lo - 1] if k_lo >= 1 else -np.inf
    hi = r[k_hi - 1] if k_hi <= n else np.inf
    return float(lo), float(hi)


def _cell(residuals, levels) -> dict:
    return {"n": int(len(residuals)),
            "q": {_lk(lv): list(conformal_bounds(residuals, lv)) for lv in levels}}


def _lk(level: float) -> str:
    return f"{float(level):.2f}".rstrip("0").rstrip(".") if level != 1 else "1"


def _binned(df: pd.DataFrame, feature: str, max_bins: int, min_group: int, levels) -> dict:
    """Quantile bins of `feature` with >= min_group residuals each: {"edges", "bins"}."""
    x = df[feature].astype(float)
    ok = x.notna()
    n_bins = min(max_bins, int(ok.sum()) // min_group)
    while n_bins >= 2:
        edges = np.unique(np.quantile(x[ok], np.arange(1, n_bins) / n_bins))
        idx = np.searchsorted(edges, x[ok].values, side="right")
        sizes = np.bincount(idx, minlength=len(edges) + 1)
        if sizes.min() >= min_group:
            res = df.resid[ok].values
            return {"edges": [float(e) for e in edges],
                    "bins": [_cell(res[idx == b], levels) for b in range(len(edges) + 1)]}
        n_bins -= 1
    return {"edges": [], "bins": []}


def fit_spec(df: pd.DataFrame, levels=LEVELS, taxonomy: str = TAXONOMY,
             min_group: int = MIN_GROUP) -> dict:
    """Fit the Mondrian quantiles.  df: columns stratum, position, age, log_pred, resid.

    Layout per stratum: position x bins of the taxonomy's feature (within-position quantiles).
    If the positions of a stratum are too small for >= 3 age bands each (the low-minute
    stratum: ~300 players per position), the positions are pooled and the stratum is split
    by age alone - age drives the error spread far more than position does.
    """
    feature, max_bins = TAXONOMIES[taxonomy]
    spec = {"taxonomy": taxonomy, "bin_feature": feature, "min_group": min_group,
            "levels": [float(lv) for lv in levels], "global": _cell(df.resid, levels), "strata": {}}
    for stratum, sdf in df.groupby("stratum"):
        if len(sdf) < min_group:
            continue                       # -> global fallback
        st = {**_cell(sdf.resid, levels), "layout": "position", "positions": {}, "edges": [], "bins": []}
        pooled = feature == "age" and np.median(sdf.position.value_counts()) // min_group < 3
        if pooled:
            st.update(layout="age", **_binned(sdf, feature, max_bins, min_group, levels))
        else:
            for pos, pdf in sdf.groupby("position"):
                if len(pdf) < min_group:
                    continue               # -> stratum fallback
                cell = {**_cell(pdf.resid, levels), "edges": [], "bins": []}
                if feature is not None:
                    cell.update(_binned(pdf, feature, max_bins, min_group, levels))
                st["positions"][pos] = cell
            if feature is not None:
                st["layout"] = f"position_{feature}"
        spec["strata"][stratum] = st
    return spec


def lookup(spec: dict, position: str | None, *, low_minutes: bool = False, age: float | None = None,
           log_pred: float | None = None, level: float = DEFAULT_LEVEL) -> tuple[float, float, str]:
    """(q_lo, q_hi, group name) of the most specific group with a fitted quantile."""
    key = _lk(level)
    stratum = "low_minutes" if low_minutes else "train"
    st = spec["strata"].get(stratum)
    if st is None or key not in st["q"]:
        lo, hi = spec["global"]["q"][key]
        return lo, hi, "global"
    x = {"age": age, "log_pred": log_pred}.get(spec.get("bin_feature") or "")
    has_x = x is not None and np.isfinite(x)
    if st.get("layout") == "age":          # pooled positions, age bands only
        if st["bins"] and has_x:
            b = int(np.searchsorted(st["edges"], float(x), side="right"))
            lo, hi = st["bins"][b]["q"][key]
            return lo, hi, f"{stratum}|{spec['bin_feature']}{b}"
        lo, hi = st["q"][key]
        return lo, hi, stratum
    pc = st["positions"].get(position) if position else None
    if pc is None:
        lo, hi = st["q"][key]
        return lo, hi, stratum
    if pc["bins"] and has_x:
        b = int(np.searchsorted(pc["edges"], float(x), side="right"))
        lo, hi = pc["bins"][b]["q"][key]
        return lo, hi, f"{stratum}|{position}|{spec['bin_feature']}{b}"
    lo, hi = pc["q"][key]
    return lo, hi, f"{stratum}|{position}"


def bounds_eur(pred_eur: float, q_lo: float, q_hi: float) -> tuple[float, float]:
    z = np.log1p(max(float(pred_eur), 0.0))
    return max(float(np.expm1(z + q_lo)), 0.0), float(np.expm1(z + q_hi))


def interval_from_spec(spec: dict, pred_eur: float, position: str | None, *, age: float | None = None,
                       low_minutes: bool = False, level: float = DEFAULT_LEVEL) -> dict:
    """{"low_eur", "high_eur", "level", "group"} for one prediction."""
    lp = float(np.log1p(max(float(pred_eur), 0.0)))
    q_lo, q_hi, group = lookup(spec, position, low_minutes=low_minutes, age=age, log_pred=lp, level=level)
    low, high = bounds_eur(pred_eur, q_lo, q_hi)
    return {"low_eur": low, "high_eur": high, "level": float(level), "group": group}


def assign(spec: dict, df: pd.DataFrame, level: float) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """Vectorised lookup: (q_lo, q_hi, group) per row of df."""
    out = [lookup(spec, r.position, low_minutes=r.stratum == "low_minutes", age=r.age,
                  log_pred=r.log_pred, level=level) for r in df.itertuples(index=False)]
    lo, hi, grp = zip(*out) if out else ([], [], [])
    return np.asarray(lo, float), np.asarray(hi, float), list(grp)


# --------------------------------------------------------------------------- data
def residual_frame(players: pd.DataFrame, preds: pd.DataFrame, variant: str) -> pd.DataFrame:
    """One row per app player: stratum, position, age, log_pred, resid (+ fold for validation)."""
    col = PRED_COL[variant]
    if col not in preds:
        raise KeyError(f"{col} missing from predictions.parquet")
    p = preds[["player_id", col] + (["prediction_type"] if "prediction_type" in preds else [])]
    d = players[["player_id", "position", "age", "minutes", "low_minutes", C.TARGET]].merge(p, on="player_id")
    if "prediction_type" in d:  # training players must have honest OOF predictions
        bad = (~d.low_minutes) & (d.prediction_type != "out_of_fold")
        if bad.any():
            raise ValueError(f"{int(bad.sum())} training players without an out-of-fold prediction")
    d = d[(d[C.TARGET] > 0) & d[col].notna()].copy()
    d["stratum"] = np.where(d.low_minutes, "low_minutes", "train")
    d["pred_eur"] = d[col].astype(float).clip(lower=0)
    d["log_pred"] = np.log1p(d.pred_eur)
    d["resid"] = np.log1p(d[C.TARGET].astype(float)) - d.log_pred
    # validation folds: training players = the KFold of ml/train.py (same order), others own KFold
    from sklearn.model_selection import KFold
    d["fold"] = -1
    for stratum in ("train", "low_minutes"):
        idx = np.flatnonzero(d.stratum.values == stratum)
        if len(idx) >= N_FOLDS:
            for k, (_, te) in enumerate(KFold(N_FOLDS, shuffle=True, random_state=C.RANDOM_STATE).split(idx)):
                d.iloc[idx[te], d.columns.get_loc("fold")] = k
    return d.reset_index(drop=True)


# --------------------------------------------------------------------------- validation
def _coverage_report(d: pd.DataFrame, lo: np.ndarray, hi: np.ndarray) -> dict:
    """Coverage + width of intervals lo/hi (log-space offsets) on residual rows d."""
    r = d.resid.values
    inside = (r >= lo) & (r <= hi)
    pred = d.pred_eur.values
    low, high = np.expm1(d.log_pred.values + lo).clip(min=0), np.expm1(d.log_pred.values + hi)
    with np.errstate(divide="ignore", invalid="ignore"):
        rel_w = np.where(pred > 0, (high - low) / pred, np.nan)
        lo_ratio, hi_ratio = low / pred, high / pred
    age_band = pd.Series(np.searchsorted(REPORT_AGE_BANDS, d.age.values), index=d.index) \
        .map(dict(enumerate(REPORT_AGE_LABELS)))
    val_terc = d.groupby(["stratum", "position"]).log_pred.transform(
        lambda s: pd.qcut(s, 3, labels=False, duplicates="drop") if len(s) >= 3 else 0)
    ins = pd.Series(inside, index=d.index)

    def by(key) -> dict:
        return {str(k): {"n": int(len(g)), "coverage": round(float(g.mean()), 4)} for k, g in ins.groupby(key)}

    return {
        "n": int(len(d)),
        "coverage": round(float(inside.mean()), 4),
        "below_low": round(float((r < lo).mean()), 4),
        "median_relative_width_by_stratum": {
            str(k): round(float(np.nanmedian(rel_w[d.stratum.values == k])), 4) for k in d.stratum.unique()},
        "above_high": round(float((r > hi).mean()), 4),
        "median_relative_width": round(float(np.nanmedian(rel_w)), 4),
        "median_low_ratio": round(float(np.nanmedian(lo_ratio)), 4),
        "median_high_ratio": round(float(np.nanmedian(hi_ratio)), 4),
        "by_stratum": by(d.stratum),
        "by_position": by(d.stratum + "|" + d.position),
        "by_age_band": by(d.stratum + "|" + age_band),
        "by_value_tercile": by(d.stratum + "|v" + val_terc.astype(int).astype(str)),
    }


def nested_cv(d: pd.DataFrame, level: float, taxonomy: str = TAXONOMY) -> dict:
    """Quantiles fitted on 4 folds of residuals, coverage measured on the held-out 5th."""
    lo = np.full(len(d), np.nan)
    hi = np.full(len(d), np.nan)
    for k in range(N_FOLDS):
        te = d.fold.values == k
        spec = fit_spec(d[~te], levels=[level], taxonomy=taxonomy)
        lo[te], hi[te], _ = assign(spec, d[te], level)
    rep = _coverage_report(d, lo, hi)
    rep["level"] = level
    rep["scheme"] = f"{N_FOLDS}-fold nested: quantiles from 4 folds of OOF residuals, coverage on the 5th"
    return rep


def _brief(rep: dict) -> dict:
    """Short summary of a coverage report (taxonomy comparison)."""
    def rng(section: str, stratum: str = "train") -> list[float]:
        v = [x["coverage"] for k, x in rep[section].items() if k.startswith(stratum + "|")]
        return [min(v), max(v)] if v else []
    return {"coverage": rep["coverage"], "median_relative_width": rep["median_relative_width"],
            "median_relative_width_train": rep["median_relative_width_by_stratum"].get("train"),
            "train_coverage_range_by_age_band": rng("by_age_band"),
            "train_coverage_range_by_position": rng("by_position"),
            "train_coverage_range_by_value_tercile": rng("by_value_tercile")}


def temporal_check(variant: str, levels=LEVELS) -> dict:
    """Run the whole procedure one season back: calibrate on season S-1, test on season S."""
    import joblib
    from sklearn.base import clone
    from sklearn.model_selection import KFold

    t0 = time.time()
    panel = pd.read_parquet(C.PANEL_PATH)
    S = int(panel.season.max())
    if "low_minutes" not in panel:
        panel["low_minutes"] = panel.minutes < C.MIN_MINUTES_TRAIN
    prev, cur = panel[panel.season == S - 1].reset_index(drop=True), panel[panel.season == S].reset_index(drop=True)
    tr = prev[~prev.low_minutes.astype(bool)].reset_index(drop=True)
    template = joblib.load(C.ARTIFACTS_DIR / f"model_{variant}.joblib")   # tuned hyperparameters
    y = np.log1p(tr[C.TARGET].values)
    oof = np.empty(len(tr))
    for f_tr, f_te in KFold(N_FOLDS, shuffle=True, random_state=C.RANDOM_STATE).split(tr):
        oof[f_te] = clone(template).fit(tr.iloc[f_tr], y[f_tr]).predict(tr.iloc[f_te])
    final = clone(template).fit(tr, y)

    def frame(df: pd.DataFrame, z: np.ndarray) -> pd.DataFrame:
        out = df[["player_id", "position", "age", C.TARGET]].copy()
        out["stratum"] = np.where(df.low_minutes.astype(bool), "low_minutes", "train")
        out["pred_eur"] = np.expm1(z).clip(min=0)
        out["log_pred"] = np.log1p(out.pred_eur)
        out["resid"] = np.log1p(out[C.TARGET].astype(float)) - out.log_pred
        return out.reset_index(drop=True)

    low_prev = prev[prev.low_minutes.astype(bool)]
    cal = pd.concat([frame(tr, oof), frame(low_prev, final.predict(low_prev))], ignore_index=True)
    test = frame(cur, final.predict(cur))
    out = {"scheme": (f"model with the final hyperparameters fitted on season {S - 1}/{S - 2000} "
                      f"(>= {C.MIN_MINUTES_TRAIN} min, n={len(tr)}); conformal quantiles from its "
                      f"{N_FOLDS}-fold OOF residuals (+ low-minute residuals); coverage on season "
                      f"{S}/{S + 1 - 2000} predicted by that model"),
           "calibration_season": S - 1, "test_season": S, "n_calibration": int(len(cal))}
    for lv in levels:
        spec = fit_spec(cal, levels=[lv])
        lo, hi, _ = assign(spec, test, lv)
        rep = _coverage_report(test, lo, hi)
        out[_lk(lv)] = {k: rep[k] for k in ("n", "coverage", "below_low", "above_high",
                                            "median_relative_width",
                                            "median_relative_width_by_stratum", "by_stratum")}
    out["seconds"] = round(time.time() - t0, 1)
    return out


# --------------------------------------------------------------------------- run
def fingerprint(preds: pd.DataFrame) -> str:
    """Short hash of the predictions the intervals were computed for (staleness check)."""
    cols = ["player_id", *[c for c in PRED_COL.values() if c in preds]]
    h = hashlib.sha256(pd.util.hash_pandas_object(preds[cols].sort_values("player_id"), index=False).values)
    return h.hexdigest()[:16]


def run(temporal: bool = True) -> dict:
    t0 = time.time()
    players = pd.read_parquet(C.PLAYERS_FEATURES_PATH)
    preds = pd.read_parquet(C.PREDICTIONS_PATH)
    out = {
        "method": ("Mondrian split-conformal prediction on out-of-fold log1p residuals "
                   "(equal-tailed, finite-sample corrected quantiles); groups: stratum "
                   "(training / low-minute player) x position x within-position age band; "
                   "low-minute stratum: age bands only"),
        "interval": "[expm1(log1p(pred) + q_lo), expm1(log1p(pred) + q_hi)] in EUR",
        "residual": "log1p(actual) - log1p(predicted)",
        "default_level": DEFAULT_LEVEL,
        "levels": list(LEVELS),
        "taxonomy": TAXONOMY,
        "min_group": MIN_GROUP,
        "predictions_fingerprint": fingerprint(preds),
        "created": pd.Timestamp.now("UTC").isoformat(timespec="seconds"),
        "variants": {},
    }
    frames = {}
    for variant in PRED_COL:
        if PRED_COL[variant] not in preds:
            log.warning("%s missing - variant %s skipped", PRED_COL[variant], variant)
            continue
        d = residual_frame(players, preds, variant)
        frames[variant] = d
        spec = fit_spec(d)
        val = {_lk(lv): nested_cv(d, lv) for lv in LEVELS}
        comp = {tax: _brief(nested_cv(d, DEFAULT_LEVEL, tax)) for tax in TAXONOMIES}
        v = {"prediction_column": PRED_COL[variant], "spec": spec, "validation": val,
             "taxonomy_comparison": comp}
        if temporal:
            try:
                v["temporal"] = temporal_check(variant)
            except Exception as exc:  # noqa: BLE001 - optional check
                log.warning("temporal check (%s) failed: %s", variant, exc)
                v["temporal"] = {"error": f"{type(exc).__name__}: {exc}"}
        out["variants"][variant] = v
        r8, r9 = val["0.8"], val["0.9"]
        log.info("%-10s nested CV coverage 80%%: %.3f (train %.3f, low-min %.3f) 90%%: %.3f | "
                 "median width 80%%: %.0f%% of the estimate (train %.0f%%; x%.2f .. x%.2f)",
                 variant, r8["coverage"], r8["by_stratum"]["train"]["coverage"],
                 r8["by_stratum"].get("low_minutes", {}).get("coverage", float("nan")),
                 r9["coverage"], 100 * r8["median_relative_width"],
                 100 * r8["median_relative_width_by_stratum"]["train"],
                 r8["median_low_ratio"], r8["median_high_ratio"])
        for tax, b in comp.items():
            log.info("%-10s   taxonomy %-14s cov=%.3f width=%.3f age-band cov %s",
                     variant, tax, b["coverage"], b["median_relative_width"],
                     b["train_coverage_range_by_age_band"])
        if temporal and "0.8" in v["temporal"]:
            log.info("%-10s temporal (%s -> %s) coverage 80%%: %.3f, 90%%: %.3f (%.0fs)", variant,
                     v["temporal"]["calibration_season"], v["temporal"]["test_season"],
                     v["temporal"]["0.8"]["coverage"], v["temporal"]["0.9"]["coverage"],
                     v["temporal"]["seconds"])

    # ---- per-player intervals of the listed (full) predictions
    d = frames["full"]
    rows = pd.DataFrame({"player_id": d.player_id.values, "predicted_value_eur": d.pred_eur.values})
    for lv, suffix in ((0.8, ""), (0.9, "_90")):
        lo, hi, grp = assign(out["variants"]["full"]["spec"], d, lv)
        rows[f"pred_low{suffix}_eur"] = np.expm1(d.log_pred.values + lo).clip(min=0)
        rows[f"pred_high{suffix}_eur"] = np.expm1(d.log_pred.values + hi)
        if lv == DEFAULT_LEVEL:
            rows["interval_group"] = grp
    rows["level"] = DEFAULT_LEVEL
    rows["predictions_fingerprint"] = out["predictions_fingerprint"]
    rows = rows[["player_id", "predicted_value_eur", "pred_low_eur", "pred_high_eur", "level",
                 "pred_low_90_eur", "pred_high_90_eur", "interval_group", "predictions_fingerprint"]]
    rows.to_parquet(INTERVALS_PARQUET, index=False)
    actual = d[C.TARGET].values
    out["app_players"] = {
        "n": int(len(rows)),
        "inside_80_pct": round(float(((actual >= rows.pred_low_eur) & (actual <= rows.pred_high_eur)).mean() * 100), 2),
        "below_low_80_n": int((actual < rows.pred_low_eur).sum()),
        "above_high_80_n": int((actual > rows.pred_high_eur).sum()),
        "note": "in-sample (the quantiles were fitted on these residuals); see validation for honest coverage",
    }
    out["seconds"] = round(time.time() - t0, 1)
    INTERVALS_JSON.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    log.info("wrote %s and %s (%d players) in %.0fs", INTERVALS_JSON.name, INTERVALS_PARQUET.name,
             len(rows), out["seconds"])
    return out


def load_spec(artifacts_dir: str | Path | None = None) -> dict | None:
    """intervals.json as a dict, or None if it has not been built."""
    path = Path(artifacts_dir or C.ARTIFACTS_DIR) / "intervals.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def summary(spec: dict | None) -> dict | None:
    """Compact, JSON-friendly summary for the API / About page."""
    if not spec:
        return None
    out = {"method": "mondrian_split_conformal", "level": spec.get("default_level", DEFAULT_LEVEL),
           "taxonomy": spec.get("taxonomy"), "variants": {}}
    for variant, v in spec.get("variants", {}).items():
        val = v.get("validation", {})
        tmp = v.get("temporal", {})
        out["variants"][variant] = {
            "coverage_80": val.get("0.8", {}).get("coverage"),
            "coverage_90": val.get("0.9", {}).get("coverage"),
            "coverage_80_train": val.get("0.8", {}).get("by_stratum", {}).get("train", {}).get("coverage"),
            "median_relative_width_80": val.get("0.8", {}).get("median_relative_width"),
            "median_relative_width_80_train": val.get("0.8", {}).get(
                "median_relative_width_by_stratum", {}).get("train"),
            "median_low_ratio_80": val.get("0.8", {}).get("median_low_ratio"),
            "median_high_ratio_80": val.get("0.8", {}).get("median_high_ratio"),
            "temporal_coverage_80": tmp.get("0.8", {}).get("coverage") if isinstance(tmp, dict) else None,
            "n_residuals": v.get("spec", {}).get("global", {}).get("n"),
        }
    return out


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    ap = argparse.ArgumentParser(description="Conformal prediction intervals (post-training step)")
    ap.add_argument("--no-temporal", action="store_true", help="skip the season S-1 -> S check")
    args = ap.parse_args(argv)
    run(temporal=not args.no_temporal)


if __name__ == "__main__":
    main()
