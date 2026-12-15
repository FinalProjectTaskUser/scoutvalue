"""
ScoutValue — central configuration for the data / ML pipeline.

All paths, constants and the Georgian feature labels used by the UI and by
SHAP explanations live here, so every other module (etl, features, train,
inference) shares exactly the same definitions.
"""
from __future__ import annotations

from pathlib import Path

# --------------------------------------------------------------------------
# Paths
# --------------------------------------------------------------------------
ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
ARTIFACTS_DIR = ROOT_DIR / "ml" / "artifacts"
FIGURES_DIR = ROOT_DIR / "reports" / "figures"
REPORTS_DIR = ROOT_DIR / "reports"

# Raw input files (Kaggle: davidcariboo/player-scores + EA Sports FC 24 complete)
RAW_FILES = {
    "players": RAW_DIR / "players.csv",
    "valuations": RAW_DIR / "player_valuations.csv",
    "appearances": RAW_DIR / "appearances.csv",
    "clubs": RAW_DIR / "clubs.csv",
    "competitions": RAW_DIR / "competitions.csv",
    "fc_players": RAW_DIR / "male_players.csv",
}

# Processed outputs (data contract, see PLAN.md)
PLAYERS_FEATURES_PATH = PROCESSED_DIR / "players_features.parquet"
PANEL_PATH = PROCESSED_DIR / "snapshots_panel.parquet"        # all season snapshots (temporal validation)
PREDICTIONS_PATH = PROCESSED_DIR / "predictions.parquet"
VALUATION_HISTORY_PATH = PROCESSED_DIR / "valuation_history.parquet"
FC_MATCHES_PATH = PROCESSED_DIR / "fc_matches.parquet"

# --------------------------------------------------------------------------
# Pipeline constants
# --------------------------------------------------------------------------
RANDOM_STATE = 42
N_JOBS = 2                     # the build machine has 2 cores
MIN_MINUTES_TRAIN = 300        # Assignment 2: players with < 300 minutes are excluded from training
PANEL_FIRST_SEASON = 2016      # first season used to build historical snapshots
PREV_VALUE_MIN_GAP_DAYS = 182  # "previous value" must be at least ~6 months older than the snapshot
STATUS_THRESHOLD_PCT = 20.0    # Assignment 2 §6.2: ±20 % → under/overvalued

# Transfermarkt domestic leagues for which appearances (minutes, goals, …) are
# available in the dataset. Snapshots in other leagues would have no stats, so
# they are excluded.  Values: readable league name and country.
COVERED_LEAGUES = {
    "GB1": ("Premier League", "England"),
    "ES1": ("LaLiga", "Spain"),
    "IT1": ("Serie A", "Italy"),
    "L1": ("Bundesliga", "Germany"),
    "FR1": ("Ligue 1", "France"),
    "NL1": ("Eredivisie", "Netherlands"),
    "PO1": ("Liga Portugal", "Portugal"),
    "BE1": ("Jupiler Pro League", "Belgium"),
    "TR1": ("Süper Lig", "Türkiye"),
    "RU1": ("Russian Premier Liga", "Russia"),
    "SC1": ("Scottish Premiership", "Scotland"),
    "GR1": ("Super League 1", "Greece"),
    "UKR1": ("Ukrainian Premier League", "Ukraine"),
    "DK1": ("Superliga", "Denmark"),
}

POSITIONS = ["Goalkeeper", "Defender", "Midfield", "Attack"]
POSITIONS_KA = {
    "Goalkeeper": "მეკარე",
    "Defender": "მცველი",
    "Midfield": "ნახევარმცველი",
    "Attack": "თავდამსხმელი",
}

# EA FC face attributes (copied as fc_<name>).  FIFA/FC version V was released
# in September of year 2000+V-1, i.e. it describes season S = 1999+V.
FC_ATTRS = ["overall", "potential", "pace", "shooting", "passing", "dribbling", "defending", "physic"]
FC_COLS = [f"fc_{a}" for a in FC_ATTRS]
FC_OUTFIELD_ATTRS = ["fc_pace", "fc_shooting", "fc_passing", "fc_dribbling", "fc_defending", "fc_physic"]
FC_LATEST_VERSION = 24

# --------------------------------------------------------------------------
# Model input schema
# --------------------------------------------------------------------------
# Raw columns accepted by the model pipeline (anything missing is treated as NaN
# and imputed inside the pipeline, so the /predict calculator can send partial input).
CATEGORICAL_INPUTS = ["position", "sub_position", "foot"]
NUMERIC_INPUTS_STATS = [
    "age", "height_cm", "league_strength", "minutes", "appearances", "goals", "assists",
    "yellow_cards", "red_cards", "minutes_share", "contract_months_left", "international_caps",
    *FC_COLS,
]
HISTORY_INPUTS = ["prev_value_eur", "peak_market_value_eur"]
VARIANTS = {
    # "full": uses the player's valuation history (strongest, used for players in the DB)
    "full": NUMERIC_INPUTS_STATS + HISTORY_INPUTS,
    # "stats_only": no valuation history — used by the /predict calculator for new players
    "stats_only": NUMERIC_INPUTS_STATS,
}
REQUIRED_INPUTS = ["age", "position", "minutes"]   # the rest can be imputed

TARGET = "market_value_eur"

# --------------------------------------------------------------------------
# Georgian labels for (engineered) model features — used by SHAP explanations
# and by the frontend.
# --------------------------------------------------------------------------
FEATURE_LABELS_KA = {
    "age": "ასაკი",
    "age_sq": "ასაკი (კვადრატი)",
    "height_cm": "სიმაღლე (სმ)",
    "league_strength": "ლიგის სიძლიერე",
    "minutes": "ნათამაშები წუთები",
    "appearances": "მატჩები",
    "goals": "გოლები",
    "assists": "საგოლე გადაცემები",
    "yellow_cards": "ყვითელი ბარათები",
    "red_cards": "წითელი ბარათები",
    "goals_per90": "გოლები 90 წუთზე",
    "assists_per90": "საგოლე გადაცემები 90 წუთზე",
    "ga_per90": "გოლი+პასი 90 წუთზე",
    "minutes_per_app": "წუთები მატჩზე",
    "minutes_share": "თამაშის დროის წილი",
    "contract_months_left": "კონტრაქტის დარჩენილი თვეები",
    "international_caps": "ნაკრებში მატჩები",
    "fc_overall": "EA FC საერთო რეიტინგი",
    "fc_potential": "EA FC პოტენციალი",
    "fc_pace": "EA FC სისწრაფე",
    "fc_shooting": "EA FC დარტყმა",
    "fc_passing": "EA FC პასი",
    "fc_dribbling": "EA FC დრიბლინგი",
    "fc_defending": "EA FC დაცვა",
    "fc_physic": "EA FC ფიზიკა",
    "fc_matched": "EA FC მონაცემები ხელმისაწვდომია",
    "log_prev_value": "წინა საბაზრო ღირებულება",
    "log_peak_value": "პიკური საბაზრო ღირებულება",
    "has_prev_value": "წინა ღირებულება ცნობილია",
    "position": "პოზიცია",
    "sub_position": "კონკრეტული პოზიცია",
    "foot": "წამყვანი ფეხი",
    "_other": "სხვა ნიშნები",
}

# English labels for figures / report
FEATURE_LABELS_EN = {
    "log_prev_value": "previous value (log)",
    "log_peak_value": "peak value (log)",
    "has_prev_value": "has previous value",
    "fc_matched": "EA FC matched",
}
