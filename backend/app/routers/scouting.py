"""Scouting tools: two-player comparison (radar) and the undervalued-players list."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..db import get_db
from ..errors import ApiError
from ..schemas import CompareResponse, PlayerSummary, Position
from ..services import players as repo
from ..services.radar import build_radar

router = APIRouter(tags=["scouting"])

COMPARE_IDS_MSG = "შედარებისთვის მიუთითეთ ზუსტად 2 ფეხბურთელის ID, მაგ.: ids=1,2"


def _parse_ids(raw: str) -> list[int]:
    """'12, 34' -> [12, 34]; anything else -> Georgian 422."""
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    if len(parts) != 2:
        raise ApiError(422, COMPARE_IDS_MSG, "ids")
    try:
        ids = [int(p) for p in parts]
    except ValueError:
        raise ApiError(422, "ფეხბურთელის ID უნდა იყოს მთელი რიცხვი", "ids") from None
    if any(i < 1 for i in ids):
        raise ApiError(422, "ფეხბურთელის ID უნდა იყოს დადებითი რიცხვი", "ids")
    if ids[0] == ids[1]:
        raise ApiError(422, "აირჩიეთ ორი განსხვავებული ფეხბურთელი", "ids")
    return ids


@router.get("/compare", response_model=CompareResponse, summary="ორი ფეხბურთელის შედარება")
def compare(
    ids: str = Query(..., max_length=50, description="ორი ID მძიმით, მაგ. 1,2"),
    db: Session = Depends(get_db),
):
    a, b = _parse_ids(ids)
    p1, p2 = repo.get_detail(db, a), repo.get_detail(db, b)  # 404 if either is missing
    return {"players": [p1, p2], "radar": build_radar(db, p1, p2)}


# Scout defaults of GET /undervalued.  Without them the list is dominated by fringe players
# valued at EUR 25-75k with a handful of minutes, for whom a model error of a few hundred
# thousand euros already reads as "+2000 %".  On the final data (6,514 players):
#   * 822 of the 1,943 "undervalued" players are worth < EUR 500k and 672 have < 300 minutes;
#   * below EUR 200k the median |diff| is 29 % (vs 17 % above EUR 500k) and 51 % of the players
#     are flagged undervalued - regression to the mean of the log-scale model, not scouting signal.
# EUR 500k is the 28th percentile of market values (median EUR 1.5M) and roughly the 25th
# percentile in the mid-ranked leagues (Portugal 0.4M, Belgium 0.45M, Russia 0.6M).
UNDERVALUED_VALUE_MIN_DEFAULT = 500_000


@router.get("/undervalued", response_model=list[PlayerSummary],
            summary="ნაკლებად შეფასებული ფეხბურთელები (diff_pct კლებადობით)",
            description="status = undervalued (±20 % rule, Assignment 2). With strong_only=true only "
                        "players whose actual value is below the 80 % prediction interval.")
def undervalued(
    position: Position | None = None,
    age_max: float | None = Query(None, ge=15, le=45),
    budget_max: float | None = Query(None, gt=0, description="მაქს. ფაქტობრივი ღირებულება, EUR"),
    value_min: float = Query(UNDERVALUED_VALUE_MIN_DEFAULT, ge=0,
                             description="მინ. ფაქტობრივი ღირებულება, EUR (ნაგულისხმევი 500 000)"),
    include_low_minutes: bool = Query(
        False, description="ჩართე < 300 წუთის მქონე ფეხბურთელებიც (შეფასება ნაკლებად სანდოა)"),
    league_id: str | None = Query(None, max_length=16),
    strong_only: bool = Query(
        False, description="მხოლოდ ძლიერი სიგნალი: ფაქტობრივი ღირებულება 80%-იანი "
                           "სანდოობის დიაპაზონის ქვედა ზღვარზე დაბალია"),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    if budget_max is not None and value_min > budget_max:
        raise ApiError(422, "მინიმალური ღირებულება ვერ იქნება მაქსიმალურ ბიუჯეტზე მეტი", "value_min")
    filters = {"position": position, "age_max": age_max, "value_min": value_min or None,
               "value_max": budget_max, "league_id": league_id, "status": "undervalued",
               "exclude_low_minutes": not include_low_minutes, "below_interval": strong_only}
    return repo.list_players(db, filters, sort="diff_pct", order="desc", page=1, page_size=limit)
