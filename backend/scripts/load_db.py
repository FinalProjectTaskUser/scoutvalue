"""Load the processed parquet files into the database (idempotent: drop + recreate).

Usage (from the repo root):
    python backend/scripts/load_db.py                       # uses DATABASE_URL / data/processed
    python backend/scripts/load_db.py --data-dir backend/tests/fixtures --database-url sqlite:///dev.db

Inputs (see PLAN.md):
    players_features.parquet   one row per player (latest season snapshot)
    predictions.parquet        player_id, predicted_value_eur, diff_pct, status
    valuation_history.parquet  player_id, date, value_eur   (optional)
    intervals.parquet          player_id, predicted_value_eur, pred_low_eur, pred_high_eur, level
                               (optional, written by `python -m ml.intervals`; rows whose
                               predicted_value_eur differs from predictions.parquet are stale
                               and are loaded without an interval)

On PostgreSQL the rows are streamed with COPY (≈20k players + several 100k
valuations load in a few seconds); other dialects (SQLite in tests) fall back to
executemany bulk inserts.
"""
from __future__ import annotations

import argparse
import io
import json
import logging
import sys
import time
from pathlib import Path

import pandas as pd
from sqlalchemy import Boolean, Connection, Date, Engine, Integer, Table, insert, text

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app import config  # noqa: E402
from app.db import Base, make_engine  # noqa: E402
from app.models import Club, League, Player, PlayerStats, Prediction, Valuation  # noqa: E402
from app.schemas import compute_status  # noqa: E402
from app.text_utils import fold  # noqa: E402

log = logging.getLogger("load_db")


# --------------------------------------------------------------------------- helpers
def _columns(table: Table) -> list[str]:
    return [c.name for c in table.columns]


def _prepare(df: pd.DataFrame, table: Table) -> pd.DataFrame:
    """Keep only the table's columns (missing ones -> NULL) and fix dtypes for the DB."""
    # only columns present in the input; absent ones get NULL / their server default
    out = df[[c for c in _columns(table) if c in df.columns]].copy()
    for col in table.columns:
        if col.name not in out.columns:
            continue
        if isinstance(col.type, Boolean):
            out[col.name] = out[col.name].astype("boolean")
        elif isinstance(col.type, Date):
            out[col.name] = pd.to_datetime(out[col.name], errors="coerce").dt.date
        elif isinstance(col.type, Integer):
            out[col.name] = pd.to_numeric(out[col.name], errors="coerce").round().astype("Int64")
        elif col.type.python_type is float:
            out[col.name] = pd.to_numeric(out[col.name], errors="coerce").astype("float64")
    # pandas NA / NaN -> None so every driver writes NULL
    return out.astype(object).where(out.notna(), None)


def _copy_postgres(conn: Connection, table: Table, df: pd.DataFrame) -> None:
    """Stream a DataFrame into Postgres with COPY ... FROM STDIN (CSV)."""
    buf = io.StringIO()
    df.to_csv(buf, index=False, header=False, na_rep="\\N")
    buf.seek(0)
    cols = ", ".join(f'"{c}"' for c in df.columns)
    cursor = conn.connection.cursor()  # raw psycopg2 cursor, same transaction
    cursor.copy_expert(
        f'COPY "{table.name}" ({cols}) FROM STDIN WITH (FORMAT csv, NULL \'\\N\')', buf
    )


def _bulk_insert(conn: Connection, table: Table, df: pd.DataFrame) -> None:
    if df.empty:
        return
    if conn.dialect.name == "postgresql":
        _copy_postgres(conn, table, df)
    else:
        conn.execute(insert(table), df.to_dict(orient="records"))
    log.info("  %-14s %7d rows", table.name, len(df))


# --------------------------------------------------------------------------- transforms
def build_frames(data_dir: Path, model_name: str | None = None) -> dict[str, pd.DataFrame]:
    """Read parquet files and split them into one DataFrame per table."""
    feats = pd.read_parquet(data_dir / "players_features.parquet")
    feats = feats.drop_duplicates("player_id", keep="last").reset_index(drop=True)

    if "league_country" not in feats:
        feats["league_country"] = None
    leagues = (  # strength of the most recent season per league
        feats.sort_values("season")
        .groupby("league_id", dropna=True)
        .agg(name=("league_name", "last"), country=("league_country", "last"),
             strength=("league_strength", "last"))
        .reset_index()
        .rename(columns={"league_id": "id"})
    )
    clubs = (
        feats.dropna(subset=["club_id"])
        .sort_values("season")
        .groupby("club_id")
        .agg(name=("club_name", "first"), league_id=("league_id", "last"))
        .reset_index()
        .rename(columns={"club_id": "id"})
    )
    players = feats.copy()
    players["search_name"] = players["name"].map(fold)
    stats = feats.copy()

    preds_path = data_dir / "predictions.parquet"
    if preds_path.exists():
        preds = pd.read_parquet(preds_path)
    else:
        log.warning("predictions.parquet not found - run ml/train.py; predicted values stay empty")
        preds = pd.DataFrame(columns=["player_id", "predicted_value_eur"])
    preds = preds[preds["player_id"].isin(feats["player_id"])].drop_duplicates("player_id", keep="last")
    if "diff_pct" not in preds or "status" not in preds:  # derive with the shared rule
        actual = preds["player_id"].map(feats.set_index("player_id")["market_value_eur"])
        res = [compute_status(p, a) for p, a in zip(preds["predicted_value_eur"], actual)]
        preds["diff_pct"], preds["status"] = zip(*res) if res else ([], [])
    if "model_name" not in preds:
        preds["model_name"] = model_name
    preds = _attach_intervals(preds, data_dir / "intervals.parquet")

    hist_path = data_dir / "valuation_history.parquet"
    if hist_path.exists():
        hist = pd.read_parquet(hist_path)
        hist = hist.rename(columns={
            "market_value_in_eur": "value_eur", "market_value_eur": "value_eur",
            "valuation_date": "date",
        })
        hist = hist[hist["player_id"].isin(feats["player_id"])].dropna(subset=["date", "value_eur"])
        hist["date"] = pd.to_datetime(hist["date"]).dt.date
        hist = hist.sort_values(["player_id", "date"])[["player_id", "date", "value_eur"]]
    else:
        log.warning("valuation_history.parquet not found - profile charts will be empty")
        hist = pd.DataFrame(columns=["player_id", "date", "value_eur"])

    return {"leagues": leagues, "clubs": clubs, "players": players, "player_stats": stats,
            "predictions": preds, "valuations": hist}


def _attach_intervals(preds: pd.DataFrame, path: Path) -> pd.DataFrame:
    """Add pred_low_eur / pred_high_eur / interval_level from intervals.parquet (if present).

    The intervals are built for one specific set of predictions; after retraining they are
    stale until `python -m ml.intervals` is re-run.  A stale row (its predicted value differs
    from predictions.parquet) gets NULL instead of a wrong range."""
    preds = preds.drop(columns=["pred_low_eur", "pred_high_eur", "interval_level"], errors="ignore")
    if not path.exists():
        log.warning("intervals.parquet not found - run `python -m ml.intervals`; ranges stay empty")
        return preds.assign(pred_low_eur=None, pred_high_eur=None, interval_level=None)
    iv = pd.read_parquet(path).drop_duplicates("player_id", keep="last")
    iv = iv.rename(columns={"level": "interval_level", "predicted_value_eur": "_iv_pred"})
    keep = ["player_id", "pred_low_eur", "pred_high_eur", "interval_level"]
    out = preds.merge(iv[keep + (["_iv_pred"] if "_iv_pred" in iv else [])], on="player_id", how="left")
    if "_iv_pred" in out:
        pred = pd.to_numeric(out["predicted_value_eur"], errors="coerce")
        stale = out["_iv_pred"].notna() & ((out["_iv_pred"] - pred).abs() > 1e-4 * pred.abs().clip(lower=1))
        if stale.any():
            log.warning("intervals.parquet is stale for %d of %d players (model retrained?) - "
                        "run `python -m ml.intervals`; their ranges stay empty", int(stale.sum()), len(out))
            out.loc[stale, ["pred_low_eur", "pred_high_eur", "interval_level"]] = None
        out = out.drop(columns="_iv_pred")
    return out


def load_all(engine: Engine, data_dir: Path, model_name: str | None = None) -> dict[str, int]:
    """Drop + recreate the schema and load everything in a single transaction."""
    t0 = time.perf_counter()
    frames = build_frames(Path(data_dir), model_name)
    order = [League, Club, Player, PlayerStats, Prediction, Valuation]  # FK order

    with engine.begin() as conn:
        Base.metadata.drop_all(conn)
        Base.metadata.create_all(conn)
        for model in order:
            table = model.__table__
            _bulk_insert(conn, table, _prepare(frames[table.name], table))
        if conn.dialect.name == "postgresql":
            _postgres_extras(conn)

    if engine.dialect.name == "postgresql":
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            conn.execute(text("ANALYZE"))
    counts = {name: len(df) for name, df in frames.items()}
    log.info("Loaded in %.2fs: %s", time.perf_counter() - t0, counts)
    return counts


def _postgres_extras(conn: Connection) -> None:
    """Trigram index for fast `name ILIKE '%q%'` search (pg_trgm is a trusted extension)."""
    try:
        with conn.begin_nested():
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
            conn.execute(text(
                "CREATE INDEX IF NOT EXISTS ix_players_search_trgm "
                "ON players USING gin (search_name gin_trgm_ops)"
            ))
    except Exception as exc:  # noqa: BLE001 - optional optimisation
        log.warning("pg_trgm not available (%s); name search falls back to a seq scan", exc)


def _model_name_from_metrics() -> str | None:
    try:
        metrics = json.loads((config.ML_ARTIFACTS_DIR / "metrics.json").read_text("utf-8"))
        return metrics.get("best_model")
    except Exception:  # noqa: BLE001
        return None


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", type=Path, default=config.DATA_DIR)
    ap.add_argument("--database-url", default=config.DATABASE_URL)
    args = ap.parse_args()

    engine = make_engine(args.database_url)
    log.info("Loading %s -> %s", args.data_dir, engine.url.render_as_string(hide_password=True))
    load_all(engine, args.data_dir, _model_name_from_metrics())


if __name__ == "__main__":
    main()
