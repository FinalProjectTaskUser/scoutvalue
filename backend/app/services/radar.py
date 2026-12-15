"""Radar chart data for GET /compare: percentile of each metric within the position group."""
from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Player, PlayerStats

# metric -> Georgian label (order = order of radar axes)
RADAR_METRICS: dict[str, str] = {
    "goals_per90": "გოლები 90 წუთში",
    "assists_per90": "საგოლე გადაცემები 90 წუთში",
    "minutes": "სათამაშო წუთები",
    "fc_pace": "სისწრაფე",
    "fc_shooting": "დარტყმა",
    "fc_passing": "პასი",
    "fc_dribbling": "დრიბლინგი",
    "fc_defending": "დაცვა",
    "fc_physic": "ფიზიკა",
}


def position_percentiles(db: Session, player: dict[str, Any]) -> dict[str, float | None]:
    """Percentile rank (0-100) of the player's metrics among players of the same position.

    percentile = (#below + 0.5 * #equal) / #non-null * 100  (standard "mid-rank" definition)
    Computed in ONE aggregate query: for every metric we count the non-null values,
    the values below and the values equal to the player's value.
    """
    metrics = {m: player.get(m) for m in RADAR_METRICS}
    present = {m: v for m, v in metrics.items() if v is not None}
    result: dict[str, float | None] = {m: None for m in RADAR_METRICS}
    if not present:
        return result

    aggs = []
    for m, v in present.items():
        col = getattr(PlayerStats, m)
        aggs += [
            func.count(col),
            func.count().filter(col < v),
            func.count().filter(col == v),
        ]
    stmt = (
        select(*aggs)
        .select_from(PlayerStats)
        .join(Player, Player.player_id == PlayerStats.player_id)
        .where(Player.position == player["position"])
    )
    row = db.execute(stmt).one()
    for i, m in enumerate(present):
        n, below, equal = row[3 * i: 3 * i + 3]
        if n:
            result[m] = round((below + 0.5 * equal) / n * 100.0, 1)
    return result


def build_radar(db: Session, p1: dict[str, Any], p2: dict[str, Any]) -> list[dict[str, Any]]:
    """Radar points for two players; metrics missing for both players are skipped."""
    pc1, pc2 = position_percentiles(db, p1), position_percentiles(db, p2)
    return [
        {"metric": m, "label_ka": label, "p1": pc1[m], "p2": pc2[m]}
        for m, label in RADAR_METRICS.items()
        if not (pc1[m] is None and pc2[m] is None)
    ]
