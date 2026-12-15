"""
Feature engineering as scikit-learn transformers.

Everything that turns raw player inputs into model features lives INSIDE the saved
sklearn Pipeline, so training, batch scoring and the /predict calculator all apply
exactly the same transformations:

    FeatureBuilder        raw inputs -> engineered features (per-90 stats, log values, …)
    GroupMedianImputer    missing numeric values -> median of the player's position
    ColumnTransformer     one-hot categoricals, standardise numerics
    regressor             LinearRegression | RandomForest | XGBoost   (target = log1p(EUR))
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost import XGBRegressor

from ml import config as C

# Engineered feature sets produced by FeatureBuilder
ENGINEERED_STATS = [
    "age", "age_sq", "height_cm", "league_strength", "minutes", "appearances", "goals", "assists",
    "yellow_cards", "red_cards", "goals_per90", "assists_per90", "ga_per90", "minutes_per_app",
    "minutes_share", "contract_months_left", "international_caps", *C.FC_COLS, "fc_matched",
]
ENGINEERED_HISTORY = ["log_prev_value", "log_peak_value", "has_prev_value"]


def engineered_numeric(variant: str) -> list[str]:
    return ENGINEERED_STATS + (ENGINEERED_HISTORY if variant == "full" else [])


class FeatureBuilder(BaseEstimator, TransformerMixin):
    """
    Derive model features from raw inputs.  Missing input columns are allowed
    (treated as NaN) so that partially filled calculator requests still work.

    league_strength_map: {league_id: strength} used when only league_id is given.
    """

    def __init__(self, variant: str = "full", league_strength_map: dict | None = None):
        self.variant = variant
        self.league_strength_map = league_strength_map

    def fit(self, X, y=None):
        return self

    def transform(self, X: pd.DataFrame) -> pd.DataFrame:
        X = pd.DataFrame(X).copy()
        for col in C.VARIANTS[self.variant] + C.CATEGORICAL_INPUTS + ["league_id"]:
            if col not in X.columns:
                X[col] = np.nan
        num = {c: pd.to_numeric(X[c], errors="coerce") for c in C.VARIANTS[self.variant]}
        out = pd.DataFrame(index=X.index)

        # league strength: explicit value, else lookup by league id
        ls = num["league_strength"]
        if self.league_strength_map:
            ls = ls.fillna(X["league_id"].map(self.league_strength_map))
        out["age"] = num["age"]
        out["age_sq"] = num["age"] ** 2
        out["height_cm"] = num["height_cm"]
        out["league_strength"] = ls
        minutes = num["minutes"].fillna(0).clip(lower=0)
        apps = num["appearances"]
        for c in ["minutes", "appearances", "goals", "assists", "yellow_cards", "red_cards"]:
            out[c] = num[c]
        out["minutes"] = minutes
        safe_min = minutes.where(minutes >= 90)                       # per-90 rates need >= 1 full game
        out["goals_per90"] = (num["goals"].fillna(0) * 90 / safe_min).fillna(0)
        out["assists_per90"] = (num["assists"].fillna(0) * 90 / safe_min).fillna(0)
        out["ga_per90"] = out["goals_per90"] + out["assists_per90"]
        out["minutes_per_app"] = (minutes / apps.where(apps > 0)).fillna(0)
        # minutes_share: given, else approximated as minutes / (90 * 40 games) — a typical
        # season incl. cups for a club in the covered leagues
        out["minutes_share"] = num["minutes_share"].fillna((minutes / (90 * 40)).clip(0, 1))
        out["contract_months_left"] = num["contract_months_left"]
        out["international_caps"] = num["international_caps"].fillna(0)

        # EA FC attributes.  Goalkeepers have no outfield face stats in EA data -> 0
        matched = num["fc_overall"].notna()
        is_gk = X["position"].eq("Goalkeeper")
        for c in C.FC_COLS:
            v = num[c]
            if c in C.FC_OUTFIELD_ATTRS:
                v = v.where(~(matched & is_gk & v.isna()), 0.0)
            out[c] = v
        out["fc_matched"] = matched.astype(float)

        if self.variant == "full":
            prev, peak = num["prev_value_eur"], num["peak_market_value_eur"]
            out["log_prev_value"] = np.log1p(prev)
            out["log_peak_value"] = np.log1p(peak.fillna(prev))
            out["has_prev_value"] = prev.notna().astype(float)

        for c in C.CATEGORICAL_INPUTS:
            out[c] = X[c].astype("object").where(X[c].notna(), "unknown").astype(str)
        return out[list(self.get_feature_names_out())]

    def get_feature_names_out(self, input_features=None):
        return np.array(engineered_numeric(self.variant) + C.CATEGORICAL_INPUTS, dtype=object)


class GroupMedianImputer(BaseEstimator, TransformerMixin):
    """Fill missing numeric values with the median of the player's position group
    (fallback: global median, then 0)."""

    def __init__(self, columns: list[str] | None = None, group_col: str = "position"):
        self.columns = columns
        self.group_col = group_col

    def fit(self, X: pd.DataFrame, y=None):
        cols = self.columns or [c for c in X.columns if c != self.group_col and X[c].dtype != object]
        self.columns_ = list(cols)
        self.feature_names_out_ = np.asarray(list(X.columns), dtype=object)
        self.global_median_ = X[self.columns_].median().fillna(0)
        self.group_median_ = X.groupby(self.group_col)[self.columns_].median()
        return self

    def transform(self, X: pd.DataFrame) -> pd.DataFrame:
        X = X.copy()
        for c in self.columns_:
            miss = X[c].isna()
            if miss.any():
                fill = X.loc[miss, self.group_col].map(self.group_median_[c])
                X.loc[miss, c] = fill.fillna(self.global_median_[c]).values
        return X

    def get_feature_names_out(self, input_features=None):
        return self.feature_names_out_


# Hand-picked hyperparameters used before tuning, and the fallback when
# ml/artifacts/best_params.json is absent.  ml/tune.py searches around them.
DEFAULT_PARAMS = {
    "linear": {},
    "random_forest": {"n_estimators": 300, "min_samples_leaf": 2, "max_features": 0.5},
    "xgboost": {"n_estimators": 700, "learning_rate": 0.04, "max_depth": 6, "min_child_weight": 3,
                "subsample": 0.8, "colsample_bytree": 0.8, "reg_lambda": 1.0},
}


def make_model(name: str, params: dict | None = None):
    """Regressors used in the study (target is log1p(market value)).

    params: hyperparameters that override DEFAULT_PARAMS[name] (e.g. tuned by ml/tune.py)."""
    if name not in DEFAULT_PARAMS:
        raise ValueError(f"unknown model {name}")
    kw = {**DEFAULT_PARAMS[name], **(params or {})}
    if name == "linear":
        return LinearRegression(**kw)
    if name == "random_forest":
        return RandomForestRegressor(**kw, n_jobs=C.N_JOBS, random_state=C.RANDOM_STATE)
    return XGBRegressor(**kw, tree_method="hist", n_jobs=C.N_JOBS, random_state=C.RANDOM_STATE)


def build_preprocessor(variant: str, league_strength_map: dict | None = None) -> Pipeline:
    """Preprocessing shared by every model: features -> impute -> encode."""
    num_cols = engineered_numeric(variant)
    ct = ColumnTransformer(
        [("num", StandardScaler(), num_cols),
         ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), C.CATEGORICAL_INPUTS)],
        verbose_feature_names_out=True,
    )
    pre = Pipeline([
        ("features", FeatureBuilder(variant=variant, league_strength_map=league_strength_map)),
        ("impute", GroupMedianImputer(columns=num_cols, group_col="position")),
        ("encode", ct),
    ])
    pre.set_output(transform="pandas")
    return pre


def build_pipeline(model_name: str, variant: str, league_strength_map: dict | None = None,
                   params: dict | None = None) -> Pipeline:
    pipe = Pipeline([*build_preprocessor(variant, league_strength_map).steps,
                     ("model", make_model(model_name, params))])
    pipe.set_output(transform="pandas")
    return pipe


def transformed_to_feature(col: str) -> str:
    """Map a ColumnTransformer output column back to its engineered feature name,
    e.g. 'num__age' -> 'age', 'cat__position_Attack' -> 'position'."""
    kind, name = col.split("__", 1)
    if kind == "cat":
        for c in sorted(C.CATEGORICAL_INPUTS, key=len, reverse=True):
            if name.startswith(c + "_"):
                return c
    return name
