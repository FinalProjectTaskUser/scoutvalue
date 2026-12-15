"""GET /health, GET /meta and generic error handling."""

API = "/api/v1"


def test_health(client, features):
    r = client.get(f"{API}/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "players": len(features), "model": "fake"}


def test_meta(client, features):
    body = client.get(f"{API}/meta").json()
    assert {lg["id"] for lg in body["leagues"]} == set(features["league_id"])
    assert body["positions"] == ["Goalkeeper", "Defender", "Midfield", "Attack"]
    assert body["position_labels"]["Attack"] == "თავდამსხმელი"
    assert len(body["clubs"]) == features["club_id"].nunique()
    assert all({"id", "name", "league_id"} <= set(c) for c in body["clubs"])
    lo, hi = body["age_range"]
    assert lo == features["age"].min() and hi == features["age"].max()
    assert body["metrics"]["best_model"] == "fake"
    # calculator bounds come from the model's training data (fake model: 0.35 .. 1.0)
    assert body["league_strength_range"] == [0.35, 1.0]
    strengths = body["league_strengths"]
    assert strengths[0] == {"id": "GB1", "name": "Premier League", "league_strength": 1.0}
    assert [s["league_strength"] for s in strengths] == sorted(
        (s["league_strength"] for s in strengths), reverse=True)
    assert body["status_labels"] == {"undervalued": "ნაკლებად შეფასებული",
                                     "fair": "სამართლიანი ფასი",
                                     "overvalued": "ზედმეტად შეფასებული"}


def test_unknown_route_georgian_404(client):
    r = client.get(f"{API}/does-not-exist")
    assert r.status_code == 404
    assert r.json()["detail"] == "მოთხოვნილი რესურსი ვერ მოიძებნა"


def test_cors_preflight(client):
    r = client.options(
        f"{API}/players",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"},
    )
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == "http://localhost:5173"
