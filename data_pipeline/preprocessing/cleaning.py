"""Reusable cleaning, deduplication, type conversion, and outlier analysis helpers."""

from __future__ import annotations

import pandas as pd


def normalize_column_names(df: pd.DataFrame) -> pd.DataFrame:
    """Standardize column names to lowercase snake_case."""
    cleaned = df.copy()
    cleaned.columns = [
        str(col).strip().lower().replace(" ", "_").replace("-", "_")
        for col in cleaned.columns
    ]
    return cleaned


def remove_duplicates(df: pd.DataFrame, subset: list[str] | None = None) -> tuple[pd.DataFrame, int]:
    """Remove duplicate rows and return (deduped_df, duplicate_count)."""
    valid_subset = [c for c in (subset or []) if c in df.columns] or None
    before = len(df)
    deduped = df.drop_duplicates(subset=valid_subset, keep="last").reset_index(drop=True)
    return deduped, before - len(deduped)


def parse_dates(df: pd.DataFrame, column: str = "observation_period") -> tuple[pd.DataFrame, int]:
    """Parse date strings to normalized datetime.date objects and flag invalid dates."""
    out = df.copy()
    if column not in out.columns:
        return out, 0
    parsed = pd.to_datetime(out[column], errors="coerce")
    invalid_count = int(parsed.isna().sum())
    out[column] = parsed.dt.date
    return out, invalid_count


def coerce_numeric(df: pd.DataFrame, column: str = "measurement_value") -> tuple[pd.DataFrame, int]:
    """Convert measurement values to float and return count of invalid values."""
    out = df.copy()
    if column not in out.columns:
        return out, 0
    numeric = pd.to_numeric(out[column], errors="coerce")
    invalid_count = int(numeric.isna().sum())
    out[column] = numeric
    return out, invalid_count


def detect_outliers_iqr(series: pd.Series, multiplier: float = 1.5) -> pd.Series:
    """Return boolean mask of outliers using Tukey's IQR rule."""
    clean = series.dropna()
    if len(clean) < 8:
        return pd.Series(False, index=series.index)
    q1 = clean.quantile(0.25)
    q3 = clean.quantile(0.75)
    iqr = q3 - q1
    if iqr == 0:
        return pd.Series(False, index=series.index)
    low = q1 - multiplier * iqr
    high = q3 + multiplier * iqr
    return (series < low) | (series > high)


def clean_observation_dataframe(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Run full cleaning pass on employment observations without destroying audit metrics."""
    stats: dict = {
        "total_records": int(len(df)),
        "duplicate_records": 0,
        "missing_values_count": int(df.isna().sum().sum()),
        "invalid_dates": 0,
        "invalid_values": 0,
        "outlier_count": 0,
        "warnings": [],
    }
    if df.empty:
        stats["warnings"].append("Input dataset is empty.")
        return df.copy(), stats

    work = normalize_column_names(df)

    # Support common aliases for uploaded datasets
    rename_map = {
        "date": "observation_period",
        "period": "observation_period",
        "year": "observation_period",
        "value": "measurement_value",
        "metric_value": "measurement_value",
        "metric": "measurement_type",
        "unit": "measurement_unit",
        "country": "location_code",
        "location": "location_code",
    }
    for src, dst in rename_map.items():
        if src in work.columns and dst not in work.columns:
            work = work.rename(columns={src: dst})

    if "observation_period" in work.columns:
        # Handle bare integer years like 2020 -> 2020-01-01
        raw_periods = work["observation_period"].astype(str).str.strip()
        is_year_only = raw_periods.str.fullmatch(r"\d{4}")
        work["observation_period"] = raw_periods.where(~is_year_only, raw_periods + "-01-01")
        work, stats["invalid_dates"] = parse_dates(work, "observation_period")

    if "measurement_value" in work.columns:
        work, stats["invalid_values"] = coerce_numeric(work, "measurement_value")

    required_cols = [c for c in ("observation_period", "measurement_value") if c in work.columns]
    if required_cols:
        work = work.dropna(subset=required_cols).reset_index(drop=True)

    # Reject negative counts for count-based metrics
    if "measurement_type" in work.columns and "measurement_value" in work.columns:
        count_mask = work["measurement_type"].astype(str).str.contains("count|level|posting|vacanc", case=False, na=False)
        neg_mask = count_mask & (work["measurement_value"] < 0)
        if neg_mask.any():
            n_neg = int(neg_mask.sum())
            stats["warnings"].append(f"Removed {n_neg} negative count/volume records.")
            work = work.loc[~neg_mask].reset_index(drop=True)

    dedup_keys = [
        k for k in (
            "occupation_code",
            "industry_code",
            "location_code",
            "observation_period",
            "measurement_type",
            "granularity",
        )
        if k in work.columns
    ]
    work, dup_count = remove_duplicates(work, dedup_keys)
    stats["duplicate_records"] = dup_count

    if "measurement_value" in work.columns and len(work) >= 8:
        outlier_mask = detect_outliers_iqr(work["measurement_value"], multiplier=3.0)
        stats["outlier_count"] = int(outlier_mask.sum())
        if stats["outlier_count"] > 0:
            stats["warnings"].append(
                f"Flagged {stats['outlier_count']} extreme numeric outliers (3x IQR); retained for audit."
            )

    if stats["invalid_dates"] > 0:
        stats["warnings"].append(f"Dropped {stats['invalid_dates']} rows with invalid dates.")
    if stats["invalid_values"] > 0:
        stats["warnings"].append(f"Dropped {stats['invalid_values']} rows with non-numeric values.")
    if dup_count > 0:
        stats["warnings"].append(f"Removed {dup_count} duplicate observation rows.")

    stats["valid_records"] = int(len(work))
    stats["removed_records"] = int(stats["total_records"] - stats["valid_records"])
    return work, stats
