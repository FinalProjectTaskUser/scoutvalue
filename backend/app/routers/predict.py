"""POST /predict - market value calculator for a hypothetical player."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_ml
from ..errors import MODEL_UNAVAILABLE, ApiError, fmt_num
from ..models import League
from ..schemas import PlayerInput, PredictResponse, compute_status, outside_interval
from ..services.ml_service import MLService, ModelInputError, ModelUnavailable

router = APIRouter(tags=["prediction"])


def build_features(inp: PlayerInput, league: League | None, ml: MLService) -> dict[str, Any]:
    """Raw model inputs for the calculator.

    Engineered features (per-90 rates, minutes share, age², log values ...) are derived
    inside the ML pipeline (ml/features.py FeatureBuilder), so the calculator and the
    training data always use exactly the same formulas.
    """
    feats: dict[str, Any] = inp.model_dump(exclude={"market_value_eur"})
    if inp.league_strength is None and league is not None:
        # prefer the value the model was trained with; fall back to the DB value
        feats["league_strength"] = ml.league_strength(league.id) or league.strength
    if league is not None:
        feats["league_name"] = league.name
    return feats


def check_league_strength(value: float, ml: MLService) -> None:
    """A custom league strength must lie inside the training range.

    Tree models cannot extrapolate: for a weaker league than the weakest training league
    (e.g. Georgia's Erovnuli Liga) the model would silently answer as for the weakest one,
    so the API refuses instead of pretending to know.
    """
    rng = ml.league_strength_range
    if rng is not None and not rng[0] <= value <= rng[1]:
        raise ApiError(
            422,
            f"ლიგის სიძლიერე უნდა იყოს {fmt_num(rng[0])}-დან {fmt_num(rng[1])}-მდე "
            "(მოდელის სასწავლო მონაცემების დიაპაზონი)",
            "league_strength",
        )


@router.post("/predict", response_model=PredictResponse, summary="საბაზრო ღირებულების პროგნოზი")
def predict(inp: PlayerInput, db: Session = Depends(get_db), ml: MLService = Depends(get_ml)):
    league = None
    if inp.league_id is not None:
        league = db.get(League, inp.league_id)
        if league is None:
            raise ApiError(422, f"ლიგა „{inp.league_id}“ ვერ მოიძებნა", "league_id")
    if inp.league_strength is not None:
        check_league_strength(inp.league_strength, ml)
    features = build_features(inp, league, ml)
    # valuation history known -> the more accurate "full" model; otherwise "stats_only"
    use_history = inp.prev_value_eur is not None or inp.peak_market_value_eur is not None

    try:
        predicted = ml.predict(features, use_history=use_history)
        explanation = ml.explain(features, top_k=10, use_history=use_history)
        interval = ml.interval(predicted, features, use_history=use_history) or {}
    except ModelUnavailable:
        raise ApiError(503, MODEL_UNAVAILABLE) from None
    except ModelInputError as exc:
        raise ApiError(422, str(exc)) from None

    diff_pct, status = compute_status(predicted, inp.market_value_eur)
    low, high = interval.get("low_eur"), interval.get("high_eur")
    return {
        "predicted_value_eur": round(predicted, 2),
        "model_variant": "full" if use_history else "stats_only",
        "league_strength": features.get("league_strength"),
        "market_value_eur": inp.market_value_eur,
        "diff_pct": None if diff_pct is None else round(diff_pct, 2),
        "status": status,
        "predicted_low_eur": None if low is None else round(low, 2),
        "predicted_high_eur": None if high is None else round(high, 2),
        "interval_level": interval.get("level"),
        "outside_interval": outside_interval(inp.market_value_eur, low, high),
        "explanation": explanation,
    }
