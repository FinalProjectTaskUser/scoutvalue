"""
ETL: raw Kaggle CSVs  ->  clean, one-row-per-player feature tables.

Outputs (data/processed/):
  snapshots_panel.parquet   one row per (player, season): the player's last market
                            valuation of that season + stats of that season up to the
                            valuation date. Used for the temporal validation.
  players_features.parquet  one row per player = his latest snapshot (data contract in PLAN.md)
  valuation_history.parquet player_id, date, value_eur for players in the app
  fc_matches.parquet        Transfermarkt <-> EA FC links

Key definitions
  season          Transfermarkt convention: season S runs 1 Jul S – 30 Jun S+1.
  snapshot        last valuation of player p inside season S (value > 0) whose club
                  plays in one of the 14 domestic leagues covered by appearances.csv.
  season stats    all appearances (league + cups + Europe) of season S dated on or
                  before the snapshot date -> no information from after the valuation.
  peak value      max valuation strictly BEFORE the snapshot date (no target leakage).
  prev value      most recent valuation at least 182 days before the snapshot date.
  league_strength median market value (EUR m) of all valued players in that league in
                  that season (from player_valuations, last valuation per player-season).
                  Data-driven, varies by season (e.g. captures Russia's post-2022 drop).

Run:  python -m ml.etl
"""
from __future__ import annotations

import json
import logging
import time

import numpy as np
import pandas as pd

from ml import config as C
from ml.entity_resolution import match_players

log = logging.getLogger("etl")


def season_of(dates: pd.Series) -> pd.Series:
    """Football season (Jul–Jun) that a date belongs to, labelled by its starting year."""
    return (dates.dt.year - (dates.dt.month < 7).astype(int)).astype(int)


# ---------------------------------------------------------------------------
# Loading & basic cleaning
# ---------------------------------------------------------------------------
def load_raw() -> dict[str, pd.DataFrame]:
    t = time.time()
    players = pd.read_csv(C.RAW_FILES["players"])
    vals = pd.read_csv(C.RAW_FILES["valuations"], parse_dates=["date"])
    apps = pd.read_csv(
        C.RAW_FILES["appearances"],
        usecols=["game_id", "player_id", "player_club_id", "date", "competition_id",
                 "yellow_cards", "red_cards", "goals", "assists", "minutes_played"],
        parse_dates=["date"],
    )
    clubs = pd.read_csv(C.RAW_FILES["clubs"])
    comps = pd.read_csv(C.RAW_FILES["competitions"])
    fc_cols = ["player_id", "fifa_version", "fifa_update", "short_name", "long_name", "dob",
               "club_name", "player_positions", *C.FC_ATTRS]
    fc = pd.read_csv(C.RAW_FILES["fc_players"], usecols=fc_cols, low_memory=False)
    log.info("raw loaded in %.1fs: players=%d valuations=%d appearances=%d clubs=%d comps=%d fc=%d",
             time.time() - t, len(players), len(vals), len(apps), len(clubs), len(comps), len(fc))
    return dict(players=players, vals=vals, apps=apps, clubs=clubs, comps=comps, fc=fc)


def clean_valuations(vals: pd.DataFrame, stats: dict) -> pd.DataFrame:
    n0 = len(vals)
    v = vals.rename(columns={"market_value_in_eur": "value_eur",
                             "player_club_domestic_competition_id": "league_id",
                             "current_club_id": "club_id",
                             "current_club_name": "club_name_val"})
    v = v.dropna(subset=["player_id", "date", "value_eur"])
    v = v[v.value_eur > 0]
    # exact duplicates (same player, same date) -> keep the last record
    v = v.sort_values(["player_id", "date"]).drop_duplicates(["player_id", "date"], keep="last")
    v["season"] = season_of(v["date"])
    stats["valuations_raw"] = int(n0)
    stats["valuations_clean"] = int(len(v))
    stats["valuations_date_range"] = [str(v.date.min().date()), str(v.date.max().date())]
    return v.reset_index(drop=True)


def clean_appearances(apps: pd.DataFrame, stats: dict) -> pd.DataFrame:
    n0 = len(apps)
    a = apps.drop_duplicates(["game_id", "player_id"])
    a = a[a.minutes_played.between(0, 130)]          # guard against corrupt minute values
    a["season"] = season_of(a["date"])
    stats["appearances_raw"] = int(n0)
    stats["appearances_clean"] = int(len(a))
    return a.reset_index(drop=True)


# ---------------------------------------------------------------------------
# Feature blocks
# ---------------------------------------------------------------------------
def club_league_seasons(a: pd.DataFrame) -> pd.DataFrame:
    """(club_id, league_id, season) combinations in which the club really played that competition."""
    return (a[["player_club_id", "competition_id", "season"]].drop_duplicates()
            .rename(columns={"player_club_id": "club_id", "competition_id": "league_id"}))


def league_strength_table(v: pd.DataFrame, played: pd.DataFrame) -> pd.DataFrame:
    """Median market value (EUR m) of a league's players per season.  Only valuations
    of clubs that actually played in that league that season are used (see
    drop_wrong_division)."""
    last = v.sort_values("date").groupby(["player_id", "season"]).tail(1)
    last = last.merge(played, on=["club_id", "league_id", "season"], how="inner")
    ls = (last.groupby(["league_id", "season"]).value_eur
              .agg(league_strength="median", league_players="size").reset_index())
    ls["league_strength"] = ls["league_strength"] / 1e6
    return ls


def build_snapshots(v: pd.DataFrame, first_season: int) -> pd.DataFrame:
    """Last valuation of each player in each season, restricted to covered leagues."""
    snap = (v[v.season >= first_season].sort_values("date")
              .groupby(["player_id", "season"]).tail(1)
              .rename(columns={"date": "snapshot_date", "value_eur": "market_value_eur"}))
    snap = snap[snap.league_id.isin(C.COVERED_LEAGUES.keys())]
    return snap.reset_index(drop=True)


def drop_wrong_division(snap: pd.DataFrame, a: pd.DataFrame, stats: dict) -> pd.DataFrame:
    """
    The league of a valuation is the club's *current* domestic league in clubs.csv, which
    is stale for relegated clubs (e.g. Leicester/Southampton in 2025/26 still carry 'GB1').
    Such players play in a second division whose matches are not in appearances.csv
    (only cup games are), so keep a snapshot only if its club actually played a league
    match in that league in that season.
    """
    played = club_league_seasons(a)
    out = snap.merge(played.assign(_ok=True), on=["club_id", "league_id", "season"], how="left")
    stats["snapshots_dropped_wrong_division"] = int(out._ok.isna().sum())
    return out[out._ok.notna()].drop(columns="_ok").reset_index(drop=True)


def add_history_features(snap: pd.DataFrame, v: pd.DataFrame) -> pd.DataFrame:
    """peak (strictly before snapshot) and prev value (>= 182 days before)."""
    hist = v[["player_id", "date", "value_eur"]].sort_values("date").copy()
    hist["cummax"] = hist.groupby("player_id").value_eur.cummax()
    s = snap.sort_values("snapshot_date")
    # peak: running max of all valuations dated strictly before the snapshot
    s = pd.merge_asof(s, hist[["player_id", "date", "cummax"]].rename(columns={"date": "d_peak"}),
                      left_on="snapshot_date", right_on="d_peak", by="player_id",
                      allow_exact_matches=False, direction="backward")
    s = s.rename(columns={"cummax": "peak_market_value_eur"}).drop(columns="d_peak")
    # prev: latest valuation at least PREV_VALUE_MIN_GAP_DAYS older than the snapshot
    s["prev_cutoff"] = s.snapshot_date - pd.Timedelta(days=C.PREV_VALUE_MIN_GAP_DAYS)
    s = s.sort_values("prev_cutoff")
    s = pd.merge_asof(s, hist[["player_id", "date", "value_eur"]]
                      .rename(columns={"date": "prev_value_date", "value_eur": "prev_value_eur"}),
                      left_on="prev_cutoff", right_on="prev_value_date", by="player_id",
                      direction="backward")
    return s.drop(columns="prev_cutoff")


def add_season_stats(snap: pd.DataFrame, a: pd.DataFrame) -> pd.DataFrame:
    """Aggregate appearances of the snapshot season dated on/before the snapshot date."""
    keys = snap[["player_id", "season", "snapshot_date"]]
    x = a.merge(keys, on=["player_id", "season"], how="inner")
    x = x[x.date <= x.snapshot_date]
    agg = x.groupby(["player_id", "season"]).agg(
        minutes=("minutes_played", "sum"), appearances=("game_id", "nunique"),
        goals=("goals", "sum"), assists=("assists", "sum"),
        yellow_cards=("yellow_cards", "sum"), red_cards=("red_cards", "sum"),
    ).reset_index()
    out = snap.merge(agg, on=["player_id", "season"], how="left")
    for c in ["minutes", "appearances", "goals", "assists", "yellow_cards", "red_cards"]:
        out[c] = out[c].fillna(0)

    # minutes_share = minutes / (90 * games the snapshot club played so far this season)
    club_games = (a[["player_club_id", "season", "game_id", "date"]]
                  .drop_duplicates(["player_club_id", "game_id"]).sort_values("date"))
    club_games["club_games"] = club_games.groupby(["player_club_id", "season"]).cumcount() + 1
    club_games = club_games.rename(columns={"player_club_id": "club_id", "date": "g_date"})
    out = out.sort_values("snapshot_date")
    out = pd.merge_asof(out, club_games[["club_id", "season", "g_date", "club_games"]],
                        left_on="snapshot_date", right_on="g_date", by=["club_id", "season"],
                        direction="backward").drop(columns="g_date")
    out["minutes_share"] = (out.minutes / (90 * out.club_games)).clip(0, 1)
    return out


def add_player_static(snap: pd.DataFrame, players: pd.DataFrame, clubs: pd.DataFrame) -> pd.DataFrame:
    p = players.rename(columns={"height_in_cm": "height_cm", "country_of_citizenship": "nationality"})
    p["date_of_birth"] = pd.to_datetime(p["date_of_birth"], errors="coerce")
    p["contract_expiration_date"] = pd.to_datetime(p["contract_expiration_date"], errors="coerce")
    cols = ["player_id", "name", "date_of_birth", "position", "sub_position", "foot", "height_cm",
            "nationality", "international_caps", "contract_expiration_date", "image_url", "last_season"]
    out = snap.merge(p[cols], on="player_id", how="inner")
    out["age"] = (out.snapshot_date - out.date_of_birth).dt.days / 365.25
    out["international_caps"] = out["international_caps"].fillna(0).astype(int)
    out["height_cm"] = out["height_cm"].where(out.height_cm.between(150, 210))
    # club name: clubs.csv, fallback to the club name stored with the valuation
    out = out.merge(clubs[["club_id", "name"]].rename(columns={"name": "club_name"}), on="club_id", how="left")
    out["club_name"] = out["club_name"].fillna(out.pop("club_name_val"))
    out["league_name"] = out.league_id.map(lambda x: C.COVERED_LEAGUES[x][0])
    out["league_country"] = out.league_id.map(lambda x: C.COVERED_LEAGUES[x][1])
    return out


def add_contract(df: pd.DataFrame) -> pd.DataFrame:
    """
    players.csv only contains the CURRENT contract end date.  It is only meaningful
    for a player's latest snapshot; for older snapshots it would leak the future
    contract, so it is set to NaN there (imputed in the model pipeline).
    """
    latest = df.groupby("player_id").snapshot_date.transform("max") == df.snapshot_date
    months = (df.contract_expiration_date - df.snapshot_date).dt.days / 30.44
    df["contract_months_left"] = np.where(latest & (months >= 0), months, np.nan)
    return df


def add_fc_attributes(df: pd.DataFrame, fc: pd.DataFrame, matches: pd.DataFrame) -> pd.DataFrame:
    """
    Attach EA FC attributes from the FIFA/FC version that corresponds to the snapshot
    season (version V describes season 1999+V; FC 24 = 2023/24).  Seasons after 2023
    use FC 24 (latest available).  If the player is missing in that version the
    previous version is used (max 1 version back), otherwise NaN.
    """
    df = df.merge(matches[["player_id", "fc_player_id"]], on="player_id", how="left")
    f = fc.rename(columns={"player_id": "fc_player_id"})
    f = f.sort_values(["fc_player_id", "fifa_version", "fifa_update"]).drop_duplicates(
        ["fc_player_id", "fifa_version"], keep="last")
    f = f[["fc_player_id", "fifa_version", *C.FC_ATTRS]].rename(columns={a: f"fc_{a}" for a in C.FC_ATTRS})
    df["fc_target_version"] = np.minimum(df.season - 1999, C.FC_LATEST_VERSION).astype(float)
    out = df
    for c in C.FC_COLS + ["fc_version"]:
        out[c] = np.nan
    for back in (0, 1):
        need = out.fc_player_id.notna() & out.fc_overall.isna()
        look = out.loc[need, ["fc_player_id", "fc_target_version"]].copy()
        look["fifa_version"] = look.fc_target_version - back
        look = look.reset_index().merge(f, on=["fc_player_id", "fifa_version"], how="inner").set_index("index")
        out.loc[look.index, C.FC_COLS] = look[C.FC_COLS].values
        out.loc[look.index, "fc_version"] = look["fifa_version"].values
    return out.drop(columns=["fc_target_version"])


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def run() -> dict:
    t0 = time.time()
    stats: dict = {}
    raw = load_raw()
    v = clean_valuations(raw["vals"], stats)
    a = clean_appearances(raw["apps"], stats)
    max_season = int(v.season.max())
    stats["max_season"] = max_season

    ls = league_strength_table(v, club_league_seasons(a))

    snap = build_snapshots(v, C.PANEL_FIRST_SEASON)
    stats["snapshots_covered_leagues"] = int(len(snap))
    snap = drop_wrong_division(snap, a, stats)
    snap = add_history_features(snap, v)
    snap = add_season_stats(snap, a)
    snap = snap.merge(ls[["league_id", "season", "league_strength"]], on=["league_id", "season"], how="left")
    snap = add_player_static(snap, raw["players"], raw["clubs"])

    # cleaning: valid position, DOB and plausible age
    n_before = len(snap)
    snap = snap[snap.position.isin(C.POSITIONS) & snap.date_of_birth.notna() & snap.age.between(15, 45)]
    stats["snapshots_dropped_invalid"] = int(n_before - len(snap))
    snap = add_contract(snap)

    # entity resolution TM <-> EA FC (on all players appearing in the panel)
    ident = snap.sort_values("snapshot_date").groupby("player_id").tail(1)[
        ["player_id", "name", "date_of_birth", "club_name"]]
    t = time.time()
    matches, mstats = match_players(ident, raw["fc"])
    log.info("entity resolution: %s (%.1fs)", mstats, time.time() - t)
    stats["entity_resolution"] = mstats
    matches.to_parquet(C.FC_MATCHES_PATH, index=False)
    snap = add_fc_attributes(snap, raw["fc"], matches)

    # derived per-90 stats (also recomputed inside the model pipeline)
    m = snap.minutes.where(snap.minutes > 0)
    snap["goals_per90"] = (snap.goals * 90 / m).fillna(0)
    snap["assists_per90"] = (snap.assists * 90 / m).fillna(0)
    snap["ga_per90"] = snap.goals_per90 + snap.assists_per90
    snap["low_minutes"] = snap.minutes < C.MIN_MINUTES_TRAIN

    int_cols = ["appearances", "goals", "assists", "yellow_cards", "red_cards", "international_caps"]
    snap[int_cols] = snap[int_cols].astype(int)
    snap = snap.sort_values(["season", "player_id"]).reset_index(drop=True)
    snap.to_parquet(C.PANEL_PATH, index=False)
    stats["panel_rows"] = int(len(snap))
    stats["panel_rows_by_season"] = {int(k): int(x) for k, x in snap.season.value_counts().sort_index().items()}

    # ---- app dataset: each player's latest snapshot -----------------------
    # the latest snapshot must be the player's most recent valuation overall
    # (players who moved to a non-covered league are dropped) and must belong to the
    # latest season.  Transfermarkt re-values active players at least twice a season,
    # so players without a valuation in the latest season are retired / inactive
    # (a check of season S-1 snapshots found retired and deceased players there).
    last_val = v.groupby("player_id").date.max().rename("last_val_date")
    latest = snap.merge(last_val, on="player_id")
    latest = latest[latest.snapshot_date == latest.last_val_date].drop(columns="last_val_date")
    stats["app_dropped_stale_season"] = int((latest.season < max_season).sum())
    latest = latest[(latest.season == max_season) & (latest.last_season >= max_season - 1)]
    latest = latest.drop_duplicates("player_id").reset_index(drop=True)
    stats["app_players"] = int(len(latest))
    stats["app_players_train_eligible"] = int((~latest.low_minutes).sum())
    stats["app_players_by_season"] = {int(k): int(x) for k, x in latest.season.value_counts().items()}
    stats["fc_match_rate_app"] = float(latest.fc_player_id.notna().mean())
    stats["fc_attr_rate_app"] = float(latest.fc_overall.notna().mean())
    stats["fc_attr_rate_panel"] = float(snap.fc_overall.notna().mean())

    contract_cols = [
        "player_id", "name", "age", "position", "sub_position", "foot", "height_cm", "nationality",
        "club_id", "club_name", "league_id", "league_name", "league_country", "league_strength", "season",
        "snapshot_date", "minutes", "appearances", "goals", "assists", "yellow_cards", "red_cards",
        "goals_per90", "assists_per90", "ga_per90", "minutes_share", "contract_months_left",
        "international_caps", "peak_market_value_eur", "prev_value_eur", *C.FC_COLS, "fc_version",
        "market_value_eur", "image_url", "low_minutes",
    ]
    latest = latest[contract_cols]
    latest["player_id"] = latest.player_id.astype(int)
    latest["club_id"] = latest.club_id.astype(int)
    latest.to_parquet(C.PLAYERS_FEATURES_PATH, index=False)

    # ---- valuation history for app players --------------------------------
    hist = v[v.player_id.isin(latest.player_id)][["player_id", "date", "value_eur"]]
    hist.to_parquet(C.VALUATION_HISTORY_PATH, index=False)
    stats["valuation_history_rows"] = int(len(hist))

    # ---- league strength map for the /predict calculator (latest season) ---
    lmap = {}
    for lid, (lname, country) in C.COVERED_LEAGUES.items():
        row = ls[(ls.league_id == lid)].sort_values("season").iloc[-1]
        lmap[lid] = {"name": lname, "country": country, "season": int(row.season),
                     "league_strength": round(float(row.league_strength), 4)}
    C.ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    (C.ARTIFACTS_DIR / "league_strength.json").write_text(json.dumps(lmap, indent=2, ensure_ascii=False), encoding="utf-8")

    stats["etl_seconds"] = round(time.time() - t0, 1)
    (C.ARTIFACTS_DIR / "etl_stats.json").write_text(json.dumps(stats, indent=2, default=str), encoding="utf-8")
    log.info("ETL done: %s", json.dumps(stats, default=str), encoding="utf-8")
    return stats


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    run()
