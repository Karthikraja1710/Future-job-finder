"""ML tests: chronological splitting, leakage prevention, metrics, forecasting, turning points."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from ml.evaluation.backtesting import rolling_origin_backtest, split_time_series
from ml.evaluation.metrics import compute_mape, evaluate_forecast
from ml.features.time_features import build_supervised_features
from ml.forecasting.arima import STATSMODELS_AVAILABLE, ExponentialSmoothingForecaster
from ml.forecasting.baselines import DriftForecaster, MovingAverageForecaster, NaiveForecaster
from ml.forecasting.xgboost_model import LinearRegressionForecaster
from ml.industry.growth_analysis import analyze_industry_growth
from ml.industry.peak_detection import detect_turning_points


@pytest.mark.ml
def test_chronological_split_preserves_order_and_no_overlap():
    dates = pd.date_range("2020-01-01", periods=48, freq="MS")
    values = np.arange(48, dtype=float)
    sp = split_time_series(values, dates)

    assert sp.train_dates[-1] < sp.val_dates[0]
    assert sp.val_dates[-1] < sp.test_dates[0]
    assert len(sp.train_y) + len(sp.val_y) + len(sp.test_y) == 48


@pytest.mark.ml
def test_feature_builder_has_no_future_leakage():
    dates = pd.date_range("2022-01-01", periods=30, freq="MS")
    values = np.arange(1, 31, dtype=float) * 10.0
    X, y, _ = build_supervised_features(values, dates, lags=(1, 2), rolling_windows=(3,))
    # lag_1 at every row must strictly equal previous target value
    assert np.all(X["lag_1"].to_numpy() < y.to_numpy())


@pytest.mark.ml
def test_zero_demand_suppresses_mape():
    y_true = np.array([10.0, 0.0, 5.0])
    y_pred = np.array([9.0, 1.0, 6.0])
    assert compute_mape(y_true, y_pred) is None
    res = evaluate_forecast(y_true, y_pred)
    assert res["mape"] is None
    assert res["smape"] is not None
    assert "zero" in res["notes"].lower()


@pytest.mark.ml
def test_baselines_and_ets_produce_ordered_intervals():
    dates = pd.date_range("2021-01-01", periods=36, freq="MS")
    y = 100.0 + np.arange(36) * 2.5 + np.sin(np.arange(36) * 2 * np.pi / 12) * 5.0

    forecasters = [NaiveForecaster, MovingAverageForecaster, DriftForecaster, LinearRegressionForecaster]
    if STATSMODELS_AVAILABLE:
        forecasters.append(ExponentialSmoothingForecaster)
    for cls in forecasters:
        model = cls().fit(y, dates, freq="MS", seasonal_period=12)
        fc = model.predict(horizon=6, coverage=0.80)
        assert len(fc.predicted) == 6
        assert np.all(fc.lower <= fc.predicted)
        assert np.all(fc.predicted <= fc.upper)

    bt = rolling_origin_backtest(y, dates, DriftForecaster, horizon=2, max_origins=4)
    assert len(bt["folds"]) >= 2
    assert bt["metrics"]["rmse"] is not None


@pytest.mark.ml
def test_turning_point_detection_finds_peak_window_and_handles_short_series():
    dates = pd.date_range("2021-01-01", periods=48, freq="MS")
    t = np.arange(48)
    # Rise smoothly to t=24 then decline persistently
    y = 500.0 - 0.8 * (t - 24) ** 2
    tps = detect_turning_points(dates, y, "observed_historical", "monthly")
    assert any(tp["direction"] == "peak_window" for tp in tps)

    assert detect_turning_points(dates[:6], y[:6], "observed_historical", "monthly") == []
    short_growth = analyze_industry_growth(dates[:2], y[:2], granularity="monthly")
    assert short_growth["classification"] == "insufficient_evidence"
