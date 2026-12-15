"""Test double implementing the ml.inference API (ValuationModel + find_similar).

Deterministic and dependency-free, so the API tests do not need trained artifacts.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

LABELS_KA = {
    "age": "ასაკი",
    "minutes": "სათამაშო წუთები",
    "goals_per90": "გოლები 90 წუთში",
    "league_strength": "ლიგის სიძლიერე",
    "fc_overall": "FC საერთო რეიტინგი",
}


class FakeValuationModel:
    """log(value) = 13 + linear terms; 'SHAP' = term contributions on the log scale."""

    feature_names = ["age", "minutes", "goals_per90", "league_strength", "fc_overall", "position"]
    _coef = {"age": -0.05, "minutes": 0.0004, "goals_per90": 1.2,
             "league_strength": 1.5, "fc_overall": 0.03}
    _base = 13.0
    # like ml.inference.ValuationModel: training league strengths and observed input ranges
    league_strength = {"GB1": 1.0, "ES1": 0.92, "NL1": 0.35}   # = synthetic fixture leagues
    training_ranges = {"league_strength": [0.35, 1.0]}

    def _terms(self, df: pd.DataFrame) -> pd.DataFrame:
        df = df.copy()
        # like the real pipeline, derive per-90 rates from raw goals/minutes when absent
        if "goals" in df and ("goals_per90" not in df or df["goals_per90"].isna().all()):
            minutes = pd.to_numeric(df["minutes"]).where(lambda m: m >= 90)
            df["goals_per90"] = (pd.to_numeric(df["goals"]) * 90 / minutes).fillna(0)
        x = df.reindex(columns=list(self._coef)).apply(pd.to_numeric).astype(float).fillna(0.0)
        return x * pd.Series(self._coef)

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        return np.expm1(self._base + self._terms(df).sum(axis=1).to_numpy())

    # like ml.inference.ValuationModel.interval(): a log-space band, wider below 300 minutes
    interval_summary = {"method": "mondrian_split_conformal", "level": 0.8,
                        "variants": {"full": {"coverage_80": 0.8, "median_relative_width_80": 0.78}}}

    def interval(self, pred_eur: float, position: str | None, *, age: float | None = None,
                 minutes: float | None = None, level: float = 0.8) -> dict:
        lo, hi = (-1.0, 0.4) if minutes is not None and minutes < 300 else (-0.35, 0.35)
        z = np.log1p(pred_eur)
        return {"low_eur": float(np.expm1(z + lo)), "high_eur": float(np.expm1(z + hi)),
                "level": level, "group": f"fake|{position}"}

    def explain(self, row: pd.DataFrame, top_k: int = 10, player_id: int | None = None) -> dict:
        terms = self._terms(row).iloc[0]
        pred = float(self.predict(row)[0])
        base = float(np.expm1(self._base))
        contrib = []
        for feat, shap_log in terms.sort_values(key=abs, ascending=False).head(top_k).items():
            contrib.append({
                "feature": feat,
                "label_ka": LABELS_KA[feat],
                "value": None if pd.isna(row.iloc[0][feat]) else float(row.iloc[0][feat]),
                "shap_log": float(shap_log),
                "impact_eur": float(pred - np.expm1(np.log1p(pred) - shap_log)),
            })
        return {"base_value_eur": base, "predicted_value_eur": pred, "contributions": contrib}


def make_find_similar(features: pd.DataFrame):
    """Build a find_similar(player_id, k, same_position) over the fixture features."""
    cols = ["age", "minutes", "goals_per90", "assists_per90", "league_strength"]
    x = features[cols].astype(float).fillna(0.0)
    x = (x - x.mean()) / x.std(ddof=0).replace(0, 1)
    vecs = x.to_numpy(copy=True)
    vecs /= np.linalg.norm(vecs, axis=1, keepdims=True).clip(min=1e-9)
    ids = features["player_id"].to_numpy()
    pos = features["position"].to_numpy()

    def find_similar(player_id: int, k: int = 5, same_position: bool = True) -> list[dict]:
        idx = int(np.where(ids == player_id)[0][0])  # IndexError if unknown
        sims = vecs @ vecs[idx]
        order = np.argsort(-sims)
        out = []
        for j in order:  # deliberately includes the player himself (backend must drop it)
            if same_position and pos[j] != pos[idx]:
                continue
            out.append({"player_id": int(ids[j]), "similarity": float(sims[j])})
            if len(out) == k:
                break
        return out

    return find_similar
