"""Regression tests for the bugs and gaps found in the final QA pass (see docs/QA_REPORT.md).

Each test names the problem it guards against.
"""
import json
import math

import pytest

from app.text_utils import fold, search_terms

API = "/api/v1"
VALID = {"age": 23, "position": "Attack", "league_id": "GB1",
         "minutes": 2400, "appearances": 30, "goals": 12, "assists": 7}


def no_nan(text: str) -> bool:
    return "NaN" not in text and "Infinity" not in text


# ------------------------------------------------------------------ search
def test_search_nul_byte_is_not_a_server_error(client):
    """BUG: q containing \\x00 crashed PostgreSQL (500). Control characters are dropped now."""
    r = client.get(f"{API}/players", params={"q": "Bei\x00dze"})
    assert r.status_code == 200
    assert fold("a\x00b\x07c") == "abc"


def test_search_terms_transliterate_georgian():
    assert search_terms("კვარაცხელია") == ["kvaratskhelia"]
    assert search_terms("ჰაალანდი") == ["haaland"]           # nominative -ი dropped
    assert search_terms("გიორგი მამარდაშვილი") == ["giorg", "mamardashvil"]
    assert search_terms("  Ødegaard  ") == ["odegaard"]
    assert search_terms("") == [] and search_terms(None) == []


@pytest.mark.parametrize("q", ["ბერიძე", "გიორგი ბერიძე", "beridze giorgi", "BERIDZE"])
def test_search_georgian_script_and_word_order(client, features, q):
    """Georgian UI users may type a name in Georgian script or in any word order."""
    items = client.get(f"{API}/players", params={"q": q, "page_size": 100}).json()["items"]
    assert items and all("Beridze" in i["name"] for i in items)
    if "გიორგი" in q or "giorgi" in q:
        assert all(i["name"].startswith("Giorgi") for i in items)


@pytest.mark.parametrize("q", ["⚽🔥", "%", "_", "\\", "'; DROP TABLE players; --", "[a-z]", "*"])
def test_search_odd_strings_return_empty_page(client, q):
    r = client.get(f"{API}/players", params={"q": q})
    assert r.status_code == 200 and r.json()["total"] == 0


# ------------------------------------------------------------------ /predict
def test_cross_field_errors_name_their_field(client):
    """BUG: cross-field 422s had field "" so the calculator could not mark the input."""
    cases = {
        "sub_position": {"sub_position": "Goalkeeper"},
        "minutes": {"minutes": 4000, "appearances": 10},
        "red_cards": {"red_cards": 5, "appearances": 2, "minutes": 180, "goals": 0, "assists": 0},
        "yellow_cards": {"yellow_cards": 7, "appearances": 3, "minutes": 270, "goals": 0, "assists": 0},
        "fc_potential": {"fc_overall": 80, "fc_potential": 70},
        "peak_market_value_eur": {"prev_value_eur": 5e6, "peak_market_value_eur": 1e6},
    }
    for field, patch in cases.items():
        body = client.post(f"{API}/predict", json={**VALID, **patch}).json()
        assert body["errors"][0]["field"] == field, (field, body)
    no_league = {k: v for k, v in VALID.items() if k != "league_id"}
    body = client.post(f"{API}/predict", json=no_league).json()
    assert body["errors"][0]["field"] == "league_id"


@pytest.mark.parametrize("value, ok", [(0.34, False), (0.35, True), (0.7, True), (1.0, True), (1.01, False), (50, False)])
def test_league_strength_must_lie_in_training_range(client, value, ok):
    """BUG: the old static bound 0.15-12 rejected the Premier League's real strength (18.0).
    Bounds now come from the model's training data (fake model: 0.35-1.0)."""
    body = {k: v for k, v in VALID.items() if k != "league_id"} | {"league_strength": value}
    r = client.post(f"{API}/predict", json=body)
    assert r.status_code == (200 if ok else 422), r.text
    if ok:
        assert r.json()["league_strength"] == value
    else:
        assert "სასწავლო მონაცემების დიაპაზონი" in r.json()["detail"]
        assert r.json()["errors"][0]["field"] == "league_strength"


def test_predict_reports_league_strength_used(client):
    body = client.post(f"{API}/predict", json=VALID).json()
    assert body["league_strength"] == 1.0          # GB1 in the fake model's training map
    assert body["model_variant"] == "stats_only"


def test_predict_extra_fields_ignored_and_nulls_accepted(client):
    nulls = {k: None for k in ["sub_position", "height_cm", "foot", "contract_months_left",
                               "international_caps", "fc_overall", "market_value_eur",
                               "prev_value_eur", "peak_market_value_eur"]}
    r = client.post(f"{API}/predict", json={**VALID, **nulls, "unknown": 1, "x": "<script>"})
    assert r.status_code == 200 and no_nan(r.text)


def test_goalkeeper_with_goals_is_accepted(client):
    r = client.post(f"{API}/predict", json={**VALID, "position": "Goalkeeper", "goals": 30})
    assert r.status_code == 200


# ------------------------------------------------------------------ /undervalued scout defaults
def test_undervalued_defaults_exclude_low_minutes_and_cheap_players(client, features):
    """BUG: the list was dominated by EUR 25k players with few minutes at +2000 %."""
    items = client.get(f"{API}/undervalued", params={"limit": 200}).json()
    assert items
    assert all(i["low_minutes"] is False and i["market_value_eur"] >= 500_000 for i in items)
    diffs = [i["diff_pct"] for i in items]
    assert diffs == sorted(diffs, reverse=True)


def test_undervalued_opt_in_low_minutes_and_value_min(client):
    everything = client.get(f"{API}/undervalued", params={
        "limit": 200, "include_low_minutes": "true", "value_min": 0}).json()
    default = client.get(f"{API}/undervalued", params={"limit": 200}).json()
    assert len(everything) > len(default)
    assert any(i["low_minutes"] for i in everything)
    assert any(i["market_value_eur"] < 500_000 for i in everything)


def test_undervalued_value_min_above_budget_is_422(client):
    r = client.get(f"{API}/undervalued", params={"value_min": 1e7, "budget_max": 1e6})
    assert r.status_code == 422 and "ბიუჯეტ" in r.json()["detail"]


def test_low_minutes_flag_in_list_and_detail(client, features):
    low = features[features.low_minutes].player_id.iloc[0]
    assert client.get(f"{API}/players/{low}").json()["low_minutes"] is True
    items = client.get(f"{API}/players", params={"page_size": 100}).json()["items"]
    assert {type(i["low_minutes"]) for i in items} == {bool}


# ------------------------------------------------------------------ misc
@pytest.mark.parametrize("ids", ["1000,1001", " 1000 , 1001 "])
def test_compare_tolerates_whitespace(client, ids):
    assert client.get(f"{API}/compare", params={"ids": ids}).status_code == 200


@pytest.mark.parametrize("k, code", [(0, 422), (1, 200), (20, 200), (21, 422), (1000, 422)])
def test_similar_k_bounds(client, features, k, code):
    pid = int(features.player_id.iloc[0])
    r = client.get(f"{API}/players/{pid}/similar", params={"k": k})
    assert r.status_code == code
    if code == 200:
        assert len(r.json()) <= k


def test_no_nan_anywhere_in_json(client, features):
    """Fixture rows contain NaN (missing FC attributes, contract, height): never emit NaN."""
    nan_ids = features[features.fc_overall.isna() | features.height_cm.isna()].player_id.head(5)
    for pid in nan_ids:
        for path in (f"/players/{pid}", f"/players/{pid}/explain", f"/players/{pid}/similar"):
            r = client.get(API + path)
            assert r.status_code == 200 and no_nan(r.text), path
            json.loads(r.text)                       # strictly valid JSON
    meta = client.get(f"{API}/meta").text
    assert no_nan(meta)
    assert all(not (isinstance(v, float) and math.isnan(v))
               for v in client.get(f"{API}/players/{nan_ids.iloc[0]}").json().values())
