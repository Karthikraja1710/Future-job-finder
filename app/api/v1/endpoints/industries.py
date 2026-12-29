"""Industry intelligence, growth trends, forecast, and turning-point endpoints."""

from __future__ import annotations

from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.database.models import (
    EmploymentObservation,
    Forecast,
    Industry,
    IndustryAnalysis,
    IndustryTurningPoint,
    Location,
    ModelRun,
)
from app.database.session import get_db

router = APIRouter(prefix="/industries", tags=["Industries"])


@router.get("")
def list_industries(db: Session = Depends(get_db)):
    industries = db.scalars(select(Industry).order_by(Industry.name)).all()
    items = []
    for ind in industries:
        analysis = db.scalar(
            select(IndustryAnalysis)
            .where(IndustryAnalysis.industry_id == ind.id)
            .order_by(desc(IndustryAnalysis.updated_at))
        )
        tp_count = len(
            db.scalars(select(IndustryTurningPoint.id).where(IndustryTurningPoint.industry_id == ind.id)).all()
        )
        items.append(
            {
                "id": ind.id,
                "code": ind.code,
                "name": ind.name,
                "sector_group": ind.sector_group,
                "taxonomy_system": ind.taxonomy_system,
                "taxonomy_mappings": ind.taxonomy_mappings,
                "description": ind.description,
                "classification": analysis.classification if analysis else "insufficient_evidence",
                "yoy_growth_pct": analysis.yoy_growth_pct if analysis else None,
                "mom_growth_pct": analysis.mom_growth_pct if analysis else None,
                "cagr_pct": analysis.cagr_pct if analysis else None,
                "rolling_growth_pct": analysis.rolling_growth_pct if analysis else None,
                "acceleration": analysis.acceleration if analysis else None,
                "volatility": analysis.volatility if analysis else None,
                "forecast_cagr_pct": analysis.forecast_cagr_pct if analysis else None,
                "uncertainty_level": analysis.uncertainty_level if analysis else "high",
                "summary": analysis.summary if analysis else "No analysis computed yet.",
                "turning_points_count": tp_count,
                "is_synthetic": analysis.is_synthetic if analysis else False,
            }
        )
    return {"items": items, "total": len(items)}


@router.get("/{industry_id}/trends")
def get_industry_trends(
    industry_id: int,
    location_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    ind = db.get(Industry, industry_id)
    if not ind:
        raise HTTPException(status_code=404, detail="Industry not found.")

    stmt = select(EmploymentObservation).where(EmploymentObservation.industry_id == industry_id)
    if location_id:
        stmt = stmt.where(EmploymentObservation.location_id == location_id)
    obs = db.scalars(stmt.order_by(EmploymentObservation.observation_period)).all()
    if not obs:
        return {"industry": ind.name, "history": [], "available_locations": []}

    loc_map = {loc.id: loc.name for loc in db.scalars(select(Location)).all()}
    avail_locs = sorted({(o.location_id, loc_map.get(o.location_id, "")) for o in obs})
    sel_loc = location_id or obs[0].location_id
    sel_meas = obs[0].measurement_type

    agg: dict[str, float] = defaultdict(float)
    is_synth = False
    for o in obs:
        if o.location_id == sel_loc and o.measurement_type == sel_meas:
            agg[str(o.observation_period)] += o.measurement_value
            if o.is_synthetic:
                is_synth = True

    analysis = db.scalar(
        select(IndustryAnalysis).where(
            IndustryAnalysis.industry_id == industry_id,
            IndustryAnalysis.location_id == sel_loc,
        )
    )

    return {
        "industry_id": ind.id,
        "industry": ind.name,
        "location_id": sel_loc,
        "location_name": loc_map.get(sel_loc),
        "measurement_type": sel_meas,
        "measurement_unit": obs[0].measurement_unit,
        "is_synthetic": is_synth,
        "available_locations": [{"id": lid, "name": lname} for lid, lname in avail_locs],
        "analysis": {
            "classification": analysis.classification if analysis else "insufficient_evidence",
            "yoy_growth_pct": analysis.yoy_growth_pct if analysis else None,
            "cagr_pct": analysis.cagr_pct if analysis else None,
            "acceleration": analysis.acceleration if analysis else None,
            "volatility": analysis.volatility if analysis else None,
            "forecast_cagr_pct": analysis.forecast_cagr_pct if analysis else None,
            "uncertainty_level": analysis.uncertainty_level if analysis else "high",
            "summary": analysis.summary if analysis else None,
        },
        "history": [{"date": d, "value": round(v, 2)} for d, v in sorted(agg.items())],
    }


@router.get("/{industry_id}/forecast")
def get_industry_forecast(
    industry_id: int,
    location_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    ind = db.get(Industry, industry_id)
    if not ind:
        raise HTTPException(status_code=404, detail="Industry not found.")

    stmt = select(Forecast).where(Forecast.industry_id == industry_id)
    if location_id:
        stmt = stmt.where(Forecast.location_id == location_id)
    fcs = db.scalars(stmt.order_by(Forecast.forecast_date)).all()
    if not fcs:
        return {"industry_id": ind.id, "industry": ind.name, "forecast": [], "status": "insufficient_data"}

    sel_loc = location_id or fcs[0].location_id
    filtered = [f for f in fcs if f.location_id == sel_loc]
    mr = db.get(ModelRun, filtered[0].model_run_id)
    return {
        "status": "ok",
        "industry_id": ind.id,
        "industry": ind.name,
        "location_id": sel_loc,
        "model_name": mr.model_name if mr else None,
        "interval_coverage": filtered[0].interval_coverage,
        "is_synthetic": any(f.is_synthetic for f in filtered),
        "forecast": [
            {
                "date": str(f.forecast_date),
                "predicted": round(f.predicted_value, 2),
                "lower": round(f.lower_bound, 2),
                "upper": round(f.upper_bound, 2),
            }
            for f in filtered
        ],
    }


@router.get("/{industry_id}/turning-points")
def get_industry_turning_points(
    industry_id: int,
    location_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    ind = db.get(Industry, industry_id)
    if not ind:
        raise HTTPException(status_code=404, detail="Industry not found.")

    stmt = select(IndustryTurningPoint).where(IndustryTurningPoint.industry_id == industry_id)
    if location_id:
        stmt = stmt.where(IndustryTurningPoint.location_id == location_id)
    tps = db.scalars(stmt.order_by(IndustryTurningPoint.estimated_date)).all()

    return {
        "industry_id": ind.id,
        "industry": ind.name,
        "items": [
            {
                "id": tp.id,
                "point_type": tp.point_type,
                "direction": tp.direction,
                "estimated_date": str(tp.estimated_date),
                "window_start": str(tp.window_start) if tp.window_start else None,
                "window_end": str(tp.window_end) if tp.window_end else None,
                "confidence_score": tp.confidence_score,
                "method": tp.method,
                "evidence_summary": tp.evidence_summary,
                "is_synthetic": tp.is_synthetic,
            }
            for tp in tps
        ],
    }
