"""Career recommendation endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.dependencies import get_optional_user
from app.database.models import (
    CareerRecommendation,
    EmploymentObservation,
    Forecast,
    Industry,
    Location,
    Occupation,
    User,
)
from app.database.session import get_db
from app.schemas.api_schemas import RecommendationRequest
from ml.recommendations.engine import recommend_careers

router = APIRouter(prefix="/recommendations", tags=["Recommendations"])


@router.post("")
def create_recommendation(
    payload: RecommendationRequest,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    occs = db.scalars(select(Occupation)).all()
    ind_map = {i.id: i.name for i in db.scalars(select(Industry)).all()}
    loc_map = {loc.id: loc.name for loc in db.scalars(select(Location)).all()}

    occ_dicts = []
    for occ in occs:
        obs_rows = db.scalars(
            select(EmploymentObservation)
            .where(EmploymentObservation.occupation_id == occ.id)
            .order_by(desc(EmploymentObservation.observation_period))
        ).all()
        top_locs = list({loc_map.get(o.location_id, "") for o in obs_rows[:20] if o.location_id in loc_map})
        growth_pct = None
        is_synth = False
        if obs_rows:
            latest = obs_rows[0]
            fcs = db.scalars(
                select(Forecast)
                .where(
                    Forecast.occupation_id == occ.id,
                    Forecast.location_id == latest.location_id,
                    Forecast.measurement_type == latest.measurement_type,
                )
                .order_by(Forecast.forecast_date)
            ).all()
            if fcs and latest.measurement_value > 1e-6:
                growth_pct = (fcs[-1].predicted_value - latest.measurement_value) / latest.measurement_value * 100.0
                is_synth = fcs[-1].is_synthetic

        occ_dicts.append(
            {
                "id": occ.id,
                "code": occ.code,
                "title": occ.title,
                "industry_name": ind_map.get(occ.industry_id) if occ.industry_id else None,
                "experience_level": occ.experience_level,
                "education_requirement": occ.education_requirement,
                "interest_tags": occ.interest_tags,
                "core_skills": occ.core_skills,
                "top_locations": top_locs,
                "forecast_growth_pct": growth_pct,
                "outlook_is_synthetic": is_synth,
                "evidence_source": "Stored forecast registry (synthetic demo)" if is_synth else "Stored taxonomy & forecast registry",
            }
        )

    rec_output = recommend_careers(
        occupations=occ_dicts,
        user_skills=payload.skills,
        user_interests=payload.interests,
        experience_level=payload.experience_level,
        preferred_location=payload.preferred_location,
        preferred_industry=payload.preferred_industry,
        weights=payload.weights,
        top_k=payload.top_k,
    )

    entity = CareerRecommendation(
        user_id=user.id if user else None,
        input_payload=payload.model_dump(),
        weights_used=rec_output["weights_used"],
        results=rec_output["results"],
        outlook_disclosure=rec_output["outlook_disclosure"],
    )
    db.add(entity)
    db.commit()
    db.refresh(entity)

    return {
        "id": entity.id,
        "weights_used": entity.weights_used,
        "outlook_disclosure": entity.outlook_disclosure,
        "results": entity.results,
        "created_at": entity.created_at.isoformat(),
    }


@router.get("/{recommendation_id}")
def get_recommendation(recommendation_id: int, db: Session = Depends(get_db)):
    entity = db.get(CareerRecommendation, recommendation_id)
    if not entity:
        raise HTTPException(status_code=404, detail="Recommendation not found.")
    return {
        "id": entity.id,
        "input_payload": entity.input_payload,
        "weights_used": entity.weights_used,
        "outlook_disclosure": entity.outlook_disclosure,
        "results": entity.results,
        "created_at": entity.created_at.isoformat(),
    }
