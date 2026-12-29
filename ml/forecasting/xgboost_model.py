"""Tabular ML time-series forecasters: Linear Regression, Random Forest, XGBoost."""

from __future__ import annotations

import numpy as np
import pandas as pd

from ml.features.time_features import build_next_step_feature_row, build_supervised_features
from ml.forecasting.base import (
    BaseForecaster,
    ForecastResult,
    make_future_dates,
    residual_interval,
)

try:
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    SKLEARN_AVAILABLE = True
except Exception:
    RandomForestRegressor = None  # type: ignore[assignment]
    Ridge = None  # type: ignore[assignment]
    Pipeline = None  # type: ignore[assignment]
    StandardScaler = None  # type: ignore[assignment]
    SKLEARN_AVAILABLE = False

try:
    from xgboost import XGBRegressor

    XGBOOST_AVAILABLE = True
except Exception:
    XGBRegressor = None  # type: ignore[assignment]
    XGBOOST_AVAILABLE = False


class _NumpyRidgeRegressor:
    """Closed-form standardized Ridge regressor in pure NumPy (zero sklearn DLL dependency)."""

    def __init__(self, alpha: float = 1.0) -> None:
        self.alpha = alpha

    def fit(self, X: np.ndarray, y: np.ndarray) -> _NumpyRidgeRegressor:
        self._mean = np.mean(X, axis=0)
        self._std = np.where(np.std(X, axis=0) < 1e-8, 1.0, np.std(X, axis=0))
        Xs = (X - self._mean) / self._std
        Xb = np.column_stack([np.ones(len(Xs)), Xs])
        eye = np.eye(Xb.shape[1])
        eye[0, 0] = 0.0  # do not regularize intercept
        self._coef = np.linalg.solve(Xb.T @ Xb + self.alpha * eye, Xb.T @ y)
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        Xs = (X - self._mean) / self._std
        Xb = np.column_stack([np.ones(len(Xs)), Xs])
        return Xb @ self._coef


class _BaseMLForecaster(BaseForecaster):
    model_family = "ml"
    min_observations = 12

    def _build_estimator(self):
        raise NotImplementedError

    def fit(self, y: np.ndarray, dates: pd.DatetimeIndex, freq: str = "MS", seasonal_period: int = 12):
        self._y = np.asarray(y, dtype=float)
        self._last_date = dates[-1]
        self._freq = freq
        self._seasonal_period = seasonal_period
        self._n_total = len(self._y)

        X, y_target, feat_names = build_supervised_features(
            self._y, dates, seasonal_period=seasonal_period
        )
        if len(X) < 6:
            raise ValueError(f"{self.model_name} requires more usable lagged rows (got {len(X)}).")

        self._feature_names = feat_names
        self._estimator = self._build_estimator()
        self._estimator.fit(X.values, y_target.values)

        # Estimate residual dispersion using chronological holdout tail when possible
        in_sample_preds = self._estimator.predict(X.values)
        self._residuals = y_target.values - in_sample_preds
        if len(X) >= 12:
            split_idx = int(len(X) * 0.75)
            cal_model = self._build_estimator()
            cal_model.fit(X.values[:split_idx], y_target.values[:split_idx])
            cal_preds = cal_model.predict(X.values[split_idx:])
            self._residuals = y_target.values[split_idx:] - cal_preds

        return self

    def predict(self, horizon: int, coverage: float = 0.80) -> ForecastResult:
        future_dates = make_future_dates(self._last_date, horizon, self._freq)
        history = list(self._y.astype(float))
        preds: list[float] = []

        for step_idx, dt in enumerate(future_dates):
            row = build_next_step_feature_row(
                history=history,
                next_date=dt,
                time_idx=self._n_total + step_idx,
                feature_names=self._feature_names,
                seasonal_period=self._seasonal_period,
            )
            X_next = np.array([[row[col] for col in self._feature_names]], dtype=float)
            val = float(self._estimator.predict(X_next)[0])
            if self.non_negative:
                val = max(0.0, val)
            preds.append(val)
            history.append(val)

        pred_arr = np.asarray(preds, dtype=float)
        low, high = residual_interval(pred_arr, self._residuals, coverage, True, self.non_negative)
        return ForecastResult(
            dates=future_dates,
            predicted=pred_arr,
            lower=low,
            upper=high,
            coverage=coverage,
            hyperparameters=self._hyperparameters,
            feature_names=self._feature_names,
        )


class LinearRegressionForecaster(_BaseMLForecaster):
    model_name = "linear_regression"
    min_observations = 10

    def _build_estimator(self):
        if SKLEARN_AVAILABLE:
            self._hyperparameters = {"estimator": "Ridge", "alpha": 1.0, "scaler": "StandardScaler"}
            return Pipeline([("scaler", StandardScaler()), ("model", Ridge(alpha=1.0))])
        self._hyperparameters = {"estimator": "NumpyRidge", "alpha": 1.0, "scaler": "z-score"}
        return _NumpyRidgeRegressor(alpha=1.0)


class RandomForestForecaster(_BaseMLForecaster):
    model_name = "random_forest"
    min_observations = 16

    def _build_estimator(self):
        if not SKLEARN_AVAILABLE:
            raise ImportError("scikit-learn is unavailable in this environment.")
        self._hyperparameters = {"n_estimators": 120, "max_depth": 6, "random_state": self.random_seed}
        return RandomForestRegressor(
            n_estimators=120,
            max_depth=6,
            random_state=self.random_seed,
            n_jobs=1,
        )


class XGBoostForecaster(_BaseMLForecaster):
    model_name = "xgboost"
    min_observations = 16

    def _build_estimator(self):
        if not XGBOOST_AVAILABLE:
            raise ImportError("xgboost is not installed.")
        self._hyperparameters = {
            "n_estimators": 120,
            "max_depth": 3,
            "learning_rate": 0.06,
            "subsample": 0.85,
            "colsample_bytree": 0.85,
            "random_state": self.random_seed,
        }
        return XGBRegressor(
            n_estimators=120,
            max_depth=3,
            learning_rate=0.06,
            subsample=0.85,
            colsample_bytree=0.85,
            random_state=self.random_seed,
            verbosity=0,
            n_jobs=1,
        )
