"""Validated read-only database evidence retrieval for the conversational AI assistant."""

from __future__ import annotations

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.database.models import (
    DataSource,
    EmploymentObservation,
    Forecast,
    Industry,
    IndustryAnalysis,
    IndustryTurningPoint,
    Location,
    ModelMetric,
    ModelRun,
    Occupation,
    Skill,
    SkillObservation,
)
from chatbot.entity_extraction import extract_entities
from chatbot.evidence import EvidenceBundle


def _occ_growth_rows(db: Session, occupation_ids: list[int] | None = None, limit: int = 8) -> list[dict]:
    occs = db.scalars(
        select(Occupation).where(Occupation.id.in_(occupation_ids)) if occupation_ids else select(Occupation)
    ).all()
    rows = []
    for occ in occs:
        latest_obs = db.scalar(
            select(EmploymentObservation)
            .where(EmploymentObservation.occupation_id == occ.id)
            .order_by(desc(EmploymentObservation.observation_period))
        )
        fcs = db.scalars(
            select(Forecast)
            .where(Forecast.occupation_id == occ.id)
            .order_by(Forecast.forecast_date)
        ).all()
        if not latest_obs or not fcs:
            continue
        # Match location of latest observation
        loc_fcs = [f for f in fcs if f.location_id == latest_obs.location_id and f.measurement_type == latest_obs.measurement_type]
        if not loc_fcs:
            continue
        end_fc = loc_fcs[-1]
        base_val = latest_obs.measurement_value
        growth_pct = ((end_fc.predicted_value - base_val) / base_val * 100.0) if base_val > 1e-6 else None
        mr = db.get(ModelRun, end_fc.model_run_id)
        val_metric = db.scalar(
            select(ModelMetric).where(ModelMetric.model_run_id == end_fc.model_run_id, ModelMetric.split == "validation")
        )
        rows.append(
            {
                "occupation": occ.title,
                "measurement_type": latest_obs.measurement_type,
                "last_observed_date": str(latest_obs.observation_period),
                "last_observed_value": round(base_val, 2),
                "forecast_end_date": str(end_fc.forecast_date),
                "forecast_value": round(end_fc.predicted_value, 2),
                "lower_bound": round(end_fc.lower_bound, 2),
                "upper_bound": round(end_fc.upper_bound, 2),
                "interval_coverage": end_fc.interval_coverage,
                "growth_pct": round(growth_pct, 1) if growth_pct is not None else None,
                "model_name": mr.model_name if mr else "unknown",
                "val_rmse": round(val_metric.rmse, 2) if val_metric and val_metric.rmse is not None else None,
                "is_synthetic": end_fc.is_synthetic,
            }
        )
    rows.sort(key=lambda r: r["growth_pct"] if r["growth_pct"] is not None else -999.0, reverse=True)
    return rows[:limit]


def retrieve_evidence(db: Session, intent: str, question: str) -> EvidenceBundle:
    """Retrieve strictly parameterized, read-only database evidence matching intent & entities."""
    entities = extract_entities(db, question)
    bundle = EvidenceBundle(intent=intent)

    if intent == "data_sources":
        sources = db.scalars(select(DataSource)).all()
        for src in sources:
            bundle.facts.append(
                {
                    "name": src.name,
                    "code": src.code,
                    "license": src.license or "Unspecified",
                    "coverage": src.geographic_coverage or "Global",
                    "is_synthetic": src.is_synthetic,
                    "limitations": src.limitations or "",
                }
            )
            bundle.citations.append(
                {"source": src.name, "url": src.source_url, "is_synthetic": src.is_synthetic}
            )
        bundle.has_synthetic_data = any(s.is_synthetic for s in sources)
        bundle.links.append({"label": "Data Sources & Methodology", "href": "/sources"})
        return bundle

    if intent == "industry_turning_points":
        tps = db.scalars(
            select(IndustryTurningPoint).order_by(desc(IndustryTurningPoint.confidence_score)).limit(8)
        ).all()
        ind_map = {i.id: i.name for i in db.scalars(select(Industry)).all()}
        for tp in tps:
            bundle.facts.append(
                {
                    "industry": ind_map.get(tp.industry_id, f"Industry #{tp.industry_id}"),
                    "direction": tp.direction,
                    "point_type": tp.point_type,
                    "estimated_date": str(tp.estimated_date),
                    "window": f"{tp.window_start} to {tp.window_end}" if tp.window_start and tp.window_end else None,
                    "confidence": tp.confidence_score,
                    "method": tp.method,
                    "evidence": tp.evidence_summary,
                    "is_synthetic": tp.is_synthetic,
                }
            )
            if tp.is_synthetic:
                bundle.has_synthetic_data = True
        bundle.citations.append({"source": "Industry Turning-Point Analysis (Savitzky-Golay slope reversal)", "is_synthetic": bundle.has_synthetic_data})
        bundle.links.append({"label": "Industry Intelligence", "href": "/industries"})
        return bundle

    if intent == "industry_outlook":
        analyses = db.scalars(select(IndustryAnalysis)).all()
        ind_map = {i.id: i.name for i in db.scalars(select(Industry)).all()}
        seen: set[int] = set()
        for a in sorted(analyses, key=lambda x: x.cagr_pct or -999, reverse=True):
            if a.industry_id in seen:
                continue
            seen.add(a.industry_id)
            bundle.facts.append(
                {
                    "industry": ind_map.get(a.industry_id, f"Industry #{a.industry_id}"),
                    "classification": a.classification,
                    "yoy_growth_pct": a.yoy_growth_pct,
                    "cagr_pct": a.cagr_pct,
                    "forecast_cagr_pct": a.forecast_cagr_pct,
                    "uncertainty_level": a.uncertainty_level,
                    "period": f"{a.analysis_start} to {a.analysis_end}",
                    "is_synthetic": a.is_synthetic,
                }
            )
            if a.is_synthetic:
                bundle.has_synthetic_data = True
        bundle.citations.append({"source": "Industry Growth Registry", "is_synthetic": bundle.has_synthetic_data})
        bundle.links.append({"label": "Industry Intelligence", "href": "/industries"})
        return bundle

    if intent == "skill_demand":
        skills = db.scalars(select(Skill)).all()
        sk_map = {s.id: s for s in skills}
        obs = db.scalars(select(SkillObservation)).all()
        if obs:
            by_skill: dict[int, list[SkillObservation]] = {}
            for o in obs:
                by_skill.setdefault(o.skill_id, []).append(o)
            ranked = []
            for sid, items in by_skill.items():
                items_sorted = sorted(items, key=lambda r: r.observation_period)
                latest_share = items_sorted[-1].demand_share * 100.0
                first_share = items_sorted[0].demand_share * 100.0
                delta = latest_share - first_share
                sk = sk_map.get(sid)
                if not sk:
                    continue
                ranked.append(
                    {
                        "skill": sk.name,
                        "category": sk.category,
                        "latest_demand_share_pct": round(latest_share, 2),
                        "change_pp": round(delta, 2),
                        "latest_period": str(items_sorted[-1].observation_period),
                        "is_synthetic": items_sorted[-1].is_synthetic,
                    }
                )
                if items_sorted[-1].is_synthetic:
                    bundle.has_synthetic_data = True
            ranked.sort(key=lambda r: r["latest_demand_share_pct"], reverse=True)
            bundle.facts = ranked[:10]
            bundle.chart_payload = {
                "type": "bar",
                "title": "Top Skills by Latest Normalized Demand Share (%)",
                "x": [r["skill"] for r in bundle.facts[:8]],
                "y": [r["latest_demand_share_pct"] for r in bundle.facts[:8]],
                "y_label": "Demand Share (%)",
            }
        # If user mentioned an occupation, append its core skills
        if entities["occupations"]:
            occ = entities["occupations"][0]
            bundle.facts.insert(
                0,
                {
                    "occupation_core_skills": occ.title,
                    "skills": occ.core_skills,
                    "is_synthetic": False,
                },
            )
        bundle.citations.append({"source": "Skill Extraction & Demand Share Registry", "is_synthetic": bundle.has_synthetic_data})
        bundle.links.append({"label": "Skill Intelligence", "href": "/skills"})
        bundle.links.append({"label": "Career Recommendation", "href": "/recommendations"})
        return bundle

    if intent == "location_compare":
        locs = db.scalars(select(Location).where(Location.code.in_(["IND", "USA", "GBR", "DEU", "JPN"]))).all()
        for loc in locs:
            obs = db.scalar(
                select(EmploymentObservation)
                .where(
                    EmploymentObservation.location_id == loc.id,
                    EmploymentObservation.measurement_type == "unemployment_rate",
                )
                .order_by(desc(EmploymentObservation.observation_period))
            )
            if obs:
                bundle.facts.append(
                    {
                        "location": loc.name,
                        "code": loc.code,
                        "measurement_type": obs.measurement_type,
                        "value": round(obs.measurement_value, 2),
                        "unit": obs.measurement_unit,
                        "period": str(obs.observation_period),
                        "is_synthetic": obs.is_synthetic,
                    }
                )
                if obs.is_synthetic:
                    bundle.has_synthetic_data = True
        if bundle.facts:
            bundle.chart_payload = {
                "type": "bar",
                "title": "Latest Unemployment Rate Comparison (%)",
                "x": [f["location"] for f in bundle.facts],
                "y": [f["value"] for f in bundle.facts],
                "y_label": "% of Labor Force",
            }
        bundle.citations.append({"source": "World Bank Open Data API v2 (ILO Modeled Estimates)", "is_synthetic": bundle.has_synthetic_data})
        bundle.links.append({"label": "Geographic Intelligence", "href": "/geography"})
        return bundle

    if intent == "model_metrics":
        selected_runs = db.scalars(
            select(ModelRun).where(ModelRun.is_selected.is_(True)).limit(8)
        ).all()
        for mr in selected_runs:
            val_m = db.scalar(
                select(ModelMetric).where(ModelMetric.model_run_id == mr.id, ModelMetric.split == "validation")
            )
            test_m = db.scalar(
                select(ModelMetric).where(ModelMetric.model_run_id == mr.id, ModelMetric.split == "test")
            )
            bundle.facts.append(
                {
                    "model_name": mr.model_name,
                    "family": mr.model_family,
                    "target": f"{mr.target_type} #{mr.target_id}",
                    "val_rmse": val_m.rmse if val_m else None,
                    "test_rmse": test_m.rmse if test_m else None,
                    "smape": val_m.smape if val_m else None,
                    "interval_coverage": test_m.interval_coverage if test_m else None,
                    "train_period": f"{mr.train_start} to {mr.train_end}",
                    "is_synthetic": mr.is_synthetic,
                }
            )
            if mr.is_synthetic:
                bundle.has_synthetic_data = True
        bundle.citations.append({"source": "Model Evaluation Registry", "is_synthetic": bundle.has_synthetic_data})
        bundle.links.append({"label": "Model Performance", "href": "/models"})
        return bundle

    # Default: occupation_forecast / occupation_compare / general_overview
    occ_ids = [o.id for o in entities["occupations"]] if entities["occupations"] else None
    rows = _occ_growth_rows(db, occupation_ids=occ_ids, limit=6)
    bundle.facts = rows
    bundle.has_synthetic_data = any(r.get("is_synthetic") for r in rows)
    if rows:
        bundle.chart_payload = {
            "type": "bar",
            "title": "Projected Occupation Demand Change (%)",
            "x": [r["occupation"] for r in rows],
            "y": [r["growth_pct"] or 0 for r in rows],
            "y_label": "Projected Change (%)",
        }
    bundle.citations.append({"source": "Stored Occupation Forecasts & Model Registry", "is_synthetic": bundle.has_synthetic_data})
    bundle.links.append({"label": "Job Demand Forecasts", "href": "/forecasts"})
    return bundle
