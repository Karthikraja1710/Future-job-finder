"""Reusable exploratory data analysis and analytics services."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.database.models import (
    DataQualityReport,
    DatasetVersion,
    EmploymentObservation,
    Forecast,
    Industry,
    IndustryAnalysis,
    Location,
    ModelRun,
    Occupation,
    Skill,
    SkillObservation,
)


def compute_dashboard_summary(db: Session) -> dict[str, Any]:
    """Compute real database-backed KPIs and overview cards."""
    occ_count = db.scalar(select(func.count(Occupation.id))) or 0
    ind_count = db.scalar(select(func.count(Industry.id))) or 0
    loc_count = db.scalar(select(func.count(Location.id))) or 0
    skill_count = db.scalar(select(func.count(Skill.id))) or 0
    obs_count = db.scalar(select(func.count(EmploymentObservation.id))) or 0
    forecast_count = db.scalar(select(func.count(Forecast.id))) or 0
    real_obs_count = (
        db.scalar(
            select(func.count(EmploymentObservation.id)).where(
                EmploymentObservation.is_synthetic.is_(False)
            )
        )
        or 0
    )
    synth_obs_count = obs_count - real_obs_count

    latest_ds = db.scalar(
        select(DatasetVersion).order_by(desc(DatasetVersion.retrieval_date))
    )
    latest_dq = db.scalar(
        select(DataQualityReport).order_by(desc(DataQualityReport.created_at))
    )

    # Top growing occupations (from selected forecast vs latest observation)
    fast_growing: list[dict[str, Any]] = []
    occs = db.scalars(select(Occupation)).all()
    for occ in occs:
        latest_obs = db.scalar(
            select(EmploymentObservation)
            .where(
                EmploymentObservation.occupation_id == occ.id,
                EmploymentObservation.measurement_type.in_(["job_posting_count", "employment_level", "vacancy_count"]),
            )
            .order_by(desc(EmploymentObservation.observation_period))
        )
        if not latest_obs:
            continue
        fcs = db.scalars(
            select(Forecast)
            .where(
                Forecast.occupation_id == occ.id,
                Forecast.location_id == latest_obs.location_id,
                Forecast.measurement_type == latest_obs.measurement_type,
            )
            .order_by(Forecast.forecast_date)
        ).all()
        if not fcs or latest_obs.measurement_value <= 1e-6:
            continue
        end_fc = fcs[-1]
        growth = (end_fc.predicted_value - latest_obs.measurement_value) / latest_obs.measurement_value * 100.0
        fast_growing.append(
            {
                "occupation_id": occ.id,
                "title": occ.title,
                "latest_value": round(latest_obs.measurement_value, 1),
                "projected_value": round(end_fc.predicted_value, 1),
                "projected_growth_pct": round(growth, 1),
                "measurement_type": latest_obs.measurement_type,
                "forecast_end": str(end_fc.forecast_date),
                "is_synthetic": end_fc.is_synthetic,
            }
        )
    fast_growing.sort(key=lambda x: x["projected_growth_pct"], reverse=True)

    # Emerging industries summary
    ind_map = {i.id: i.name for i in db.scalars(select(Industry)).all()}
    emerging_inds: list[dict[str, Any]] = []
    seen_ind: set[int] = set()
    for ia in db.scalars(select(IndustryAnalysis).order_by(desc(IndustryAnalysis.cagr_pct))).all():
        if ia.industry_id in seen_ind:
            continue
        seen_ind.add(ia.industry_id)
        emerging_inds.append(
            {
                "industry_id": ia.industry_id,
                "name": ind_map.get(ia.industry_id, f"Industry #{ia.industry_id}"),
                "classification": ia.classification,
                "yoy_growth_pct": ia.yoy_growth_pct,
                "cagr_pct": ia.cagr_pct,
                "forecast_cagr_pct": ia.forecast_cagr_pct,
                "uncertainty_level": ia.uncertainty_level,
                "is_synthetic": ia.is_synthetic,
            }
        )

    # Top skills overview
    sk_map = {s.id: s for s in db.scalars(select(Skill)).all()}
    sk_latest: dict[int, SkillObservation] = {}
    for so in db.scalars(select(SkillObservation).order_by(SkillObservation.observation_period)).all():
        sk_latest[so.skill_id] = so
    top_skills = sorted(
        [
            {
                "skill_id": sid,
                "name": sk_map[sid].name,
                "category": sk_map[sid].category,
                "demand_share_pct": round(so.demand_share * 100.0, 2),
                "is_synthetic": so.is_synthetic,
            }
            for sid, so in sk_latest.items()
            if sid in sk_map
        ],
        key=lambda x: x["demand_share_pct"],
        reverse=True,
    )[:8]

    # Recent datasets
    recent_datasets = [
        {
            "id": ds.id,
            "dataset_name": ds.dataset_name,
            "version_tag": ds.version_tag,
            "record_count": ds.record_count,
            "retrieval_date": ds.retrieval_date.isoformat(),
            "is_synthetic": ds.is_synthetic,
        }
        for ds in db.scalars(select(DatasetVersion).order_by(desc(DatasetVersion.retrieval_date)).limit(5)).all()
    ]

    latest_real_period = db.scalar(
        select(func.max(EmploymentObservation.observation_period)).where(
            EmploymentObservation.is_synthetic.is_(False)
        )
    )
    latest_synth_period = db.scalar(
        select(func.max(EmploymentObservation.observation_period)).where(
            EmploymentObservation.is_synthetic.is_(True)
        )
    )

    # Selected model count
    selected_models = db.scalar(select(func.count(ModelRun.id)).where(ModelRun.is_selected.is_(True))) or 0

    return {
        "kpis": {
            "occupations_analyzed": occ_count,
            "industries_analyzed": ind_count,
            "locations_covered": loc_count,
            "skills_tracked": skill_count,
            "historical_observations": obs_count,
            "real_observations": real_obs_count,
            "synthetic_observations": synth_obs_count,
            "forecast_points": forecast_count,
            "selected_models": selected_models,
            "last_data_update": latest_ds.retrieval_date.isoformat() if latest_ds else None,
            "latest_real_data_date": str(latest_real_period) if latest_real_period else None,
            "latest_real_data_year": latest_real_period.year if latest_real_period else None,
            "latest_synthetic_data_date": str(latest_synth_period) if latest_synth_period else None,
            "latest_synthetic_data_year": latest_synth_period.year if latest_synth_period else None,
        },
        "has_synthetic_data": synth_obs_count > 0,
        "has_real_data": real_obs_count > 0,
        "data_quality": {
            "latest_score": latest_dq.quality_score if latest_dq else None,
            "valid_records": latest_dq.valid_records if latest_dq else 0,
            "duplicate_records": latest_dq.duplicate_records if latest_dq else 0,
            "warnings": latest_dq.warnings if latest_dq else [],
        },
        "fast_growing_occupations": fast_growing[:6],
        "emerging_industries": emerging_inds[:6],
        "top_skills": top_skills,
        "recent_datasets": recent_datasets,
    }


def compute_overall_trends(db: Session, measurement_type: str = "job_posting_count") -> dict[str, Any]:
    """Return aggregated historical vs forecast trend series for a single measurement type."""
    obs_rows = db.scalars(
        select(EmploymentObservation).where(
            EmploymentObservation.measurement_type == measurement_type,
            EmploymentObservation.occupation_id.is_not(None),
        )
    ).all()
    if not obs_rows:
        # Fallback to any available measurement type
        alt = db.scalar(
            select(EmploymentObservation.measurement_type).limit(1)
        )
        if not alt:
            return {"measurement_type": measurement_type, "history": [], "forecast": [], "is_synthetic": False}
        measurement_type = alt
        obs_rows = db.scalars(
            select(EmploymentObservation).where(EmploymentObservation.measurement_type == measurement_type)
        ).all()

    hist_map: dict[str, list[float]] = defaultdict(list)
    is_synth = False
    unit = obs_rows[0].measurement_unit
    for r in obs_rows:
        hist_map[str(r.observation_period)].append(r.measurement_value)
        if r.is_synthetic:
            is_synth = True

    agg_fn = sum if "count" in measurement_type or "level" in measurement_type else np.mean
    history = [
        {"date": d, "value": round(float(agg_fn(vals)), 2)}
        for d, vals in sorted(hist_map.items())
    ]

    fc_rows = db.scalars(
        select(Forecast).where(
            Forecast.measurement_type == measurement_type,
            Forecast.occupation_id.is_not(None),
        )
    ).all()
    fc_map: dict[str, tuple[list[float], list[float], list[float]]] = defaultdict(lambda: ([], [], []))
    for f in fc_rows:
        ds = str(f.forecast_date)
        fc_map[ds][0].append(f.predicted_value)
        fc_map[ds][1].append(f.lower_bound)
        fc_map[ds][2].append(f.upper_bound)

    forecast = [
        {
            "date": d,
            "predicted": round(float(agg_fn(p)), 2),
            "lower": round(float(agg_fn(lo)), 2),
            "upper": round(float(agg_fn(hi)), 2),
        }
        for d, (p, lo, hi) in sorted(fc_map.items())
    ]

    return {
        "measurement_type": measurement_type,
        "measurement_unit": unit,
        "history": history,
        "forecast": forecast,
        "is_synthetic": is_synth,
    }


def compute_eda_report(df: pd.DataFrame) -> dict[str, Any]:
    """Reusable Pandas/NumPy/SciPy EDA summary for notebooks and analytics endpoints."""
    if df.empty:
        return {"rows": 0, "summary": {}, "missing_pct": {}}

    numeric_cols = df.select_dtypes(include="number").columns.tolist()
    stats = {}
    for col in numeric_cols:
        s = df[col].dropna()
        if s.empty:
            continue
        stats[col] = {
            "count": int(len(s)),
            "mean": round(float(s.mean()), 3),
            "std": round(float(s.std()), 3) if len(s) > 1 else 0.0,
            "min": round(float(s.min()), 3),
            "q25": round(float(s.quantile(0.25)), 3),
            "median": round(float(s.median()), 3),
            "q75": round(float(s.quantile(0.75)), 3),
            "max": round(float(s.max()), 3),
        }
    missing_pct = {
        col: round(float(df[col].isna().mean() * 100.0), 2) for col in df.columns
    }
    return {"rows": int(len(df)), "summary": stats, "missing_pct": missing_pct}
