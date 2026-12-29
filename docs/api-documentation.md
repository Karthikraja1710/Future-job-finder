# REST API Documentation (`/api/v1`)

Interactive OpenAPI/Swagger docs are served live at **`/docs`** and ReDoc at **`/redoc`**.

## Endpoints

| Group | Method & Path | Auth | Purpose |
|---|---|---|---|
| System | `GET /health` | Public | Health check & DB connectivity |
| System | `GET /api/v1/system/status` | Public | Runtime status, library availability, KPI counts |
| Auth | `POST /api/v1/auth/register` | Public | Register standard `user` account |
| Auth | `POST /api/v1/auth/login` | Public | Issue JWT + HttpOnly cookie |
| Auth | `POST /api/v1/auth/logout` | Public | Clear session cookie |
| Auth | `GET /api/v1/auth/me` | User | Active user profile |
| Dashboard | `GET /api/v1/dashboard/summary` | Public | Live DB KPIs, quality, top roles/industries/skills |
| Dashboard | `GET /api/v1/dashboard/trends` | Public | Aggregated historical vs forecast trend |
| Occupations | `GET /api/v1/occupations` | Public | Paginated & searchable occupations |
| Occupations | `GET /api/v1/occupations/{id}` | Public | Occupation metadata & taxonomy codes |
| Occupations | `GET /api/v1/occupations/{id}/history` | Public | Historical single-metric observations |
| Occupations | `GET /api/v1/occupations/{id}/forecast` | Public | Forecast + prediction intervals + model metrics |
| Industries | `GET /api/v1/industries` | Public | Classifications, CAGR, YoY, volatility |
| Industries | `GET /api/v1/industries/{id}/trends` | Public | Industry historical series |
| Industries | `GET /api/v1/industries/{id}/forecast` | Public | Industry forecast trajectory |
| Industries | `GET /api/v1/industries/{id}/turning-points` | Public | Historical & forecast turning windows |
| Skills | `GET /api/v1/skills` | Public | Searchable skill taxonomy & shares |
| Skills | `GET /api/v1/skills/trending` | Public | Emerging/declining skills + co-occurrence matrix |
| Skills | `GET /api/v1/skills/{id}/history` | Public | Normalized skill demand share history |
| Skills | `GET /api/v1/skills/{id}/forecast` | Public | Skill share forecast (if supported) |
| Locations | `GET /api/v1/locations` | Public | Countries & Indian state hubs |
| Locations | `GET /api/v1/locations/compare` | Public | Cross-country single-metric comparison |
| Locations | `GET /api/v1/locations/{id}/employment` | Public | Regional occupation & industry breakdown |
| Recommendations | `POST /api/v1/recommendations` | Optional | Compute & store hybrid career recommendations |
| Recommendations | `GET /api/v1/recommendations/{id}` | Public | Retrieve stored recommendation |
| Chat | `POST /api/v1/chat/sessions` | Optional | Create chat session |
| Chat | `POST /api/v1/chat/messages` | Public | Evidence-grounded RAG response |
| Chat | `GET /api/v1/chat/sessions/{id}` | Public | Fetch session history |
| Sources | `GET /api/v1/sources` | Public | Verified source directory |
| Sources | `GET /api/v1/datasets` | Public | Imported dataset versions & scores |
| Sources | `GET /api/v1/datasets/{id}/quality` | Public | Full data quality report |
| Models | `GET /api/v1/models` | Public | Model runs, validation/test metrics |
| Models | `GET /api/v1/models/{id}/metrics` | Public | Hyperparameters, features, versions, splits |
| Models | `GET /api/v1/models/{id}/backtesting` | Public | Rolling-origin folds & residuals |
| Admin | `POST /api/v1/admin/datasets/upload` | **Admin** | Validated CSV/JSON/XLSX upload & ingestion |
| Admin | `POST /api/v1/admin/ingestion/run` | **Admin** | Background World Bank API sync |
| Admin | `POST /api/v1/admin/models/train` | **Admin** | Background model training & evaluation |
| Admin | `POST /api/v1/admin/forecasts/generate` | **Admin** | Background forecast regeneration |
| Admin | `GET /api/v1/admin/tasks/{id}` | **Admin** | Poll background task state |
| Admin | `GET /api/v1/admin/overview` | **Admin** | Recent ingestion runs, tasks, audit logs |
