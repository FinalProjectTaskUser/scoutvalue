"""Player search, profile, SHAP explanation and similar players."""
from __future__ import annotations

import logging
from typing import Literal

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_ml
from ..errors import MODEL_UNAVAILABLE, ApiError
from ..schemas import PlayerDetail, PlayerExplanation, PlayerPage, Position, SimilarPlayer, Status
from ..services import players as repo
from ..services.ml_service import MLService, ModelInputError, ModelUnavailable

router = APIRouter(prefix="/players", tags=["players"])
log = logging.getLogger("scoutvalue.api")

SortKey = Literal["market_value_eur", "predicted_value_eur", "diff_pct", "age", "name"]
PlayerId = Path(..., ge=1, le=2_147_483_647, description="Transfermarkt player id")


@router.get("", response_model=PlayerPage, summary="ფეხბურთელების ძიება და ფილტრაცია")
def list_players(
    q: str | None = Query(None, max_length=100, description="სახელის ნაწილი"),
    league_id: str | None = Query(None, max_length=16),
    club_id: int | None = Query(None, ge=1),
    position: Position | None = None,
    age_min: float | None = Query(None, ge=15, le=45),
    age_max: float | None = Query(None, ge=15, le=45),
    value_min: float | None = Query(None, ge=0),
    value_max: float | None = Query(None, ge=0),
    status: Status | None = None,
    sort: SortKey = "market_value_eur",
    order: Literal["asc", "desc"] = "desc",
    page: int = Query(1, ge=1, le=100_000),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    filters = {
        "q": q.strip() if q else None, "league_id": league_id, "club_id": club_id,
        "position": position, "age_min": age_min, "age_max": age_max,
        "value_min": value_min, "value_max": value_max, "status": status,
    }
    if age_min is not None and age_max is not None and age_min > age_max:
        raise ApiError(422, "მინიმალური ასაკი ვერ იქნება მაქსიმალურზე მეტი", "age_min")
    if value_min is not None and value_max is not None and value_min > value_max:
        raise ApiError(422, "მინიმალური ღირებულება ვერ იქნება მაქსიმალურზე მეტი", "value_min")
    total = repo.count_players(db, filters)
    items = repo.list_players(db, filters, sort, order, page, page_size) if total else []
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/{player_id}", response_model=PlayerDetail, summary="ფეხბურთელის პროფილი")
def get_player(player_id: int = PlayerId, db: Session = Depends(get_db)):
    return repo.get_detail(db, player_id)


@router.get("/{player_id}/explain", response_model=PlayerExplanation,
            summary="SHAP ახსნა: რა განსაზღვრავს პროგნოზს")
def explain_player(
    player_id: int = PlayerId,
    top_k: int = Query(10, ge=1, le=30),
    db: Session = Depends(get_db),
    ml: MLService = Depends(get_ml),
):
    detail = repo.get_detail(db, player_id, with_history=False)
    try:
        explanation = ml.explain(repo.feature_row(detail), top_k=top_k, player_id=player_id)
    except ModelUnavailable:
        raise ApiError(503, MODEL_UNAVAILABLE) from None
    except ModelInputError as exc:  # stored row rejected by the model's own validation
        raise ApiError(422, str(exc)) from None
    # Training players are explained with the cross-validation fold model that did not see
    # them, i.e. the model behind their listed out-of-fold prediction; so
    # predicted_value_eur == listed_predicted_value_eur (asserted in tests/test_real_model.py).
    return {"player_id": player_id, **explanation,
            "listed_predicted_value_eur": detail["predicted_value_eur"],
            "prediction_type": detail["prediction_type"],
            "predicted_low_eur": detail["predicted_low_eur"],
            "predicted_high_eur": detail["predicted_high_eur"],
            "interval_level": detail["interval_level"]}


@router.get("/{player_id}/similar", response_model=list[SimilarPlayer],
            summary="მსგავსი ფეხბურთელები (კოსინუსური მსგავსება)")
def similar_players(
    player_id: int = PlayerId,
    k: int = Query(5, ge=1, le=20),
    db: Session = Depends(get_db),
    ml: MLService = Depends(get_ml),
):
    me = repo.get_detail(db, player_id, with_history=False)  # 404 if unknown
    try:
        # ask for one extra in case the index returns the player himself
        hits = ml.similar(player_id, k=k + 1, same_position=True)
    except ModelUnavailable:
        raise ApiError(503, MODEL_UNAVAILABLE) from None
    except (KeyError, IndexError, ValueError) as exc:
        log.warning("find_similar(%s) failed: %s", player_id, exc)
        return []

    hits = [h for h in hits if int(h["player_id"]) != player_id]
    summaries = repo.get_summaries(db, [int(h["player_id"]) for h in hits])
    result = []
    for h in hits:  # keep similarity order; skip ids not in DB / other positions
        s = summaries.get(int(h["player_id"]))
        if s and s["position"] == me["position"]:
            result.append({**s, "similarity": round(float(h["similarity"]), 4)})
        if len(result) == k:
            break
    return result
