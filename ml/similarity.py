"""
"Similar players" index — cosine similarity on z-scored, position-relevant features.

For every player the 50 most similar players are pre-computed twice:
  * same_position: only players of the same position, using the feature set that
    matters for that position (e.g. shooting/dribbling for attackers, defending/physic
    for defenders); features are z-scored within the position group
  * any position:  a common feature set z-scored over all players
Missing values (mainly EA FC attributes of unmatched players) are filled with the
position median before scaling.  Per-90 rates use max(minutes, 450) in the denominator
to damp noise from players with very few minutes.  Market value (log) is included with
weight 0.5 so that neighbours are similar in profile first and in price second.

Run:  python -m ml.similarity   (after ml.etl)  -> ml/artifacts/similarity_index.joblib
"""
from __future__ import annotations

import logging

import joblib
import numpy as np
import pandas as pd

from ml import config as C

log = logging.getLogger("similarity")
TOP_K = 50

BASE = ["age", "log_value", "league_strength", "minutes_share"]
POSITION_FEATURES = {
    "Goalkeeper": BASE + ["minutes", "height_cm", "international_caps", "fc_overall", "fc_potential"],
    "Defender": BASE + ["height_cm", "goals_per90", "assists_per90", "fc_overall", "fc_pace",
                        "fc_passing", "fc_defending", "fc_physic"],
    "Midfield": BASE + ["goals_per90", "assists_per90", "fc_overall", "fc_passing", "fc_dribbling",
                        "fc_defending", "fc_physic"],
    "Attack": BASE + ["goals_per90", "assists_per90", "fc_overall", "fc_pace", "fc_shooting",
                      "fc_dribbling", "fc_passing"],
}
COMMON_FEATURES = BASE + ["height_cm", "goals_per90", "assists_per90", "fc_overall", "fc_pace",
                          "fc_passing", "fc_dribbling", "fc_defending", "fc_physic"]
WEIGHTS = {"log_value": 0.5}


def similarity_frame(players: pd.DataFrame) -> pd.DataFrame:
    df = players.copy()
    denom = df.minutes.clip(lower=450)
    df["goals_per90"] = df.goals * 90 / denom
    df["assists_per90"] = df.assists * 90 / denom
    df["log_value"] = np.log1p(df.market_value_eur)
    # goalkeepers have no outfield FC attributes
    gk = df.position.eq("Goalkeeper") & df.fc_overall.notna()
    for c in C.FC_OUTFIELD_ATTRS:
        df.loc[gk & df[c].isna(), c] = 0.0
    cols = sorted(set(COMMON_FEATURES) | {f for v in POSITION_FEATURES.values() for f in v})
    for c in cols:
        df[c] = df[c].fillna(df.groupby("position")[c].transform("median")).fillna(df[c].median())
    return df


def _unit_matrix(df: pd.DataFrame, feats: list[str]) -> np.ndarray:
    X = df[feats].to_numpy(float)
    X = (X - X.mean(0)) / np.where(X.std(0) > 0, X.std(0), 1.0)
    X = X * np.array([WEIGHTS.get(f, 1.0) for f in feats])
    return X / np.maximum(np.linalg.norm(X, axis=1, keepdims=True), 1e-12)


def _top_k(U: np.ndarray, k: int, chunk: int = 2000) -> tuple[np.ndarray, np.ndarray]:
    n = len(U)
    k = min(k, n - 1)
    idx = np.zeros((n, k), dtype=np.int32)
    sim = np.zeros((n, k), dtype=np.float32)
    for s in range(0, n, chunk):
        S = U[s:s + chunk] @ U.T
        S[np.arange(len(S)), np.arange(s, s + len(S))] = -np.inf     # exclude self
        part = np.argpartition(-S, k, axis=1)[:, :k]
        ps = np.take_along_axis(S, part, axis=1)
        order = np.argsort(-ps, axis=1)
        idx[s:s + chunk] = np.take_along_axis(part, order, axis=1)
        sim[s:s + chunk] = np.take_along_axis(ps, order, axis=1)
    return idx, sim


def build_index(players: pd.DataFrame) -> dict:
    df = similarity_frame(players).reset_index(drop=True)
    ids = df.player_id.to_numpy(np.int64)
    same = {}
    for pos, feats in POSITION_FEATURES.items():
        g = df.index[df.position == pos].to_numpy()
        if len(g) < 2:
            continue
        idx, sim = _top_k(_unit_matrix(df.loc[g], feats), TOP_K)
        for row, i in enumerate(g):
            same[int(ids[i])] = (ids[g[idx[row]]], sim[row])
    idx, sim = _top_k(_unit_matrix(df, COMMON_FEATURES), TOP_K)
    anyp = {int(ids[i]): (ids[idx[i]], sim[i]) for i in range(len(ids))}
    return {"same_position": same, "any_position": anyp, "features": POSITION_FEATURES,
            "common_features": COMMON_FEATURES, "top_k": TOP_K}


def query(index: dict, player_id: int, k: int = 5, same_position: bool = True) -> list[dict]:
    table = index["same_position" if same_position else "any_position"]
    pid = int(player_id)
    if pid not in table:
        raise KeyError("ფეხბურთელი ვერ მოიძებნა")
    nbr, sim = table[pid]
    k = max(0, min(int(k), len(nbr)))
    return [{"player_id": int(n), "similarity": round(float(s), 4)} for n, s in zip(nbr[:k], sim[:k])]


def run() -> None:
    players = pd.read_parquet(C.PLAYERS_FEATURES_PATH)
    index = build_index(players)
    joblib.dump(index, C.ARTIFACTS_DIR / "similarity_index.joblib", compress=3)
    log.info("similarity index: %d players", len(index["any_position"]))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    run()
