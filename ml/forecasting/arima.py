"""Statistical time-series models: ARIMA, SARIMA, and Exponential Smoothing (ETS)."""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd

from ml.forecasting.base import (
    BaseForecaster,
    ForecastResult,
    make_future_dates,
    residual_interval,
)

try:
    from statsmodels.tsa.holtwinters import ExponentialSmoothing
    from statsmodels.tsa.statespace.sarimax import SARIMAX

    STATSMODELS_AVAILABLE = True
except Exception:
    ExponentialSmoothing = None  # type: ignore[assignment]
    SARIMAX = None  # type: ignore[assignment]
    STATSMODELS_AVAILABLE = False


class ARIMAForecaster(BaseForecaster):
    model_name = "arima"
    model_family = "statistical"
    min_observations = 8

    def __init__(self, order: tuple[int, int, int] = (1, 1, 1), **kwargs) -> None:
        super().__init__(**kwargs)
        self.order = order

    def fit(self, y: np.ndarray, dates: pd.DatetimeIndex, freq: str = "MS", seasonal_period: int = 12):
        self._y = np.asarray(y, dtype=float)
        self._last_date = dates[-1]
        self._freq = freq
        self._seasonal_period = seasonal_period

        best_aic = float("inf")
        best_res = None
        best_order = (1, 1, 0)
        candidates = [(1, 1, 1), (1, 1, 0), (0, 1, 1), (2, 1, 0), (1, 0, 0)]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            for order in candidates:
                if len(self._y) <= sum(order) + 3:
                    continue
                try:
                    res = SARIMAX(
                        self._y,
                        order=order,
                        trend="c" if order[1] == 0 else "n",
                        enforce_stationarity=False,
                        enforce_invertibility=False,
                    ).fit(disp=False, maxiter=100)
                    if np.isfinite(res.aic) and res.aic < best_aic:
                        best_aic = float(res.aic)
                        best_res = res
                        best_order = order
                except Exception:
                    continue
        if best_res is None:
            raise RuntimeError("ARIMA failed to converge on this series.")
        self._result = best_res
        self._hyperparameters = {"order": list(best_order), "aic": round(best_aic, 2)}
        return self

    def predict(self, horizon: int, coverage: float = 0.80) -> ForecastResult:
        fc = self._result.get_forecast(steps=horizon)
        preds = np.asarray(fc.predicted_mean, dtype=float)
        alpha = max(0.01, min(0.5, 1.0 - coverage))
        ci = fc.conf_int(alpha=alpha)
        low = np.asarray(ci[:, 0], dtype=float)
        high = np.asarray(ci[:, 1], dtype=float)
        if self.non_negative:
            preds = np.maximum(preds, 0.0)
            low = np.maximum(low, 0.0)
        low = np.minimum(low, preds)
        high = np.maximum(high, preds)
        return ForecastResult(
            dates=make_future_dates(self._last_date, horizon, self._freq),
            predicted=preds,
            lower=low,
            upper=high,
            coverage=coverage,
            hyperparameters=self._hyperparameters,
        )


class SARIMAForecaster(BaseForecaster):
    model_name = "sarima"
    model_family = "statistical"
    min_observations = 24

    def fit(self, y: np.ndarray, dates: pd.DatetimeIndex, freq: str = "MS", seasonal_period: int = 12):
        self._y = np.asarray(y, dtype=float)
        self._last_date = dates[-1]
        self._freq = freq
        self._seasonal_period = seasonal_period
        if seasonal_period < 4 or len(self._y) < seasonal_period * 2:
            raise ValueError("Insufficient observations for seasonal SARIMA.")

        order = (1, 1, 1)
        s_order = (1, 0, 1, seasonal_period)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            try:
                res = SARIMAX(
                    self._y,
                    order=order,
                    seasonal_order=s_order,
                    enforce_stationarity=False,
                    enforce_invertibility=False,
                ).fit(disp=False, maxiter=80)
            except Exception:
                s_order = (0, 1, 0, seasonal_period)
                res = SARIMAX(
                    self._y,
                    order=(1, 1, 0),
                    seasonal_order=s_order,
                    enforce_stationarity=False,
                    enforce_invertibility=False,
                ).fit(disp=False, maxiter=80)
                order = (1, 1, 0)

        self._result = res
        self._hyperparameters = {
            "order": list(order),
            "seasonal_order": list(s_order),
            "aic": round(float(res.aic), 2) if np.isfinite(res.aic) else None,
        }
        return self

    def predict(self, horizon: int, coverage: float = 0.80) -> ForecastResult:
        fc = self._result.get_forecast(steps=horizon)
        preds = np.asarray(fc.predicted_mean, dtype=float)
        ci = fc.conf_int(alpha=max(0.01, min(0.5, 1.0 - coverage)))
        low = np.asarray(ci[:, 0], dtype=float)
        high = np.asarray(ci[:, 1], dtype=float)
        if self.non_negative:
            preds = np.maximum(preds, 0.0)
            low = np.maximum(low, 0.0)
        low = np.minimum(low, preds)
        high = np.maximum(high, preds)
        return ForecastResult(
            dates=make_future_dates(self._last_date, horizon, self._freq),
            predicted=preds,
            lower=low,
            upper=high,
            coverage=coverage,
            hyperparameters=self._hyperparameters,
        )


class ExponentialSmoothingForecaster(BaseForecaster):
    model_name = "exponential_smoothing"
    model_family = "statistical"
    min_observations = 6

    def fit(self, y: np.ndarray, dates: pd.DatetimeIndex, freq: str = "MS", seasonal_period: int = 12):
        self._y = np.asarray(y, dtype=float)
        self._last_date = dates[-1]
        self._freq = freq
        self._seasonal_period = seasonal_period

        use_seasonal = seasonal_period >= 4 and len(self._y) >= seasonal_period * 2
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            model = ExponentialSmoothing(
                self._y,
                trend="add",
                damped_trend=True,
                seasonal="add" if use_seasonal else None,
                seasonal_periods=seasonal_period if use_seasonal else None,
                initialization_method="estimated",
            )
            res = model.fit(optimized=True)

        self._result = res
        self._residuals = np.asarray(res.resid, dtype=float)
        self._hyperparameters = {
            "trend": "add_damped",
            "seasonal": "add" if use_seasonal else None,
            "seasonal_periods": seasonal_period if use_seasonal else None,
        }
        return self

    def predict(self, horizon: int, coverage: float = 0.80) -> ForecastResult:
        preds = np.asarray(self._result.forecast(horizon), dtype=float)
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
