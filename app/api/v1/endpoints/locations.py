"""Geographic employment analysis and cross-country comparison endpoints."""

from __future__ import annotations

from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.database.models import (
    DataSource,
    EmploymentObservation,
    Industry,
    Location,
    Occupation,
)
from app.database.session import get_db

router = APIRouter(prefix="/locations", tags=["Locations"])


@router.get("")
def list_locations(
    level: str | None = Query(default=None),
    country_code: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    stmt = select(Location)
    if level:
        stmt = stmt.where(Location.level == level)
    if country_code:
        stmt = stmt.where(Location.country_code == country_code.upper())
    locs = db.scalars(stmt.order_by(Location.level, Location.name)).all()
    items = []
    for loc in locs:
        latest_post = db.scalar(
            select(EmploymentObservation)
            .where(
                EmploymentObservation.location_id == loc.id,
                EmploymentObservation.measurement_type == "job_posting_count",
            )
            .order_by(desc(EmploymentObservation.observation_period))
        )
        latest_unemp = db.scalar(
            select(EmploymentObservation)
            .where(
                EmploymentObservation.location_id == loc.id,
                EmploymentObservation.measurement_type == "unemployment_rate",
                EmploymentObservation.is_synthetic.is_(False),
            )
            .order_by(desc(EmploymentObservation.observation_period))
        )
        est_unemp = db.scalar(
            select(EmploymentObservation)
            .where(
                EmploymentObservation.location_id == loc.id,
                EmploymentObservation.measurement_type == "unemployment_rate",
                EmploymentObservation.is_synthetic.is_(True),
            )
            .order_by(desc(EmploymentObservation.observation_period))
        )
        display_unemp = est_unemp if (est_unemp and (not latest_unemp or est_unemp.observation_period > latest_unemp.observation_period)) else latest_unemp
        items.append(
            {
                "id": loc.id,
                "code": loc.code,
                "name": loc.name,
                "level": loc.level,
                "country_code": loc.country_code,
                "country_name": loc.country_name,
                "state_region": loc.state_region,
                "latitude": loc.latitude,
                "longitude": loc.longitude,
                "has_posting_data": latest_post is not None,
                "has_macro_data": display_unemp is not None,
                "latest_unemployment_rate": round(display_unemp.measurement_value, 2) if display_unemp else None,
                "latest_unemployment_period": str(display_unemp.observation_period) if display_unemp else None,
                "latest_real_unemployment_period": str(latest_unemp.observation_period) if latest_unemp else None,
                "latest_real_unemployment_rate": round(latest_unemp.measurement_value, 2) if latest_unemp else None,
                "unemployment_is_synthetic": display_unemp.is_synthetic if display_unemp else False,
                "unemployment_status": "Estimated/Forecast" if (display_unemp and display_unemp.is_synthetic) else "Actual (World Bank)",
            }
        )
    return {"items": items, "total": len(items)}


@router.get("/compare")
def compare_locations(
    codes: str = Query(default="IND,USA,GBR,CAN,DEU,AUS,JPN,BRA,SGP,FRA"),
    measurement_type: str = Query(default="unemployment_rate"),
    db: Session = Depends(get_db),
):
    code_list = [c.strip().upper() for c in codes.split(",") if c.strip()][:12]
    locs = db.scalars(select(Location).where(Location.code.in_(code_list))).all()
    src_map = {s.id: s.name for s in db.scalars(select(DataSource)).all()}

    series = []
    warnings = [
        "Cross-country comparisons are restricted to a single measurement_type. "
        "Note population scale differences and differing observation periods when interpreting results."
    ]
    any_estimated = False
    periods_seen: set[str] = set()
    for loc in locs:
        obs = db.scalars(
            select(EmploymentObservation)
            .where(
                EmploymentObservation.location_id == loc.id,
                EmploymentObservation.measurement_type == measurement_type,
            )
            .order_by(EmploymentObservation.observation_period, EmploymentObservation.is_synthetic)
        ).all()
        if not obs:
            continue

        # If both official real and estimated exist for the same year, keep official real ONLY
        by_period: dict[object, EmploymentObservation] = {}
        for o in obs:
            prev = by_period.get(o.observation_period)
            if prev is None or (prev.is_synthetic and not o.is_synthetic):
                by_period[o.observation_period] = o
        deduped = [by_period[p] for p in sorted(by_period.keys())]

        real_pts = [o for o in deduped if not o.is_synthetic]
        est_pts = [o for o in deduped if o.is_synthetic]
        if est_pts:
            any_estimated = True
        periods_seen.add(f"{deduped[0].observation_period}..{deduped[-1].observation_period}")
        series.append(
            {
                "location_id": loc.id,
                "code": loc.code,
                "name": loc.name,
                "level": loc.level,
                "measurement_unit": deduped[0].measurement_unit,
                "source_name": src_map.get(real_pts[0].source_id if real_pts else deduped[0].source_id),
                "is_synthetic": len(real_pts) == 0,
                "has_estimated_points": len(est_pts) > 0,
                "latest_real_period": str(real_pts[-1].observation_period) if real_pts else None,
                "latest_value": round(deduped[-1].measurement_value, 2),
                "latest_period": str(deduped[-1].observation_period),
                "points": [
                    {
                        "date": str(o.observation_period),
                        "value": round(o.measurement_value, 2),
                        "is_synthetic": o.is_synthetic,
                        "data_status": "Forecast/Estimated" if o.is_synthetic else "Actual",
                    }
                    for o in deduped
                ],
            }
        )
    if any_estimated:
        warnings.append(
            "Solid lines show actual official World Bank data (2000-2025). Dashed segments/diamonds "
            "show Forecast/Estimated 2026 values from a separate dataset (never official World Bank data)."
        )
    if len(periods_seen) > 1:
        warnings.append("Selected locations have different historical observation spans.")

    return {
        "measurement_type": measurement_type,
        "series": series,
        "warnings": warnings,
    }


@router.get("/{location_id}/employment")
def location_employment(location_id: int, db: Session = Depends(get_db)):
    loc = db.get(Location, location_id)
    if not loc:
        raise HTTPException(status_code=404, detail="Location not found.")

    obs = db.scalars(
        select(EmploymentObservation)
        .where(EmploymentObservation.location_id == location_id)
        .order_by(EmploymentObservation.observation_period)
    ).all()
    occ_map = {o.id: o.title for o in db.scalars(select(Occupation)).all()}
    ind_map = {i.id: i.name for i in db.scalars(select(Industry)).all()}

    occ_totals: dict[str, float] = defaultdict(float)
    ind_totals: dict[str, float] = defaultdict(float)
    macro_latest: dict[str, dict] = {}
    is_synth = False

    for o in obs:
        if o.is_synthetic:
            is_synth = True
        if o.measurement_type == "job_posting_count":
            if o.occupation_id and o.occupation_id in occ_map:
                occ_totals[occ_map[o.occupation_id]] += o.measurement_value
            if o.industry_id and o.industry_id in ind_map:
                ind_totals[ind_map[o.industry_id]] += o.measurement_value
        else:
            macro_latest[o.measurement_type] = {
                "value": round(o.measurement_value, 2),
                "unit": o.measurement_unit,
                "period": str(o.observation_period),
                "is_synthetic": o.is_synthetic,
            }

    return {
        "location": {"id": loc.id, "code": loc.code, "name": loc.name, "level": loc.level, "country_name": loc.country_name},
        "is_synthetic": is_synth,
        "top_occupations": [
            {"occupation": k, "total_postings": round(v, 0)}
            for k, v in sorted(occ_totals.items(), key=lambda x: x[1], reverse=True)[:8]
        ],
        "industry_concentration": [
            {"industry": k, "total_postings": round(v, 0)}
            for k, v in sorted(ind_totals.items(), key=lambda x: x[1], reverse=True)[:8]
        ],
        "macro_indicators": macro_latest,
    }
