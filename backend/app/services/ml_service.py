"""Thin wrapper around the ML package (ml/inference.py, built by the ML sub-team).

The backend never touches sklearn/xgboost objects directly; it talks to

    ValuationModel(artifacts_dir, variant).predict(df) / .explain(row, top_k) / .feature_names
    find_similar(player_id, k, same_position)

through `MLService`. Two model variants are used (see ml/config.py):

* ``full``       - uses the player's valuation history (prev/peak value); used for players
                   stored in the database and for calculator requests that include history;
* ``stats_only`` - no valuation history; used by the /predict calculator for new players.

Tests inject a fake model with the same interface, so the API can be tested without
trained artifacts.
"""
from __future__ import annotations

import json
import logging
import math
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

import numpy as np
import pandas as pd

from .. import config

log = logging.getLogger("scoutvalue.ml")


class ValuationModelProtocol(Protocol):
    """Interface of ml.inference.ValuationModel (see PLAN.md, 'ML API')."""

    feature_names: list[str]

    def predict(self, df: pd.DataFrame) -> np.ndarray: ...

    def explain(self, row: pd.DataFrame, top_k: int = 10, player_id: int | None = None) -> dict: ...

    # optional: def interval(pred_eur, position, *, age=None, minutes=None) -> dict | None


SimilarFn = Callable[..., list[dict[str, Any]]]


class ModelUnavailable(RuntimeError):
    """The endpoint needs the model, but it is not loaded (-> HTTP 503)."""


class ModelInputError(ValueError):
    """The model rejected the input; the message is Georgian (-> HTTP 422)."""


def _clean(obj: Any) -> Any:
    """Recursively convert numpy scalars / NaN into JSON-friendly python values."""
    if isinstance(obj, dict):
        return {k: _clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    if isinstance(obj, np.generic):
        obj = obj.item()
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    return obj


def _is_georgian(text: str) -> bool:
    return any("Ⴀ" <= ch <= "ჿ" for ch in text)


class MLService:
    def __init__(
        self,
        model: ValuationModelProtocol | None,
        similar_fn: SimilarFn | None = None,
        metrics: dict[str, Any] | None = None,
        model_name: str | None = None,
        calculator_model: ValuationModelProtocol | None = None,
    ):
        self.model = model                                  # variant "full"
        self.calculator_model = calculator_model or model   # variant "stats_only"
        self.similar_fn = similar_fn
        self.metrics = metrics or {}
        self.model_name = model_name or self._guess_name()

    # ------------------------------------------------------------------ loading
    @classmethod
    def load(cls, artifacts_dir: Path | None = None) -> "MLService":
        """Import ml.inference from the repo root and load the artifacts once (app startup).

        Never raises: if anything is missing the service is returned in an
        'unavailable' state and only /predict, /explain and /similar answer 503.
        """
        artifacts_dir = Path(artifacts_dir or config.ML_ARTIFACTS_DIR)
        metrics = _read_json(artifacts_dir / "metrics.json")
        repo_root = str(config.REPO_ROOT)  # pickled pipelines reference ml.features
        if repo_root not in sys.path:
            sys.path.insert(0, repo_root)
        try:
            from ml import inference  # type: ignore[import-not-found]

            full = inference.ValuationModel(str(artifacts_dir), variant="full")
            try:
                calc = inference.ValuationModel(str(artifacts_dir), variant="stats_only")
            except Exception as exc:  # noqa: BLE001 - calculator falls back to the full model
                log.warning("stats_only model not available (%s); calculator uses 'full'", exc)
                calc = None

            def similar_fn(player_id: int, k: int = 5, same_position: bool = True):
                return inference.find_similar(player_id, k=k, same_position=same_position,
                                              artifacts_dir=artifacts_dir)

            svc = cls(full, similar_fn, metrics, getattr(full, "model_name", None), calc)
            svc.warm_up()
            log.info("ML model loaded from %s (%s)", artifacts_dir, svc.model_name)
            return svc
        except Exception as exc:  # noqa: BLE001 - startup must not crash the API
            log.warning("ML model NOT loaded (%s: %s) - prediction endpoints return 503",
                        type(exc).__name__, exc)
            return cls(None, None, metrics, model_name="unavailable")

    def warm_up(self) -> None:
        """Build the SHAP explainers and load the similarity index now, so that the first
        user request is not ~1 s slower than the others."""
        sample = {"age": 25.0, "position": "Midfield", "minutes": 1800.0, "appearances": 25,
                  "goals": 2, "assists": 3}
        try:
            for model in {id(m): m for m in (self.model, self.calculator_model) if m}.values():
                if hasattr(model, "warm_up"):      # fold models + all SHAP explainers
                    model.warm_up()
            for use_history in (True, False):
                self.explain(sample, top_k=1, use_history=use_history)
            if self.similar_fn is not None:
                try:
                    self.similar_fn(-1, k=1)
                except KeyError:
                    pass  # expected: the dummy id is unknown, but the index is now cached
        except Exception as exc:  # noqa: BLE001 - warm-up is best effort
            log.warning("ML warm-up failed: %s", exc)

    def _guess_name(self) -> str:
        name = getattr(self.model, "model_name", None)
        if name:
            return str(name)
        for key in ("best_model", "model", "model_name"):
            if isinstance(self.metrics.get(key), str):
                return self.metrics[key]
        return "unavailable" if self.model is None else "unknown"

    @property
    def available(self) -> bool:
        return self.model is not None

    def league_strength(self, league_id: str | None) -> float | None:
        """league_strength the model was trained with (ml/artifacts/league_strength.json)."""
        mapping = getattr(self.model, "league_strength", None) or {}
        return mapping.get(league_id) if league_id else None

    @property
    def league_strength_range(self) -> tuple[float, float] | None:
        """[min, max] league_strength of the training data (feature_list.json, written by
        ml/train.py).  The calculator only accepts values inside it: tree models cannot
        extrapolate, a weaker league would silently be treated as the weakest one."""
        for model in (self.calculator_model, self.model):
            rng = (getattr(model, "training_ranges", None) or {}).get("league_strength")
            if rng:
                return float(rng[0]), float(rng[1])
        mapping = getattr(self.model, "league_strength", None) or {}
        if mapping:  # older artifacts without training_ranges
            return float(min(mapping.values())), float(max(mapping.values()))
        return None

    # ------------------------------------------------------------------ API
    @staticmethod
    def _frame(model: ValuationModelProtocol, features: dict[str, Any]) -> pd.DataFrame:
        """One-row DataFrame; columns the model expects but we lack are added as NaN.

        Extra columns are kept: the ML pipeline selects its own inputs (e.g. league_id
        for the league-strength lookup), so nothing useful is dropped here.
        """
        df = pd.DataFrame([features])
        for col in getattr(model, "feature_names", None) or []:
            if col not in df.columns:
                df[col] = np.nan
        for col in df.columns:  # object columns holding only None -> float NaN
            if df[col].isna().all():
                df[col] = np.nan
        return df

    def _call(self, fn: Callable[[], Any]) -> Any:
        try:
            return fn()
        except ValueError as exc:  # ml.inference.InvalidInputError has Georgian messages
            if _is_georgian(str(exc)):
                raise ModelInputError(str(exc)) from exc
            raise

    def _pick(self, use_history: bool) -> ValuationModelProtocol:
        model = self.model if use_history else self.calculator_model
        if model is None:
            raise ModelUnavailable()
        return model

    def predict(self, features: dict[str, Any], use_history: bool = True) -> float:
        model = self._pick(use_history)
        pred = self._call(lambda: model.predict(self._frame(model, features)))
        return max(float(np.asarray(pred).ravel()[0]), 0.0)

    def explain(self, features: dict[str, Any], top_k: int = 10, use_history: bool = True,
                player_id: int | None = None) -> dict[str, Any]:
        """SHAP explanation.  `player_id` (stored players only) selects the cross-validation
        fold model that produced the player's listed out-of-fold prediction."""
        model = self._pick(use_history)
        kwargs: dict[str, Any] = {"top_k": top_k}
        if player_id is not None:
            kwargs["player_id"] = player_id
        return _clean(self._call(lambda: model.explain(self._frame(model, features), **kwargs)))

    def interval(self, predicted_eur: float, features: dict[str, Any],
                 use_history: bool = True) -> dict[str, Any] | None:
        """Conformal prediction interval {"low_eur", "high_eur", "level", ...} of a calculator
        prediction (ml/intervals.py), or None if the model has no intervals."""
        model = self._pick(use_history)
        fn = getattr(model, "interval", None)
        if fn is None:
            return None

        def num(key: str) -> float | None:
            v = features.get(key)
            return None if v is None else float(v)

        try:
            return _clean(fn(predicted_eur, features.get("position"), age=num("age"),
                             minutes=num("minutes")))
        except Exception as exc:  # noqa: BLE001 - the range is optional, the estimate is not
            log.warning("interval() failed: %s", exc)
            return None

    @property
    def interval_summary(self) -> dict[str, Any] | None:
        """Method + measured coverage of the intervals (GET /meta, About page)."""
        return _clean(getattr(self.model, "interval_summary", None))

    def similar(self, player_id: int, k: int = 5, same_position: bool = True) -> list[dict[str, Any]]:
        if self.similar_fn is None:
            raise ModelUnavailable()
        return _clean(self.similar_fn(player_id, k=k, same_position=same_position))


def _read_json(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except Exception as exc:  # noqa: BLE001
        log.warning("Could not read %s: %s", path, exc)
        return {}
