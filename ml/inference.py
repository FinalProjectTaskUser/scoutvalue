"""
Inference API used by the backend (contract: PLAN.md "ML API").

    from ml.inference import ValuationModel, find_similar
    m = ValuationModel("ml/artifacts")                  # variant="full" (with valuation history)
    calc = ValuationModel("ml/artifacts", variant="stats_only")   # /predict calculator
    m.predict(df)            -> np.ndarray of EUR values (expm1 already applied)
    m.explain(row, top_k=10, player_id=None)
                             -> {"base_value_eur", "predicted_value_eur", "contributions": [...]}
    find_similar(player_id, k=5, same_position=True) -> [{"player_id", "similarity"}]
    m.interval(pred_eur, position, age=…, minutes=…)      -> {"low_eur", "high_eur", "level", "group"} | None
    interval(pred_eur, position, variant="full")          (module-level shortcut)

Prediction intervals come from ml/artifacts/intervals.json, built by the post-training
step `python -m ml.intervals` (Mondrian split-conformal on out-of-fold residuals, see
ml/intervals.py).  If the file is missing the interval helpers return None.

Which model explains a stored player?  predictions.parquet lists an OUT-OF-FOLD
prediction for every training player (>= 300 minutes): it comes from the one of the 5
cross-validation fold models that did not see him.  explain(..., player_id=id) therefore
uses that same fold model (model_<variant>_folds.joblib), so the explanation sums exactly
to the listed value.  Players outside the training set (low minutes, calculator input)
are explained with the final model fitted on all training players, which is also the
model that produced their listed prediction.

The project root must be on sys.path (the pickled pipelines reference ml.features).
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from ml import config as C
from ml import explain as E
from ml import intervals as I
from ml import similarity as S

MSG = {
    "empty": "შეყვანილი მონაცემები ცარიელია",
    "missing": "აუცილებელი ველი აკლია: {}",
    "position": "პოზიცია უნდა იყოს ერთ-ერთი: {}",
    "age": "ასაკი უნდა იყოს 15-დან 45-მდე",
    "negative": "ველი „{}“ არ შეიძლება იყოს უარყოფითი",
    "number": "ველი „{}“ უნდა იყოს რიცხვი",
    "variant": "უცნობი მოდელის ვარიანტი: {}",
}
NON_NEGATIVE = ["minutes", "appearances", "goals", "assists", "yellow_cards", "red_cards",
                "international_caps", "contract_months_left", "prev_value_eur", "peak_market_value_eur"]


class InvalidInputError(ValueError):
    """Raised for invalid model input; message is in Georgian (shown to the user)."""


class ValuationModel:
    def __init__(self, artifacts_dir: str | Path | None = None, variant: str = "full"):
        if variant not in C.VARIANTS:
            raise InvalidInputError(MSG["variant"].format(variant))
        self.artifacts_dir = Path(artifacts_dir or C.ARTIFACTS_DIR)
        self.variant = variant
        self.pipeline = joblib.load(self.artifacts_dir / f"model_{variant}.joblib")
        meta = json.loads((self.artifacts_dir / "feature_list.json").read_text(encoding="utf-8"))
        self.model_name: str = meta["best_model"]
        # raw input columns accepted by predict()
        self.feature_names: list[str] = meta["variants"][variant]["raw_inputs"]
        self.league_strength = {k: v["league_strength"] for k, v in json.loads(
            (self.artifacts_dir / "league_strength.json").read_text(encoding="utf-8")).items()}
        # observed training range of numeric inputs (e.g. league_strength), see ml/train.py
        self.training_ranges: dict[str, list[float]] = meta.get("training_ranges", {})
        # SHAP explanations always use an XGBoost pipeline
        xgb_path = self.artifacts_dir / (f"model_{variant}.joblib" if self.model_name == "xgboost"
                                         else f"xgb_{variant}.joblib")
        self._xgb_path = xgb_path
        self._xgb = None
        self._explainer = None
        # cross-validation fold models (loaded lazily on the first training-player explain)
        self._folds_path = self.artifacts_dir / f"model_{variant}_folds.joblib"
        self._folds: dict | None = None
        self._fold_explainers: dict[int, object] = {}
        # conformal prediction intervals (ml/intervals.py); None if not built yet
        spec = I.load_spec(self.artifacts_dir)
        variant_spec = (spec or {}).get("variants", {}).get(variant)
        self.interval_spec: dict | None = variant_spec["spec"] if variant_spec else None
        self.interval_summary: dict | None = I.summary(spec)

    # ------------------------------------------------------------------ utils
    def validate(self, df: pd.DataFrame) -> pd.DataFrame:
        if isinstance(df, dict):
            df = pd.DataFrame([df])
        if not isinstance(df, pd.DataFrame) or df.empty:
            raise InvalidInputError(MSG["empty"])
        df = df.copy()
        for col in C.REQUIRED_INPUTS:
            if col not in df.columns or df[col].isna().any():
                raise InvalidInputError(MSG["missing"].format(C.FEATURE_LABELS_KA.get(col, col)))
        if not df["position"].isin(C.POSITIONS).all():
            raise InvalidInputError(MSG["position"].format(", ".join(C.POSITIONS)))
        for col in set(df.columns) & set(C.VARIANTS["full"]):
            num = pd.to_numeric(df[col], errors="coerce")
            if (num.isna() & df[col].notna()).any():
                raise InvalidInputError(MSG["number"].format(C.FEATURE_LABELS_KA.get(col, col)))
            df[col] = num
        if not df["age"].between(15, 45).all():
            raise InvalidInputError(MSG["age"])
        for col in NON_NEGATIVE:
            if col in df.columns and (df[col] < 0).any():
                raise InvalidInputError(MSG["negative"].format(C.FEATURE_LABELS_KA.get(col, col)))
        return df

    # ---------------------------------------------------------------- predict
    def predict(self, df: pd.DataFrame) -> np.ndarray:
        """Market value in EUR for every row of df."""
        X = self.validate(df)
        return np.expm1(self.pipeline.predict(X)).clip(min=0)

    # ---------------------------------------------------------------- explain
    def _ensure_explainer(self):
        if self._explainer is None:
            self._xgb = joblib.load(self._xgb_path)
            self._explainer = E.make_explainer(self._xgb)

    def _load_folds(self) -> dict:
        if self._folds is None:
            if self.model_name == "xgboost" and self._folds_path.exists():
                self._folds = joblib.load(self._folds_path)
            else:  # older artifacts / non-XGBoost winner: fall back to the final model
                self._folds = {"pipelines": [], "fold_by_player": {}}
        return self._folds

    def fold_of(self, player_id: int | None) -> int | None:
        """CV fold in which `player_id` was held out, or None if he was not a training player."""
        if player_id is None:
            return None
        return self._load_folds()["fold_by_player"].get(int(player_id))

    def _model_for(self, player_id: int | None):
        """(pipeline, explainer, fold) that produced the listed prediction of this player."""
        fold = self.fold_of(player_id)
        if fold is None:
            self._ensure_explainer()
            return self._xgb, self._explainer, None
        pipe = self._folds["pipelines"][fold]
        if fold not in self._fold_explainers:          # TreeExplainer built once per fold
            self._fold_explainers[fold] = E.make_explainer(pipe)
        return pipe, self._fold_explainers[fold], fold

    def explain(self, row: pd.DataFrame, top_k: int = 10, player_id: int | None = None) -> dict:
        """SHAP explanation of the first row (contributions in log space and EUR).

        player_id: id of a stored player.  For training players the out-of-fold model is
        explained, so predicted_value_eur equals the listed (out-of-fold) prediction.
        """
        X = self.validate(row)
        pipe, explainer, fold = self._model_for(player_id)
        out = E.explain_row(pipe, explainer, X, top_k=top_k)
        out["model"] = "xgboost"
        out["variant"] = self.variant
        out["model_scope"] = "full_model" if fold is None else "out_of_fold"
        out["fold"] = fold
        return out

    # --------------------------------------------------------------- interval
    def interval(self, pred_eur: float, position: str | None, *, age: float | None = None,
                 minutes: float | None = None, low_minutes: bool | None = None,
                 level: float = I.DEFAULT_LEVEL) -> dict | None:
        """Conformal prediction interval of one prediction of this variant:
        {"low_eur", "high_eur", "level", "group"}, or None if intervals.json is missing.

        `minutes` (or `low_minutes`) selects the low-minute stratum (< 300 min: wider
        interval); `age` the age band of the position."""
        if self.interval_spec is None or pred_eur is None or not np.isfinite(pred_eur):
            return None
        if low_minutes is None:
            low_minutes = minutes is not None and np.isfinite(minutes) and minutes < C.MIN_MINUTES_TRAIN
        age = None if age is None or not np.isfinite(age) else float(age)
        return I.interval_from_spec(self.interval_spec, float(pred_eur), position, age=age,
                                    low_minutes=bool(low_minutes), level=level)

    def predict_interval(self, df: pd.DataFrame, level: float = I.DEFAULT_LEVEL) -> pd.DataFrame:
        """predict() plus the interval bounds: columns predicted_value_eur, low_eur, high_eur."""
        X = self.validate(df)
        pred = self.predict(X)
        rows = []
        for p, r in zip(pred, X.to_dict("records")):
            iv = self.interval(p, r.get("position"), age=r.get("age"), minutes=r.get("minutes"), level=level)
            rows.append({"predicted_value_eur": p, "low_eur": iv and iv["low_eur"],
                         "high_eur": iv and iv["high_eur"]})
        return pd.DataFrame(rows, index=X.index)

    def warm_up(self) -> None:
        """Load the fold models and build every SHAP explainer now (backend start-up)."""
        self._ensure_explainer()
        for fold in range(len(self._load_folds()["pipelines"])):
            pid = next(p for p, f in self._folds["fold_by_player"].items() if f == fold)
            self._model_for(pid)


# ---------------------------------------------------------------- intervals
@lru_cache(maxsize=4)
def _interval_spec(artifacts_dir: str, variant: str) -> dict | None:
    spec = I.load_spec(artifacts_dir)
    v = (spec or {}).get("variants", {}).get(variant)
    return v["spec"] if v else None


def interval(pred_eur: float, position: str | None, variant: str = "full", level: float = I.DEFAULT_LEVEL,
             *, age: float | None = None, minutes: float | None = None,
             artifacts_dir: str | Path | None = None) -> dict | None:
    """Conformal interval {"low_eur", "high_eur", "level", "group"} without loading a model."""
    spec = _interval_spec(str(artifacts_dir or C.ARTIFACTS_DIR), variant)
    if spec is None:
        return None
    low_minutes = minutes is not None and minutes < C.MIN_MINUTES_TRAIN
    return I.interval_from_spec(spec, pred_eur, position, age=age, low_minutes=low_minutes, level=level)


# ---------------------------------------------------------------- similarity
@lru_cache(maxsize=4)
def _similarity_index(artifacts_dir: str) -> dict:
    return joblib.load(Path(artifacts_dir) / "similarity_index.joblib")


def find_similar(player_id: int, k: int = 5, same_position: bool = True,
                 artifacts_dir: str | Path | None = None) -> list[dict]:
    """k most similar players (cosine similarity), never including the player himself.
    Raises KeyError for unknown player ids."""
    index = _similarity_index(str(artifacts_dir or C.ARTIFACTS_DIR))
    return S.query(index, player_id, k=k, same_position=same_position)
