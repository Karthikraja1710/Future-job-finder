"""Skill intelligence, trending skills, co-occurrence, history, and forecast endpoints."""

from __future__ import annotations

from collections import defaultdict

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import (
    Forecast,
    JobPosting,
    JobPostingSkill,
    ModelRun,
    Occupation,
    Skill,
    SkillObservation,
)
from app.database.session import get_db
from ml.nlp.skill_extraction import compute_skill_cooccurrence

router = APIRouter(prefix="/skills", tags=["Skills"])


@router.get("")
def list_skills(
    search: str | None = Query(default=None),
    category: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    stmt = select(Skill)
    if category:
        stmt = stmt.where(Skill.category == category)
    rows = db.scalars(stmt.order_by(Skill.name)).all()
    if search:
        q = search.strip().lower()
        rows = [s for s in rows if q in s.name.lower() or q in s.category.lower()]

    obs_by_skill: dict[int, list[SkillObservation]] = defaultdict(list)
    for so in db.scalars(select(SkillObservation)).all():
        obs_by_skill[so.skill_id].append(so)

    fc_skill_ids = set(db.scalars(select(Forecast.skill_id).where(Forecast.skill_id.is_not(None))).all())
    categories = sorted({s.category for s in db.scalars(select(Skill)).all()})

    items = []
    for s in rows:
        obs_list = sorted(obs_by_skill.get(s.id, []), key=lambda r: r.observation_period)
        latest_share = round(obs_list[-1].demand_share * 100.0, 2) if obs_list else None
        first_share = round(obs_list[0].demand_share * 100.0, 2) if obs_list else None
        delta = round(latest_share - first_share, 2) if latest_share is not None and first_share is not None else None
        items.append(
            {
                "id": s.id,
                "code": s.code,
                "name": s.name,
                "category": s.category,
                "latest_demand_share_pct": latest_share,
                "growth_change_pp": delta,
                "has_forecast": s.id in fc_skill_ids,
                "is_synthetic": any(o.is_synthetic for o in obs_list),
            }
        )
    return {"items": items, "total": len(items), "categories": categories}


@router.get("/trending")
def trending_skills(limit: int = Query(default=15, ge=3, le=40), db: Session = Depends(get_db)):
    skills = {s.id: s for s in db.scalars(select(Skill)).all()}
    obs_by_skill: dict[int, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    synth_flags: dict[int, bool] = {}
    for so in db.scalars(select(SkillObservation)).all():
        obs_by_skill[so.skill_id][str(so.observation_period)].append(so.demand_share * 100.0)
        synth_flags[so.skill_id] = synth_flags.get(so.skill_id, False) or so.is_synthetic

    ranked = []
    for sid, p_map in obs_by_skill.items():
        if sid not in skills or len(p_map) < 2:
            continue
        periods = sorted(p_map.keys())
        early = float(np.mean([np.mean(p_map[p]) for p in periods[: min(6, len(periods) // 2)]]))
        late = float(np.mean([np.mean(p_map[p]) for p in periods[-min(6, len(periods) // 2) :]]))
        growth_pp = late - early
        rel_growth = ((late - early) / early * 100.0) if early > 0.1 else None
        ranked.append(
            {
                "skill_id": sid,
                "name": skills[sid].name,
                "category": skills[sid].category,
                "early_share_pct": round(early, 2),
                "latest_share_pct": round(late, 2),
                "change_pp": round(growth_pp, 2),
                "relative_growth_pct": round(rel_growth, 1) if rel_growth is not None else None,
                "trend_label": "emerging" if growth_pp >= 3.0 else ("growing" if growth_pp >= 0.8 else ("declining" if growth_pp <= -1.0 else "stable")),
                "is_synthetic": synth_flags.get(sid, False),
            }
        )

    ranked.sort(key=lambda r: r["change_pp"], reverse=True)

    # Co-occurrence matrix from extracted job posting skills
    jps = db.scalars(select(JobPostingSkill)).all()
    by_posting: dict[int, list[str]] = defaultdict(list)
    for row in jps:
        if row.skill_id in skills:
            by_posting[row.job_posting_id].append(skills[row.skill_id].name)
    cooc = compute_skill_cooccurrence(list(by_posting.values()), top_n=10)

    # Occupation-specific skill counts
    posting_occ = {p.id: p.occupation_id for p in db.scalars(select(JobPosting)).all()}
    occ_map = {o.id: o.title for o in db.scalars(select(Occupation)).all()}
    occ_skill_counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for row in jps:
        oid = posting_occ.get(row.job_posting_id)
        if oid in occ_map and row.skill_id in skills:
            occ_skill_counts[occ_map[oid]][skills[row.skill_id].name] += 1

    occ_skills_top = [
        {
            "occupation": occ_name,
            "top_skills": [k for k, _ in sorted(s_dict.items(), key=lambda x: x[1], reverse=True)[:6]],
        }
        for occ_name, s_dict in sorted(occ_skill_counts.items())
    ]

    return {
        "trending": ranked[:limit],
        "declining": list(reversed(ranked[-5:])) if ranked else [],
        "cooccurrence": cooc,
        "occupation_skills": occ_skills_top,
    }


@router.get("/{skill_id}/history")
def skill_history(skill_id: int, db: Session = Depends(get_db)):
    skill = db.get(Skill, skill_id)
    if not skill:
        raise HTTPException(status_code=404, detail="Skill not found.")
    obs = db.scalars(
        select(SkillObservation)
        .where(SkillObservation.skill_id == skill_id)
        .order_by(SkillObservation.observation_period)
    ).all()
    by_period: dict[str, list[float]] = defaultdict(list)
    counts: dict[str, int] = defaultdict(int)
    is_synth = False
    for o in obs:
        by_period[str(o.observation_period)].append(o.demand_share * 100.0)
        counts[str(o.observation_period)] += o.posting_count
        if o.is_synthetic:
            is_synth = True

    return {
        "skill_id": skill.id,
        "name": skill.name,
        "category": skill.category,
        "measurement_type": "skill_demand_share",
        "measurement_unit": "percent_of_postings",
        "is_synthetic": is_synth,
        "items": [
            {
                "date": d,
                "demand_share_pct": round(float(np.mean(vals)), 2),
                "posting_count": counts[d],
            }
            for d, vals in sorted(by_period.items())
        ],
    }


@router.get("/{skill_id}/forecast")
def skill_forecast(skill_id: int, db: Session = Depends(get_db)):
    skill = db.get(Skill, skill_id)
    if not skill:
        raise HTTPException(status_code=404, detail="Skill not found.")
    fcs = db.scalars(
        select(Forecast)
        .where(Forecast.skill_id == skill_id)
        .order_by(Forecast.forecast_date)
    ).all()
    if not fcs:
        return {
            "status": "insufficient_data",
            "skill_id": skill.id,
            "name": skill.name,
            "message": "Insufficient historical skill observations to produce a supported forecast.",
            "forecast": [],
        }
    mr = db.get(ModelRun, fcs[0].model_run_id)
    return {
        "status": "ok",
        "skill_id": skill.id,
        "name": skill.name,
        "model_name": mr.model_name if mr else None,
        "interval_coverage": fcs[0].interval_coverage,
        "is_synthetic": any(f.is_synthetic for f in fcs),
        "forecast": [
            {
                "date": str(f.forecast_date),
                "predicted": round(f.predicted_value, 2),
                "lower": round(f.lower_bound, 2),
                "upper": round(f.upper_bound, 2),
            }
            for f in fcs
        ],
    }
