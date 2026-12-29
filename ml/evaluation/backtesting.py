"""Chronological train/validation/test splitting and rolling-origin backtesting."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from ml.evaluation.metrics import evaluate_forecast


@dataclass
class ChronologicalSplit:
    train_y: np.ndarray
    train_dates: pd.DatetimeIndex
    val_y: np.ndarray
    val_dates: pd.DatetimeIndex
    test_y: np.ndarray
    test_dates: pd.DatetimeIndex


def split_time_series(
    values: np.ndarray,
    dates: pd.DatetimeIndex,
    val_ratio: float = 0.15,
    test_ratio: float = 0.15,
    min_val: int = 2,
    min_test: int = 2,
) -> ChronologicalSplit:
    """Strictly chronological split — never shuffles observations."""
    n = len(values)
    if n < min_val + min_test + 4:
        raise ValueError(f"Series too short ({n} points) for train/val/test split.")

    n_test = max(min_test, int(round(n * test_ratio)))
    n_val = max(min_val, int(round(n * val_ratio)))
    n_train = n - n_val - n_test
    if n_train < 4:
        n_val = max(1, (n - 4) // 2)
        n_test = max(1, n - 4 - n_val)
        n_train = n - n_val - n_test

    return ChronologicalSplit(
        train_y=values[:n_train],
        train_dates=dates[:n_train],
        val_y=values[n_train : n_train + n_val],
        val_dates=dates[n_train : n_train + n_val],
        test_y=values[n_train + n_val :],
        test_dates=dates[n_train + n_val :],
    )


def rolling_origin_backtest(
    values: np.ndarray,
    dates: pd.DatetimeIndex,
    model_factory: Callable[[], Any],
    horizon: int = 1,
    initial_train_size: int | None = None,
    max_origins: int = 8,
    freq: str = "MS",
    seasonal_period: int = 12,
    coverage: float = 0.80,
) -> dict[str, Any]:
    """Expanding-window rolling-origin backtest producing out-of-sample errors and residuals."""
    n = len(values)
    if initial_train_size is None:
        initial_train_size = max(6, int(n * 0.6))

    available = n - initial_train_size - horizon + 1
    if available <= 0:
        return {"folds": [], "metrics": evaluate_forecast(np.array([]), np.array([])), "residuals": []}

    step = max(1, available // max_origins)
    origins = list(range(initial_train_size, n - horizon + 1, step))[-max_origins:]

    all_true: list[float] = []
    all_pred: list[float] = []
    all_low: list[float] = []
    all_high: list[float] = []
    folds: list[dict[str, Any]] = []
    residuals: list[dict[str, Any]] = []

    for origin in origins:
        tr_y = values[:origin]
        tr_d = dates[:origin]
        act_y = values[origin : origin + horizon]
        act_d = dates[origin : origin + horizon]

        try:
            model = model_factory()
            model.fit(tr_y, tr_d, freq=freq, seasonal_period=seasonal_period)
            fc = model.predict(horizon=horizon, coverage=coverage)
        except Exception:
            continue

        all_true.extend(act_y.tolist())
        all_pred.extend(fc.predicted.tolist())
        all_low.extend(fc.lower.tolist())
        all_high.extend(fc.upper.tolist())

        fold_metrics = evaluate_forecast(act_y, fc.predicted, fc.lower, fc.upper)
        folds.append(
            {
                "origin_date": str(tr_d[-1].date()),
                "rmse": fold_metrics["rmse"],
                "mae": fold_metrics["mae"],
                "smape": fold_metrics["smape"],
            }
        )
        for d, a, p in zip(act_d, act_y, fc.predicted, strict=False):
            residuals.append(
                {
                    "date": str(d.date()),
                    "actual": round(float(a), 4),
                    "predicted": round(float(p), 4),
                    "residual": round(float(a - p), 4),
                }
            )

    agg = evaluate_forecast(
        np.asarray(all_true),
        np.asarray(all_pred),
        np.asarray(all_low),
        np.asarray(all_high),
    )
    return {"folds": folds, "metrics": agg, "residuals": residuals}
