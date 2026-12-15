# ScoutValue backend image.
# Build context is the REPOSITORY ROOT (the API imports ml/inference.py and reads
# data/processed + ml/artifacts):   docker build -f backend/Dockerfile -t scoutvalue-api .
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# libgomp is needed by xgboost wheels
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install -r backend/requirements.txt

COPY backend/ backend/
COPY ml/ ml/
COPY data/processed/ data/processed/

EXPOSE 8000
WORKDIR /app/backend
# (Re)loads parquet -> Postgres (idempotent, a few seconds), then starts the API.
# Set LOAD_DB_ON_START=0 to skip the reload.
CMD ["sh", "-c", "if [ \"${LOAD_DB_ON_START:-1}\" = 1 ]; then python scripts/load_db.py || exit 1; fi; exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
