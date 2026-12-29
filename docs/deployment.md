# Deployment Guide

## Option 1: Local Development (SQLite Demo Mode)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env to set SECRET_KEY, SEED_ADMIN=true, ADMIN_EMAIL, ADMIN_PASSWORD if desired

alembic upgrade head
python scripts/setup_database.py
python scripts/ingest_data.py        # Real World Bank API v2 data
python scripts/seed_demo_data.py     # Optional clearly-labeled synthetic demo data
python scripts/train_models.py       # Train, backtest & generate forecasts
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Open `http://127.0.0.1:8000`.

## Option 2: Docker Compose (PostgreSQL 16 + FastAPI)

```bash
cp .env.example .env
# Set strong POSTGRES_PASSWORD and SECRET_KEY in .env
docker compose up --build -d
docker compose exec app python scripts/setup_database.py
docker compose exec app python scripts/ingest_data.py
docker compose exec app python scripts/seed_demo_data.py   # optional demo
docker compose exec app python scripts/train_models.py
```

## Optional Automatic World Bank Sync Scheduler

- **Single-worker local dev:** Set `ENABLE_SCHEDULER=true` and `SCHEDULER_INTERVAL_HOURS=24` in `.env` (defaults to `ENABLE_SCHEDULER=false`).
- **Multi-worker / production (Cron or Docker):** Keep `ENABLE_SCHEDULER=false` on API workers and execute the standalone job once per cycle:

```bash
python -m app.services.scheduler
```

## Optional Local LLM (Ollama)

```bash
ollama pull llama3.2
# Set LLM_PROVIDER=ollama in .env
```

If Ollama is stopped or unreachable, the chatbot automatically falls back to its deterministic evidence-grounded responder without returning an error.
