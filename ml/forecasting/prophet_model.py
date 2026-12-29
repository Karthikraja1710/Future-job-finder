"""Optional Prophet wrapper — gracefully reports unavailability when Prophet is not installed."""

from __future__ import annotations

import numpy as np
import pandas as pd

from ml.forecasting.base import BaseForecaster, ForecastResult

try:
    from prophet import Prophet  # type: ignore[import-not-found]

    PROPHET_AVAILABLE = True
except Exception:
    Prophet = None
    PROPHET_AVAILABLE = False


class ProphetForecaster(BaseForecaster):
    model_name = "prophet"
    model_family = "statistical"
    min_observations = 24

    def fit(self, y: np.ndarray, dates: pd.DatetimeIndex, freq: str = "MS", seasonal_period: int = 12):
        if not PROPHET_AVAILABLE:
            raise ImportError("Prophet is not installed in this environment.")
        self._last_date = dates[-1]
        self._freq = freq
        df = pd.DataFrame({"ds": dates, "y": np.asarray(y, dtype=float)})
        self._model = Prophet(yearly_seasonality=seasonal_period >= 4, weekly_seasonality=False, daily_seasonality=False)
        self._model.fit(df)
        self._hyperparameters = {"yearly_seasonality": seasonal_period >= 4}
        return self

    def predict(self, horizon: int, coverage: float = 0.80) -> ForecastResult:
        future_dates = pd.date_range(
            start=self._last_date, periods=horizon + 1, freq=self._freq
        )[1:]
        fc = self._model.predict(pd.DataFrame({"ds": future_dates}))
        preds = np.asarray(fc["yhat"], dtype=float)
        low = np.asarray(fc["yhat_lower"], dtype=float)
        high = np.asarray(fc["yhat_upper"], dtype=float)
        if self.non_negative:
            preds = np.maximum(preds, 0.0)
            low = np.maximum(low, 0.0)
        return ForecastResult(
            dates=list(future_dates),
            predicted=preds,
            lower=np.minimum(low, preds),
            upper=np.maximum(high, preds),
            coverage=coverage,
            hyperparameters=self._hyperparameters,
        )
