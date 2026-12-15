# ScoutValue — ფეხბურთელის საბაზრო ღირებულების შეფასება და სკაუტინგის ვებპლატფორმა

Bachelor's project prototype (Assignment №3) — team Avto, Giorgi, Kristine.
See `PLAN.md` for the architecture, data contract and REST API, `reports/ml_summary.md` for
data & model results, `docs/QA_REPORT.md` for the final QA pass and `docs/TEST_SCENARIOS.md`
for the manual test scenarios (Georgian).

**Live demo:** https://scoutvalue.onrender.com (free Render instance — the first visit after
15 minutes of inactivity takes ~50 s to wake up). API docs: https://scoutvalue.onrender.com/docs

## Online deployment (Render)

* `render.yaml` is a Render Blueprint: one Docker web service (`scoutvalue`) + one PostgreSQL 16
  database (`scoutvalue-db`), both free plan, Frankfurt. `DATABASE_URL` is wired by Render
  (`fromDatabase`), so no credentials are stored in Git.
* The root `Dockerfile` builds a **single service**: stage 1 builds the React app, stage 2 runs
  FastAPI, which serves both `/api/v1` and the built UI (any non-API path falls back to
  `index.html`, so links like `/player/123` work on refresh). On start it loads
  `data/processed` into Postgres (`LOAD_DB_ON_START=1`) and binds to Render's `$PORT`.
* Memory: SHAP values are computed with XGBoost's built-in TreeSHAP
  (`booster.predict(..., pred_contribs=True)`, identical to `shap.TreeExplainer`), so the
  `shap` library is not loaded by the API; peak RSS ~353 MB, within the 512 MB free instance.
* Redeploy after a push: Render dashboard → `scoutvalue` → *Manual Deploy* (the repo is read by
  its public URL, so pushes do not trigger deploys automatically).
* Local development still uses `docker-compose.yml` (separate db / backend / nginx frontend).

## Light / dark theme

The UI follows the operating-system colour scheme by default; the sun/moon button next to the
logo switches theme and the choice is remembered in the browser (`localStorage` key `sv-theme`).
Colours are CSS variables (`frontend/src/index.css`), charts read them via `useChartColors()`
(`frontend/src/lib/theme.tsx`). Screenshots of both themes: `docs/screenshots/final/dark/`.

## Confidence range (prediction interval)

Every valuation comes with an 80 % range, e.g. "€10.2 მლნ (80%: €8.1–12.9 მლნ)": in about 8 of
10 cases the real value falls inside it. Method: Mondrian split-conformal prediction on the
model's **out-of-fold** log residuals, with separate quantiles per player group (position × age
band; players with < 300 minutes form their own stratum, banded by age). Measured by nested
5-fold CV: 80.3 % coverage (90 % level: 90.2 %), and 77.8 % when calibrated on 2024/25 and
checked on 2025/26. The median range is −32 % / +43 % of the estimate (−54 % / +107 % for the
calculator's stats-only model). Details and all numbers: `ml/intervals.py`,
`ml/artifacts/intervals.json`.

* **After every retraining** (`python -m ml.train`), run `python -m ml.intervals` (~1–2 min;
  `--no-temporal` skips the season check, ~5 s) and reload the DB (`python backend/scripts/load_db.py`).
  It writes `ml/artifacts/intervals.json` and `data/processed/intervals.parquet`;
  `predictions.parquet` is not touched. Stale ranges (computed for older predictions) are
  detected by `ml/tests/test_intervals.py` and loaded as NULL by `load_db.py`.
* API: `predicted_low_eur`, `predicted_high_eur`, `interval_level` (0.8) and `outside_interval`
  on players, profile, explain and `/predict`; `GET /undervalued?strong_only=true` keeps players
  whose actual value is below the range (a stronger signal than the ±20 % status, which is unchanged).
* UI: range under the model estimate (profile, calculator, tables), blue band on the value
  gauge and the value-history chart, "მხოლოდ ძლიერი სიგნალი" toggle on the undervalued page,
  method on the About page. Screenshots: `docs/screenshots/final/intervals/`.

## Quick start

| Requirement | Version |
|---|---|
| **Python** | **3.12, 3.13 or 3.14** (64-bit). 3.11 does **not** work: the pinned numpy 2.5 / scipy 1.18 / xgboost 3.4 / shap 0.54 need ≥ 3.12. Developed and tested with 3.13. |
| PostgreSQL | 16 |
| Node.js | 18 or newer (for the frontend) |

The trained model (`ml/artifacts/*.joblib`) is pickled with **scikit-learn 1.9.1 and xgboost 3.4.1**;
`backend/requirements.txt` pins exactly these versions — do not upgrade them, or the model will not load.
Processed data (`data/processed/`) and model artifacts are part of the repository, so the app runs
without downloading the raw Kaggle CSVs or retraining.

* **Windows, no Docker:** create the database once (Option B, step 2), then double-click / run
  `run_windows.bat` in the repository root. It creates `.venv`, installs the packages, loads the
  database, starts the API (`:8000`) and the UI (`:5173`) in two windows and opens the browser.
* **Docker:** `docker compose up --build` → http://localhost:3000.

<!-- BACKEND:START -->
## Backend (FastAPI + PostgreSQL)

```
backend/
  app/
    main.py            FastAPI app: CORS, /api/v1 prefix, loads the ML model once at startup
    config.py          settings from env vars (DATABASE_URL, ML_ARTIFACTS_DIR, DATA_DIR, CORS_ORIGINS, SKIP_ML)
    db.py              SQLAlchemy 2 engine + session dependency
    models.py          tables: leagues, clubs, players, player_stats, valuations, predictions
    schemas.py         Pydantic v2 request/response models, PlayerInput validation, status rule
    errors.py          Georgian error messages + exception handlers (422/404/503)
    routers/           meta.py (/health, /meta), players.py, scouting.py (/compare, /undervalued), predict.py
    services/          ml_service.py (wraps ml/inference.py), players.py (queries), radar.py (percentiles)
  scripts/
    load_db.py         parquet -> PostgreSQL (drop + recreate, COPY bulk load, idempotent)
    make_api_examples.py   regenerates API_EXAMPLES.md from a running server
    start_local_postgres.sh  Linux helper: local PG16 cluster without Docker
  tests/               pytest suite (SQLite + synthetic fixtures + fake model)
  API_EXAMPLES.md      real curl requests and responses
```

Environment variables (all optional):

| variable | default |
|---|---|
| `DATABASE_URL` | `postgresql+psycopg2://scout:scout@localhost:5432/scoutvalue` |
| `ML_ARTIFACTS_DIR` | `<repo>/ml/artifacts` |
| `DATA_DIR` | `<repo>/data/processed` (input of `load_db.py`) |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` |
| `SKIP_ML` | `0` (set `1` to start without loading the model; `/predict`, `/explain`, `/similar` then return 503) |

Python **3.12+** is required (see the table above); the code was tested with Python 3.13.
The ML data (`data/processed/*.parquet`) and model (`ml/artifacts/`) are included in the repository
(rebuild them with the commands in `reports/ml_summary.md`).

### Option A — Docker (simplest)

```bash
docker compose up --build
```

* UI: http://localhost:3000 (nginx, proxies `/api` to the backend) · API docs (Swagger): http://localhost:8000/docs
* The backend container reloads the parquet files into Postgres on every start (≈ seconds).
  Set `LOAD_DB_ON_START: "0"` in `docker-compose.yml` to skip that.

### Option B — without Docker (Windows)

Steps 3–5 are exactly what `run_windows.bat` does; run them by hand if you prefer.

1. Install **PostgreSQL 16** from https://www.postgresql.org/download/windows/ (keep port 5432),
   **Python 3.12/3.13** from https://www.python.org/downloads/windows/ (tick *Add python.exe to PATH*)
   and **Node.js LTS** from https://nodejs.org/.
2. Create the user and database (in *SQL Shell (psql)* as user `postgres`, or in PowerShell with
   `& "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres`):
   ```sql
   CREATE ROLE scout LOGIN PASSWORD 'scout';
   CREATE DATABASE scoutvalue OWNER scout;
   ```
3. Install Python packages and load the data (PowerShell, from the repository root):
   ```powershell
   python --version                      # must be 3.12 or newer
   python -m venv .venv
   .venv\Scripts\Activate.ps1           # cmd.exe: .venv\Scripts\activate.bat
   pip install -r backend\requirements.txt
   python backend\scripts\load_db.py     # ~5 s, idempotent (drops and reloads the tables)
   ```
   If PowerShell refuses to run `Activate.ps1`, run
   `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.
   Different connection? `$env:DATABASE_URL="postgresql+psycopg2://user:pass@host:5432/db"`.
4. Start the API:
   ```powershell
   cd backend
   uvicorn app.main:app --port 8000
   ```
   Check: http://localhost:8000/api/v1/health → `{"status":"ok","players":…,"model":"…"}`.
5. Start the frontend (`cd frontend && npm install && npm run dev`) → http://localhost:5173.

### Linux sandbox without Docker

```bash
sudo bash backend/scripts/start_local_postgres.sh   # PG16 cluster in /tmp/pgdata, role scout/scout, db scoutvalue
python backend/scripts/load_db.py
cd backend && uvicorn app.main:app --port 8000
```

### Tests

```bash
cd backend && python -m pytest          # 178 tests: SQLite + synthetic fixtures + fake model, plus real-model tests
cd .. && python -m pytest ml/tests      # 40 tests on the real artifacts
python -m pytest frontend/e2e           # 23 Playwright E2E tests; needs API on :8000 and `npm run dev` on :5173
                                        # (or E2E_BASE=http://127.0.0.1:8000 when the API serves the built UI)
                                        # (pip install playwright && python -m playwright install chromium)
```

The main tests need neither PostgreSQL nor the trained model. `tests/test_real_model.py`
additionally runs the API on the real `data/processed` + `ml/artifacts` (skipped if they are
missing). The tests cover health/meta, filtering, sorting,
pagination, SQL-injection attempts, 404s, SHAP explanation, similar players, comparison radar,
undervalued list and ~50 valid/invalid `/predict` inputs with Georgian error messages.

### Model usage

* The model is loaded **once** at startup (`MLService.load`, with a warm-up of the SHAP
  explainers and the similarity index). If artifacts are missing the API still starts:
  read endpoints work, `/predict`, `/players/{id}/explain`, `/players/{id}/similar` return 503.
* Stored players are explained with the `full` model variant (uses value history). A training
  player is explained with the cross-validation **fold model that did not see him**, i.e. the model
  behind his listed out-of-fold prediction, so the SHAP waterfall adds up exactly to the value in
  the tables (`model_scope: "out_of_fold"`); low-minute players use the final model (`"full_model"`).
* `/predict` accepts `league_strength` only inside the training range published by `/meta`
  (`league_strength_range`, currently 0.4–18.0 = league median value in € M). Tree models cannot
  extrapolate, so a weaker league (e.g. Georgia's Erovnuli Liga, not in the data) would silently be
  valued like the weakest training league; the API refuses instead of pretending.
* `/undervalued` defaults to scout-relevant players: `value_min=500000` and
  `include_low_minutes=false` (see the comment in `routers/scouting.py` for the justification).
  `/predict` uses `stats_only`, unless `prev_value_eur` / `peak_market_value_eur` are sent,
  in which case the `full` variant is used (`model_variant` in the response says which).
* Regenerate `backend/API_EXAMPLES.md` with `python backend/scripts/make_api_examples.py`
  while the server is running.

### Error format

All errors are JSON with a Georgian `detail`:

```json
{"detail": "ასაკი უნდა იყოს 15-დან 45 წლამდე", "errors": [{"field": "age", "message": "ასაკი უნდა იყოს 15-დან 45 წლამდე", "type": "greater_than_equal"}]}
{"detail": "ფეხბურთელი ვერ მოიძებნა"}
```
<!-- BACKEND:END -->
