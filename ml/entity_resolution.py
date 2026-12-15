"""
Entity resolution: Transfermarkt player  <->  EA Sports FC (FIFA) player.

The two sources share no common key, so players are linked by name and date of
birth in three passes (each EA player can be linked to at most one TM player):

1. exact    — normalised full name (unidecode, lowercase, letters only) AND identical date of birth
2. dob_fuzzy — identical date of birth AND fuzzy name score >= 90
               score = max(token_sort_ratio, token_set_ratio) of TM name vs EA long_name,
               and token_sort_ratio vs EA short_name ("K. Mbappé")
3. year_fuzzy — fallback for slightly wrong DOBs: same birth YEAR, token_sort_ratio >= 90
               AND club names agree (partial ratio >= 70)

The EA dataset is the "complete" one (FIFA 15 … FC 24); EA `player_id` (sofifa id)
is stable across versions, so a single link gives us the whole attribute history.
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd
from rapidfuzz import fuzz, process
from unidecode import unidecode

NAME_THRESHOLD = 90
CLUB_THRESHOLD = 70


def normalize_name(s: object) -> str:
    """'Kylian Mbappé Lottin' -> 'kylian mbappe lottin'."""
    if not isinstance(s, str):
        return ""
    s = unidecode(s).lower()
    s = re.sub(r"[^a-z ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _club_norm(s: object) -> str:
    s = normalize_name(s)
    # drop generic club tokens so that "Società Sportiva Lazio S.p.A." ~ "Lazio"
    stop = {"fc", "cf", "ac", "as", "sc", "afc", "sv", "fk", "sk", "ss", "spa", "s", "p", "a",
            "club", "de", "futbol", "football", "calcio", "sportiva", "societa", "the", "ssc",
            "us", "rc", "sad", "if", "bk", "kv", "krc", "ud", "cd", "rcd", "vfl", "vfb", "tsg"}
    return " ".join(t for t in s.split() if t not in stop)


def build_fc_identity(fc: pd.DataFrame) -> pd.DataFrame:
    """One identity row per EA player (from his latest FIFA/FC version)."""
    ident = (fc.sort_values(["player_id", "fifa_version"])
               .groupby("player_id", as_index=False).last()
               [["player_id", "short_name", "long_name", "dob", "club_name", "fifa_version"]])
    ident = ident.rename(columns={"player_id": "fc_player_id"})
    ident["dob"] = pd.to_datetime(ident["dob"], errors="coerce")
    ident["long_norm"] = ident["long_name"].map(normalize_name)
    ident["short_norm"] = ident["short_name"].map(normalize_name)
    ident["club_norm"] = ident["club_name"].map(_club_norm)
    return ident


def match_players(tm: pd.DataFrame, fc: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """
    tm: columns player_id, name, date_of_birth, club_name
    fc: raw EA male_players rows (all versions)
    Returns (matches[player_id, fc_player_id, match_method, match_score], stats dict)
    """
    tm = tm[["player_id", "name", "date_of_birth", "club_name"]].drop_duplicates("player_id").copy()
    tm["dob"] = pd.to_datetime(tm["date_of_birth"], errors="coerce")
    tm["name_norm"] = tm["name"].map(normalize_name)
    tm["club_norm"] = tm["club_name"].map(_club_norm)
    tm = tm[tm["dob"].notna() & (tm["name_norm"] != "")]
    ident = build_fc_identity(fc)
    ident = ident[ident["dob"].notna()]

    results: list[pd.DataFrame] = []

    # ---- pass 1: exact normalised name + DOB -------------------------------
    ex = tm.merge(ident, left_on=["name_norm", "dob"], right_on=["long_norm", "dob"], how="inner",
                  suffixes=("", "_fc"))
    ex = ex.drop_duplicates("player_id", keep=False)          # ambiguous -> skip
    ex = ex.assign(match_method="exact", match_score=100.0)
    results.append(ex[["player_id", "fc_player_id", "match_method", "match_score"]])

    def remaining():
        done_tm = set(pd.concat(results)["player_id"])
        done_fc = set(pd.concat(results)["fc_player_id"])
        return tm[~tm.player_id.isin(done_tm)], ident[~ident.fc_player_id.isin(done_fc)]

    # ---- pass 2: same DOB, fuzzy name --------------------------------------
    tm_r, id_r = remaining()
    cand = tm_r.merge(id_r, on="dob", how="inner", suffixes=("", "_fc"))
    if len(cand):
        s1 = [fuzz.token_sort_ratio(a, b) for a, b in zip(cand.name_norm, cand.long_norm)]
        s2 = [fuzz.token_set_ratio(a, b) for a, b in zip(cand.name_norm, cand.long_norm)]
        s3 = [fuzz.token_sort_ratio(a, b) for a, b in zip(cand.name_norm, cand.short_norm)]
        cand["match_score"] = np.max([s1, s2, s3], axis=0)
        cand = cand[cand.match_score >= NAME_THRESHOLD]
        cand = cand.sort_values("match_score", ascending=False)
        # one-to-one: best EA candidate per TM player, then best TM player per EA id
        cand = cand.drop_duplicates("player_id").drop_duplicates("fc_player_id")
        cand = cand.assign(match_method="dob_fuzzy")
        results.append(cand[["player_id", "fc_player_id", "match_method", "match_score"]])

    # ---- pass 3: same birth year, fuzzy name + club agreement --------------
    tm_r, id_r = remaining()
    tm_r = tm_r.assign(year=tm_r.dob.dt.year)
    id_r = id_r.assign(year=id_r.dob.dt.year)
    rows = []
    for year, g_tm in tm_r.groupby("year"):
        g_fc = id_r[id_r.year == year]
        if g_fc.empty:
            continue
        sc = process.cdist(g_tm.name_norm.tolist(), g_fc.long_norm.tolist(),
                           scorer=fuzz.token_sort_ratio, score_cutoff=NAME_THRESHOLD, workers=2)
        ii, jj = np.nonzero(sc)
        for i, j in zip(ii, jj):
            t, f = g_tm.iloc[i], g_fc.iloc[j]
            club = fuzz.partial_ratio(t.club_norm, f.club_norm) if t.club_norm and f.club_norm else 0
            if club >= CLUB_THRESHOLD:
                rows.append((t.player_id, f.fc_player_id, "year_fuzzy", float(sc[i, j])))
    if rows:
        yf = pd.DataFrame(rows, columns=["player_id", "fc_player_id", "match_method", "match_score"])
        yf = yf.sort_values("match_score", ascending=False)
        yf = yf.drop_duplicates("player_id").drop_duplicates("fc_player_id")
        results.append(yf)

    matches = pd.concat(results, ignore_index=True)
    stats = {
        "tm_players_considered": int(len(tm)),
        "fc_players": int(len(ident)),
        "matched_total": int(len(matches)),
        "by_method": matches.match_method.value_counts().to_dict(),
    }
    return matches, stats
