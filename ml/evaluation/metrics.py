"""Forecast evaluation metrics with zero-safe MAPE handling."""

from __future__ import annotations

import numpy as np


def compute_mae(y_true: np.ndarray, y_pred: np.ndarray) -> float | None:
    if len(y_true) == 0:
        return None
    return float(np.mean(np.abs(y_true - y_pred)))


def compute_rmse(y_true: np.ndarray, y_pred: np.ndarray) -> float | None:
    if len(y_true) == 0:
        return None
    return float(np.sqrt(np.mean((y_true - y_pred) ** 2)))


def compute_mape(y_true: np.ndarray, y_pred: np.ndarray, eps: float = 1e-6) -> float | None:
    """Return MAPE (%) only when all actual values are strictly non-zero above eps."""
    if len(y_true) == 0:
        return None
    if np.any(np.abs(y_true) <= eps):
        return None
    return float(np.mean(np.abs((y_true - y_pred) / y_true)) * 100.0)


def compute_smape(y_true: np.ndarray, y_pred: np.ndarray, eps: float = 1e-9) -> float | None:
    """Symmetric Mean Absolute Percentage Error (%), robust near zero."""
    if len(y_true) == 0:
        return None
    denom = np.abs(y_true) + np.abs(y_pred)
    safe = np.where(denom <= eps, eps, denom)
    return float(np.mean(2.0 * np.abs(y_pred - y_true) / safe) * 100.0)


def compute_interval_coverage(
    y_true: np.ndarray,
    lower: np.ndarray,
    upper: np.ndarray,
) -> float | None:
    """Empirical fraction of observations falling within [lower, upper]."""
    if len(y_true) == 0:
        return None
    inside = (y_true >= lower) & (y_true <= upper)
    return float(np.mean(inside))


def evaluate_forecast(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    lower: np.ndarray | None = None,
    upper: np.ndarray | None = None,
) -> dict[str, float | int | str | None]:
    yt = np.asarray(y_true, dtype=float)
    yp = np.asarray(y_pred, dtype=float)
    mape = compute_mape(yt, yp)
    notes = None
    if mape is None and len(yt) > 0:
        notes = "MAPE omitted because actual series contains zero or near-zero values; use sMAPE/MAE."
    coverage = None
    if lower is not None and upper is not None:
        coverage = compute_interval_coverage(yt, np.asarray(lower, dtype=float), np.asarray(upper, dtype=float))
    return {
        "mae": round(compute_mae(yt, yp), 4) if compute_mae(yt, yp) is not None else None,
        "rmse": round(compute_rmse(yt, yp), 4) if compute_rmse(yt, yp) is not None else None,
        "mape": round(mape, 4) if mape is not None else None,
        "smape": round(compute_smape(yt, yp), 4) if compute_smape(yt, yp) is not None else None,
        "interval_coverage": round(coverage, 4) if coverage is not None else None,
        "n_points": int(len(yt)),
        "notes": notes,
    }
