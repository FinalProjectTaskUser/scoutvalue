"""Pydantic v2 request/response schemas (the REST contract from PLAN.md)."""
from __future__ import annotations

import datetime as dt
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic_core import PydanticCustomError

# ---------------------------------------------------------------------------
# Domain constants
# ---------------------------------------------------------------------------
Position = Literal["Goalkeeper", "Defender", "Midfield", "Attack"]
Status = Literal["undervalued", "fair", "overvalued"]
Foot = Literal["left", "right", "both"]

POSITIONS: list[str] = ["Goalkeeper", "Defender", "Midfield", "Attack"]
POSITION_LABELS_KA: dict[str, str] = {
    "Goalkeeper": "მეკარე",
    "Defender": "მცველი",
    "Midfield": "ნახევარმცველი",
    "Attack": "თავდამსხმელი",
}
STATUS_LABELS_KA: dict[str, str] = {
    "undervalued": "ნაკლებად შეფასებული",
    "fair": "სამართლიანი ფასი",
    "overvalued": "ზედმეტად შეფასებული",
}

# Transfermarkt sub-positions grouped by main position (used to validate /predict input)
SUB_POSITIONS: dict[str, set[str]] = {
    "Goalkeeper": {"Goalkeeper"},
    "Defender": {"Centre-Back", "Left-Back", "Right-Back"},
    "Midfield": {
        "Defensive Midfield", "Central Midfield", "Attacking Midfield",
        "Left Midfield", "Right Midfield",
    },
    "Attack": {"Centre-Forward", "Second Striker", "Left Winger", "Right Winger"},
}

# league_strength = median market value (EUR million) of the players of a league in a season
# (ml/etl.py -> ml/artifacts/league_strength.json, e.g. Premier League 18.0, Scotland 0.4).
# PlayerInput only rules out absurd values; the real bounds are the TRAINING range, read from
# the model artifacts at runtime (MLService.league_strength_range, checked in routers/predict.py
# and published by GET /meta), so they can never drift from the trained model.
LEAGUE_STRENGTH_SANITY_MAX = 100.0

# Status rule (Assignment 2, §6.2)
UNDERVALUED_THRESHOLD = 20.0
OVERVALUED_THRESHOLD = -20.0


def outside_interval(actual: float | None, low: float | None, high: float | None) -> bool | None:
    """True if the actual value lies outside the model's prediction interval (a stronger
    signal than the ±20 % status rule); None when the interval or the actual is unknown."""
    if actual is None or low is None or high is None:
        return None
    return bool(actual < low or actual > high)


def compute_status(predicted: float, actual: float | None) -> tuple[float | None, str | None]:
    """Return (diff_pct, status) for a predicted vs actual market value."""
    if actual is None or actual <= 0:
        return None, None
    diff = (predicted - actual) / actual * 100.0
    if diff > UNDERVALUED_THRESHOLD:
        return diff, "undervalued"
    if diff < OVERVALUED_THRESHOLD:
        return diff, "overvalued"
    return diff, "fair"


# ---------------------------------------------------------------------------
# Responses
# ---------------------------------------------------------------------------
class PlayerSummary(BaseModel):
    player_id: int
    name: str
    age: float | None = None
    position: str
    club_name: str | None = None
    league_name: str | None = None
    market_value_eur: float | None = None
    predicted_value_eur: float | None = None
    diff_pct: float | None = None
    status: str | None = None
    image_url: str | None = None
    low_minutes: bool | None = Field(
        None, description="< 300 minutes this season: not used for training, less reliable estimate")
    predicted_low_eur: float | None = Field(
        None, description="lower bound of the conformal prediction interval (interval_level)")
    predicted_high_eur: float | None = Field(
        None, description="upper bound of the conformal prediction interval (interval_level)")
    interval_level: float | None = Field(
        None, description="nominal coverage of the interval, 0.8 = the actual value falls inside "
                          "in ~8 of 10 cases (measured by cross-validation)")
    outside_interval: bool | None = Field(
        None, description="actual value outside the interval: stronger signal than the ±20 % status")


class PlayerPage(BaseModel):
    items: list[PlayerSummary]
    total: int
    page: int
    page_size: int


class SimilarPlayer(PlayerSummary):
    similarity: float


class ValuationPoint(BaseModel):
    date: dt.date
    value_eur: float


class PlayerDetail(PlayerSummary):
    """Summary + every stored attribute/feature + market value history."""

    sub_position: str | None = None
    foot: str | None = None
    height_cm: float | None = None
    nationality: str | None = None
    club_id: int | None = None
    league_id: str | None = None
    league_strength: float | None = None
    season: int | None = None
    snapshot_date: dt.date | None = None
    prediction_type: str | None = None
    minutes: float | None = None
    appearances: int | None = None
    goals: int | None = None
    assists: int | None = None
    yellow_cards: int | None = None
    red_cards: int | None = None
    goals_per90: float | None = None
    assists_per90: float | None = None
    ga_per90: float | None = None
    minutes_share: float | None = None
    contract_months_left: float | None = None
    international_caps: int | None = None
    peak_market_value_eur: float | None = None
    prev_value_eur: float | None = None
    fc_overall: float | None = None
    fc_potential: float | None = None
    fc_pace: float | None = None
    fc_shooting: float | None = None
    fc_passing: float | None = None
    fc_dribbling: float | None = None
    fc_defending: float | None = None
    fc_physic: float | None = None
    valuation_history: list[ValuationPoint] = []


class Contribution(BaseModel):
    model_config = ConfigDict(extra="allow")

    feature: str
    label_ka: str | None = None
    value: float | str | bool | None = None
    shap_log: float
    impact_eur: float


class Explanation(BaseModel):
    model_config = ConfigDict(extra="allow")

    base_value_eur: float
    predicted_value_eur: float
    contributions: list[Contribution]
    variant: str | None = Field(None, description="full (with value history) | stats_only")
    model_scope: str | None = Field(
        None, description="out_of_fold: CV fold model that did not see the player | full_model")
    fold: int | None = None


class PlayerExplanation(Explanation):
    player_id: int
    listed_predicted_value_eur: float | None = Field(
        None, description="value shown in tables (predictions table); equals predicted_value_eur")
    prediction_type: str | None = None
    predicted_low_eur: float | None = None
    predicted_high_eur: float | None = None
    interval_level: float | None = None


class RadarPoint(BaseModel):
    metric: str
    label_ka: str
    p1: float | None = Field(None, description="Percentile (0-100) of player 1 within his position")
    p2: float | None = Field(None, description="Percentile (0-100) of player 2 within his position")


class CompareResponse(BaseModel):
    players: list[PlayerDetail]
    radar: list[RadarPoint]


class NamedItem(BaseModel):
    id: str | int
    name: str


class ClubItem(BaseModel):
    id: int
    name: str
    league_id: str | None = None


class MetaResponse(BaseModel):
    leagues: list[NamedItem]
    positions: list[str]
    position_labels: dict[str, str]
    status_labels: dict[str, str]
    clubs: list[ClubItem]
    age_range: list[float]
    league_strength_range: list[float] | None = Field(
        None, description="[min, max] league_strength of the training data (calculator bounds)")
    league_strengths: list[dict[str, Any]] = Field(
        default_factory=list, description="league_strength of every training league (calculator)")
    metrics: dict[str, Any]
    intervals: dict[str, Any] | None = Field(
        None, description="prediction-interval method and measured coverage (ml/intervals.py)")


class HealthResponse(BaseModel):
    status: str
    players: int
    model: str


class PredictResponse(BaseModel):
    predicted_value_eur: float
    model_variant: str = Field(..., description="full (with value history) | stats_only")
    league_strength: float | None = Field(None, description="league_strength used by the model")
    market_value_eur: float | None = None
    diff_pct: float | None = None
    status: str | None = None
    predicted_low_eur: float | None = Field(None, description="interval lower bound, EUR")
    predicted_high_eur: float | None = Field(None, description="interval upper bound, EUR")
    interval_level: float | None = Field(None, description="nominal coverage, e.g. 0.8")
    outside_interval: bool | None = Field(
        None, description="market_value_eur given and outside the interval")
    explanation: Explanation | None = None


# ---------------------------------------------------------------------------
# Request: POST /predict
# ---------------------------------------------------------------------------
class PlayerInput(BaseModel):
    """Hypothetical player for the value calculator.

    Bounds are deliberately generous but rule out impossible values. Cross-field
    plausibility checks live in `_check_consistency`. Error texts are translated to
    Georgian by app.errors (field labels + message templates).
    """

    model_config = ConfigDict(
        extra="ignore",
        allow_inf_nan=False,          # rejects NaN/Infinity and JSON numbers like 1e400
        str_strip_whitespace=True,
        json_schema_extra={
            "example": {
                "age": 23, "position": "Attack", "sub_position": "Left Winger",
                "league_id": "GB1", "minutes": 2400, "appearances": 30, "goals": 12,
                "assists": 7, "height_cm": 180, "foot": "right",
                "contract_months_left": 30, "international_caps": 12,
                "fc_overall": 80, "fc_pace": 88, "market_value_eur": 35000000,
            }
        },
    )

    age: float = Field(..., ge=15, le=45)
    position: Position
    sub_position: str | None = Field(None, max_length=48)
    league_id: str | None = Field(None, min_length=1, max_length=16)
    league_strength: float | None = Field(
        None, gt=0, le=LEAGUE_STRENGTH_SANITY_MAX,
        description="EUR million (league median value); must lie in /meta league_strength_range")
    minutes: float = Field(..., ge=0, le=6000)
    appearances: int = Field(..., ge=0, le=80)
    goals: int = Field(..., ge=0, le=150)
    assists: int = Field(..., ge=0, le=150)
    yellow_cards: int = Field(0, ge=0, le=40)
    red_cards: int = Field(0, ge=0, le=10)
    height_cm: float | None = Field(None, ge=140, le=220)
    foot: Foot | None = None
    contract_months_left: float | None = Field(None, ge=0, le=120)
    international_caps: int | None = Field(None, ge=0, le=300)
    # optional valuation history: if given, the more accurate "full" model variant is used
    prev_value_eur: float | None = Field(None, ge=0, le=500_000_000)
    peak_market_value_eur: float | None = Field(None, ge=0, le=500_000_000)
    fc_overall: float | None = Field(None, ge=1, le=99)
    fc_potential: float | None = Field(None, ge=1, le=99)
    fc_pace: float | None = Field(None, ge=1, le=99)
    fc_shooting: float | None = Field(None, ge=1, le=99)
    fc_passing: float | None = Field(None, ge=1, le=99)
    fc_dribbling: float | None = Field(None, ge=1, le=99)
    fc_defending: float | None = Field(None, ge=1, le=99)
    fc_physic: float | None = Field(None, ge=1, le=99)
    market_value_eur: float | None = Field(None, gt=0, le=500_000_000)

    @model_validator(mode="after")
    def _check_consistency(self) -> "PlayerInput":
        """Cross-field plausibility rules; messages are already in Georgian."""
        def fail(code: str, msg: str) -> None:
            raise PydanticCustomError(code, msg)

        if self.league_id is None and self.league_strength is None:
            fail("league_required", "მიუთითეთ ლიგა (league_id) ან ლიგის სიძლიერე (league_strength)")
        if self.sub_position and self.sub_position not in SUB_POSITIONS[self.position]:
            fail("sub_position_mismatch",
                 f"ქვეპოზიცია „{self.sub_position}“ არ შეესაბამება პოზიციას „{self.position}“")
        if self.appearances == 0 and (self.minutes > 0 or self.goals > 0 or self.assists > 0):
            fail("no_appearances",
                 "თუ მატჩების რაოდენობა 0-ია, წუთები, გოლები და საგოლე გადაცემებიც 0 უნდა იყოს")
        if self.minutes > self.appearances * 120:
            fail("minutes_vs_appearances",
                 "სათამაშო წუთები ვერ აღემატება მატჩების რაოდენობას × 120 წუთს")
        if self.goals > self.appearances * 10:
            fail("goals_vs_appearances",
                 "გოლების რაოდენობა არარეალურია: მაქსიმუმ 10 გოლი ერთ მატჩზე")
        if self.assists > self.appearances * 10:
            fail("assists_vs_appearances",
                 "საგოლე გადაცემების რაოდენობა არარეალურია: მაქსიმუმ 10 ერთ მატჩზე")
        if self.red_cards > self.appearances:
            fail("red_cards_vs_appearances", "ბარათების რაოდენობა ვერ აღემატება მატჩების რაოდენობას")
        if self.yellow_cards > self.appearances * 2:
            fail("yellow_cards_vs_appearances", "ბარათების რაოდენობა ვერ აღემატება მატჩების რაოდენობას")
        if (self.prev_value_eur is not None and self.peak_market_value_eur is not None
                and self.peak_market_value_eur < self.prev_value_eur):
            fail("peak_lt_prev", "პიკური ღირებულება ვერ იქნება წინა ღირებულებაზე ნაკლები")
        if (self.fc_overall is not None and self.fc_potential is not None
                and self.fc_potential < self.fc_overall):
            fail("potential_lt_overall", "FC პოტენციალი ვერ იქნება საერთო რეიტინგზე ნაკლები")
        return self
