"""Leak-free feature engineering for time-series regression models."""

from __future__ import annotations

import numpy as np
import pandas as pd


def build_supervised_features(
    values: np.ndarray,
    dates: pd.DatetimeIndex,
    lags: tuple[int, ...] = (1, 2, 3, 6, 12),
    rolling_windows: tuple[int, ...] = (3, 6),
    seasonal_period: int = 12,
) -> tuple[pd.DataFrame, pd.Series, list[str]]:
    """Construct lag, rolling, calendar, seasonal, and growth features strictly from past values."""
    s = pd.Series(values.astype(float), index=dates, name="y")
    feats = pd.DataFrame(index=dates)

    max_usable_lag = max(1, min(len(s) // 3, max(lags)))
    active_lags = [lag for lag in lags if lag <= max_usable_lag] or [1]
    for lag in active_lags:
        feats[f"lag_{lag}"] = s.shift(lag)

    shifted = s.shift(1)
    for win in rolling_windows:
        if win <= max(2, len(s) // 3):
            feats[f"roll_mean_{win}"] = shifted.rolling(win, min_periods=win).mean()
            feats[f"roll_std_{win}"] = shifted.rolling(win, min_periods=win).std().fillna(0.0)

    if len(s) >= 6:
        feats["hist_pct_change_1"] = shifted.pct_change().replace([np.inf, -np.inf], 0.0).fillna(0.0)

    feats["time_idx"] = np.arange(len(s), dtype=float)
    if seasonal_period >= 4:
        month = dates.month.astype(float)
        feats["sin_season"] = np.sin(2.0 * np.pi * month / seasonal_period)
        feats["cos_season"] = np.cos(2.0 * np.pi * month / seasonal_period)
        feats["quarter"] = dates.quarter.astype(float)

    valid_mask = feats.notna().all(axis=1)
    X = feats.loc[valid_mask].copy()
    y = s.loc[valid_mask].copy()
    return X, y, list(X.columns)


def build_next_step_feature_row(
    history: list[float],
    next_date: pd.Timestamp,
    time_idx: int,
    feature_names: list[str],
    seasonal_period: int = 12,
) -> dict[str, float]:
    """Build a single future feature vector strictly from observed/recursively predicted history."""
    arr = np.asarray(history, dtype=float)
    row: dict[str, float] = {}
    for name in feature_names:
        if name.startswith("lag_"):
            lag = int(name.split("_")[1])
            row[name] = float(arr[-lag]) if len(arr) >= lag else float(arr[0])
        elif name.startswith("roll_mean_"):
            win = int(name.split("_")[2])
            tail = arr[-win:] if len(arr) >= win else arr
            row[name] = float(np.mean(tail))
        elif name.startswith("roll_std_"):
            win = int(name.split("_")[2])
            tail = arr[-win:] if len(arr) >= win else arr
            row[name] = float(np.std(tail, ddof=1)) if len(tail) > 1 else 0.0
        elif name == "hist_pct_change_1":
            if len(arr) >= 2 and abs(arr[-2]) > 1e-9:
                row[name] = float((arr[-1] - arr[-2]) / arr[-2])
            else:
                row[name] = 0.0
        elif name == "time_idx":
            row[name] = float(time_idx)
        elif name == "sin_season":
            row[name] = float(np.sin(2.0 * np.pi * next_date.month / seasonal_period))
        elif name == "cos_season":
            row[name] = float(np.cos(2.0 * np.pi * next_date.month / seasonal_period))
        elif name == "quarter":
            row[name] = float(next_date.quarter)
        else:
            row[name] = 0.0
    return row
