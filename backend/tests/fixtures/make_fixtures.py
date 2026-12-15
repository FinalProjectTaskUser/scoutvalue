"""Generate a tiny synthetic dataset that follows the PLAN.md parquet contract.

Only used by the backend tests (and for developing before the real ML artifacts
exist). Deterministic: re-running produces identical files.

    python backend/tests/fixtures/make_fixtures.py                    # 120 players (tests)
    python backend/tests/fixtures/make_fixtures.py --n 20000 --out /tmp/big   # load test
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent
N_PLAYERS = 120

# synthetic league strengths (test data only; the real ones come from ml/etl.py)
LEAGUES = [("GB1", "Premier League", 1.0), ("ES1", "LaLiga", 0.92), ("NL1", "Eredivisie", 0.35)]
SUBS = {
    "Goalkeeper": ["Goalkeeper"],
    "Defender": ["Centre-Back", "Left-Back", "Right-Back"],
    "Midfield": ["Central Midfield", "Attacking Midfield", "Defensive Midfield"],
    "Attack": ["Centre-Forward", "Left Winger", "Right Winger"],
}
FIRST = ["Giorgi", "Luka", "Nika", "David", "Levan", "Saba", "Otar", "Zurab", "Irakli", "Beka"]
LAST = ["Beridze", "Kapanadze", "Gelashvili", "Lobjanidze", "Tsiklauri", "Mamardashvili",
        "Kvaratskhelia", "Mikautadze", "Chakvetadze", "Zivzivadze", "Davitashvili", "Kiteishvili"]


def make(rng: np.random.Generator, n: int = N_PLAYERS) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    rows = []
    for i in range(n):
        pid = 1000 + i
        lg_id, lg_name, strength = LEAGUES[i % len(LEAGUES)]
        club_id = 10 + (i % 9)  # 3 clubs per league
        position = list(SUBS)[i % 4]
        apps = int(rng.integers(0, 38))
        minutes = float(apps * rng.integers(20, 91)) if apps else 0.0
        goal_rate = {"Goalkeeper": 0.0, "Defender": 0.05, "Midfield": 0.15, "Attack": 0.4}[position]
        goals = int(rng.poisson(goal_rate * apps)) if apps else 0
        assists = int(rng.poisson(goal_rate * 0.6 * apps)) if apps else 0
        has_fc = i % 5 != 0  # 20 % of players are not matched with EA FC
        fc = {f"fc_{a}": (float(rng.integers(40, 90)) if has_fc else np.nan)
              for a in ("overall", "pace", "shooting", "passing", "dribbling", "defending", "physic")}
        if position == "Goalkeeper":  # EA FC has no outfield stats for keepers
            for a in ("pace", "shooting", "passing", "dribbling", "defending", "physic"):
                fc[f"fc_{a}"] = np.nan
        fc["fc_potential"] = fc["fc_overall"] + 3 if has_fc else np.nan
        value = float(round(np.exp(rng.normal(14.5, 1.3)) * strength, -4)) + 50_000
        p90 = (lambda x: x / minutes * 90) if minutes else (lambda x: 0.0)
        rows.append({
            "player_id": pid,
            "name": f"{FIRST[i % len(FIRST)]} {LAST[i % len(LAST)]}" + ("" if i < 100 else f" {i}"),
            "age": float(round(rng.uniform(17, 36), 1)),
            "position": position,
            "sub_position": SUBS[position][i % len(SUBS[position])],
            "foot": ["right", "left", "both", None][i % 4],
            "height_cm": float(rng.integers(168, 198)),
            "nationality": "Georgia" if lg_id == "GE1" else "Spain",
            "club_id": club_id,
            "club_name": f"Club {club_id}",
            "league_id": lg_id,
            "league_name": lg_name,
            "league_country": {"GB1": "England", "ES1": "Spain", "NL1": "Netherlands"}[lg_id],
            "league_strength": strength,
            "season": 2025,
            "snapshot_date": pd.Timestamp("2025-06-01"),
            "minutes": minutes,
            "appearances": apps,
            "goals": goals,
            "assists": assists,
            "yellow_cards": int(rng.integers(0, 8)),
            "red_cards": int(rng.integers(0, 2)),
            "goals_per90": p90(goals),
            "assists_per90": p90(assists),
            "ga_per90": p90(goals + assists),
            "minutes_share": min(minutes / 3420, 1.0),
            "contract_months_left": float(rng.integers(0, 60)),
            "international_caps": int(rng.integers(0, 60)),
            "peak_market_value_eur": value * float(rng.uniform(1.0, 2.0)),
            "prev_value_eur": np.nan if i % 7 == 0 else value * float(rng.uniform(0.7, 1.3)),
            **fc,
            "market_value_eur": value,
            "image_url": None,
            "low_minutes": minutes < 300,
        })
    feats = pd.DataFrame(rows)

    # predictions: noisy multiple of the actual value -> mix of the three statuses
    factor = rng.lognormal(0, 0.35, len(feats))
    preds = pd.DataFrame({"player_id": feats["player_id"],
                          "predicted_value_eur": feats["market_value_eur"] * factor})
    preds["diff_pct"] = (preds["predicted_value_eur"] - feats["market_value_eur"]) / feats["market_value_eur"] * 100
    preds["status"] = np.select([preds["diff_pct"] > 20, preds["diff_pct"] < -20],
                                ["undervalued", "overvalued"], "fair")

    hist = []
    for pid, val in zip(feats["player_id"], feats["market_value_eur"]):
        for k, d in enumerate(pd.date_range("2021-01-01", periods=5, freq="6MS")):
            hist.append({"player_id": pid, "date": d, "value_eur": val * (0.6 + 0.1 * k)})
    return feats, preds, pd.DataFrame(hist)


def make_intervals(preds: pd.DataFrame) -> pd.DataFrame:
    """Synthetic conformal intervals (same columns as ml/intervals.py writes): a fixed
    log-space band [-0.4, +0.35] around every prediction, wider for every 7th player."""
    wide = (preds["player_id"] % 7 == 0).to_numpy()
    z = np.log1p(preds["predicted_value_eur"].to_numpy())
    return pd.DataFrame({
        "player_id": preds["player_id"],
        "predicted_value_eur": preds["predicted_value_eur"],
        "pred_low_eur": np.expm1(z + np.where(wide, -0.9, -0.4)),
        "pred_high_eur": np.expm1(z + np.where(wide, 0.6, 0.35)),
        "level": 0.8,
    })


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=N_PLAYERS)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--intervals-only", action="store_true",
                    help="only (re)write intervals.parquet from the existing predictions.parquet")
    args = ap.parse_args(argv)
    if args.intervals_only:
        make_intervals(pd.read_parquet(args.out / "predictions.parquet")).to_parquet(
            args.out / "intervals.parquet", index=False)
        return
    args.out.mkdir(parents=True, exist_ok=True)
    feats, preds, hist = make(np.random.default_rng(42), args.n)
    feats.to_parquet(args.out / "players_features.parquet", index=False)
    preds.to_parquet(args.out / "predictions.parquet", index=False)
    hist.to_parquet(args.out / "valuation_history.parquet", index=False)
    make_intervals(preds).to_parquet(args.out / "intervals.parquet", index=False)
    print(f"wrote {len(feats)} players, {len(hist)} valuations to {args.out}")


if __name__ == "__main__":
    main()
