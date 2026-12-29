"""Data quality scoring and schema validation reporting."""

from __future__ import annotations

from typing import Any

import pandas as pd


def compute_quality_report(
    cleaned_df: pd.DataFrame,
    cleaning_stats: dict[str, Any],
) -> dict[str, Any]:
    """Generate structured data quality metrics, coverage summary, and score (0-100)."""
    total = max(int(cleaning_stats.get("total_records", 0)), 0)
    valid = int(cleaning_stats.get("valid_records", len(cleaned_df)))
    duplicates = int(cleaning_stats.get("duplicate_records", 0))
    missing = int(cleaning_stats.get("missing_values_count", 0))
    removed = int(cleaning_stats.get("removed_records", max(total - valid, 0)))
    warnings = list(cleaning_stats.get("warnings", []))

    if total == 0:
        return {
            "total_records": 0,
            "valid_records": 0,
            "duplicate_records": 0,
            "missing_values_count": 0,
            "removed_records": 0,
            "quality_score": 0.0,
            "coverage_summary": {},
            "warnings": warnings or ["Empty dataset."],
            "column_stats": {},
        }

    validity_ratio = valid / total
    dedup_penalty = min(duplicates / total, 0.3) * 20.0
    missing_ratio = missing / max(total * max(len(cleaned_df.columns), 1), 1)
    quality_score = round(max(0.0, min(100.0, validity_ratio * 100.0 - dedup_penalty - missing_ratio * 25.0)), 2)

    coverage: dict[str, Any] = {}
    if not cleaned_df.empty:
        if "observation_period" in cleaned_df.columns:
            coverage["date_min"] = str(cleaned_df["observation_period"].min())
            coverage["date_max"] = str(cleaned_df["observation_period"].max())
            coverage["unique_periods"] = int(cleaned_df["observation_period"].nunique())
        for col in ("location_code", "occupation_code", "industry_code", "measurement_type"):
            if col in cleaned_df.columns:
                coverage[f"unique_{col}"] = int(cleaned_df[col].dropna().nunique())

    column_stats: dict[str, Any] = {}
    for col in cleaned_df.columns:
        column_stats[col] = {
            "null_count": int(cleaned_df[col].isna().sum()),
            "unique_count": int(cleaned_df[col].nunique(dropna=True)),
            "dtype": str(cleaned_df[col].dtype),
        }

    if "measurement_type" in cleaned_df.columns and cleaned_df["measurement_type"].nunique() > 1:
        warnings.append(
            "Dataset contains multiple measurement types; analytical queries must filter by a single measurement_type."
        )

    return {
        "total_records": total,
        "valid_records": valid,
        "duplicate_records": duplicates,
        "missing_values_count": missing,
        "removed_records": removed,
        "quality_score": quality_score,
        "coverage_summary": coverage,
        "warnings": warnings,
        "column_stats": column_stats,
    }
