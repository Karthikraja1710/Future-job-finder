"""Baseline forecasting models: Naive, Seasonal Naive, Moving Average, Drift."""

from __future__ import annotations

import numpy as np
import pandas as pd

from ml.forecasting.base import (
    BaseForecaster,
    ForecastResult,
    make_future_dates,
    residual_interval,
)


class NaiveForecaster(BaseForecaster):
    model_name = "naive"
    model_family = "baseline"
    min_observations = 3

    def fit(self, y: np.ndarray, dates: pd.DatetimeIndex, freq: str = "MS", seasonal_period: int = 12):
        self._y = np.asarray(y, dtype=float)
        self._last_date = dates[-1]
        self._freq = freq
        self._seasonal_period = seasonal_period
        self._residuals = np.diff(self._y) if len(self._y) > 1 else np.array([0.0])
        self._hyperparameters = {"strategy": "last_observed_value"}
        return self

    def predict(self, horizon: int, coverage: float = 0.80) -> ForecastResult:
        preds = np.full(horizon, self._y[-1], dtype=float)
        if self.non_negative:
            preds = np.maximum(preds, 0.0)
        low, high = residual_interval(preds, self._residuals, coverage, True, self.non_negative)
        return ForecastResult(
            dates=make_future_dates(self._last_date, horizon, self._freq),
            predicted=preds,
            lower=low,
            upper=high,
            coverage=coverage,
            hyperparameters=self._hyperparameters,
        )


class SeasonalNaiveForecaster(BaseForecaster):
    model_name = "seasonal_naive"
    model_family = "baseline"
    min_observations = 6

    def fit(self, y: np.ndarray, dates: pd.DatetimeIndex, freq: str = "MS", seasonal_period: int = 12):
        self._y = np.asarray(y, dtype=float)
        self._last_date = dates[-1]
        self._freq = freq
        self._seasonal_period = max(2, min(seasonal_period, max(2, len(self._y) // 2)))
        m = self._seasonal_period
        self._residuals = self._y[m:] - self._y[:-m] if len(self._y) > m else np.diff(self._y)
        self._hyperparameters = {"seasonal_period": m}
        return self

    def predict(self, horizon: int, coverage: float = 0.80) -> ForecastResult:
        m = self._seasonal_period
        pattern = self._y[-m:]
        preds = np.array([pattern[i % m] for i in range(horizon)], dtype=float)
        if self.non_negative:
            preds = np.maximum(preds, 0.0)
        low, high = residual_interval(preds, self._residuals, coverage, True, self.non_negative)
        return ForecastResult(
            dates=make_future_dates(self._last_date, horizon, self._freq),
            predicted=preds,
            lower=low,
            upper=high,
            coverage=coverage,
            hyperparameters=self._hyperparameters,
        )


class MovingAverageForecaster(BaseForecaster):
    model_name = "moving_average"
    model_family = "baseline"
    min_observations = 4

    def __init__(self, window: int = 6, **kwargs) -> None:
        super().__init__(**kwargs)
        self.window = window

    def fit(self, y: np.ndarray, dates: pd.DatetimeIndex, freq: str = "MS", seasonal_period: int = 12):
        self._y = np.asarray(y, dtype=float)
        self._last_date = dates[-1]
        self._freq = freq
        self._w = max(2, min(self.window, len(self._y) - 1))
        preds_hist = [np.mean(self._y[i - self._w : i]) for i in range(self._w, len(self._y))]
        self._residuals = self._y[self._w :] - np.asarray(preds_hist, dtype=float)
        self._hyperparameters = {"window": self._w}
        return self

    def predict(self, horizon: int, coverage: float = 0.80) -> ForecastResult:
        val = float(np.mean(self._y[-self._w :]))
        preds = np.full(horizon, max(val, 0.0) if self.non_negative else val, dtype=float)
        low, high = residual_interval(preds, self._residuals, coverage, True, self.non_negative)
        return ForecastResult(
            dates=make_future_dates(self._last_date, horizon, self._freq),
            predicted=preds,
            lower=low,
            upper=high,
            coverage=coverage,
            hyperparameters=self._hyperparameters,
        )


class DriftForecaster(BaseForecaster):
    model_name = "drift"
    model_family = "baseline"
    min_observations = 4

    def fit(self, y: np.ndarray, dates: pd.DatetimeIndex, freq: str = "MS", seasonal_period: int = 12):
        self._y = np.asarray(y, dtype=float)
        self._last_date = dates[-1]
        self._freq = freq
        self._slope = float((self._y[-1] - self._y[0]) / max(len(self._y) - 1, 1))
        fitted_diff = np.diff(self._y)
        self._residuals = fitted_diff - self._slope
        self._hyperparameters = {"drift_slope": round(self._slope, 4)}
        return self

    def predict(self, horizon: int, coverage: float = 0.80) -> ForecastResult:
        steps = np.arange(1, horizon + 1, dtype=float)
        preds = self._y[-1] + self._slope * steps
        if self.non_negative:
            preds = np.maximum(preds, 0.0)
        low, high = residual_interval(preds, self._residuals, coverage, True, self.non_negative)
        return ForecastResult(
            dates=make_future_dates(self._last_date, horizon, self._freq),
            predicted=preds,
            lower=low,
            upper=high,
            coverage=coverage,
            hyperparameters=self._hyperparameters,
        )
