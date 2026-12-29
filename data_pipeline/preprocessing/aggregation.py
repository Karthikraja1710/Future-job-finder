"""Time-series resampling and aggregation utilities."""

from __future__ import annotations

import pandas as pd


def resample_time_series(
    df: pd.DataFrame,
    date_col: str = "observation_period",
    value_col: str = "measurement_value",
    freq: str = "MS",
    agg: str = "mean",
) -> pd.DataFrame:
    """Resample a single-metric time series to regular calendar intervals."""
    if df.empty:
        return df.copy()
    work = df[[date_col, value_col]].copy()
    work[date_col] = pd.to_datetime(work[date_col])
    work = work.sort_values(date_col).set_index(date_col)
    if agg == "sum":
        resampled = work[value_col].resample(freq).sum(min_count=1)
    else:
        resampled = work[value_col].resample(freq).mean()
    out = resampled.reset_index()
    out[date_col] = out[date_col].dt.date
    return out.dropna(subset=[value_col]).reset_index(drop=True)
