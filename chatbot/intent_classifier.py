"""Prompt-injection sanitization and deterministic intent classification."""

from __future__ import annotations

import re

_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.IGNORECASE),
    re.compile(r"system\s+prompt", re.IGNORECASE),
    re.compile(r"\b(drop|delete|truncate|update|insert|alter)\s+table\b", re.IGNORECASE),
    re.compile(r";\s*--", re.IGNORECASE),
    re.compile(r"<\s*script[^>]*>", re.IGNORECASE),
]


def sanitize_user_question(text: str) -> tuple[str, bool]:
    """Sanitize input and flag potential prompt-injection or SQL-injection attempts."""
    flagged = any(pat.search(text) for pat in _INJECTION_PATTERNS)
    cleaned = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", text).strip()[:1000]
    return cleaned, flagged


def classify_intent(question: str) -> str:
    """Classify employment analytics question into a validated query intent."""
    q = question.lower()
    if any(k in q for k in ("dataset", "source", "which data", "license", "synthetic", "methodology")):
        return "data_sources"
    if any(k in q for k in ("confidence interval", "prediction interval", "accuracy", "rmse", "mae", "smape", "model performance")):
        return "model_metrics"
    if any(k in q for k in ("compare", " vs ", "versus", "difference between")):
        if any(c in q for c in ("india", "usa", "united states", "germany", "japan", "uk")):
            return "location_compare"
        return "occupation_compare"
    if any(k in q for k in ("india", "usa", "united states", "state", "karnataka", "maharashtra", "telangana", "region")):
        if any(k in q for k in ("industry", "emerging", "growing", "slowing")):
            return "industry_outlook"
        return "location_compare"
    if any(k in q for k in ("slow", "peak", "turning point", "declin", "stagnat")):
        return "industry_turning_points"
    if any(k in q for k in ("industry", "industries", "sector", "emerging")):
        return "industry_outlook"
    if any(k in q for k in ("skill", "learn", "roadmap", "python", "sql", "ai skill")):
        return "skill_demand"
    if any(k in q for k in ("grow", "2030", "future", "forecast", "demand", "career", "job", "occupation")):
        return "occupation_forecast"
    return "general_overview"
