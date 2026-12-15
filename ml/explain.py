"""
SHAP explanations for the XGBoost pipeline, expressed in EUR.

The model predicts z = log1p(value).  TreeExplainer gives exact additive
contributions in log space:

    z_pred = z_base + sum_i phi_i                     (phi_i = SHAP value of feature i)

Users think in euros, so contributions are converted with *secant scaling*:

    k        = (expm1(z_pred) - expm1(z_base)) / (z_pred - z_base)     (k > 0, expm1 is monotone)
    impact_i = k * phi_i

(In practice expm1(z_pred) is taken from the pipeline's own prediction, i.e. exactly the
value stored in predictions.parquet, and z_pred - z_base = sum_i phi_i.)

Properties:  sum_i impact_i == pred_eur - base_eur exactly, every impact keeps the sign
of its SHAP value, and the ranking of features is identical in log and EUR space.  (k is
the slope of the chord of expm1 between base and prediction; when z_pred == z_base, k is
the derivative exp(z_base).)  One-hot columns of a categorical feature are summed back
into that feature, so e.g. "position" gets a single contribution.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ml import config as C
from ml.features import transformed_to_feature

# engineered features whose displayed value is shown on the original (EUR) scale
_LOG_DISPLAY = {"log_prev_value", "log_peak_value"}


class _XGBNativeExplainer:
    """Exact TreeSHAP values from XGBoost itself (``pred_contribs=True``).

    Gives the same numbers as ``shap.TreeExplainer`` (path-dependent TreeSHAP) but
    without importing the ``shap`` library or copying the trees, which keeps the
    API's memory under the 512 MB limit of a small cloud instance.
    """

    def __init__(self, model):
        import xgboost as xgb
        self._xgb = xgb
        self._booster = model.get_booster()
        self.expected_value = None

    def shap_values(self, Xt):
        contribs = self._booster.predict(self._xgb.DMatrix(Xt), pred_contribs=True)
        self.expected_value = float(contribs[0, -1])     # bias column = base value
        return contribs[:, :-1]


def make_explainer(pipe):
    model = pipe.named_steps["model"]
    if hasattr(model, "get_booster"):                  # XGBoost: native TreeSHAP
        return _XGBNativeExplainer(model)
    import shap                                        # other tree models (offline use)
    return shap.TreeExplainer(model)


def shap_grouped(pipe, explainer, X_raw: pd.DataFrame) -> tuple[pd.DataFrame, np.ndarray]:
    """SHAP values (log space) aggregated per engineered feature, plus base value(s)."""
    Xt = pipe[:-1].transform(X_raw)
    sv = explainer.shap_values(Xt)
    groups = [transformed_to_feature(c) for c in Xt.columns]
    df = pd.DataFrame(sv, columns=groups, index=X_raw.index)
    df = df.T.groupby(level=0, sort=False).sum().T
    base = np.broadcast_to(np.asarray(explainer.expected_value, dtype=float).ravel(), (len(X_raw),))
    return df, base


def secant_scale(z_base: float, z_pred: float) -> float:
    if abs(z_pred - z_base) < 1e-9:
        return float(np.exp(z_base))
    return float((np.expm1(z_pred) - np.expm1(z_base)) / (z_pred - z_base))


def explain_row(pipe, explainer, row: pd.DataFrame, top_k: int = 10) -> dict:
    """Explanation dict for the first row of `row` (contract in PLAN.md).

    `predicted_value_eur` is the pipeline's own prediction, expm1(pipe.predict(row)),
    computed exactly as in ml/train.py, so it equals the stored prediction to the cent.
    The EUR impacts are scaled so that base + sum(impacts) == that prediction exactly
    (the log-space SHAP sum agrees with the XGBoost margin up to float32 rounding).
    """
    row = row.iloc[[0]]
    phi_df, base = shap_grouped(pipe, explainer, row)
    phi = phi_df.iloc[0].astype("float64")     # float32 SHAP values -> exact float64 sums
    z_base = float(base[0])
    base_eur = float(np.expm1(z_base))
    pred_eur = float(np.expm1(pipe.predict(row))[0])
    phi_sum = float(phi.sum())
    # secant slope between base and prediction (see module docstring)
    k = (pred_eur - base_eur) / phi_sum if abs(phi_sum) > 1e-6 else 0.0
    if not k > 0:      # prediction ~ base value, or float32 noise flipped a sign
        k = secant_scale(z_base, z_base + phi_sum)

    # displayed feature values: engineered values before/after imputation
    feats = pipe.named_steps["features"].transform(row)
    imputed = pipe.named_steps["impute"].transform(feats)

    def display_value(f):
        v = imputed[f].iloc[0]
        if f in C.CATEGORICAL_INPUTS:
            return None if v == "unknown" else str(v)
        if pd.isna(v):
            return None
        v = float(v)
        return float(np.expm1(v)) if f in _LOG_DISPLAY else round(v, 4)

    order = phi.abs().sort_values(ascending=False).index.tolist()
    top, rest = order[:top_k], order[top_k:]
    contributions = []
    for f in top:
        was_missing = f in feats.columns and f not in C.CATEGORICAL_INPUTS and pd.isna(feats[f].iloc[0])
        contributions.append({
            "feature": f,
            "label_ka": C.FEATURE_LABELS_KA.get(f, f),
            "value": display_value(f),
            "imputed": bool(was_missing),
            "shap_log": float(phi[f]),
            "impact_eur": float(k * phi[f]),
        })
    if rest:
        s = float(phi[rest].sum())
        contributions.append({"feature": "_other", "label_ka": C.FEATURE_LABELS_KA["_other"],
                              "value": None, "imputed": False, "shap_log": s, "impact_eur": float(k * s),
                              "n_features": len(rest)})
    return {
        "base_value_eur": base_eur,
        "predicted_value_eur": pred_eur,
        "method": "SHAP TreeExplainer (log1p space), converted to EUR by secant scaling",
        "contributions": contributions,
    }
