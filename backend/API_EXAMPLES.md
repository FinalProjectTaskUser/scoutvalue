# ScoutValue API — request/response examples

Captured from the running server (http://localhost:8000) on 2026-12-15 with `backend/scripts/make_api_examples.py`. Long arrays are truncated, floats rounded to 4 decimals. Interactive documentation (OpenAPI/Swagger): `GET /docs`.

All errors share one shape: `{"detail": "<Georgian text>", "errors": [{"field", "message", "type"}]}` (`errors` only for 422).

## 1. Health check

```bash
curl -s 'http://localhost:8000/api/v1/health'
```

HTTP **200** · 4 ms

```json
{
  "status": "ok",
  "players": 6514,
  "model": "xgboost"
}
```

## 2. Filter metadata (leagues, clubs, positions, model metrics)

```bash
curl -s 'http://localhost:8000/api/v1/meta'
```

HTTP **200** · 9 ms

```json
{
  "leagues": [
    {
      "id": "L1",
      "name": "Bundesliga"
    },
    {
      "id": "NL1",
      "name": "Eredivisie"
    }
  ],
  "positions": [
    "Goalkeeper",
    "Defender",
    "Midfield",
    "Attack"
  ],
  "position_labels": {
    "Goalkeeper": "მეკარე",
    "Defender": "მცველი",
    "Midfield": "ნახევარმცველი",
    "Attack": "თავდამსხმელი"
  },
  "status_labels": {
    "undervalued": "ნაკლებად შეფასებული",
    "fair": "სამართლიანი ფასი",
    "overvalued": "ზედმეტად შეფასებული"
  },
  "clubs": [
    {
      "id": 2036,
      "name": "1. Fußballclub Heidenheim 1846",
      "league_id": "L1"
    },
    {
      "id": 3,
      "name": "1.FC Köln",
      "league_id": "L1"
    }
  ],
  "age_range": [
    16.4216,
    43.384
  ],
  "league_strength_range": [
    0.4,
    18.0
  ],
  "league_strengths": [
    {
      "id": "GB1",
      "name": "Premier League",
      "league_strength": 18.0
    },
    {
      "id": "IT1",
      "name": "Serie A",
      "league_strength": 5.0
    }
  ],
  "metrics": {
    "summary": {
      "model": "xgboost",
      "model_title": "XGBoost",
      "variant": "full",
      "r2": 0.9192,
      "r2_log": 0.9606,
      "mae_eur": 1554640.4889,
      "rmse_eur": 4374399.5638,
      "cv_r2_log_mean": 0.9598,
      "cv_r2_log_std": 0.0032,
      "temporal_r2_log": 0.9572,
      "stats_only_r2_log": 0.8622,
      "n_train": 5222,
      "n_players": 6514,
      "status_counts": "{…}"
    },
    "best_model": "xgboost",
    "selection_rule": "highest mean 5-fold CV R² (log scale), full variant",
    "hyperparameters": {
      "source": "best_params.json (ml/tune.py, Optuna)",
      "params": "{…}"
    },
    "dataset": {
      "n_train": 5222,
      "n_players_app": 6514,
      "min_minutes": 300,
      "latest_season": 2025
    },
    "results": {
      "full": "{…}",
      "stats_only": "{…}",
      "naive_prev_value": "{…}"
    },
    "feature_importance_gain": {
      "full": "{…}",
      "stats_only": "{…}"
    },
    "train_seconds": 167.4
  },
  "intervals": {
    "method": "mondrian_split_conformal",
    "level": 0.8,
    "taxonomy": "position_age",
    "variants": {
      "full": "{…}",
      "stats_only": "{…}"
    }
  }
}
```

_Truncated: `leagues`: showing 2 of 14 items; `clubs`: showing 2 of 236 items; `league_strengths`: showing 2 of 14 items; `metrics.summary.status_counts`: nested object collapsed; `metrics.hyperparameters.params`: nested object collapsed; `metrics.results.full`: nested object collapsed; `metrics.results.stats_only`: nested object collapsed; `metrics.results.naive_prev_value`: nested object collapsed; `metrics.feature_importance_gain.full`: nested object collapsed; `metrics.feature_importance_gain.stats_only`: nested object collapsed; `intervals.variants.full`: nested object collapsed; `intervals.variants.stats_only`: nested object collapsed._

## 3. Search + filter + sort + paginate

```bash
curl -s 'http://localhost:8000/api/v1/players?position=Attack&age_max=23&sort=predicted_value_eur&order=desc&page=1&page_size=5'
```

HTTP **200** · 10 ms

```json
{
  "items": [
    {
      "player_id": 937958,
      "name": "Lamine Yamal",
      "age": 18.8966,
      "position": "Attack",
      "club_name": "FC Barcelona",
      "league_name": "LaLiga",
      "market_value_eur": 200000000.0,
      "predicted_value_eur": 131703784.0,
      "diff_pct": -34.1481,
      "status": "overvalued",
      "image_url": "https://img.a.transfermarkt.technology/portrait/header/937958-1773173768.jpg?lm=1",
      "low_minutes": false,
      "predicted_low_eur": 83058330.0221,
      "predicted_high_eur": 211192088.2663,
      "interval_level": 0.8,
      "outside_interval": false
    },
    {
      "player_id": 914562,
      "name": "Désiré Doué",
      "age": 20.9938,
      "position": "Attack",
      "club_name": "Paris Saint-Germain",
      "league_name": "Ligue 1",
      "market_value_eur": 120000000.0,
      "predicted_value_eur": 115803320.0,
      "diff_pct": -3.4972,
      "status": "fair",
      "image_url": "https://img.a.transfermarkt.technology/portrait/header/914562-1667317075.jpg?lm=1",
      "low_minutes": false,
      "predicted_low_eur": 73030782.2009,
      "predicted_high_eur": 185695082.1441,
      "interval_level": 0.8,
      "outside_interval": false
    }
  ],
  "total": 535,
  "page": 1,
  "page_size": 5
}
```

_Truncated: `items`: showing 2 of 5 items._

## 4. Name search (accent-insensitive, every word must match)

```bash
curl -s 'http://localhost:8000/api/v1/players?q=haala&page_size=3'
```

HTTP **200** · 5 ms

```json
{
  "items": [
    {
      "player_id": 418560,
      "name": "Erling Haaland",
      "age": 25.8672,
      "position": "Attack",
      "club_name": "Manchester City",
      "league_name": "Premier League",
      "market_value_eur": 200000000.0,
      "predicted_value_eur": 128938568.0,
      "diff_pct": -35.5307,
      "status": "overvalued",
      "image_url": "https://img.a.transfermarkt.technology/portrait/header/418560-1709108116.png?lm=1",
      "low_minutes": false,
      "predicted_low_eur": 89809749.9731,
      "predicted_high_eur": 179066856.8029,
      "interval_level": 0.8,
      "outside_interval": true
    }
  ],
  "total": 1,
  "page": 1,
  "page_size": 3
}
```

## 5. Name search in Georgian script (transliterated)

```bash
curl -s 'http://localhost:8000/api/v1/players?q=%E1%83%99%E1%83%95%E1%83%90%E1%83%A0%E1%83%90%E1%83%AA%E1%83%AE%E1%83%94%E1%83%9A%E1%83%98%E1%83%90&page_size=3'
```

HTTP **200** · 5 ms

```json
{
  "items": [
    {
      "player_id": 502670,
      "name": "Khvicha Kvaratskhelia",
      "age": 25.2977,
      "position": "Attack",
      "club_name": "Paris Saint-Germain",
      "league_name": "Ligue 1",
      "market_value_eur": 140000000.0,
      "predicted_value_eur": 113149440.0,
      "diff_pct": -19.179,
      "status": "fair",
      "image_url": "https://img.a.transfermarkt.technology/portrait/header/502670-1777411223.jpg?lm=1",
      "low_minutes": false,
      "predicted_low_eur": 76615058.0475,
      "predicted_high_eur": 165203475.6479,
      "interval_level": 0.8,
      "outside_interval": false
    }
  ],
  "total": 1,
  "page": 1,
  "page_size": 3
}
```

## 6. Player profile (stats + valuation history)

```bash
curl -s 'http://localhost:8000/api/v1/players/418560'
```

HTTP **200** · 5 ms

```json
{
  "player_id": 418560,
  "name": "Erling Haaland",
  "age": 25.8672,
  "position": "Attack",
  "club_name": "Manchester City",
  "league_name": "Premier League",
  "market_value_eur": 200000000.0,
  "predicted_value_eur": 128938568.0,
  "diff_pct": -35.5307,
  "status": "overvalued",
  "image_url": "https://img.a.transfermarkt.technology/portrait/header/418560-1709108116.png?lm=1",
  "low_minutes": false,
  "predicted_low_eur": 89809749.9731,
  "predicted_high_eur": 179066856.8029,
  "interval_level": 0.8,
  "outside_interval": true,
  "sub_position": "Centre-Forward",
  "foot": "left",
  "height_cm": 195.0,
  "nationality": "Norway",
  "club_id": 281,
  "league_id": "GB1",
  "league_strength": 18.0,
  "season": 2025,
  "snapshot_date": "2026-06-03",
  "prediction_type": "out_of_fold",
  "minutes": 4145.0,
  "appearances": 52,
  "goals": 39,
  "assists": 8,
  "yellow_cards": 2,
  "red_cards": 0,
  "goals_per90": 0.8468,
  "assists_per90": 0.1737,
  "ga_per90": 1.0205,
  "minutes_share": 0.7676,
  "contract_months_left": 96.8791,
  "international_caps": 54,
  "peak_market_value_eur": 200000000.0,
  "prev_value_eur": 180000000.0,
  "fc_overall": 91.0,
  "fc_potential": 94.0,
  "fc_pace": 89.0,
  "fc_shooting": 93.0,
  "fc_passing": 66.0,
  "fc_dribbling": 80.0,
  "fc_defending": 45.0,
  "fc_physic": 88.0,
  "valuation_history": [
    {
      "date": "2016-12-18",
      "value_eur": 200000.0
    },
    {
      "date": "2017-12-23",
      "value_eur": 300000.0
    }
  ]
}
```

_Truncated: `valuation_history`: showing 2 of 27 items._

## 7. SHAP explanation (out-of-fold model: sums exactly to the listed prediction)

```bash
curl -s 'http://localhost:8000/api/v1/players/418560/explain?top_k=5'
```

HTTP **200** · 91 ms

```json
{
  "base_value_eur": 2461730.0787,
  "predicted_value_eur": 128938568.0,
  "contributions": [
    {
      "feature": "log_prev_value",
      "label_ka": "წინა საბაზრო ღირებულება",
      "value": 180000000.0,
      "shap_log": 2.47,
      "impact_eur": 78919311.398,
      "imputed": false
    },
    {
      "feature": "log_peak_value",
      "label_ka": "პიკური საბაზრო ღირებულება",
      "value": 200000000.0,
      "shap_log": 0.493,
      "impact_eur": 15752617.8025,
      "imputed": false
    }
  ],
  "variant": "full",
  "model_scope": "out_of_fold",
  "fold": 0,
  "player_id": 418560,
  "listed_predicted_value_eur": 128938568.0,
  "prediction_type": "out_of_fold",
  "predicted_low_eur": 89809749.9731,
  "predicted_high_eur": 179066856.8029,
  "interval_level": 0.8,
  "method": "SHAP TreeExplainer (log1p space), converted to EUR by secant scaling",
  "model": "xgboost"
}
```

_Truncated: `contributions`: showing 2 of 6 items._

## 8. Similar players (cosine similarity, same position)

```bash
curl -s 'http://localhost:8000/api/v1/players/418560/similar?k=3'
```

HTTP **200** · 8 ms

```json
[
  {
    "player_id": 324358,
    "name": "Ollie Watkins",
    "age": 30.4257,
    "position": "Attack",
    "club_name": "Aston Villa",
    "league_name": "Premier League",
    "market_value_eur": 25000000.0,
    "predicted_value_eur": 24081072.0,
    "diff_pct": -3.6757,
    "status": "fair",
    "image_url": "https://img.a.transfermarkt.technology/portrait/header/324358-1708341279.jpg?lm=1",
    "low_minutes": false,
    "predicted_low_eur": 17351281.3746,
    "predicted_high_eur": 31455748.3196,
    "interval_level": 0.8,
    "outside_interval": false,
    "similarity": 0.911
  },
  {
    "player_id": 595809,
    "name": "Beto",
    "age": 28.3368,
    "position": "Attack",
    "club_name": "Everton FC",
    "league_name": "Premier League",
    "market_value_eur": 18000000.0,
    "predicted_value_eur": 14641835.0,
    "diff_pct": -18.6565,
    "status": "fair",
    "image_url": "https://img.a.transfermarkt.technology/portrait/header/595809-1711746870.jpg?lm=1",
    "low_minutes": false,
    "predicted_low_eur": 10198496.2778,
    "predicted_high_eur": 20334237.1207,
    "interval_level": 0.8,
    "outside_interval": false,
    "similarity": 0.9063
  },
  {
    "player_id": 331726,
    "name": "Tammy Abraham",
    "age": 28.668,
    "position": "Attack",
    "club_name": "Aston Villa",
    "league_name": "Premier League",
    "market_value_eur": 18000000.0,
    "predicted_value_eur": 18308354.0,
    "diff_pct": 1.7131,
    "status": "fair",
    "image_url": "https://img.a.transfermarkt.technology/portrait/header/331726-1761563884.jpg?lm=1",
    "low_minutes": false,
    "predicted_low_eur": 12752341.577,
    "predicted_high_eur": 25426212.6366,
    "interval_level": 0.8,
    "outside_interval": false,
    "similarity": 0.9026
  }
]
```

## 9. Compare two players (radar = percentile within position)

```bash
curl -s 'http://localhost:8000/api/v1/compare?ids=418560,937958'
```

HTTP **200** · 17 ms

```json
{
  "players": [
    {
      "player_id": 418560,
      "name": "Erling Haaland",
      "age": 25.8672,
      "position": "Attack",
      "club_name": "Manchester City",
      "league_name": "Premier League",
      "market_value_eur": 200000000.0,
      "predicted_value_eur": 128938568.0,
      "diff_pct": -35.5307,
      "status": "overvalued",
      "image_url": "https://img.a.transfermarkt.technology/portrait/header/418560-1709108116.png?lm=1",
      "low_minutes": false,
      "predicted_low_eur": 89809749.9731,
      "predicted_high_eur": 179066856.8029,
      "interval_level": 0.8,
      "outside_interval": true,
      "sub_position": "Centre-Forward",
      "foot": "left",
      "height_cm": 195.0,
      "nationality": "Norway",
      "club_id": 281,
      "league_id": "GB1",
      "league_strength": 18.0,
      "season": 2025,
      "snapshot_date": "2026-06-03",
      "prediction_type": "out_of_fold",
      "minutes": 4145.0,
      "appearances": 52,
      "goals": 39,
      "assists": 8,
      "yellow_cards": 2,
      "red_cards": 0,
      "goals_per90": 0.8468,
      "assists_per90": 0.1737,
      "ga_per90": 1.0205,
      "minutes_share": 0.7676,
      "contract_months_left": 96.8791,
      "international_caps": 54,
      "peak_market_value_eur": 200000000.0,
      "prev_value_eur": 180000000.0,
      "fc_overall": 91.0,
      "fc_potential": 94.0,
      "fc_pace": 89.0,
      "fc_shooting": 93.0,
      "fc_passing": 66.0,
      "fc_dribbling": 80.0,
      "fc_defending": 45.0,
      "fc_physic": 88.0,
      "valuation_history": [
        {
          "date": "2016-12-18",
          "value_eur": 200000.0
        },
        {
          "date": "2017-12-23",
          "value_eur": 300000.0
        }
      ]
    },
    {
      "player_id": 937958,
      "name": "Lamine Yamal",
      "age": 18.8966,
      "position": "Attack",
      "club_name": "FC Barcelona",
      "league_name": "LaLiga",
      "market_value_eur": 200000000.0,
      "predicted_value_eur": 131703784.0,
      "diff_pct": -34.1481,
      "status": "overvalued",
      "image_url": "https://img.a.transfermarkt.technology/portrait/header/937958-1773173768.jpg?lm=1",
      "low_minutes": false,
      "predicted_low_eur": 83058330.0221,
      "predicted_high_eur": 211192088.2663,
      "interval_level": 0.8,
      "outside_interval": false,
      "sub_position": "Right Winger",
      "foot": "left",
      "height_cm": 183.0,
      "nationality": "Spain",
      "club_id": 131,
      "league_id": "ES1",
      "league_strength": 3.5,
      "season": 2025,
      "snapshot_date": "2026-06-05",
      "prediction_type": "out_of_fold",
      "minutes": 3702.0,
      "appearances": 45,
      "goals": 24,
      "assists": 18,
      "yellow_cards": 6,
      "red_cards": 0,
      "goals_per90": 0.5835,
      "assists_per90": 0.4376,
      "ga_per90": 1.0211,
      "minutes_share": 0.7216,
      "contract_months_left": 60.8081,
      "international_caps": 31,
      "peak_market_value_eur": 200000000.0,
      "prev_value_eur": 200000000.0,
      "fc_overall": null,
      "fc_potential": null,
      "fc_pace": null,
      "fc_shooting": null,
      "fc_passing": null,
      "fc_dribbling": null,
      "fc_defending": null,
      "fc_physic": null,
      "valuation_history": [
        {
          "date": "2023-08-21",
          "value_eur": 25000000.0
        },
        {
          "date": "2023-10-13",
          "value_eur": 50000000.0
        }
      ]
    }
  ],
  "radar": [
    {
      "metric": "goals_per90",
      "label_ka": "გოლები 90 წუთში",
      "p1": 97.7,
      "p2": 90.9
    },
    {
      "metric": "assists_per90",
      "label_ka": "საგოლე გადაცემები 90 წუთში",
      "p1": 66.2,
      "p2": 95.5
    },
    {
      "metric": "minutes",
      "label_ka": "სათამაშო წუთები",
      "p1": 99.9,
      "p2": 98.9
    },
    {
      "metric": "fc_pace",
      "label_ka": "სისწრაფე",
      "p1": 93.1,
      "p2": null
    },
    {
      "metric": "fc_shooting",
      "label_ka": "დარტყმა",
      "p1": 99.9,
      "p2": null
    },
    {
      "metric": "fc_passing",
      "label_ka": "პასი",
      "p1": 69.0,
      "p2": null
    },
    {
      "metric": "fc_dribbling",
      "label_ka": "დრიბლინგი",
      "p1": 88.1,
      "p2": null
    },
    {
      "metric": "fc_defending",
      "label_ka": "დაცვა",
      "p1": 83.4,
      "p2": null
    },
    {
      "metric": "fc_physic",
      "label_ka": "ფიზიკა",
      "p1": 99.9,
      "p2": null
    }
  ]
}
```

_Truncated: `players.valuation_history`: showing 2 of 27 items; `players.valuation_history`: showing 2 of 11 items._

## 10. Undervalued players (diff_pct > +20 %, sorted desc; defaults value_min=500000, include_low_minutes=false)

```bash
curl -s 'http://localhost:8000/api/v1/undervalued?position=Midfield&age_max=24&budget_max=10000000&limit=3'
```

HTTP **200** · 9 ms

```json
[
  {
    "player_id": 743395,
    "name": "Noah Mbamba",
    "age": 21.41,
    "position": "Midfield",
    "club_name": "FCV Dender EH",
    "league_name": "Jupiler Pro League",
    "market_value_eur": 2000000.0,
    "predicted_value_eur": 5535979.0,
    "diff_pct": 176.799,
    "status": "undervalued",
    "image_url": "https://img.a.transfermarkt.technology/portrait/header/743395-1689709933.jpg?lm=1",
    "low_minutes": false,
    "predicted_low_eur": 3667369.5135,
    "predicted_high_eur": 8449170.5033,
    "interval_level": 0.8,
    "outside_interval": true
  },
  {
    "player_id": 670683,
    "name": "Hugo Félix",
    "age": 22.2341,
    "position": "Midfield",
    "club_name": "CD Tondela",
    "league_name": "Liga Portugal",
    "market_value_eur": 800000.0,
    "predicted_value_eur": 2207766.75,
    "diff_pct": 175.9708,
    "status": "undervalued",
    "image_url": "https://img.a.transfermarkt.technology/portrait/header/670683-1649417739.jpg?lm=1",
    "low_minutes": false,
    "predicted_low_eur": 1462558.8985,
    "predicted_high_eur": 3369557.4809,
    "interval_level": 0.8,
    "outside_interval": true
  },
  {
    "player_id": 1292917,
    "name": "Djé",
    "age": 22.987,
    "position": "Midfield",
    "club_name": "CD Santa Clara",
    "league_name": "Liga Portugal",
    "market_value_eur": 800000.0,
    "predicted_value_eur": 2099129.0,
    "diff_pct": 162.3911,
    "status": "undervalued",
    "image_url": "https://img.a.transfermarkt.technology/portrait/header/default.jpg?lm=1",
    "low_minutes": false,
    "predicted_low_eur": 1390590.6326,
    "predicted_high_eur": 3203751.4301,
    "interval_level": 0.8,
    "outside_interval": true
  }
]
```

## 11. Undervalued incl. low-minute and cheap players (opt-in)

```bash
curl -s 'http://localhost:8000/api/v1/undervalued?include_low_minutes=true&value_min=0&limit=3'
```

HTTP **200** · 11 ms

```json
[
  {
    "player_id": 1060259,
    "name": "Diamanti Legisi",
    "age": 19.6222,
    "position": "Attack",
    "club_name": "Volou Neos Podosferikos Syllogos",
    "league_name": "Super League 1",
    "market_value_eur": 75000.0,
    "predicted_value_eur": 3106048.0,
    "diff_pct": 4041.3973,
    "status": "undervalued",
    "image_url": "https://img.a.transfermarkt.technology/portrait/header/1060259-1694786774.jpg?lm=1",
    "low_minutes": false,
    "predicted_low_eur": 1958813.2134,
    "predicted_high_eur": 4980668.1408,
    "interval_level": 0.8,
    "outside_interval": true
  },
  {
    "player_id": 1145508,
    "name": "Lasse Legolas",
    "age": 19.2909,
    "position": "Attack",
    "club_name": "Odense Boldklub",
    "league_name": "Superliga",
    "market_value_eur": 25000.0,
    "predicted_value_eur": 717840.4375,
    "diff_pct": 2771.3618,
    "status": "undervalued",
    "image_url": "https://img.a.transfermarkt.technology/portrait/header/1145508-1782858346.jpg?lm=1",
    "low_minutes": true,
    "predicted_low_eur": 129628.6471,
    "predicted_high_eur": 971489.1432,
    "interval_level": 0.8,
    "outside_interval": true
  },
  {
    "player_id": 1020420,
    "name": "Anders Hoeg",
    "age": 20.1615,
    "position": "Midfield",
    "club_name": "Sönderjyske Fodbold",
    "league_name": "Superliga",
    "market_value_eur": 25000.0,
    "predicted_value_eur": 612665.9375,
    "diff_pct": 2350.6638,
    "status": "undervalued",
    "image_url": "https://img.a.transfermarkt.technology/portrait/header/default.jpg?lm=1",
    "low_minutes": true,
    "predicted_low_eur": 110635.9663,
    "predicted_high_eur": 829151.3165,
    "interval_level": 0.8,
    "outside_interval": true
  }
]
```

## 12. Value calculator (stats_only variant: no value history given)

```bash
curl -s -X POST 'http://localhost:8000/api/v1/predict' \
  -H 'Content-Type: application/json' \
  -d '{"age": 23, "position": "Attack", "sub_position": "Left Winger", "league_id": "GB1", "minutes": 2400, "appearances": 30, "goals": 12, "assists": 7, "height_cm": 180, "foot": "right", "contract_months_left": 30, "international_caps": 12, "market_value_eur": 35000000}'
```

HTTP **200** · 136 ms

```json
{
  "predicted_value_eur": 27545128.0,
  "model_variant": "stats_only",
  "league_strength": 18.0,
  "market_value_eur": 35000000.0,
  "diff_pct": -21.3,
  "status": "overvalued",
  "predicted_low_eur": 11923626.86,
  "predicted_high_eur": 59139801.33,
  "interval_level": 0.8,
  "outside_interval": false,
  "explanation": {
    "base_value_eur": 2429585.9259,
    "predicted_value_eur": 27545128.0,
    "contributions": [
      {
        "feature": "league_strength",
        "label_ka": "ლიგის სიძლიერე",
        "value": 18.0,
        "shap_log": 1.0143,
        "impact_eur": 10491474.5734,
        "imputed": false
      },
      {
        "feature": "minutes",
        "label_ka": "ნათამაშები წუთები",
        "value": 2400.0,
        "shap_log": 0.2702,
        "impact_eur": 2794469.5434,
        "imputed": false
      }
    ],
    "variant": "stats_only",
    "model_scope": "full_model",
    "fold": null,
    "method": "SHAP TreeExplainer (log1p space), converted to EUR by secant scaling",
    "model": "xgboost"
  }
}
```

_Truncated: `explanation.contributions`: showing 2 of 11 items._

## 13. Value calculator with a custom league strength (inside the training range)

```bash
curl -s -X POST 'http://localhost:8000/api/v1/predict' \
  -H 'Content-Type: application/json' \
  -d '{"age": 23, "position": "Attack", "sub_position": "Left Winger", "minutes": 2400, "appearances": 30, "goals": 12, "assists": 7, "height_cm": 180, "foot": "right", "contract_months_left": 30, "international_caps": 12, "market_value_eur": 35000000, "league_strength": 0.4}'
```

HTTP **200** · 138 ms

```json
{
  "predicted_value_eur": 4699767.5,
  "model_variant": "stats_only",
  "league_strength": 0.4,
  "market_value_eur": 35000000.0,
  "diff_pct": -86.57,
  "status": "overvalued",
  "predicted_low_eur": 2034416.43,
  "predicted_high_eur": 10090471.99,
  "interval_level": 0.8,
  "outside_interval": true,
  "explanation": {
    "base_value_eur": 2429585.9259,
    "predicted_value_eur": 4699767.5,
    "contributions": [
      {
        "feature": "league_strength",
        "label_ka": "ლიგის სიძლიერე",
        "value": 0.4,
        "shap_log": -0.81,
        "impact_eur": -2787132.6332,
        "imputed": false
      },
      {
        "feature": "minutes",
        "label_ka": "ნათამაშები წუთები",
        "value": 2400.0,
        "shap_log": 0.2995,
        "impact_eur": 1030473.8384,
        "imputed": false
      }
    ],
    "variant": "stats_only",
    "model_scope": "full_model",
    "fold": null,
    "method": "SHAP TreeExplainer (log1p space), converted to EUR by secant scaling",
    "model": "xgboost"
  }
}
```

_Truncated: `explanation.contributions`: showing 2 of 11 items._

## 14. Value calculator with value history (full variant)

```bash
curl -s -X POST 'http://localhost:8000/api/v1/predict' \
  -H 'Content-Type: application/json' \
  -d '{"age": 23, "position": "Attack", "sub_position": "Left Winger", "league_id": "GB1", "minutes": 2400, "appearances": 30, "goals": 12, "assists": 7, "height_cm": 180, "foot": "right", "contract_months_left": 30, "international_caps": 12, "market_value_eur": 35000000, "prev_value_eur": 20000000, "peak_market_value_eur": 25000000}'
```

HTTP **200** · 141 ms

```json
{
  "predicted_value_eur": 32707464.0,
  "model_variant": "full",
  "league_strength": 18.0,
  "market_value_eur": 35000000.0,
  "diff_pct": -6.55,
  "status": "fair",
  "predicted_low_eur": 20626797.65,
  "predicted_high_eur": 52447678.22,
  "interval_level": 0.8,
  "outside_interval": false,
  "explanation": {
    "base_value_eur": 2437274.4013,
    "predicted_value_eur": 32707464.0,
    "contributions": [
      {
        "feature": "log_prev_value",
        "label_ka": "წინა საბაზრო ღირებულება",
        "value": 20000000.0,
        "shap_log": 1.1174,
        "impact_eur": 13025942.1791,
        "imputed": false
      },
      {
        "feature": "log_peak_value",
        "label_ka": "პიკური საბაზრო ღირებულება",
        "value": 25000000.0,
        "shap_log": 0.3951,
        "impact_eur": 4605606.1462,
        "imputed": false
      }
    ],
    "variant": "full",
    "model_scope": "full_model",
    "fold": null,
    "method": "SHAP TreeExplainer (log1p space), converted to EUR by secant scaling",
    "model": "xgboost"
  }
}
```

_Truncated: `explanation.contributions`: showing 2 of 11 items._

## 15. Error: unknown player (404)

```bash
curl -s 'http://localhost:8000/api/v1/players/999999999'
```

HTTP **404** · 5 ms

```json
{
  "detail": "ფეხბურთელი ვერ მოიძებნა"
}
```

## 16. Error: sort column not in whitelist (422)

```bash
curl -s 'http://localhost:8000/api/v1/players?sort=password'
```

HTTP **422** · 2 ms

```json
{
  "detail": "დალაგების ველი: დაუშვებელი მნიშვნელობა. დასაშვებია: 'market_value_eur', 'predicted_value_eur', 'diff_pct', 'age' ან 'name'",
  "errors": [
    {
      "field": "sort",
      "message": "დალაგების ველი: დაუშვებელი მნიშვნელობა. დასაშვებია: 'market_value_eur', 'predicted_value_eur', 'diff_pct', 'age' ან 'name'",
      "type": "literal_error"
    }
  ]
}
```

## 17. Error: compare needs exactly two ids (422)

```bash
curl -s 'http://localhost:8000/api/v1/compare?ids=418560'
```

HTTP **422** · 2 ms

```json
{
  "detail": "შედარებისთვის მიუთითეთ ზუსტად 2 ფეხბურთელის ID, მაგ.: ids=1,2",
  "errors": [
    {
      "field": "ids",
      "message": "შედარებისთვის მიუთითეთ ზუსტად 2 ფეხბურთელის ID, მაგ.: ids=1,2",
      "type": "value_error"
    }
  ]
}
```

## 18. Error: invalid calculator input (422, Georgian messages)

```bash
curl -s -X POST 'http://localhost:8000/api/v1/predict' \
  -H 'Content-Type: application/json' \
  -d '{"age": 14, "position": "Striker", "league_id": "GB1", "minutes": -5, "appearances": 10, "goals": "ბევრი", "assists": 1}'
```

HTTP **422** · 2 ms

```json
{
  "detail": "ასაკი უნდა იყოს 15-დან 45 წლამდე; პოზიცია: დაუშვებელი მნიშვნელობა. დასაშვებია: 'Goalkeeper', 'Defender', 'Midfield' ან 'Attack'; სათამაშო წუთები უნდა იყოს მინიმუმ 0; გოლები უნდა იყოს მთელი რიცხვი",
  "errors": [
    {
      "field": "age",
      "message": "ასაკი უნდა იყოს 15-დან 45 წლამდე",
      "type": "greater_than_equal"
    },
    {
      "field": "position",
      "message": "პოზიცია: დაუშვებელი მნიშვნელობა. დასაშვებია: 'Goalkeeper', 'Defender', 'Midfield' ან 'Attack'",
      "type": "literal_error"
    },
    {
      "field": "minutes",
      "message": "სათამაშო წუთები უნდა იყოს მინიმუმ 0",
      "type": "greater_than_equal"
    },
    {
      "field": "goals",
      "message": "გოლები უნდა იყოს მთელი რიცხვი",
      "type": "int_parsing"
    }
  ]
}
```

## 19. Error: implausible combination (422)

```bash
curl -s -X POST 'http://localhost:8000/api/v1/predict' \
  -H 'Content-Type: application/json' \
  -d '{"age": 23, "position": "Attack", "sub_position": "Left Winger", "league_id": "GB1", "minutes": 4000, "appearances": 10, "goals": 12, "assists": 7, "height_cm": 180, "foot": "right", "contract_months_left": 30, "international_caps": 12, "market_value_eur": 35000000}'
```

HTTP **422** · 2 ms

```json
{
  "detail": "სათამაშო წუთები ვერ აღემატება მატჩების რაოდენობას × 120 წუთს",
  "errors": [
    {
      "field": "minutes",
      "message": "სათამაშო წუთები ვერ აღემატება მატჩების რაოდენობას × 120 წუთს",
      "type": "minutes_vs_appearances"
    }
  ]
}
```

## 20. Error: league strength outside the training range (422)

```bash
curl -s -X POST 'http://localhost:8000/api/v1/predict' \
  -H 'Content-Type: application/json' \
  -d '{"age": 23, "position": "Attack", "sub_position": "Left Winger", "minutes": 2400, "appearances": 30, "goals": 12, "assists": 7, "height_cm": 180, "foot": "right", "contract_months_left": 30, "international_caps": 12, "market_value_eur": 35000000, "league_strength": 0.1}'
```

HTTP **422** · 2 ms

```json
{
  "detail": "ლიგის სიძლიერე უნდა იყოს 0.4-დან 18-მდე (მოდელის სასწავლო მონაცემების დიაპაზონი)",
  "errors": [
    {
      "field": "league_strength",
      "message": "ლიგის სიძლიერე უნდა იყოს 0.4-დან 18-მდე (მოდელის სასწავლო მონაცემების დიაპაზონი)",
      "type": "value_error"
    }
  ]
}
```

## 21. Error: conflicting filters (422)

```bash
curl -s 'http://localhost:8000/api/v1/players?age_min=30&age_max=20'
```

HTTP **422** · 2 ms

```json
{
  "detail": "მინიმალური ასაკი ვერ იქნება მაქსიმალურზე მეტი",
  "errors": [
    {
      "field": "age_min",
      "message": "მინიმალური ასაკი ვერ იქნება მაქსიმალურზე მეტი",
      "type": "value_error"
    }
  ]
}
```
