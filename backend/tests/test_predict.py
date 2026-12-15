"""POST /predict: happy path and input validation with Georgian error messages."""
import math

import pytest

API = "/api/v1"

VALID = {
    "age": 23, "position": "Attack", "league_id": "GB1",
    "minutes": 2400, "appearances": 30, "goals": 12, "assists": 7,
}


def post(client, body):
    return client.post(f"{API}/predict", json=body)


def has_georgian(text: str) -> bool:
    return any("Ⴀ" <= ch <= "ჿ" for ch in text)


# ----------------------------------------------------------------- valid input
def test_predict_minimal(client):
    r = post(client, VALID)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["predicted_value_eur"] > 0
    assert body["market_value_eur"] is None and body["status"] is None
    assert body["model_variant"] == "stats_only"
    exp = body["explanation"]
    assert exp["contributions"] and math.isclose(exp["predicted_value_eur"], body["predicted_value_eur"], rel_tol=1e-6)


def test_predict_uses_engineered_features(client):
    """goals_per90 is derived from goals/minutes -> more goals => higher value (fake model)."""
    low = post(client, {**VALID, "goals": 1}).json()["predicted_value_eur"]
    high = post(client, {**VALID, "goals": 25}).json()["predicted_value_eur"]
    assert high > low


def test_predict_league_strength_instead_of_league(client):
    body = {k: v for k, v in VALID.items() if k != "league_id"} | {"league_strength": 0.8}
    assert post(client, body).status_code == 200


@pytest.mark.parametrize("actual, status", [(1_000, "undervalued"), (1e12 / 1e4, None), (5e8, "overvalued")])
def test_predict_with_market_value(client, actual, status):
    body = post(client, {**VALID, "market_value_eur": actual}).json()
    pred = body["predicted_value_eur"]
    expected_diff = (pred - actual) / actual * 100
    assert math.isclose(body["diff_pct"], expected_diff, rel_tol=1e-3)
    expected = "undervalued" if expected_diff > 20 else "overvalued" if expected_diff < -20 else "fair"
    assert body["status"] == expected
    if status:
        assert body["status"] == status


def test_predict_with_history_uses_full_variant(client):
    body = post(client, {**VALID, "prev_value_eur": 2e7, "peak_market_value_eur": 3e7}).json()
    assert body["model_variant"] == "full"


def test_predict_all_optional_fields(client):
    full = {**VALID, "sub_position": "Left Winger", "yellow_cards": 3, "red_cards": 0,
            "height_cm": 181.5, "foot": "left", "contract_months_left": 24, "international_caps": 10,
            "peak_market_value_eur": 4e7, "fc_overall": 80, "fc_potential": 86, "fc_pace": 90,
            "fc_shooting": 78, "fc_passing": 75, "fc_dribbling": 85, "fc_defending": 35, "fc_physic": 70}
    assert post(client, full).status_code == 200


def test_predict_numeric_strings_are_coerced(client):
    assert post(client, {**VALID, "age": "23", "minutes": "2400"}).status_code == 200


def test_predict_boundaries_inclusive(client):
    assert post(client, {**VALID, "age": 15}).status_code == 200
    assert post(client, {**VALID, "age": 45}).status_code == 200
    assert post(client, {**VALID, "minutes": 0, "appearances": 0, "goals": 0, "assists": 0}).status_code == 200


# ----------------------------------------------------------------- invalid input
AGE_MSG = "ასაკი უნდა იყოს 15-დან 45 წლამდე"


@pytest.mark.parametrize("patch, field, message", [
    ({"age": 14}, "age", AGE_MSG),
    ({"age": 46}, "age", AGE_MSG),
    ({"age": 14.99}, "age", AGE_MSG),
    ({"age": -1}, "age", AGE_MSG),
    ({"age": "ოცი"}, "age", "ასაკი უნდა იყოს რიცხვი"),
    ({"age": None}, "age", "ასაკი უნდა იყოს რიცხვი"),
    ({"age": [23]}, "age", "ასაკი უნდა იყოს რიცხვი"),
    ({"minutes": -10}, "minutes", "სათამაშო წუთები უნდა იყოს მინიმუმ 0"),
    ({"minutes": 1e9}, "minutes", "სათამაშო წუთები არ უნდა აღემატებოდეს 6000-ს"),
    ({"goals": -1}, "goals", "გოლები უნდა იყოს მინიმუმ 0"),
    ({"goals": 2.5}, "goals", "გოლები უნდა იყოს მთელი რიცხვი"),
    ({"goals": "many"}, "goals", "გოლები უნდა იყოს მთელი რიცხვი"),
    ({"goals": 10**30}, "goals", "გოლები არ უნდა აღემატებოდეს 150-ს"),
    ({"assists": -3}, "assists", "საგოლე გადაცემები უნდა იყოს მინიმუმ 0"),
    ({"appearances": -1}, "appearances", "მატჩების რაოდენობა უნდა იყოს მინიმუმ 0"),
    ({"position": "Striker"}, "position", "პოზიცია: დაუშვებელი მნიშვნელობა"),
    ({"position": "attack"}, "position", "პოზიცია: დაუშვებელი მნიშვნელობა"),
    ({"foot": "middle"}, "foot", "წამყვანი ფეხი: დაუშვებელი მნიშვნელობა"),
    ({"height_cm": 100}, "height_cm", "სიმაღლე უნდა იყოს 140-დან 220 სმ-მდე"),
    ({"fc_pace": 120}, "fc_pace", "სისწრაფე (FC) უნდა იყოს 1-დან 99-მდე"),
    ({"market_value_eur": 0}, "market_value_eur", "ფაქტობრივი საბაზრო ღირებულება უნდა იყოს 0-ზე მეტი"),
    ({"market_value_eur": 1e15}, "market_value_eur", "არ უნდა აღემატებოდეს"),
    ({"league_id": ""}, "league_id", "ლიგა არ შეიძლება იყოს ცარიელი"),
    ({"contract_months_left": -1}, "contract_months_left", "კონტრაქტის დარჩენილი თვეები"),
    ({"league_strength": 500}, "league_strength", "ლიგის სიძლიერე არ უნდა აღემატებოდეს 100-ს"),
    ({"league_strength": 0}, "league_strength", "ლიგის სიძლიერე უნდა იყოს 0-ზე მეტი"),
    ({"prev_value_eur": -1}, "prev_value_eur", "წინა საბაზრო ღირებულება უნდა იყოს მინიმუმ 0"),
])
def test_predict_field_errors(client, patch, field, message):
    r = post(client, {**VALID, **patch})
    assert r.status_code == 422, r.text
    body = r.json()
    assert message in body["detail"]
    assert field in {e["field"] for e in body["errors"]}


@pytest.mark.parametrize("missing", ["age", "position", "minutes", "appearances", "goals", "assists"])
def test_predict_missing_required(client, missing):
    body = {k: v for k, v in VALID.items() if k != missing}
    r = post(client, body)
    assert r.status_code == 422
    assert "სავალდებულო ველი" in r.json()["detail"]


@pytest.mark.parametrize("patch, message", [
    ({"minutes": 500, "appearances": 0, "goals": 0, "assists": 0}, "მატჩების რაოდენობა 0-ია"),
    ({"minutes": 4000, "appearances": 10}, "× 120"),
    ({"goals": 120, "appearances": 10, "minutes": 900}, "გოლების რაოდენობა არარეალურია"),
    ({"assists": 101, "appearances": 10, "minutes": 900}, "საგოლე გადაცემების რაოდენობა არარეალურია"),
    ({"red_cards": 5, "appearances": 2, "minutes": 180, "goals": 0, "assists": 0}, "ბარათების"),
    ({"fc_overall": 80, "fc_potential": 70}, "პოტენციალი"),
    ({"prev_value_eur": 5e6, "peak_market_value_eur": 1e6}, "პიკური ღირებულება"),
    ({"position": "Defender", "sub_position": "Left Winger"}, "არ შეესაბამება"),
])
def test_predict_cross_field_rules(client, patch, message):
    r = post(client, {**VALID, **patch})
    assert r.status_code == 422, r.text
    assert message in r.json()["detail"]


def test_predict_league_required(client):
    body = {k: v for k, v in VALID.items() if k != "league_id"}
    r = post(client, body)
    assert r.status_code == 422
    assert "მიუთითეთ ლიგა" in r.json()["detail"]


def test_predict_unknown_league(client):
    r = post(client, {**VALID, "league_id": "XX9"})
    assert r.status_code == 422
    assert r.json()["detail"] == "ლიგა „XX9“ ვერ მოიძებნა"


@pytest.mark.parametrize("raw", ['{"age": 23,', "not json", "[1, 2]", '"text"', "null"])
def test_predict_malformed_body(client, raw):
    r = client.post(f"{API}/predict", content=raw, headers={"Content-Type": "application/json"})
    assert r.status_code == 422
    assert has_georgian(r.json()["detail"])


def test_predict_infinity_rejected(client):
    raw = '{"age": 23, "position": "Attack", "league_id": "GB1", "minutes": 1e400, ' \
          '"appearances": 30, "goals": 1, "assists": 1}'
    r = client.post(f"{API}/predict", content=raw, headers={"Content-Type": "application/json"})
    assert r.status_code == 422
    assert "სათამაშო წუთები" in r.json()["detail"]


def test_predict_multiple_errors_reported(client):
    r = post(client, {"age": 99, "position": "X", "minutes": -1, "appearances": 1, "goals": 1, "assists": 1})
    errs = r.json()["errors"]
    assert {"age", "position", "minutes"} <= {e["field"] for e in errs}
    assert all(has_georgian(e["message"]) for e in errs)


def test_predict_without_model_is_503(no_model_client):
    r = post(no_model_client, VALID)
    assert r.status_code == 503
    assert has_georgian(r.json()["detail"])
