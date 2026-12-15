# ScoutValue — ფეხბურთელის საბაზრო ღირებულების შეფასება და სკაუტინგის ვებპლატფორმა
Assignment №3 prototype — system design and API contract. Team: Avto, Giorgi, Kristine.

## Stack (fixed by Assignment №2)
- Data/ML: Python 3.12+, pandas, numpy, scikit-learn, XGBoost, SHAP (TreeExplainer), joblib
- Backend: FastAPI + Pydantic v2 + SQLAlchemy 2 + PostgreSQL 16 (psycopg2). `DATABASE_URL` env var.
  Tests may use SQLite via the same SQLAlchemy models, but Postgres is the primary/target DB.
- Frontend: React 18 + Vite + Tailwind CSS + Recharts. UI language: Georgian (ქართული).
- Run: docker-compose.yml (postgres + backend + frontend) AND a no-docker path (documented in README).

## Directory layout (paths relative to the repository root)
```
data/raw/            # source CSVs (Transfermarkt players.csv, player_valuations.csv, appearances.csv, clubs.csv, competitions.csv; EA FC male_players.csv)
data/processed/      # players_features.parquet (one row per player, latest season), etc.
ml/                  # Giorgi: etl.py, features.py, train.py, explain.py, similarity.py, config.py
ml/artifacts/        # model.joblib (full sklearn Pipeline), metrics.json, feature_list.json, shap_background.joblib, similarity_index.joblib
reports/figures/     # PNG charts for the report (EDA, model comparison, SHAP summary, pred vs actual)
backend/app/         # Kristine: main.py, db.py, models.py, schemas.py, routers/, services/ (ml_service.py)
backend/scripts/load_db.py   # loads data/processed + predictions into Postgres
backend/tests/       # pytest
frontend/            # Kristine: Vite React app
docs/                # Avto: test scenarios, screenshots, Georgian UI strings
```

## Data contract: data/processed/players_features.parquet
One row per player (player's latest season snapshot with a market value). Required columns:
player_id:int, name:str, age:float, position:str (Goalkeeper|Defender|Midfield|Attack), sub_position:str,
foot:str|null, height_cm:float|null, nationality:str|null, club_id:int, club_name:str,
league_id:str, league_name:str, league_strength:float, season:int,
minutes:float, appearances:int, goals:int, assists:int, yellow_cards:int, red_cards:int,
goals_per90:float, assists_per90:float, ga_per90:float, minutes_share:float,
contract_months_left:float|null, international_caps:int,
peak_market_value_eur:float|null (max historical value BEFORE snapshot date — no leakage of target),
fc_overall, fc_potential, fc_pace, fc_shooting, fc_passing, fc_dribbling, fc_defending, fc_physic (float|null; from EA FC if matched),
market_value_eur:float (target), image_url:str|null
Plus predictions written by ml/train.py to data/processed/predictions.parquet:
player_id, predicted_value_eur, diff_pct, status (undervalued|fair|overvalued)
Status rule (Assignment 2 §6.2): diff_pct = (pred - actual)/actual*100; >+20 → undervalued; <-20 → overvalued; else fair.

## ML API (Python, used by backend) — ml/inference.py
```python
class ValuationModel:
    def __init__(self, artifacts_dir): ...
    feature_names: list[str]
    def predict(self, df: pd.DataFrame) -> np.ndarray            # EUR, already inverse-transformed (expm1)
    def explain(self, row: pd.DataFrame, top_k=10) -> dict          # {"base_value_eur", "predicted_value_eur", "contributions":[{"feature","label_ka","value","shap_log","impact_eur"}]}
def find_similar(player_id, k=5, same_position=True) -> list[{"player_id","similarity"}]
```
Target transform: z = log1p(y); ŷ = expm1(ẑ). Models: LinearRegression (baseline), RandomForest, XGBoost.
Metrics on EUR scale: MAE, RMSE, R² (+ R² on log scale). Validation: random 80/20 + 5-fold CV + temporal split (train ≤ season S-1, test = S).

## REST API (prefix /api/v1) — backend
- GET  /health → {"status":"ok","players":N,"model":"xgboost"}
- GET  /meta → {"leagues":[{id,name}], "positions":[...], "clubs":[{id,name,league_id}], "age_range":[min,max], "metrics":{...from metrics.json}}
- GET  /players?q=&league_id=&club_id=&position=&age_min=&age_max=&value_min=&value_max=&status=&sort=market_value_eur|predicted_value_eur|diff_pct|age|name&order=asc|desc&page=1&page_size=20
       → {"items":[PlayerSummary], "total":int, "page":int, "page_size":int}
       PlayerSummary: player_id,name,age,position,club_name,league_name,market_value_eur,predicted_value_eur,diff_pct,status,image_url,
                      predicted_low_eur,predicted_high_eur,interval_level (0.8),outside_interval (80% confidence range, see ml/intervals.py)
- GET  /undervalued also accepts strong_only=true (actual value below the 80% range), value_min, include_low_minutes
- GET  /players/{id} → PlayerDetail = PlayerSummary + all stats/attributes + "valuation_history":[{date,value_eur}]
- GET  /players/{id}/explain → SHAP explanation (see ML API)
- GET  /players/{id}/similar?k=5 → [PlayerSummary + similarity]
- GET  /compare?ids=1,2 → {"players":[PlayerDetail,PlayerDetail], "radar":[{"metric","label_ka", "p1":0-100,"p2":0-100}]}  (percentile within position)
- GET  /undervalued?position=&age_max=&budget_max=&league_id=&limit=50 → [PlayerSummary] sorted by diff_pct desc
- POST /predict  body PlayerInput {age(15-45), position, league_id|league_strength, minutes>=0, appearances>=0, goals>=0, assists>=0, height_cm?, foot?, contract_months_left?, international_caps?, fc_* optional, market_value_eur? (optional actual)}
       → {"predicted_value_eur", "market_value_eur"?, "diff_pct"?, "status"?, "explanation": {...}}
       Invalid input → 422 with Georgian-friendly messages.
Errors: 404 {"detail":"ფეხბურთელი ვერ მოიძებნა"}.

## Frontend pages (Georgian)
/ მთავარი (search + filters table) · /player/:id პროფილი (stats, actual vs predicted, SHAP waterfall, value history, similar players)
/undervalued ნაკლებად შეფასებულები · /compare შედარება (radar) · /predict კალკულატორი · /about მოდელის შესახებ (metrics, charts)

## Team split (for the report)
- Avto: dataset acquisition, EDA charts, Georgian UI texts/translation review, manual test scenarios + screenshots, README install guide.
- Giorgi: ETL + entity resolution (TM↔EA FC fuzzy matching), feature engineering, 3 models + CV + temporal validation, SHAP, cosine similarity, ML figures.
- Kristine: PostgreSQL schema + loader, FastAPI endpoints + Pydantic validation + tests, React frontend (all pages, charts), docker-compose.
