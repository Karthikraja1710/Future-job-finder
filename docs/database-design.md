# Database Design & ER Diagram

The database uses **25 normalized tables** defined via SQLAlchemy 2.x (`app/database/models/`) and versioned through Alembic (`migrations/`).

## Integrity Guarantees

- Surrogate integer primary keys and strict foreign keys (`PRAGMA foreign_keys=ON` enabled on SQLite).
- Unique natural-key constraints prevent duplicate ingestion (`employment_observations`, `job_postings`, `skill_observations`, `dataset_versions`).
- `CHECK` constraints enforce valid roles (`user`/`admin`), ingestion statuses, location levels, observation granularities, demand share bounds `[0, 1]`, exactly one target on `forecasts`, and ordered intervals (`lower_bound <= predicted_value <= upper_bound`).
- Composite indexes optimize lookup queries on `(occupation_id, location_id, measurement_type, observation_period)` and forecast horizons.
- Every analytical row records `is_synthetic` so synthetic demo records are never mixed silently with real observations.

## Entity-Relationship Diagram

```mermaid
erDiagram
    users ||--o| user_profiles : has
    users ||--o{ career_recommendations : requests
    users ||--o{ chat_sessions : owns
    users ||--o{ audit_logs : generates

    data_sources ||--o{ dataset_versions : provides
    dataset_versions ||--o{ ingestion_runs : triggers
    ingestion_runs ||--o| data_quality_reports : produces
    dataset_versions ||--o{ employment_observations : supplies
    dataset_versions ||--o{ job_postings : supplies
    dataset_versions ||--o{ skill_observations : supplies

    occupations ||--o{ occupation_aliases : maps
    occupations ||--o{ employment_observations : tracks
    occupations ||--o{ job_postings : categorizes
    occupations ||--o{ forecasts : projects

    industries ||--o{ occupations : groups
    industries ||--o{ employment_observations : tracks
    industries ||--o{ industry_analyses : evaluates
    industries ||--o{ industry_turning_points : detects
    industries ||--o{ forecasts : projects

    locations ||--o{ employment_observations : scopes
    locations ||--o{ job_postings : scopes
    locations ||--o{ skill_observations : scopes
    locations ||--o{ forecasts : scopes

    skills ||--o{ skill_aliases : normalizes
    job_postings ||--o{ job_posting_skills : yields
    skills ||--o{ job_posting_skills : matches
    skills ||--o{ skill_observations : aggregates
    skills ||--o{ forecasts : projects

    model_runs ||--o{ model_metrics : records
    model_runs ||--o{ forecasts : generates
    model_runs ||--o{ industry_analyses : informs

    chat_sessions ||--o{ chat_messages : stores
```
