"""GET /health and GET /meta (dropdown values for the frontend filters)."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_ml
from ..models import Club, League, Player
from ..schemas import (
    POSITION_LABELS_KA,
    POSITIONS,
    STATUS_LABELS_KA,
    HealthResponse,
    MetaResponse,
)
from ..services.ml_service import MLService

router = APIRouter(tags=["meta"])


@router.get("/health", response_model=HealthResponse, summary="სერვისის მდგომარეობა")
def health(db: Session = Depends(get_db), ml: MLService = Depends(get_ml)):
    try:
        n = db.scalar(select(func.count()).select_from(Player)) or 0
    except SQLAlchemyError:
        return JSONResponse(status_code=503,
                            content={"status": "db_unavailable", "players": 0, "model": ml.model_name})
    return {"status": "ok", "players": n, "model": ml.model_name}


@router.get("/meta", response_model=MetaResponse, summary="ფილტრების მნიშვნელობები და მოდელის მეტრიკები")
def meta(db: Session = Depends(get_db), ml: MLService = Depends(get_ml)):
    # only leagues/clubs that actually have players (keeps dropdowns short)
    league_ids = select(Player.league_id).distinct().scalar_subquery()
    leagues = db.execute(
        select(League.id, League.name).where(League.id.in_(league_ids)).order_by(League.name)
    ).all()
    club_ids = select(Player.club_id).distinct().scalar_subquery()
    clubs = db.execute(
        select(Club.id, Club.name, Club.league_id).where(Club.id.in_(club_ids)).order_by(Club.name)
    ).all()
    age_min, age_max = db.execute(select(func.min(Player.age), func.max(Player.age))).one()
    # calculator: league strengths the model was trained with (DB copy if the model is missing)
    names = dict(db.execute(select(League.id, League.name)).all())
    trained = getattr(ml.model, "league_strength", None) or {}
    if not trained:
        trained = dict(db.execute(select(League.id, League.strength)
                                  .where(League.strength.is_not(None))).all())
    strengths = sorted(({"id": i, "name": names.get(i, i), "league_strength": float(v)}
                        for i, v in trained.items()), key=lambda d: -d["league_strength"])
    ls_range = ml.league_strength_range
    if ls_range is None and strengths:
        ls_range = (strengths[-1]["league_strength"], strengths[0]["league_strength"])
    return {
        "leagues": [{"id": i, "name": n} for i, n in leagues],
        "positions": POSITIONS,
        "position_labels": POSITION_LABELS_KA,
        "status_labels": STATUS_LABELS_KA,
        "clubs": [{"id": i, "name": n, "league_id": lg} for i, n, lg in clubs],
        "age_range": [age_min or 15, age_max or 45],
        "league_strength_range": list(ls_range) if ls_range else None,  # /predict bounds
        "league_strengths": strengths,
        "metrics": ml.metrics,
        "intervals": ml.interval_summary,
    }
