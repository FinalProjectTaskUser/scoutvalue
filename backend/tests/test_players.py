"""GET /players (search/filter/sort/paginate), /players/{id}, /explain, /similar."""
import pytest

API = "/api/v1"
NOT_FOUND = "ფეხბურთელი ვერ მოიძებნა"


def get(client, path, **params):
    return client.get(f"{API}{path}", params=params)


# ----------------------------------------------------------------- list
def test_list_default(client, features):
    body = get(client, "/players").json()
    assert body["total"] == len(features)
    assert body["page"] == 1 and body["page_size"] == 20
    assert len(body["items"]) == 20
    item = body["items"][0]
    assert set(item) == {"player_id", "name", "age", "position", "club_name", "league_name",
                         "market_value_eur", "predicted_value_eur", "diff_pct", "status", "image_url",
                         "low_minutes", "predicted_low_eur", "predicted_high_eur", "interval_level",
                         "outside_interval"}
    values = [i["market_value_eur"] for i in body["items"]]  # default: value desc
    assert values == sorted(values, reverse=True)
    assert values[0] == features["market_value_eur"].max()


def test_pagination_is_disjoint_and_complete(client, features):
    seen = []
    for page in range(1, 6):
        body = get(client, "/players", page=page, page_size=30).json()
        seen += [i["player_id"] for i in body["items"]]
    assert len(seen) == len(set(seen)) == len(features)


def test_page_past_end_is_empty(client, features):
    body = get(client, "/players", page=999, page_size=100).json()
    assert body["items"] == [] and body["total"] == len(features)


@pytest.mark.parametrize("sort", ["market_value_eur", "predicted_value_eur", "diff_pct", "age", "name"])
@pytest.mark.parametrize("order", ["asc", "desc"])
def test_sorting(client, sort, order):
    items = get(client, "/players", sort=sort, order=order, page_size=100).json()["items"]
    key = (lambda i: i["name"].lower()) if sort == "name" else (lambda i: i[sort])
    vals = [key(i) for i in items]
    assert vals == sorted(vals, reverse=(order == "desc"))


@pytest.mark.parametrize("params, check", [
    ({"position": "Attack"}, lambda i: i["position"] == "Attack"),
    ({"league_id": "NL1"}, lambda i: i["league_name"] == "Eredivisie"),
    ({"club_id": 10}, lambda i: i["club_name"] == "Club 10"),
    ({"age_min": 20, "age_max": 25}, lambda i: 20 <= i["age"] <= 25),
    ({"value_min": 1e6, "value_max": 5e6}, lambda i: 1e6 <= i["market_value_eur"] <= 5e6),
    ({"status": "undervalued"}, lambda i: i["status"] == "undervalued"),
    ({"q": "kvara"}, lambda i: "kvara" in i["name"].lower()),
    ({"q": "  BERIDZE "}, lambda i: "beridze" in i["name"].lower()),
])
def test_filters(client, features, params, check):
    body = get(client, "/players", page_size=100, **params).json()
    assert body["total"] > 0, params
    assert body["total"] == len(body["items"])
    assert all(check(i) for i in body["items"])


def test_filter_total_matches_dataset(client, features):
    body = get(client, "/players", position="Defender", league_id="GB1").json()
    expected = ((features.position == "Defender") & (features.league_id == "GB1")).sum()
    assert body["total"] == expected


def test_fold_accents():
    from app.text_utils import fold

    assert fold("  Martin ØDEGAARD ") == "martin odegaard"
    assert fold("Niki Mäenpää") == "niki maenpaa"
    assert fold("Çağlar Söyüncü") == "caglar soyuncu"


def test_search_no_match_and_wildcards_are_literal(client):
    assert get(client, "/players", q="zzzz").json()["total"] == 0
    # '%' and '_' must not act as LIKE wildcards
    assert get(client, "/players", q="%").json()["total"] == 0
    assert get(client, "/players", q="_").json()["total"] == 0


def test_sql_injection_attempts_are_harmless(client, features):
    r = get(client, "/players", q="'; DROP TABLE players; --")
    assert r.status_code == 200 and r.json()["total"] == 0
    r = get(client, "/players", sort="name; DROP TABLE players")
    assert r.status_code == 422
    assert get(client, "/health").json()["players"] == len(features)


@pytest.mark.parametrize("params, field, text", [
    ({"sort": "salary"}, "sort", "დალაგების ველი: დაუშვებელი მნიშვნელობა"),
    ({"order": "up"}, "order", "დალაგების მიმართულება: დაუშვებელი მნიშვნელობა"),
    ({"page": 0}, "page", "გვერდი უნდა იყოს მინიმუმ 1"),
    ({"page_size": 1000}, "page_size", "გვერდის ზომა უნდა იყოს 1-დან 100-მდე"),
    ({"age_min": 10}, "age_min", "ასაკი უნდა იყოს 15-დან 45 წლამდე"),
    ({"position": "Striker"}, "position", "დაუშვებელი მნიშვნელობა"),
    ({"status": "cheap"}, "status", "დაუშვებელი მნიშვნელობა"),
    ({"value_min": "abc"}, "value_min", "უნდა იყოს რიცხვი"),
    ({"age_min": 30, "age_max": 20}, "age_min", "მინიმალური ასაკი ვერ იქნება მაქსიმალურზე მეტი"),
])
def test_invalid_list_params(client, params, field, text):
    r = get(client, "/players", **params)
    assert r.status_code == 422
    body = r.json()
    assert text in body["detail"]
    assert body["errors"][0]["field"] == field


# ----------------------------------------------------------------- detail
def test_detail(client, features):
    row = features.iloc[7]
    r = get(client, f"/players/{row.player_id}")
    assert r.status_code == 200
    d = r.json()
    assert d["name"] == row["name"] and d["position"] == row["position"]
    assert d["goals"] == row["goals"] and d["season"] == row["season"]
    assert d["snapshot_date"] == "2025-06-01" and d["low_minutes"] == bool(row["low_minutes"])
    assert d["prev_value_eur"] == (None if row.isna()["prev_value_eur"] else row["prev_value_eur"])
    assert d["predicted_value_eur"] is not None and d["status"] in {"undervalued", "fair", "overvalued"}
    hist = d["valuation_history"]
    assert len(hist) == 5
    assert [h["date"] for h in hist] == sorted(h["date"] for h in hist)


def test_detail_nulls_preserved(client, features):
    pid = int(features.player_id[features.fc_overall.isna()].iloc[0])
    d = get(client, f"/players/{pid}").json()
    assert d["fc_overall"] is None


def test_detail_404_georgian(client):
    r = get(client, "/players/999999")
    assert r.status_code == 404
    assert r.json() == {"detail": NOT_FOUND}


@pytest.mark.parametrize("bad", ["abc", "0", "-5", "1.5"])
def test_detail_invalid_id(client, bad):
    r = get(client, f"/players/{bad}")
    assert r.status_code == 422
    assert "ფეხბურთელის ID" in r.json()["detail"]


# ----------------------------------------------------------------- explain
def test_explain(client, features):
    pid = int(features.player_id.iloc[3])
    r = get(client, f"/players/{pid}/explain")
    assert r.status_code == 200
    body = r.json()
    assert body["player_id"] == pid
    assert body["base_value_eur"] > 0 and body["predicted_value_eur"] > 0
    c = body["contributions"]
    assert 1 <= len(c) <= 10
    assert {"feature", "label_ka", "value", "shap_log", "impact_eur"} <= set(c[0])
    assert abs(c[0]["shap_log"]) >= abs(c[-1]["shap_log"])


def test_explain_top_k_and_404(client, features):
    pid = int(features.player_id.iloc[3])
    assert len(get(client, f"/players/{pid}/explain", top_k=2).json()["contributions"]) == 2
    assert get(client, "/players/999999/explain").status_code == 404


def test_explain_without_model_is_503(no_model_client, features):
    r = no_model_client.get(f"{API}/players/{int(features.player_id.iloc[0])}/explain")
    assert r.status_code == 503
    assert "მოდელი" in r.json()["detail"]


# ----------------------------------------------------------------- similar
def test_similar_excludes_self_same_position(client, features):
    row = features.iloc[5]
    r = get(client, f"/players/{row.player_id}/similar", k=5)
    assert r.status_code == 200
    items = r.json()
    assert len(items) == 5
    assert row.player_id not in {i["player_id"] for i in items}
    assert all(i["position"] == row.position for i in items)
    sims = [i["similarity"] for i in items]
    assert sims == sorted(sims, reverse=True)
    assert all(-1 <= s <= 1 for s in sims)


def test_similar_validation_and_404(client, features):
    pid = int(features.player_id.iloc[0])
    assert get(client, f"/players/{pid}/similar", k=0).status_code == 422
    assert get(client, f"/players/{pid}/similar", k=21).status_code == 422
    r = get(client, "/players/999999/similar")
    assert r.status_code == 404 and r.json()["detail"] == NOT_FOUND
