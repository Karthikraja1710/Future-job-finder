"""Base forecaster interface and shared residual-calibrated interval helpers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import norm


@dataclass
class ForecastResult:
    """Standardized forecast output returned by every forecaster."""

    dates: list[pd.Timestamp]
    predicted: np.ndarray
    lower: np.ndarray
    upper: np.ndarray
    coverage: float = 0.80
    hyperparameters: dict[str, Any] = field(default_factory=dict)
    feature_names: list[str] = field(default_factory=list)


def make_future_dates(last_date: pd.Timestamp, horizon: int, freq: str) -> list[pd.Timestamp]:
    """Generate consecutive future timestamps matching series frequency."""
    if freq == "YS" or freq == "AS":
        return [last_date + pd.DateOffset(years=i) for i in range(1, horizon + 1)]
    if freq == "QS":
        return [last_date + pd.DateOffset(months=3 * i) for i in range(1, horizon + 1)]
    return [last_date + pd.DateOffset(months=i) for i in range(1, horizon + 1)]


def residual_interval(
    predicted: np.ndarray,
    residuals: np.ndarray,
    coverage: float = 0.80,
    grow_with_horizon: bool = True,
    non_negative: bool = True,
) -> tuple[np.ndarray, np.ndarray]:
    """Compute calibrated prediction intervals from in-sample / CV residual dispersion."""
    z = float(norm.ppf(0.5 + coverage / 2.0))
    clean = residuals[np.isfinite(residuals)]
    sigma = float(np.std(clean, ddof=1)) if len(clean) >= 2 else float(np.mean(np.abs(predicted)) * 0.08 + 1e-6)
    sigma = max(sigma, 1e-6)

    steps = np.arange(1, len(predicted) + 1, dtype=float)
    scale = np.sqrt(steps) if grow_with_horizon else np.ones_like(steps)
    margin = z * sigma * scale

    lower = predicted - margin
    upper = predicted + margin
    if non_negative:
        lower = np.maximum(lower, 0.0)
    # Guarantee mathematical interval ordering
    lower = np.minimum(lower, predicted)
    upper = np.maximum(upper, predicted)
    return lower, upper


class BaseForecaster(ABC):
    """Common contract for baseline, statistical, and ML time-series forecasters."""

    model_name: str = "base"
    model_family: str = "baseline"
    min_observations: int = 4

    def __init__(self, random_seed: int = 42, non_negative: bool = True) -> None:
        self.random_seed = random_seed
        self.non_negative = non_negative
        self._last_date: pd.Timestamp | None = None
        self._freq: str = "MS"
        self._seasonal_period: int = 12
        self._feature_names: list[str] = []
        self._hyperparameters: dict[str, Any] = {}

    @abstractmethod
    def fit(
        self,
        y: np.ndarray,
        dates: pd.DatetimeIndex,
        freq: str = "MS",
        seasonal_period: int = 12,
    ) -> BaseForecaster:
        """Fit forecaster strictly on historical training observations."""

    @abstractmethod
    def predict(self, horizon: int, coverage: float = 0.80) -> ForecastResult:
        """Produce point forecasts and prediction intervals for `horizon` future steps."""
