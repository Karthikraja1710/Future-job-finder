"""Hybrid content-based career recommendation engine with heuristic weights."""

from __future__ import annotations

import math
from typing import Any

from ml.nlp.skill_taxonomy import normalize_skill_name

DEFAULT_WEIGHTS: dict[str, float] = {
    "skill_compatibility": 0.40,
    "interest_compatibility": 0.20,
    "employment_outlook": 0.20,
    "experience_alignment": 0.10,
    "location_preference": 0.10,
}

_EXP_ORDER = {"entry": 1, "junior": 1, "mid": 2, "intermediate": 2, "senior": 3, "lead": 4}


def _cosine_similarity(vec_a: set[str], vec_b: set[str]) -> float:
    if not vec_a or not vec_b:
        return 0.0
    overlap = len(vec_a & vec_b)
    return overlap / math.sqrt(len(vec_a) * len(vec_b))


def _experience_score(user_exp: str | None, occ_exp: str | None) -> float:
    if not user_exp:
        return 0.7
    u = _EXP_ORDER.get(user_exp.strip().lower(), 2)
    o = _EXP_ORDER.get((occ_exp or "mid").strip().lower(), 2)
    diff = abs(u - o)
    return {0: 1.0, 1: 0.72, 2: 0.42}.get(diff, 0.25)


def _outlook_score(growth_pct: float | None) -> float:
    if growth_pct is None:
        return 0.5  # neutral when forecast is unavailable
    # Map [-15%, +35%] growth linearly to [0, 1]
    return max(0.0, min(1.0, (growth_pct + 15.0) / 50.0))


def recommend_careers(
    occupations: list[dict[str, Any]],
    user_skills: list[str],
    user_interests: list[str] | None = None,
    experience_level: str | None = None,
    preferred_location: str | None = None,
    preferred_industry: str | None = None,
    weights: dict[str, float] | None = None,
    top_k: int = 8,
) -> dict[str, Any]:
    """Rank occupations using explainable heuristic compatibility scores — never job probabilities."""
    w = {**DEFAULT_WEIGHTS, **(weights or {})}
    total_w = sum(w.values()) or 1.0
    w = {k: round(v / total_w, 4) for k, v in w.items()}

    norm_user_skills = {normalize_skill_name(s).lower(): normalize_skill_name(s) for s in user_skills if s.strip()}
    user_skill_keys = set(norm_user_skills.keys())
    user_interest_keys = {i.strip().lower() for i in (user_interests or []) if i.strip()}
    pref_loc = (preferred_location or "").strip().lower()
    pref_ind = (preferred_industry or "").strip().lower()

    any_outlook_missing = False
    scored: list[dict[str, Any]] = []

    for occ in occupations:
        occ_skills_map = {normalize_skill_name(s).lower(): normalize_skill_name(s) for s in occ.get("core_skills", [])}
        occ_skill_keys = set(occ_skills_map.keys())
        occ_interests = {t.strip().lower() for t in occ.get("interest_tags", [])}

        # Skill compatibility combines cosine similarity and coverage of occupation core skills
        cos_sim = _cosine_similarity(user_skill_keys, occ_skill_keys)
        coverage = (len(user_skill_keys & occ_skill_keys) / len(occ_skill_keys)) if occ_skill_keys else 0.0
        skill_score = 0.55 * cos_sim + 0.45 * coverage

        interest_score = _cosine_similarity(user_interest_keys, occ_interests) if user_interest_keys else 0.5

        growth_pct = occ.get("forecast_growth_pct")
        if growth_pct is None:
            any_outlook_missing = True
        outlook_sc = _outlook_score(growth_pct)

        exp_sc = _experience_score(experience_level, occ.get("experience_level"))

        available_locs = [loc_name.lower() for loc_name in occ.get("top_locations", [])]
        if pref_loc:
            loc_sc = 1.0 if any(pref_loc in loc for loc in available_locs) else 0.45
        else:
            loc_sc = 0.7

        ind_name = (occ.get("industry_name") or "").lower()
        industry_bonus = 0.03 if (pref_ind and pref_ind in ind_name) else 0.0

        final = (
            w["skill_compatibility"] * skill_score
            + w["interest_compatibility"] * interest_score
            + w["employment_outlook"] * outlook_sc
            + w["experience_alignment"] * exp_sc
            + w["location_preference"] * loc_sc
            + industry_bonus
        )
        final_pct = round(max(0.0, min(100.0, final * 100.0)), 1)

        matched = sorted(occ_skills_map[k] for k in (user_skill_keys & occ_skill_keys))
        missing = sorted(occ_skills_map[k] for k in (occ_skill_keys - user_skill_keys))

        roadmap = [
            {
                "phase": f"Step {idx + 1}",
                "skill": sk,
                "priority": "High" if idx < 2 else ("Medium" if idx < 4 else "Optional"),
                "action": f"Complete hands-on project or certification covering {sk}.",
            }
            for idx, sk in enumerate(missing[:6])
        ]

        outlook_label = (
            f"Projected {growth_pct:+.1f}% demand change"
            if growth_pct is not None
            else "Forecast unavailable (skill-based estimate)"
        )

        explanation = (
            f"Matched {len(matched)}/{len(occ_skills_map)} core skills "
            f"(skill score {skill_score * 100:.0f}%, interest {interest_score * 100:.0f}%). "
            f"{outlook_label}. This score reflects heuristic compatibility — not a hiring probability."
        )

        scored.append(
            {
                "occupation_id": occ["id"],
                "occupation_code": occ["code"],
                "title": occ["title"],
                "industry_name": occ.get("industry_name"),
                "experience_level": occ.get("experience_level"),
                "education_requirement": occ.get("education_requirement"),
                "compatibility_score": final_pct,
                "component_scores": {
                    "skill": round(skill_score * 100.0, 1),
                    "interest": round(interest_score * 100.0, 1),
                    "outlook": round(outlook_sc * 100.0, 1),
                    "experience": round(exp_sc * 100.0, 1),
                    "location": round(loc_sc * 100.0, 1),
                },
                "matched_skills": matched,
                "missing_skills": missing,
                "employment_outlook": {
                    "available": growth_pct is not None,
                    "forecast_growth_pct": round(growth_pct, 2) if growth_pct is not None else None,
                    "label": outlook_label,
                    "is_synthetic": occ.get("outlook_is_synthetic", False),
                },
                "learning_roadmap": roadmap,
                "explanation": explanation,
                "supporting_evidence": occ.get("evidence_source", "Taxonomy & stored forecast registry"),
            }
        )

    scored.sort(key=lambda r: r["compatibility_score"], reverse=True)
    disclosure = (
        "Compatibility scores use configurable heuristic defaults (40% skill, 20% interest, "
        "20% employment outlook, 10% experience, 10% location) and do not represent scientifically "
        "validated probabilities of securing employment. No protected characteristics are used."
    )
    if any_outlook_missing:
        disclosure += " Forecast data was unavailable for one or more roles; neutral outlook (50%) was applied."

    return {
        "weights_used": w,
        "results": scored[:top_k],
        "outlook_disclosure": disclosure,
    }
