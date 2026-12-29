"""Unit tests for preprocessing, validation, NLP skill extraction, and recommendations."""

from __future__ import annotations

import pandas as pd
import pytest

from data_pipeline.preprocessing.cleaning import clean_observation_dataframe
from data_pipeline.preprocessing.normalization import normalize_observations_frame
from data_pipeline.preprocessing.validation import compute_quality_report
from ml.nlp.skill_extraction import SkillExtractor, compute_skill_cooccurrence
from ml.nlp.skill_taxonomy import normalize_skill_name
from ml.recommendations.engine import recommend_careers


@pytest.mark.unit
def test_cleaning_removes_duplicates_invalid_and_negatives():
    raw = pd.DataFrame(
        [
            {"location": "Bangalore", "date": "2025-01-01", "metric": "job_posting_count", "value": 120},
            {"location": "Bangalore", "date": "2025-01-01", "metric": "job_posting_count", "value": 120},
            {"location": "India", "date": "not-a-date", "metric": "job_posting_count", "value": 80},
            {"location": "India", "date": "2025-02-01", "metric": "job_posting_count", "value": -5},
            {"location": "USA", "date": "2025-02-01", "metric": "job_posting_count", "value": 250},
        ]
    )
    cleaned, stats = clean_observation_dataframe(raw)
    cleaned = normalize_observations_frame(cleaned)
    report = compute_quality_report(cleaned, stats)

    assert len(cleaned) == 2
    assert set(cleaned["location_code"].tolist()) == {"IND-KA", "USA"}
    assert stats["duplicate_records"] == 1
    assert stats["invalid_dates"] == 1
    assert report["total_records"] == 5
    assert 0.0 <= report["quality_score"] <= 100.0


@pytest.mark.unit
def test_cleaning_handles_empty_dataframe():
    cleaned, stats = clean_observation_dataframe(pd.DataFrame())
    report = compute_quality_report(cleaned, stats)
    assert cleaned.empty
    assert report["quality_score"] == 0.0


@pytest.mark.unit
def test_skill_synonym_normalization_and_extraction():
    assert normalize_skill_name("JS") == "JavaScript"
    assert normalize_skill_name("Postgres") == "PostgreSQL"
    assert normalize_skill_name("ML") == "Machine Learning"

    extractor = SkillExtractor()
    text = "Hiring engineer experienced in Python, JS, Postgres, ML, C++, CI/CD, and K8s."
    found = {item["name"] for item in extractor.extract(text)}
    assert {"Python", "JavaScript", "PostgreSQL", "Machine Learning", "C++", "CI/CD", "Kubernetes"} <= found

    cooc = compute_skill_cooccurrence([["Python", "SQL"], ["Python", "SQL", "Docker"]], top_n=3)
    assert "Python" in cooc["skills"]
    assert cooc["matrix"][0][0] >= 2


@pytest.mark.unit
def test_career_recommender_handles_missing_outlook_and_explains_scores():
    occs = [
        {
            "id": 1,
            "code": "OCC_A",
            "title": "Data Scientist",
            "industry_name": "IT",
            "experience_level": "mid",
            "interest_tags": ["data", "ai"],
            "core_skills": ["Python", "SQL", "Machine Learning", "Statistics"],
            "top_locations": ["India"],
            "forecast_growth_pct": None,  # missing outlook
        },
        {
            "id": 2,
            "code": "OCC_B",
            "title": "Solar Engineer",
            "industry_name": "Energy",
            "experience_level": "mid",
            "interest_tags": ["energy"],
            "core_skills": ["Solar PV Design", "AutoCAD"],
            "top_locations": ["Germany"],
            "forecast_growth_pct": 12.0,
        },
    ]
    out = recommend_careers(
        occupations=occs,
        user_skills=["Python", "SQL", "ML"],
        user_interests=["data", "ai"],
        experience_level="mid",
        preferred_location="India",
    )
    assert out["results"][0]["title"] == "Data Scientist"
    assert out["results"][0]["missing_skills"] == ["Statistics"]
    assert "unavailable" in out["outlook_disclosure"].lower()


@pytest.mark.unit
def test_world_bank_loader_dynamic_end_year_and_missing_future_year(tmp_path):
    from datetime import UTC, datetime
    from unittest.mock import MagicMock, patch

    from app.schemas.api_schemas import IngestionRunRequest
    from data_pipeline.ingestion.api_loader import WorldBankAPILoader

    curr_year = datetime.now(UTC).year
    loader = WorldBankAPILoader(countries=["IND"], indicators=["SL.UEM.TOTL.ZS"], data_dir=tmp_path)
    assert loader.end_year == curr_year

    req = IngestionRunRequest()
    assert req.end_year == curr_year
    with pytest.raises(ValueError):
        IngestionRunRequest(end_year=curr_year + 5)

    # Simulate World Bank returning null for current year (not published yet)
    fake_payload = [
        {"page": 1, "pages": 1, "lastupdated": f"{curr_year}-12-16"},
        [
            {"country": {"value": "India"}, "countryiso3code": "IND", "date": str(curr_year), "value": None},
            {"country": {"value": "India"}, "countryiso3code": "IND", "date": "2025", "value": 4.219},
            {"country": {"value": "India"}, "countryiso3code": "IND", "date": "2024", "value": 4.173},
        ],
    ]
    mock_resp = MagicMock()
    mock_resp.json.return_value = fake_payload
    mock_resp.raise_for_status.return_value = None
    with patch("data_pipeline.ingestion.api_loader.httpx.Client") as mock_client_cls:
        mock_client_cls.return_value.__enter__.return_value.get.return_value = mock_resp
        bundle = loader.load()

    assert len(bundle.dataframe) == 2
    assert bundle.metadata.observation_end.year == 2025
    assert bundle.metadata.version_tag == "wb-2024-2025"
    assert bundle.metadata.extra["requested_end_year"] == curr_year
    assert bundle.metadata.extra["latest_available_year"] == 2025


@pytest.mark.integration
def test_official_world_bank_replaces_estimated_2026_row(test_db_url):
    from datetime import date

    from sqlalchemy import select

    from app.database.models import DataSource, EmploymentObservation
    from app.database.session import session_scope
    from data_pipeline.ingestion.base import DatasetMetadata, RawDatasetBundle
    from data_pipeline.pipeline import ingest_observation_bundle

    est_df = pd.DataFrame([{
        "location_code": "IND",
        "observation_period": "2026-01-01",
        "granularity": "annual",
        "measurement_type": "unemployment_rate",
        "measurement_value": 4.25,
        "measurement_unit": "percent_of_labor_force",
        "is_synthetic": True,
    }])
    est_bundle = RawDatasetBundle(
        dataframe=est_df,
        metadata=DatasetMetadata(
            source_code="macro_forecast_2026",
            source_name="Estimated 2026",
            dataset_name="Estimated 2026 Test",
            version_tag="est-test-v1",
            is_synthetic=True,
        ),
    )

    real_df = pd.DataFrame([{
        "location_code": "IND",
        "observation_period": "2026-01-01",
        "granularity": "annual",
        "measurement_type": "unemployment_rate",
        "measurement_value": 4.10,
        "measurement_unit": "percent_of_labor_force",
        "is_synthetic": False,
    }])
    real_bundle = RawDatasetBundle(
        dataframe=real_df,
        metadata=DatasetMetadata(
            source_code="world_bank_v2",
            source_name="World Bank",
            dataset_name="WB Test",
            version_tag="wb-test-v1",
            is_synthetic=False,
        ),
    )

    with session_scope() as db:
        ingest_observation_bundle(db, est_bundle, trigger_type="test")
        ingest_observation_bundle(db, real_bundle, trigger_type="test")

        rows = db.scalars(
            select(EmploymentObservation).where(
                EmploymentObservation.observation_period == date(2026, 1, 1),
                EmploymentObservation.measurement_type == "unemployment_rate",
            )
        ).all()
        assert len(rows) == 1
        assert rows[0].is_synthetic is False
        assert rows[0].measurement_value == pytest.approx(4.10)
        wb_src = db.scalar(select(DataSource).where(DataSource.code == "world_bank_v2"))
        assert rows[0].source_id == wb_src.id
