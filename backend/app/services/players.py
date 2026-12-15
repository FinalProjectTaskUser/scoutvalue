"""Query helpers shared by the routers (a small repository layer).

All SQL is built with SQLAlchemy expressions and bound parameters; user-supplied
sort keys are mapped through a whitelist, never interpolated into SQL.
"""
from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from ..errors import PLAYER_NOT_FOUND, ApiError
from ..models import Club, League, Player, PlayerStats, Prediction, Valuation
from ..schemas import outside_interval
from ..text_utils import search_terms

# Columns of PlayerSummary in response order
SUMMARY_COLUMNS = (
    Player.player_id,
    Player.name,
    Player.age,
    Player.position,
    Club.name.label("club_name"),
    League.name.label("league_name"),
    Player.market_value_eur,
    Prediction.predicted_value_eur,
    Prediction.diff_pct,
    Prediction.status,
    Player.image_url,
    PlayerStats.low_minutes,
    Prediction.pred_low_eur.label("predicted_low_eur"),
    Prediction.pred_high_eur.label("predicted_high_eur"),
    Prediction.interval_level,
)

# Extra columns for PlayerDetail (and the ML feature row)
DETAIL_COLUMNS = (
    Player.sub_position,
    Player.foot,
    Player.height_cm,
    Player.nationality,
    Player.club_id,
    Player.league_id,
    PlayerStats.season,
    PlayerStats.snapshot_date,
    Prediction.prediction_type,
    PlayerStats.league_strength,
    PlayerStats.minutes,
    PlayerStats.appearances,
    PlayerStats.goals,
    PlayerStats.assists,
    PlayerStats.yellow_cards,
    PlayerStats.red_cards,
    PlayerStats.goals_per90,
    PlayerStats.assists_per90,
    PlayerStats.ga_per90,
    PlayerStats.minutes_share,
    PlayerStats.contract_months_left,
    PlayerStats.international_caps,
    PlayerStats.peak_market_value_eur,
    PlayerStats.prev_value_eur,
    PlayerStats.fc_overall,
    PlayerStats.fc_potential,
    PlayerStats.fc_pace,
    PlayerStats.fc_shooting,
    PlayerStats.fc_passing,
    PlayerStats.fc_dribbling,
    PlayerStats.fc_defending,
    PlayerStats.fc_physic,
)

# Whitelisted sort keys -> SQL expressions (protects against SQL injection)
SORT_COLUMNS = {
    "market_value_eur": Player.market_value_eur,
    "predicted_value_eur": Prediction.predicted_value_eur,
    "diff_pct": Prediction.diff_pct,
    "age": Player.age,
    "name": func.lower(Player.name),
}


def _joined(stmt: Select) -> Select:
    """Attach the joins needed by SUMMARY_COLUMNS / DETAIL_COLUMNS."""
    return (
        stmt.select_from(Player)
        .outerjoin(Club, Club.id == Player.club_id)
        .outerjoin(League, League.id == Player.league_id)
        .outerjoin(Prediction, Prediction.player_id == Player.player_id)
        .outerjoin(PlayerStats, PlayerStats.player_id == Player.player_id)
    )


def summary_query() -> Select:
    return _joined(select(*SUMMARY_COLUMNS))


def detail_query() -> Select:
    return _joined(select(*SUMMARY_COLUMNS, *DETAIL_COLUMNS))


def apply_filters(stmt: Select, f: dict[str, Any]) -> Select:
    """Apply the optional filters of GET /players and GET /undervalued."""
    # every word of the query must occur in the accent-folded name ("odegaard" finds
    # "Ødegaard", "saka bukayo" finds "Bukayo Saka", Georgian script is transliterated);
    # LIKE wildcards are escaped, Postgres uses the pg_trgm GIN index created by load_db.py
    for word in search_terms(f.get("q")):
        stmt = stmt.where(Player.search_name.contains(word, autoescape=True))
    if f.get("league_id"):
        stmt = stmt.where(Player.league_id == f["league_id"])
    if f.get("club_id") is not None:
        stmt = stmt.where(Player.club_id == f["club_id"])
    if f.get("position"):
        stmt = stmt.where(Player.position == f["position"])
    if f.get("age_min") is not None:
        stmt = stmt.where(Player.age >= f["age_min"])
    if f.get("age_max") is not None:
        stmt = stmt.where(Player.age <= f["age_max"])
    if f.get("value_min") is not None:
        stmt = stmt.where(Player.market_value_eur >= f["value_min"])
    if f.get("value_max") is not None:
        stmt = stmt.where(Player.market_value_eur <= f["value_max"])
    if f.get("status"):
        stmt = stmt.where(Prediction.status == f["status"])
    if f.get("below_interval"):
        # strong signal: the actual value is below the whole prediction interval
        stmt = stmt.where(Player.market_value_eur < Prediction.pred_low_eur)
    if f.get("exclude_low_minutes"):
        # < 300 minutes: not used for training, prediction much less reliable
        low = select(PlayerStats.player_id).where(PlayerStats.low_minutes.is_(True))
        stmt = stmt.where(Player.player_id.not_in(low))
    return stmt


def count_players(db: Session, filters: dict[str, Any]) -> int:
    stmt = select(func.count()).select_from(Player)
    if filters.get("status") or filters.get("below_interval"):  # need the predictions join
        stmt = stmt.outerjoin(Prediction, Prediction.player_id == Player.player_id)
    return db.scalar(apply_filters(stmt, filters)) or 0


def list_players(
    db: Session, filters: dict[str, Any], sort: str, order: str, page: int, page_size: int
) -> list[dict[str, Any]]:
    col = SORT_COLUMNS[sort]
    direction = col.desc() if order == "desc" else col.asc()
    stmt = (
        apply_filters(summary_query(), filters)
        .order_by(direction.nulls_last(), Player.player_id)  # stable pagination
        .limit(page_size)
        .offset((page - 1) * page_size)
    )
    return [_as_dict(r) for r in db.execute(stmt)]


def _as_dict(row) -> dict[str, Any]:
    """Result row -> dict, plus the derived `outside_interval` flag."""
    d = dict(row._mapping)
    d["outside_interval"] = outside_interval(
        d.get("market_value_eur"), d.get("predicted_low_eur"), d.get("predicted_high_eur"))
    return d


def get_summaries(db: Session, ids: Sequence[int]) -> dict[int, dict[str, Any]]:
    """player_id -> summary dict for the given ids (unordered)."""
    if not ids:
        return {}
    rows = db.execute(summary_query().where(Player.player_id.in_(list(ids))))
    return {r.player_id: _as_dict(r) for r in rows}


def get_detail(db: Session, player_id: int, with_history: bool = True) -> dict[str, Any]:
    """Full player record; raises a Georgian 404 if it does not exist."""
    row = db.execute(detail_query().where(Player.player_id == player_id)).first()
    if row is None:
        raise ApiError(404, PLAYER_NOT_FOUND)
    data = _as_dict(row)
    if with_history:
        hist = db.execute(
            select(Valuation.date, Valuation.value_eur)
            .where(Valuation.player_id == player_id)
            .order_by(Valuation.date)
        )
        data["valuation_history"] = [{"date": d, "value_eur": v} for d, v in hist]
    return data


def feature_row(detail: dict[str, Any]) -> dict[str, Any]:
    """Model input features for a stored player (same column names as the parquet)."""
    # MLService reindexes to model.feature_names, so extra keys are harmless;
    # we only remove outputs of the model itself and presentation-only fields.
    drop = {"predicted_value_eur", "diff_pct", "status", "prediction_type", "image_url",
            "valuation_history", "predicted_low_eur", "predicted_high_eur", "interval_level",
            "outside_interval"}
    return {k: v for k, v in detail.items() if k not in drop}
