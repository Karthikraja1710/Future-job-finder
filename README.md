# AI-Powered Future Employment and Industry Trend Prediction System

A modular, evidence-grounded employment analytics, time-series forecasting, industry turning-point detection, NLP skill intelligence, hybrid career recommendation, and RAG conversational AI platform.

> **Transparency Disclaimer:** Forecasts are statistical estimates grounded in historical observations and backtested models — **not guaranteed future outcomes**. Real macroeconomic benchmarks are sourced from **World Bank Open Data API v2 (CC BY 4.0)**. Granular occupation/job-posting demo series are explicitly flagged `is_synthetic=True` and never presented as empirical labour statistics.

## Key Features

- **12-Layer Modular Architecture** separating ingestion, preprocessing, storage, ML, NLP, recommendations, RAG chatbot, FastAPI REST API, and 11-page responsive frontend.
- **25 Normalized Database Tables** (SQLAlchemy 2.x + Alembic) supporting **PostgreSQL 16** (Docker/CI/prod) and **SQLite** (local demo).
- **Verified Data Ingestion & Quality Pipeline:** Live **World Bank API v2** loader, CSV/JSON/Excel upload loader, immutable SHA-256 raw snapshots, taxonomy mappings (`ISCO-08`, `SOC`, `NCO-2015`, `ISIC`, `NAICS`, `NIC`), and 0–100 data quality reports.
- **Forecasting & Evaluation Suite:** Baselines (`Naive`, `Seasonal Naive`, `Moving Average`, `Drift`), Statistical (`ARIMA`, `SARIMA`, `ETS`, optional `Prophet`), and ML (`Ridge`, `Random Forest`, `XGBoost`) with chronological splits, rolling-origin backtesting, zero-safe MAPE, sMAPE, and calibrated prediction intervals.
- **Industry Peak & Turning-Point Detection:** YoY, MoM, CAGR, acceleration, volatility, and Savitzky-Golay persistent slope-reversal detection reported as uncertainty windows.
- **NLP Skill Intelligence:** Regex + synonym-normalized taxonomy extraction (`JS→JavaScript`, `Postgres→PostgreSQL`, `ML→Machine Learning`), TF-IDF scoring, co-occurrence heatmap, and normalized skill-share forecasting.
- **Hybrid Career Recommender:** Explainable skill-gap roadmap using configurable heuristic defaults (40% skill / 20% interest / 20% outlook / 10% experience / 10% location) with zero protected attributes.
- **Evidence-Grounded RAG Chatbot:** Prompt-injection guards, parameterized read-only retrieval, source citations, embedded charts, and provider abstraction (`fallback`, `ollama`, `external`).
- **11-Page SaaS Dashboard:** Landing, Overview, Job Forecasts, Industries, Skills, Geography, Career Recommender, AI Assistant, Model Performance, Data Sources, and protected Admin Dashboard (light & dark themes).

## Quick Start

```powershell
# 1. Create virtual environment & install verified dependencies
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. Configure environment
Copy-Item .env.example .env

# 3. Run database migrations & seed reference catalogs
alembic upgrade head
python scripts/setup_database.py

# 4. Ingest real World Bank API v2 data (CC BY 4.0)
python scripts/ingest_data.py

# 5. (Optional) Seed explicitly labeled synthetic demo dataset for full occupation/skill/NLP demo
python scripts/seed_demo_data.py

# 6. Train forecasting models, run rolling backtesting & detect turning points
python scripts/train_models.py

# 7. Launch server
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Visit **`http://127.0.0.1:8000`** (dashboard) or **`http://127.0.0.1:8000/docs`** (OpenAPI/Swagger).

## Documentation

- [Architecture](docs/architecture.md)
- [Database Design & ER Diagram](docs/database-design.md)
- [Verified Data Sources](docs/data-sources.md)
- [ML & NLP Methodology](docs/methodology.md)
- [API Documentation](docs/api-documentation.md)
- [Deployment Guide](docs/deployment.md)
- [Viva Preparation Guide](docs/viva-guide.md)

## Testing & Linting

```powershell
pytest
ruff check app data_pipeline ml chatbot scripts tests
```

## License

MIT License — see [LICENSE](LICENSE).
