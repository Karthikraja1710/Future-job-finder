# System Architecture

## 12-Layer Modular Architecture

1. **Data Source Layer** — Verified public APIs (`World Bank API v2`), file imports (CSV/JSON/Excel), documented manual portals (`ILOSTAT`, `BLS`, `India PLFS`, `O*NET`, `ESCO`), and explicitly flagged synthetic demonstration fixture.
2. **Data Ingestion Layer** (`data_pipeline/ingestion/`) — Abstract `BaseLoader`, `FileLoader`, `WorldBankAPILoader`, `VERIFIED_SOURCES` registry.
3. **Raw Data Storage** (`data/raw/`, `data/metadata/`) — Immutable CSV snapshots with SHA-256 checksums and JSON metadata manifests.
4. **Preprocessing & Validation** (`data_pipeline/preprocessing/`) — Column normalization, date parsing, negative-count guards, deduplication, IQR outlier flagging, taxonomy mapping (`ISCO-08`, `SOC`, `NCO-2015`, `ISIC`, `NAICS`, `NIC`), and quality scoring (0–100).
5. **Processed Data Storage** (`app/database/`) — 25 normalized SQLAlchemy 2.x tables managed via Alembic (`PostgreSQL` for production/Docker, `SQLite` for local demo).
6. **Feature Engineering** (`ml/features/`) — Strictly leak-free lagged, rolling mean/std, calendar, seasonal Fourier, and historical growth features.
7. **ML, NLP & Recommendations** (`ml/`) — Baselines (`Naive`, `Seasonal Naive`, `Moving Average`, `Drift`), statistical (`ARIMA`, `SARIMA`, `ETS`, optional `Prophet`), ML (`Ridge`, `Random Forest`, `XGBoost`), Savitzky-Golay turning-point detection, taxonomy/regex/TF-IDF skill extraction, and hybrid career recommender.
8. **Model Evaluation & Registry** (`ml/evaluation/`, `ml/registry/`) — Chronological train/val/test split, rolling-origin backtesting, MAE/RMSE/zero-safe MAPE/sMAPE/PI coverage, baseline-aware selection, and Joblib artifact caching.
9. **Analytics Services** (`app/services/`) — Reusable Pandas/NumPy/SQLAlchemy aggregations serving persisted forecasts (zero retraining on requests).
10. **REST API Layer** (`app/api/v1/`) — FastAPI versioned endpoints, Pydantic v2 schemas, JWT/cookie RBAC, rate limiting, security headers, non-blocking background tasks, audit logging.
11. **Conversational AI Layer** (`chatbot/`) — Sanitization/prompt-injection guard → intent classifier → entity extractor → parameterized read-only retrieval → evidence bundle → provider abstraction (`fallback`, `ollama`, `external`).
12. **Interactive Frontend** (`frontend/`) — 11 responsive Jinja2 + Tailwind CSS + Plotly.js + Lucide pages with light/dark themes and transparent real vs. synthetic badges.

## End-to-End Data Flow

```mermaid
flowchart LR
    S["Public APIs & Files"] --> I["Ingestion Loaders"]
    I --> R["Raw Immutable Snapshots"]
    R --> P["Cleaning, Normalization & Quality Report"]
    P --> DB[("PostgreSQL / SQLite")]
    DB --> FE["Leak-Free Features"]
    FE --> M["Model Suite & Rolling Backtest"]
    M --> REG["Joblib Registry & Forecasts"]
    REG --> DB
    DB --> API["FastAPI /api/v1"]
    DB --> RAG["Evidence-Grounded RAG"]
    RAG --> API
    API --> UI["11-Page Dashboard"]
```
