"""GET /compare (radar percentiles) and GET /undervalued."""
import pytest

API = "/api/v1"


def ids_of(features, position, n=2, with_fc=True):
    sub = features[features.position == position]
    if with_fc:
        sub = sub[sub.fc_overall.notna()]
    return [int(x) for x in sub.player_id.iloc[:n]]


# ----------------------------------------------------------------- compare
def test_compare_two_attackers(client, features):
    a, b = ids_of(features, "Attack")
    r = client.get(f"{API}/compare", params={"ids": f"{a},{b}"})
    assert r.status_code == 200
    body = r.json()
    assert [p["player_id"] for p in body["players"]] == [a, b]
    assert "valuation_history" in body["players"][0]
    radar = body["radar"]
    assert [m["metric"] for m in radar] == [
        "goals_per90", "assists_per90", "minutes", "fc_pace", "fc_shooting",
        "fc_passing", "fc_dribbling", "fc_defending", "fc_physic"]
    for m in radar:
        assert m["label_ka"] and any("Ⴀ" <= ch <= "ჿ" for ch in m["label_ka"])
        assert 0 <= m["p1"] <= 100 and 0 <= m["p2"] <= 100


def test_compare_percentile_is_within_position(client, features):
    """Recompute the mid-rank percentile in pandas and compare with the API."""
    a, b = ids_of(features, "Midfield")
    radar = client.get(f"{API}/compare", params={"ids": f"{a},{b}"}).json()["radar"]
    group = features[features.position == "Midfield"]["minutes"]
    v = features.set_index("player_id").loc[a, "minutes"]
    expected = round(((group < v).sum() + 0.5 * (group == v).sum()) / group.notna().sum() * 100, 1)
    assert next(m for m in radar if m["metric"] == "minutes")["p1"] == expected


def test_compare_skips_metrics_null_for_both(client, features):
    """Goalkeepers have no EA FC outfield attributes -> those axes are dropped."""
    a, b = ids_of(features, "Goalkeeper")
    radar = client.get(f"{API}/compare", params={"ids": f"{a},{b}"}).json()["radar"]
    assert {m["metric"] for m in radar} == {"goals_per90", "assists_per90", "minutes"}


def test_compare_keeps_metric_null_for_one(client, features):
    with_fc = ids_of(features, "Attack", 1)[0]
    without = int(features[(features.position == "Attack") & features.fc_pace.isna()].player_id.iloc[0])
    radar = client.get(f"{API}/compare", params={"ids": f"{with_fc},{without}"}).json()["radar"]
    pace = next(m for m in radar if m["metric"] == "fc_pace")
    assert pace["p1"] is not None and pace["p2"] is None


@pytest.mark.parametrize("ids", ["1000", "1000,1001,1002", "", ",", "1000,abc", "1000,1000", "0,1000"])
def test_compare_bad_ids(client, ids):
    r = client.get(f"{API}/compare", params={"ids": ids})
    assert r.status_code == 422
    assert any("Ⴀ" <= ch <= "ჿ" for ch in r.json()["detail"])


def test_compare_missing_param(client):
    r = client.get(f"{API}/compare")
    assert r.status_code == 422
    assert "სავალდებულო" in r.json()["detail"]


def test_compare_unknown_player(client):
    r = client.get(f"{API}/compare", params={"ids": "1000,999999"})
    assert r.status_code == 404
    assert r.json()["detail"] == "ფეხბურთელი ვერ მოიძებნა"


# ----------------------------------------------------------------- undervalued
def test_undervalued_sorted_desc(client, features):
    items = client.get(f"{API}/undervalued").json()
    assert items, "fixture must contain undervalued players"
    assert all(i["status"] == "undervalued" and i["diff_pct"] > 20 for i in items)
    diffs = [i["diff_pct"] for i in items]
    assert diffs == sorted(diffs, reverse=True)


def test_undervalued_filters(client):
    items = client.get(f"{API}/undervalued", params={
        "position": "Defender", "age_max": 35, "budget_max": 5e7, "league_id": "GB1", "limit": 3,
    }).json()
    assert len(items) <= 3
    for i in items:
        assert i["position"] == "Defender" and i["age"] <= 35
        assert i["market_value_eur"] <= 5e7 and i["league_name"] == "Premier League"


def test_undervalued_limit_validation(client):
    assert client.get(f"{API}/undervalued", params={"limit": 0}).status_code == 422
    assert client.get(f"{API}/undervalued", params={"limit": 201}).status_code == 422
    r = client.get(f"{API}/undervalued", params={"budget_max": -1})
    assert r.status_code == 422 and "ბიუჯეტი" in r.json()["detail"]
