"""Occupation listing, history, and forecast endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import (
    DataSource,
    EmploymentObservation,
    Forecast,
    Industry,
    Location,
    ModelMetric,
    ModelRun,
    Occupation,
)
from app.database.session import get_db

router = APIRouter(prefix="/occupations", tags=["Occupations"])


@router.get("")
def list_occupations(
    search: str | None = Query(default=None),
    industry_id: int | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
):
    stmt = select(Occupation)
    if industry_id:
        stmt = stmt.where(Occupation.industry_id == industry_id)
    rows = db.scalars(stmt.order_by(Occupation.title)).all()
    if search:
        s = search.strip().lower()
        rows = [r for r in rows if s in r.title.lower() or s in (r.description or "").lower()]

    total = len(rows)
    start = (page - 1) * page_size
    page_rows = rows[start : start + page_size]
    ind_map = {i.id: i.name for i in db.scalars(select(Industry)).all()}

    items = []
    for o in page_rows:
        has_fc = db.scalar(select(Forecast.id).where(Forecast.occupation_id == o.id).limit(1)) is not None
        items.append(
            {
                "id": o.id,
                "code": o.code,
                "title": o.title,
                "industry_id": o.industry_id,
                "industry_name": ind_map.get(o.industry_id) if o.industry_id else None,
                "taxonomy_system": o.taxonomy_system,
                "taxonomy_mappings": o.taxonomy_mappings,
                "experience_level": o.experience_level,
                "education_requirement": o.education_requirement,
                "core_skills": o.core_skills,
                "has_forecast": has_fc,
            }
        )
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/{occupation_id}")
def get_occupation(occupation_id: int, db: Session = Depends(get_db)):
    occ = db.get(Occupation, occupation_id)
    if not occ:
        raise HTTPException(status_code=404, detail="Occupation not found.")
    ind = db.get(Industry, occ.industry_id) if occ.industry_id else None
    return {
        "id": occ.id,
        "code": occ.code,
        "title": occ.title,
        "industry_id": occ.industry_id,
        "industry_name": ind.name if ind else None,
        "taxonomy_system": occ.taxonomy_system,
        "taxonomy_mappings": occ.taxonomy_mappings,
        "experience_level": occ.experience_level,
        "education_requirement": occ.education_requirement,
        "description": occ.description,
        "interest_tags": occ.interest_tags,
        "core_skills": occ.core_skills,
    }


@router.get("/{occupation_id}/history")
def get_occupation_history(
    occupation_id: int,
    location_id: int | None = Query(default=None),
    measurement_type: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    occ = db.get(Occupation, occupation_id)
    if not occ:
        raise HTTPException(status_code=404, detail="Occupation not found.")

    stmt = select(EmploymentObservation).where(EmploymentObservation.occupation_id == occupation_id)
    if location_id:
        stmt = stmt.where(EmploymentObservation.location_id == location_id)
    if measurement_type:
        stmt = stmt.where(EmploymentObservation.measurement_type == measurement_type)
    obs = db.scalars(stmt.order_by(EmploymentObservation.observation_period)).all()

    if not obs:
        return {"occupation": occ.title, "items": [], "available_locations": [], "available_measurements": []}

    loc_map = {loc.id: loc.name for loc in db.scalars(select(Location)).all()}
    src_map = {s.id: s.name for s in db.scalars(select(DataSource)).all()}
    available_locs = sorted({(o.location_id, loc_map.get(o.location_id, "")) for o in obs})
    available_meas = sorted({o.measurement_type for o in obs})

    target_loc = location_id or obs[0].location_id
    target_meas = measurement_type or obs[0].measurement_type
    filtered = [o for o in obs if o.location_id == target_loc and o.measurement_type == target_meas]

    return {
        "occupation_id": occ.id,
        "occupation": occ.title,
        "location_id": target_loc,
        "location_name": loc_map.get(target_loc),
        "measurement_type": target_meas,
        "measurement_unit": filtered[0].measurement_unit if filtered else "",
        "is_synthetic": any(o.is_synthetic for o in filtered),
        "source_name": src_map.get(filtered[0].source_id) if filtered else None,
        "available_locations": [{"id": lid, "name": lname} for lid, lname in available_locs],
        "available_measurements": available_meas,
        "items": [
            {"date": str(o.observation_period), "value": round(o.measurement_value, 4)}
            for o in filtered
        ],
    }


@router.get("/{occupation_id}/forecast")
def get_occupation_forecast(
    occupation_id: int,
    location_id: int | None = Query(default=None),
    measurement_type: str | None = Query(default=None),
    horizon_months: int = Query(default=36, ge=1, le=120),
    db: Session = Depends(get_db),
):
    occ = db.get(Occupation, occupation_id)
    if not occ:
        raise HTTPException(status_code=404, detail="Occupation not found.")

    hist_stmt = select(EmploymentObservation).where(EmploymentObservation.occupation_id == occupation_id)
    if location_id:
        hist_stmt = hist_stmt.where(EmploymentObservation.location_id == location_id)
    if measurement_type:
        hist_stmt = hist_stmt.where(EmploymentObservation.measurement_type == measurement_type)
    hist_obs = db.scalars(hist_stmt.order_by(EmploymentObservation.observation_period)).all()

    if not hist_obs:
        return {
            "status": "insufficient_data",
            "occupation_id": occ.id,
            "occupation": occ.title,
            "message": "No historical observations found for the selected filters.",
            "history": [],
            "forecast": [],
        }

    sel_loc = location_id or hist_obs[0].location_id
    sel_meas = measurement_type or hist_obs[0].measurement_type
    hist_filtered = [o for o in hist_obs if o.location_id == sel_loc and o.measurement_type == sel_meas]

    fc_rows = db.scalars(
        select(Forecast)
        .where(
            Forecast.occupation_id == occupation_id,
            Forecast.location_id == sel_loc,
            Forecast.measurement_type == sel_meas,
        )
        .order_by(Forecast.forecast_date)
    ).all()

    loc = db.get(Location, sel_loc)
    src = db.get(DataSource, hist_filtered[0].source_id) if hist_filtered else None
    if not fc_rows:
        return {
            "status": "insufficient_data",
            "occupation_id": occ.id,
            "occupation": occ.title,
            "location_name": loc.name if loc else None,
            "measurement_type": sel_meas,
            "message": "Insufficient historical observations or model has not been trained for this series yet.",
            "history": [{"date": str(o.observation_period), "value": round(o.measurement_value, 4)} for o in hist_filtered],
            "forecast": [],
        }

    # Trim to requested horizon (for monthly points, cap at horizon_months; annual uses ceiling years)
    gran = hist_filtered[0].granularity
    max_steps = horizon_months if gran == "monthly" else max(1, (horizon_months + 11) // 12)
    fc_sliced = fc_rows[:max_steps]

    mr = db.get(ModelRun, fc_sliced[0].model_run_id)
    val_m = db.scalar(
        select(ModelMetric).where(ModelMetric.model_run_id == fc_sliced[0].model_run_id, ModelMetric.split == "validation")
    )
    test_m = db.scalar(
        select(ModelMetric).where(ModelMetric.model_run_id == fc_sliced[0].model_run_id, ModelMetric.split == "test")
    )

    last_val = hist_filtered[-1].measurement_value
    end_val = fc_sliced[-1].predicted_value
    growth_pct = ((end_val - last_val) / last_val * 100.0) if last_val > 1e-6 else None

    return {
        "status": "ok",
        "occupation_id": occ.id,
        "occupation": occ.title,
        "location_id": sel_loc,
        "location_name": loc.name if loc else None,
        "measurement_type": sel_meas,
        "measurement_unit": fc_sliced[0].measurement_unit,
        "granularity": gran,
        "interval_coverage": fc_sliced[0].interval_coverage,
        "expected_growth_pct": round(growth_pct, 2) if growth_pct is not None else None,
        "model": {
            "id": mr.id if mr else None,
            "name": mr.model_name if mr else None,
            "family": mr.model_family if mr else None,
            "train_period": f"{mr.train_start} to {mr.train_end}" if mr else None,
            "selection_reason": mr.selection_reason if mr else None,
            "limitations": mr.limitations if mr else None,
            "validation_metrics": {
                "mae": val_m.mae if val_m else None,
                "rmse": val_m.rmse if val_m else None,
                "mape": val_m.mape if val_m else None,
                "smape": val_m.smape if val_m else None,
                "interval_coverage": val_m.interval_coverage if val_m else None,
            },
            "test_metrics": {
                "mae": test_m.mae if test_m else None,
                "rmse": test_m.rmse if test_m else None,
                "mape": test_m.mape if test_m else None,
                "smape": test_m.smape if test_m else None,
                "interval_coverage": test_m.interval_coverage if test_m else None,
            },
        },
        "source": {
            "name": src.name if src else "Unknown",
            "url": src.source_url if src else None,
            "license": src.license if src else None,
            "is_synthetic": any(f.is_synthetic for f in fc_sliced),
        },
        "generated_at": fc_sliced[0].forecast_generated_at.isoformat(),
        "history": [{"date": str(o.observation_period), "value": round(o.measurement_value, 4)} for o in hist_filtered],
        "forecast": [
            {
                "date": str(f.forecast_date),
                "predicted": round(f.predicted_value, 4),
                "lower": round(f.lower_bound, 4),
                "upper": round(f.upper_bound, 4),
            }
            for f in fc_sliced
        ],
    }
