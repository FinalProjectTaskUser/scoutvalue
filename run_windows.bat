@echo off
REM ===========================================================================
REM  ScoutValue - start everything on Windows WITHOUT Docker.
REM
REM  Prerequisites (once, see README.md "Option B"):
REM    * Python 3.12, 3.13 or 3.14 (64-bit) on PATH   - 3.11 is NOT supported
REM      (numpy 2.5 / scipy 1.18 / xgboost 3.4 / shap 0.54 need Python >= 3.12)
REM    * Node.js 18+ (npm) on PATH
REM    * PostgreSQL 16 running on localhost:5432 with role scout/scout and
REM      database scoutvalue (README.md shows the two psql commands)
REM
REM  Usage (from the repository root):   run_windows.bat
REM  Another database:  set DATABASE_URL=postgresql+psycopg2://user:pass@host:5432/db
REM ===========================================================================
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1

REM --- 1. Python version check ------------------------------------------------
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)" 2>nul
if errorlevel 1 (
    echo [ScoutValue] Python 3.12+ is required. Found:
    python --version
    echo Install Python 3.12 or 3.13 from https://www.python.org/downloads/windows/
    exit /b 1
)

REM --- 2. virtual environment + packages (first run only) ---------------------
if not exist ".venv\Scripts\python.exe" (
    echo [ScoutValue] Creating virtual environment .venv ...
    python -m venv .venv || exit /b 1
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r backend\requirements.txt || exit /b 1
)

REM --- 3. load data/processed + predictions into PostgreSQL (idempotent) ------
echo [ScoutValue] Loading data into PostgreSQL ...
".venv\Scripts\python.exe" backend\scripts\load_db.py
if errorlevel 1 (
    echo [ScoutValue] Could not load the database. Is PostgreSQL running and do role
    echo              "scout" and database "scoutvalue" exist? See README.md, Option B.
    exit /b 1
)

REM --- 4. API on http://localhost:8000 (own window) ---------------------------
start "ScoutValue API" /D "%~dp0backend" cmd /k ""%~dp0.venv\Scripts\python.exe" -m uvicorn app.main:app --port 8000"

REM --- 5. frontend on http://localhost:5173 (own window) -----------------------
if not exist "frontend\node_modules" (
    echo [ScoutValue] Installing frontend packages (npm install) ...
    pushd frontend
    call npm install || (popd & exit /b 1)
    popd
)
start "ScoutValue UI" /D "%~dp0frontend" cmd /k "npm run dev"

REM --- 6. open the browser once the dev server is up -------------------------
timeout /t 8 /nobreak >nul
start "" http://localhost:5173
echo [ScoutValue] API: http://localhost:8000/docs   UI: http://localhost:5173
echo [ScoutValue] Close the two windows "ScoutValue API" and "ScoutValue UI" to stop.
endlocal
