"""Seed an EXPLICITLY LABELED synthetic demonstration dataset (seed=42) for academic demos.

NOTE: Never present these synthetic values as real-world labour market statistics.
Every row carries is_synthetic=True and belongs to source_code='synthetic_demo'.
"""

from __future__ import annotations

import sys
from collections import defaultdict
from datetime import UTC, date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
import pandas as pd
from sqlalchemy import select

import app.database.models  # noqa: F401
from app.config.settings import get_settings
from app.database.base import Base
from app.database.models import (
    DatasetVersion,
    DataSource,
    JobPosting,
    JobPostingSkill,
    Location,
    Occupation,
    Skill,
    SkillAlias,
    SkillObservation,
)
from app.database.session import engine, session_scope
from data_pipeline.ingestion.base import DatasetMetadata, persist_raw_snapshot
from data_pipeline.pipeline import ingest_observation_bundle, seed_reference_catalogs
from ml.nlp.skill_extraction import SkillExtractor
from ml.nlp.skill_taxonomy import SKILL_TAXONOMY


def _seed_skills_catalog(db) -> dict[str, Skill]:
    skill_map: dict[str, Skill] = {}
    for item in SKILL_TAXONOMY:
        sk = db.scalar(select(Skill).where(Skill.code == item["code"]))
        if not sk:
            sk = Skill(
                code=item["code"],
                name=item["name"],
                category=item["category"],
                taxonomy_source="internal_curated",
            )
            db.add(sk)
            db.flush()
        for alias in item.get("aliases", []):
            exists = db.scalar(select(SkillAlias).where(SkillAlias.alias == alias.lower()))
            if not exists:
                db.add(SkillAlias(skill_id=sk.id, alias=alias.lower()))
        skill_map[sk.code] = sk
    db.commit()
    return skill_map


def _build_synthetic_observations(rng: np.random.Generator) -> pd.DataFrame:
    """Create 60 months (2022-01 to 2026-12) of synthetic monthly job postings across occupations & hubs."""
    months = pd.date_range("2022-01-01", "2026-12-01", freq="MS")

    # Scripted trend profiles: (occ_code, ind_code, base, trend_per_month, phase, curve)
    profiles = [
        ("OCC_AI_ENG", "IND_IT", 420, 14.5, 0.2, "accel"),
        ("OCC_DATA_SCI", "IND_IT", 510, 9.2, 0.6, "linear"),
        ("OCC_DATA_ENG", "IND_IT", 460, 11.0, 1.0, "linear"),
        ("OCC_SWE", "IND_IT", 1450, 8.5, 0.0, "slowdown"),
        ("OCC_CLOUD_DEVOPS", "IND_IT", 540, 10.2, 0.4, "linear"),
        ("OCC_CYBER", "IND_IT", 390, 9.6, 0.8, "accel"),
        ("OCC_FIN_ANALYST", "IND_FIN", 620, 4.1, 1.2, "slowdown"),
        ("OCC_BIOINFO", "IND_HC", 210, 6.8, 0.5, "accel"),
        ("OCC_RENEW_ENG", "IND_ENE", 240, 10.8, 1.4, "accel"),
        ("OCC_ROBOTICS", "IND_MFG", 280, 7.6, 0.7, "linear"),
        ("OCC_SC_ANALYST", "IND_LOG", 490, 3.8, 1.6, "peak"),
        ("OCC_BPO_EXEC", "IND_BPO", 920, -6.5, 0.3, "decline"),
    ]

    hub_weights = [
        ("IND", 1.0),
        ("IND-KA", 0.32),
        ("IND-MH", 0.25),
        ("IND-TS", 0.18),
        ("IND-TN", 0.11),
        ("IND-DL", 0.14),
        ("IND-GJ", 0.08),
        ("USA", 1.28),
    ]

    rows = []
    for occ_code, ind_code, base, slope, phase, curve in profiles:
        for loc_code, scale in hub_weights:
            # Generate national + state/benchmark monthly series
            for t, dt in enumerate(months):
                seasonal = 1.0 + 0.09 * np.sin(2.0 * np.pi * (dt.month / 12.0) + phase)
                if curve == "accel":
                    trend = base + slope * t + 0.085 * (t**2)
                elif curve == "slowdown":
                    # Strong early rise tapering into mild growth
                    trend = base + slope * (t - 0.0085 * max(0, t - 24) ** 2)
                elif curve == "peak":
                    # Clear statistical peak turning window around month 34
                    trend = base + slope * t - 0.14 * max(0, t - 28) ** 2
                elif curve == "decline":
                    trend = max(180.0, base + slope * t - 0.03 * (t**2))
                else:
                    trend = base + slope * t

                noise = rng.normal(0.0, base * 0.035)
                val = max(25.0, (trend * seasonal + noise) * scale)
                rows.append(
                    {
                        "occupation_code": occ_code,
                        "industry_code": ind_code,
                        "location_code": loc_code,
                        "observation_period": dt.strftime("%Y-%m-%d"),
                        "granularity": "monthly",
                        "measurement_type": "job_posting_count",
                        "measurement_value": round(float(val), 1),
                        "measurement_unit": "postings",
                        "is_synthetic": True,
                    }
                )
    return pd.DataFrame(rows)


def _seed_job_postings_and_skills(db, rng: np.random.Generator, source: DataSource, ds_version: DatasetVersion) -> tuple[int, int]:
    """Create synthetic job postings, run real NLP SkillExtractor, and store normalized skill shares."""
    existing_count = len(db.scalars(select(JobPosting.id).where(JobPosting.is_synthetic.is_(True)).limit(1)).all())
    if existing_count > 0:
        return 0, 0

    skill_map = _seed_skills_catalog(db)
    extractor = SkillExtractor()

    occs = db.scalars(select(Occupation)).all()
    locs = {loc.code: loc.id for loc in db.scalars(select(Location)).all()}
    hub_codes = ["IND-KA", "IND-MH", "IND-TS", "IND-TN", "IND-DL", "USA"]
    synonym_phrases = {
        "JavaScript": ["JavaScript", "JS"],
        "PostgreSQL": ["PostgreSQL", "Postgres"],
        "Machine Learning": ["Machine Learning", "ML"],
        "Kubernetes": ["Kubernetes", "K8s"],
        "Generative AI": ["Generative AI", "GenAI", "LLMs", "RAG"],
        "Deep Learning": ["Deep Learning", "neural networks"],
        "CI/CD": ["CI/CD", "GitHub Actions"],
        "Power BI": ["Power BI", "Tableau"],
    }

    # Generate 36 months (2024-01 to 2026-12) of postings so skill forecasting has 36 monthly points
    months = pd.date_range("2024-01-01", "2026-12-01", freq="MS")
    postings_created = 0
    skill_obs_counts: dict[tuple[int, date], int] = defaultdict(int)
    month_totals: dict[date, int] = defaultdict(int)

    for m_idx, dt in enumerate(months):
        p_date = dt.date()
        ai_prob = min(0.85, 0.18 + 0.018 * m_idx)  # rising Generative AI / MLOps share
        data_entry_prob = max(0.08, 0.45 - 0.01 * m_idx)  # declining legacy skill

        # 24 postings per month -> 864 realistic synthetic job descriptions
        for i in range(24):
            occ = occs[(m_idx * 7 + i) % len(occs)]
            loc_code = hub_codes[(m_idx + i) % len(hub_codes)]
            chosen_skills = list(occ.core_skills[:5])

            if rng.random() < ai_prob and occ.code in ("OCC_AI_ENG", "OCC_DATA_SCI", "OCC_SWE", "OCC_DATA_ENG", "OCC_BIOINFO"):
                chosen_skills.append("Generative AI")
            if rng.random() < (0.25 + 0.012 * m_idx) and occ.code in ("OCC_AI_ENG", "OCC_CLOUD_DEVOPS", "OCC_DATA_ENG"):
                chosen_skills.append("MLOps")
            if rng.random() < (0.20 + 0.010 * m_idx) and occ.code in ("OCC_SWE", "OCC_CLOUD_DEVOPS"):
                chosen_skills.append("Terraform")
            if rng.random() < (0.30 + 0.01 * m_idx) and occ.code in ("OCC_SWE", "OCC_DATA_ENG", "OCC_AI_ENG"):
                chosen_skills.append("PostgreSQL")
            if occ.code == "OCC_BPO_EXEC" and rng.random() < data_entry_prob:
                chosen_skills.append("Data Entry")

            rendered = [
                str(rng.choice(synonym_phrases[s])) if s in synonym_phrases else s
                for s in dict.fromkeys(chosen_skills)
            ]
            desc = (
                f"Seeking a {occ.title} to build production workflows. "
                f"Required experience includes {', '.join(rendered)}. "
                f"Strong problem-solving and stakeholder communication expected."
            )
            ext_id = f"SYN-{p_date.strftime('%Y%m')}-{i:03d}"
            jp = JobPosting(
                external_id=ext_id,
                source_id=source.id,
                dataset_version_id=ds_version.id,
                occupation_id=occ.id,
                industry_id=occ.industry_id,
                location_id=locs.get(loc_code),
                title_raw=occ.title,
                company_name=f"Demo Employer {(i % 9) + 1} (Synthetic)",
                description=desc,
                experience_level=occ.experience_level,
                posted_date=p_date,
                is_synthetic=True,
            )
            db.add(jp)
            db.flush()
            postings_created += 1
            month_totals[p_date] += 1

            extracted = extractor.extract(desc)
            seen_codes: set[str] = set()
            for item in extracted:
                sk = skill_map.get(item["code"])
                if not sk or sk.code in seen_codes:
                    continue
                seen_codes.add(sk.code)
                db.add(
                    JobPostingSkill(
                        job_posting_id=jp.id,
                        skill_id=sk.id,
                        extraction_method=item["method"],
                        confidence=item["confidence"],
                    )
                )
                skill_obs_counts[(sk.id, p_date)] += 1

    # Aggregate normalized skill demand shares (posting_count / total_postings in period)
    skill_obs_created = 0
    for (sk_id, p_date), cnt in skill_obs_counts.items():
        total_p = month_totals[p_date]
        share = min(1.0, cnt / max(total_p, 1))
        db.add(
            SkillObservation(
                skill_id=sk_id,
                occupation_id=None,
                industry_id=None,
                location_id=locs.get("IND"),
                observation_period=p_date,
                posting_count=cnt,
                total_postings=total_p,
                demand_share=round(share, 5),
                source_id=source.id,
                dataset_version_id=ds_version.id,
                is_synthetic=True,
            )
        )
        skill_obs_created += 1

    db.commit()
    return postings_created, skill_obs_created


def main() -> None:
    settings = get_settings()
    settings.ensure_directories()
    Base.metadata.create_all(bind=engine)
    rng = np.random.default_rng(42)

    df = _build_synthetic_observations(rng)
    meta = DatasetMetadata(
        source_code="synthetic_demo",
        source_name="Synthetic Demonstration Dataset (Explicitly Labeled)",
        dataset_name="Synthetic Monthly Occupation Job Postings (2022-2026)",
        source_url=None,
        license="Internal Academic Demo Fixture (MIT)",
        publication_date=date(2026, 12, 29),
        retrieval_date=datetime.now(UTC),
        observation_start=date(2022, 1, 1),
        observation_end=date(2026, 12, 1),
        geographic_coverage="India (National & 6 States) + USA Benchmark",
        granularity="monthly",
        measurement_type="job_posting_count",
        version_tag="demo-v1",
        is_synthetic=True,
        limitations=(
            "SYNTHETIC DEMONSTRATION DATA ONLY — NOT real-world employment statistics. "
            "Generated with seed=42 to exercise forecasting, turning-point detection, NLP skill "
            "extraction, and dashboard UI workflows."
        ),
        extra={"seed": 42, "months": 60},
    )
    raw_path, checksum = persist_raw_snapshot(df, meta, settings.data_dir, "synthetic_demo_postings")
    sample_path = settings.data_dir / "sample" / "synthetic_demo_postings.csv"
    df.head(120).to_csv(sample_path, index=False)

    from data_pipeline.ingestion.base import RawDatasetBundle

    bundle = RawDatasetBundle(dataframe=df, metadata=meta, raw_file_path=raw_path, checksum_sha256=checksum)
    with session_scope() as db:
        seed_reference_catalogs(db)
        _seed_skills_catalog(db)
        run = ingest_observation_bundle(
            db, bundle, trigger_type="synthetic_seed", processed_dir=settings.data_dir / "processed"
        )
        print(
            f"[SYNTHETIC DEMO] IngestionRun #{run.id}: "
            f"inserted={run.records_inserted}, updated={run.records_updated}, skipped={run.records_skipped}"
        )
        src = db.scalar(select(DataSource).where(DataSource.code == "synthetic_demo"))
        ds_ver = db.get(DatasetVersion, run.dataset_version_id)
        if src and ds_ver:
            jp_cnt, so_cnt = _seed_job_postings_and_skills(db, rng, src, ds_ver)
            print(f"[SYNTHETIC DEMO] Job postings extracted={jp_cnt}, SkillObservation rows={so_cnt}")


if __name__ == "__main__":
    main()
