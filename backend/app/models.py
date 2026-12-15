"""ORM models = PostgreSQL schema.

    leagues 1─* clubs 1─* players 1─1 player_stats      (season snapshot features)
                                   1─* valuations        (market value history)
                                   1─1 predictions       (model output per player)

`players` keeps the columns used for filtering/sorting in the search table
(age, position, league, market value) so the list endpoint needs only cheap joins.
`player_stats` holds the full feature snapshot the ML model was trained on.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class League(Base):
    __tablename__ = "leagues"

    id: Mapped[str] = mapped_column(String(16), primary_key=True)  # Transfermarkt code, e.g. "GB1"
    name: Mapped[str] = mapped_column(String(128))
    country: Mapped[str | None] = mapped_column(String(64))
    strength: Mapped[float | None] = mapped_column(Float)  # league_strength feature (latest season)


class Club(Base):
    __tablename__ = "clubs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(String(160))
    league_id: Mapped[str | None] = mapped_column(
        ForeignKey("leagues.id", ondelete="SET NULL"), index=True
    )


class Player(Base):
    __tablename__ = "players"

    player_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(String(160))
    # lower-case name without diacritics (app.text_utils.fold) for accent-insensitive search
    search_name: Mapped[str] = mapped_column(String(160))
    age: Mapped[float | None] = mapped_column(Float)  # age at the snapshot date
    position: Mapped[str] = mapped_column(String(16))  # Goalkeeper|Defender|Midfield|Attack
    sub_position: Mapped[str | None] = mapped_column(String(48))
    foot: Mapped[str | None] = mapped_column(String(8))
    height_cm: Mapped[float | None] = mapped_column(Float)
    nationality: Mapped[str | None] = mapped_column(String(80))
    club_id: Mapped[int | None] = mapped_column(ForeignKey("clubs.id", ondelete="SET NULL"))
    league_id: Mapped[str | None] = mapped_column(ForeignKey("leagues.id", ondelete="SET NULL"))
    market_value_eur: Mapped[float | None] = mapped_column(Float)  # actual (target) value
    image_url: Mapped[str | None] = mapped_column(String(512))

    __table_args__ = (
        Index("ix_players_name_lower", func.lower(name)),  # sort by name
        Index("ix_players_search_name", "search_name"),
        Index("ix_players_league_id", "league_id"),
        Index("ix_players_club_id", "club_id"),
        Index("ix_players_position_age", "position", "age"),
        Index("ix_players_market_value", "market_value_eur"),
    )


class PlayerStats(Base):
    """Feature snapshot of the player's latest season (one row per player)."""

    __tablename__ = "player_stats"

    player_id: Mapped[int] = mapped_column(
        ForeignKey("players.player_id", ondelete="CASCADE"), primary_key=True
    )
    season: Mapped[int | None] = mapped_column(Integer)
    snapshot_date: Mapped[dt.date | None] = mapped_column(Date)  # date of the market value used as target
    low_minutes: Mapped[bool | None] = mapped_column(Boolean)  # < 300 min: excluded from training
    league_strength: Mapped[float | None] = mapped_column(Float)
    minutes: Mapped[float | None] = mapped_column(Float)
    appearances: Mapped[int | None] = mapped_column(Integer)
    goals: Mapped[int | None] = mapped_column(Integer)
    assists: Mapped[int | None] = mapped_column(Integer)
    yellow_cards: Mapped[int | None] = mapped_column(Integer)
    red_cards: Mapped[int | None] = mapped_column(Integer)
    goals_per90: Mapped[float | None] = mapped_column(Float)
    assists_per90: Mapped[float | None] = mapped_column(Float)
    ga_per90: Mapped[float | None] = mapped_column(Float)
    minutes_share: Mapped[float | None] = mapped_column(Float)
    contract_months_left: Mapped[float | None] = mapped_column(Float)
    international_caps: Mapped[int | None] = mapped_column(Integer)
    peak_market_value_eur: Mapped[float | None] = mapped_column(Float)
    prev_value_eur: Mapped[float | None] = mapped_column(Float)  # last value >= 6 months before snapshot
    # EA Sports FC attributes (null when the player could not be matched)
    fc_overall: Mapped[float | None] = mapped_column(Float)
    fc_potential: Mapped[float | None] = mapped_column(Float)
    fc_pace: Mapped[float | None] = mapped_column(Float)
    fc_shooting: Mapped[float | None] = mapped_column(Float)
    fc_passing: Mapped[float | None] = mapped_column(Float)
    fc_dribbling: Mapped[float | None] = mapped_column(Float)
    fc_defending: Mapped[float | None] = mapped_column(Float)
    fc_physic: Mapped[float | None] = mapped_column(Float)


class Valuation(Base):
    """Historical Transfermarkt market values (for the profile chart)."""

    __tablename__ = "valuations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.player_id", ondelete="CASCADE"))
    date: Mapped[dt.date] = mapped_column(Date)
    value_eur: Mapped[float] = mapped_column(Float)

    __table_args__ = (Index("ix_valuations_player_date", "player_id", "date"),)


class Prediction(Base):
    """Model output for each stored player (written by ml/train.py + ml/intervals.py,
    loaded by load_db.py)."""

    __tablename__ = "predictions"

    player_id: Mapped[int] = mapped_column(
        ForeignKey("players.player_id", ondelete="CASCADE"), primary_key=True
    )
    predicted_value_eur: Mapped[float] = mapped_column(Float)
    diff_pct: Mapped[float | None] = mapped_column(Float)  # (pred - actual) / actual * 100
    status: Mapped[str | None] = mapped_column(String(16))  # undervalued|fair|overvalued
    model_name: Mapped[str | None] = mapped_column(String(32))
    # out_of_fold (honest CV prediction) | model_low_minutes (player not used for training) | ...
    prediction_type: Mapped[str | None] = mapped_column(String(32))
    # conformal prediction interval (ml/intervals.py -> data/processed/intervals.parquet);
    # NULL when the intervals were not built or are stale (computed for other predictions)
    pred_low_eur: Mapped[float | None] = mapped_column(Float)
    pred_high_eur: Mapped[float | None] = mapped_column(Float)
    interval_level: Mapped[float | None] = mapped_column(Float)  # nominal coverage, e.g. 0.8
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, server_default=func.now())

    __table_args__ = (
        Index("ix_predictions_diff_pct", "diff_pct"),
        Index("ix_predictions_predicted_value", "predicted_value_eur"),
        Index("ix_predictions_status_diff", "status", "diff_pct"),
    )
