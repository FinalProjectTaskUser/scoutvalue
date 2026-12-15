# ScoutValue — single-service image for cloud hosting (Render).
# Stage 1 builds the React frontend; stage 2 runs FastAPI, which serves both the
# REST API (/api/v1) and the built UI from the same origin.
# Local multi-container setup is still docker-compose.yml.

# ---- stage 1: frontend build ----
FROM node:20-alpine AS frontend
WORKDIR /fe
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
ENV VITE_USE_MOCKS=0
RUN npm run build

# ---- stage 2: API + UI ----
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install -r backend/requirements.txt
COPY backend/ backend/
COPY ml/ ml/
COPY data/processed/ data/processed/
COPY --from=frontend /fe/dist frontend/dist
WORKDIR /app/backend
EXPOSE 8000
# Loads parquet -> Postgres (idempotent, seconds), then starts the API on $PORT.
CMD ["sh", "-c", "if [ \"${LOAD_DB_ON_START:-1}\" = 1 ]; then python scripts/load_db.py || exit 1; fi; exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
