"""Statistically supported turning-point / persistent slowdown detection."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd
from scipy.signal import savgol_filter


def _smooth_series(y: np.ndarray, granularity: str) -> np.ndarray:
    """Apply Savitzky-Golay smoothing so noisy spikes are never mistaken for turning points."""
    win = 11 if granularity == "monthly" else 5
    win = min(win, len(y) if len(y) % 2 == 1 else len(y) - 1)
    if win >= 5:
        return savgol_filter(y, window_length=win, polyorder=2)
    return pd.Series(y).rolling(3, center=True, min_periods=1).mean().to_numpy()


def detect_turning_points(
    dates: list | pd.DatetimeIndex,
    values: list[float] | np.ndarray,
    point_type: str = "observed_historical",
    granularity: str = "monthly",
) -> list[dict[str, Any]]:
    """Detect statistically supported trend reversals / sustained slowdowns — not chart maxima."""
    y = np.asarray(values, dtype=float)
    dt_idx = pd.to_datetime(dates)
    min_len = 18 if granularity == "monthly" else 7
    if len(y) < min_len:
        return []

    smooth = _smooth_series(y, granularity)
    first_deriv = np.gradient(smooth)
    persistence = 4 if granularity == "monthly" else 2
    half_window_days = 90 if granularity == "monthly" else 365
    std_d = float(np.std(first_deriv)) + 1e-9

    points: list[dict[str, Any]] = []
    reversal_indices: list[int] = []

    # Pass 1: Detect true persistent slope reversals (peak windows & troughs) first so slowdowns never mask them
    i = persistence
    while i < len(first_deriv) - persistence - 1:
        prev_seg = first_deriv[i - persistence : i]
        # Skip pivot index i itself because a smooth extremum crosses zero right at i
        next_seg = first_deriv[i + 1 : i + 1 + persistence]

        if np.all(prev_seg > 0.05 * std_d) and np.all(next_seg < -0.05 * std_d):
            est_dt: date = dt_idx[i].date()
            magnitude = float(abs(np.mean(prev_seg) - np.mean(next_seg)) / std_d)
            conf = float(round(min(0.92, max(0.35, 0.45 + 0.15 * magnitude)), 2))
            points.append(
                {
                    "point_type": point_type,
                    "direction": "peak_window",
                    "estimated_date": est_dt,
                    "window_start": est_dt - timedelta(days=half_window_days),
                    "window_end": est_dt + timedelta(days=half_window_days),
                    "confidence_score": conf,
                    "method": "savgol_persistent_slope_reversal",
                    "evidence_summary": (
                        f"Smoothed trend slope reversed from +{float(np.mean(prev_seg)):.2f} to "
                        f"{float(np.mean(next_seg)):.2f} per period and persisted for {persistence} consecutive periods."
                    ),
                }
            )
            reversal_indices.append(i)
            i += persistence * 2
            continue

        if np.all(prev_seg < -0.05 * std_d) and np.all(next_seg > 0.05 * std_d):
            est_dt = dt_idx[i].date()
            magnitude = float(abs(np.mean(next_seg) - np.mean(prev_seg)) / std_d)
            conf = float(round(min(0.90, max(0.35, 0.45 + 0.14 * magnitude)), 2))
            points.append(
                {
                    "point_type": point_type,
                    "direction": "trough",
                    "estimated_date": est_dt,
                    "window_start": est_dt - timedelta(days=half_window_days),
                    "window_end": est_dt + timedelta(days=half_window_days),
                    "confidence_score": conf,
                    "method": "savgol_persistent_slope_reversal",
                    "evidence_summary": (
                        f"Smoothed trend turned upward from {float(np.mean(prev_seg)):.2f} to "
                        f"+{float(np.mean(next_seg)):.2f} per period over {persistence} consecutive periods."
                    ),
                }
            )
            reversal_indices.append(i)
            i += persistence * 2
            continue

        i += 1

    # Pass 2: Detect sustained decelerations (positive but sharply slowing growth) away from peak reversals
    i = persistence
    while i < len(first_deriv) - persistence - 1:
        if any(abs(i - r_idx) <= persistence * 2 for r_idx in reversal_indices):
            i += 1
            continue
        prev_seg = first_deriv[i - persistence : i]
        next_seg = first_deriv[i + 1 : i + 1 + persistence]
        prev_mean = float(np.mean(prev_seg))
        next_mean = float(np.mean(next_seg))
        if prev_mean > 0.4 * std_d and next_mean > 0 and next_mean < 0.45 * prev_mean:
            if np.all(next_seg < prev_mean * 0.65):
                est_dt = dt_idx[i].date()
                drop_pct = float((1.0 - next_mean / max(prev_mean, 1e-9)) * 100.0)
                conf = float(round(min(0.85, max(0.30, 0.35 + drop_pct / 200.0)), 2))
                points.append(
                    {
                        "point_type": point_type,
                        "direction": "slowdown",
                        "estimated_date": est_dt,
                        "window_start": est_dt - timedelta(days=half_window_days),
                        "window_end": est_dt + timedelta(days=half_window_days),
                        "confidence_score": conf,
                        "method": "savgol_sustained_deceleration",
                        "evidence_summary": (
                            f"Smoothed growth slope decelerated by {drop_pct:.0f}% "
                            f"(from +{prev_mean:.2f} to +{next_mean:.2f}/period) "
                            f"for {persistence} consecutive periods."
                        ),
                    }
                )
                i += persistence * 2
                continue
        i += 1

    points.sort(key=lambda p: p["estimated_date"])
    return points
