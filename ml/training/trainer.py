"""End-to-end model training, rolling backtesting, selection, and forecast persistence."""

from __future__ import annotations

import logging
import platform
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import (
    EmploymentObservation,
    Forecast,
    IndustryAnalysis,
    IndustryTurningPoint,
    ModelMetric,
    ModelRun,
    SkillObservation,
)
from ml.evaluation.backtesting import rolling_origin_backtest, split_time_series
from ml.evaluation.metrics import evaluate_forecast
from ml.evaluation.model_selection import select_best_model
from ml.forecasting.arima import (
    STATSMODELS_AVAILABLE,
    ARIMAForecaster,
    ExponentialSmoothingForecaster,
    SARIMAForecaster,
)
from ml.forecasting.base import BaseForecaster
from ml.forecasting.baselines import (
    DriftForecaster,
    MovingAverageForecaster,
    NaiveForecaster,
    SeasonalNaiveForecaster,
)
from ml.forecasting.prophet_model import PROPHET_AVAILABLE, ProphetForecaster
from ml.forecasting.xgboost_model import (
    SKLEARN_AVAILABLE,
    XGBOOST_AVAILABLE,
    LinearRegressionForecaster,
    RandomForestForecaster,
    XGBoostForecaster,
)
from ml.industry.growth_analysis import analyze_industry_growth
from ml.industry.peak_detection import detect_turning_points
from ml.registry.artifact_store import save_model_artifact

logger = logging.getLogger(__name__)


def _software_versions() -> dict[str, str]:
    versions = {
        "python": platform.python_version(),
        "numpy": np.__version__,
        "pandas": pd.__version__,
    }
    if SKLEARN_AVAILABLE:
        import sklearn

        versions["scikit-learn"] = sklearn.__version__
    if STATSMODELS_AVAILABLE:
        import statsmodels

        versions["statsmodels"] = statsmodels.__version__
    if XGBOOST_AVAILABLE:
        import xgboost

        versions["xgboost"] = xgboost.__version__
    if PROPHET_AVAILABLE:
        import prophet  # type: ignore[import-not-found]

        versions["prophet"] = prophet.__version__
    return versions


def _candidate_factories(random_seed: int, non_negative: bool = True) -> list[type[BaseForecaster]]:
    factories: list[type[BaseForecaster]] = [
        NaiveForecaster,
        SeasonalNaiveForecaster,
        MovingAverageForecaster,
        DriftForecaster,
        LinearRegressionForecaster,
    ]
    if STATSMODELS_AVAILABLE:
        factories.extend([ExponentialSmoothingForecaster, ARIMAForecaster, SARIMAForecaster])
    if SKLEARN_AVAILABLE:
        factories.append(RandomForestForecaster)
    if XGBOOST_AVAILABLE:
        factories.append(XGBoostForecaster)
    if PROPHET_AVAILABLE:
        factories.append(ProphetForecaster)
    return factories


def _train_and_forecast_series(
    db: Session,
    target_type: str,
    target_id: int,
    location_id: int | None,
    measurement_type: str,
    measurement_unit: str,
    dates: list,
    values: list[float],
    granularity: str,
    horizon: int,
    dataset_version_id: int | None,
    is_synthetic: bool,
    artifacts_dir: Path,
    coverage: float = 0.80,
    random_seed: int = 42,
    non_negative: bool = True,
) -> dict[str, Any]:
    """Run full train -> validate -> select -> test -> refit -> persist cycle on one series."""
    freq = "MS" if granularity == "monthly" else ("QS" if granularity == "quarterly" else "YS")
    seasonal_period = 12 if granularity == "monthly" else (4 if granularity == "quarterly" else 1)

    dt_idx = pd.DatetimeIndex(pd.to_datetime(dates)).sort_values()
    order_idx = np.argsort(pd.to_datetime(dates).to_numpy())
    y_arr = np.asarray(values, dtype=float)[order_idx]

    if len(y_arr) < 6:
        run = ModelRun(
            model_name="insufficient_data",
            model_family="baseline",
            target_type=target_type,
            target_id=target_id,
            location_id=location_id,
            measurement_type=measurement_type,
            dataset_version_id=dataset_version_id,
            status="insufficient_data",
            is_selected=False,
            n_observations=len(y_arr),
            limitations=f"Only {len(y_arr)} observations available; minimum 6 required for forecasting.",
            is_synthetic=is_synthetic,
            software_versions=_software_versions(),
        )
        db.add(run)
        db.flush()
        return {"status": "insufficient_data", "target": f"{target_type}:{target_id}"}

    split = split_time_series(y_arr, dt_idx)
    candidates: list[dict[str, Any]] = []
    sw_versions = _software_versions()

    for cls in _candidate_factories(random_seed, non_negative):
        if len(split.train_y) < cls.min_observations:
            continue
        if cls.model_name in ("seasonal_naive", "sarima") and seasonal_period < 4:
            continue
        try:
            model = cls(random_seed=random_seed, non_negative=non_negative)
            model.fit(split.train_y, split.train_dates, freq=freq, seasonal_period=seasonal_period)
            val_fc = model.predict(horizon=len(split.val_y), coverage=coverage)
            val_metrics = evaluate_forecast(split.val_y, val_fc.predicted, val_fc.lower, val_fc.upper)

            candidates.append(
                {
                    "cls": cls,
                    "model_name": cls.model_name,
                    "model_family": cls.model_family,
                    "val_metrics": val_metrics,
                    "hyperparameters": val_fc.hyperparameters,
                    "feature_names": val_fc.feature_names,
                }
            )
        except Exception as exc:
            logger.debug("Skipping %s for %s:%s (%s)", cls.model_name, target_type, target_id, exc)
            continue

    winner, selection_reason = select_best_model(candidates)
    if winner is None:
        return {"status": "failed", "target": f"{target_type}:{target_id}"}

    # Deselect previous selected runs for this exact series
    prev_runs = db.scalars(
        select(ModelRun).where(
            ModelRun.target_type == target_type,
            ModelRun.target_id == target_id,
            ModelRun.location_id == location_id,
            ModelRun.measurement_type == measurement_type,
            ModelRun.is_selected.is_(True),
        )
    ).all()
    for pr in prev_runs:
        pr.is_selected = False
        pr.status = "archived"

    # Evaluate candidates and persist metrics; run full backtest & test evaluation for winner
    selected_run: ModelRun | None = None
    best_model_cls = winner["cls"]

    # Untouched test evaluation for winner using train+val fit
    tv_y = np.concatenate([split.train_y, split.val_y])
    tv_d = split.train_dates.append(split.val_dates)
    test_model = best_model_cls(random_seed=random_seed, non_negative=non_negative)
    test_model.fit(tv_y, tv_d, freq=freq, seasonal_period=seasonal_period)
    test_fc = test_model.predict(horizon=len(split.test_y), coverage=coverage)
    test_metrics = evaluate_forecast(split.test_y, test_fc.predicted, test_fc.lower, test_fc.upper)

    backtest = rolling_origin_backtest(
        values=y_arr,
        dates=dt_idx,
        model_factory=lambda: best_model_cls(random_seed=random_seed, non_negative=non_negative),
        horizon=min(3 if granularity == "monthly" else 1, max(1, len(y_arr) // 8)),
        freq=freq,
        seasonal_period=seasonal_period,
        coverage=coverage,
    )

    # Final refit on all historical observations for future horizon
    final_model = best_model_cls(random_seed=random_seed, non_negative=non_negative)
    final_model.fit(y_arr, dt_idx, freq=freq, seasonal_period=seasonal_period)
    future_fc = final_model.predict(horizon=horizon, coverage=coverage)

    artifact_key = f"{target_type}_{target_id}_loc{location_id or 'all'}_{measurement_type}_{winner['model_name']}"
    artifact_path = save_model_artifact(
        model=final_model,
        metadata={
            "model_name": winner["model_name"],
            "model_family": winner["model_family"],
            "target_type": target_type,
            "target_id": target_id,
            "location_id": location_id,
            "measurement_type": measurement_type,
            "val_metrics": winner["val_metrics"],
            "test_metrics": test_metrics,
            "hyperparameters": future_fc.hyperparameters,
            "software_versions": sw_versions,
            "trained_at": datetime.now(UTC).isoformat(),
            "is_synthetic": is_synthetic,
        },
        artifacts_dir=artifacts_dir,
        artifact_key=artifact_key,
    )

    for cand in candidates:
        is_win = cand["model_name"] == winner["model_name"]
        mr = ModelRun(
            model_name=cand["model_name"],
            model_family=cand["model_family"],
            model_version="1.0.0",
            target_type=target_type,
            target_id=target_id,
            location_id=location_id,
            measurement_type=measurement_type,
            dataset_version_id=dataset_version_id,
            status="selected" if is_win else "trained",
            is_selected=is_win,
            train_start=split.train_dates[0].date(),
            train_end=split.train_dates[-1].date(),
            val_start=split.val_dates[0].date(),
            val_end=split.val_dates[-1].date(),
            test_start=split.test_dates[0].date(),
            test_end=split.test_dates[-1].date(),
            n_observations=len(y_arr),
            random_seed=random_seed,
            artifact_path=str(artifact_path) if is_win else None,
            hyperparameters=cand["hyperparameters"],
            feature_definitions=cand["feature_names"],
            software_versions=sw_versions,
            backtesting_summary=backtest if is_win else {},
            selection_reason=selection_reason if is_win else "Benchmarked during model selection.",
            limitations=(
                "SYNTHETIC DEMO DATA — not real-world forecasts. "
                if is_synthetic
                else ""
            )
            + "Forecasts extrapolate historical patterns and cannot anticipate structural shocks.",
            is_synthetic=is_synthetic,
        )
        db.add(mr)
        db.flush()

        vm = cand["val_metrics"]
        db.add(
            ModelMetric(
                model_run_id=mr.id,
                split="validation",
                mae=vm["mae"],
                rmse=vm["rmse"],
                mape=vm["mape"],
                smape=vm["smape"],
                interval_coverage=vm["interval_coverage"],
                n_points=vm["n_points"],
                notes=vm["notes"],
            )
        )
        if is_win:
            selected_run = mr
            db.add(
                ModelMetric(
                    model_run_id=mr.id,
                    split="test",
                    mae=test_metrics["mae"],
                    rmse=test_metrics["rmse"],
                    mape=test_metrics["mape"],
                    smape=test_metrics["smape"],
                    interval_coverage=test_metrics["interval_coverage"],
                    n_points=test_metrics["n_points"],
                    notes=test_metrics["notes"],
                )
            )
            bm = backtest["metrics"]
            if bm["n_points"] > 0:
                db.add(
                    ModelMetric(
                        model_run_id=mr.id,
                        split="backtest",
                        mae=bm["mae"],
                        rmse=bm["rmse"],
                        mape=bm["mape"],
                        smape=bm["smape"],
                        interval_coverage=bm["interval_coverage"],
                        n_points=bm["n_points"],
                        notes=bm["notes"],
                    )
                )

    if selected_run is not None:
        # Remove old forecasts for same target/location/measurement_type
        fk_col = (
            Forecast.occupation_id
            if target_type == "occupation"
            else (Forecast.industry_id if target_type == "industry" else Forecast.skill_id)
        )
        old_fcs = db.scalars(
            select(Forecast).where(
                fk_col == target_id,
                Forecast.location_id == location_id,
                Forecast.measurement_type == measurement_type,
            )
        ).all()
        for old_f in old_fcs:
            db.delete(old_f)
        db.flush()

        for dt, pred, lo, hi in zip(
            future_fc.dates,
            future_fc.predicted,
            future_fc.lower,
            future_fc.upper,
            strict=False,
        ):
            row_kwargs: dict[str, Any] = {
                "model_run_id": selected_run.id,
                "location_id": location_id,
                "measurement_type": measurement_type,
                "measurement_unit": measurement_unit,
                "forecast_date": dt.date(),
                "predicted_value": round(float(pred), 4),
                "lower_bound": round(float(lo), 4),
                "upper_bound": round(float(hi), 4),
                "interval_coverage": coverage,
                "is_synthetic": is_synthetic,
            }
            if target_type == "occupation":
                row_kwargs["occupation_id"] = target_id
            elif target_type == "industry":
                row_kwargs["industry_id"] = target_id
            else:
                row_kwargs["skill_id"] = target_id
            db.add(Forecast(**row_kwargs))

    db.flush()
    return {
        "status": "selected",
        "target": f"{target_type}:{target_id}",
        "model_name": winner["model_name"],
        "val_rmse": winner["val_metrics"]["rmse"],
        "test_rmse": test_metrics["rmse"],
        "forecast_dates": [d.date() for d in future_fc.dates],
        "forecast_values": future_fc.predicted.tolist(),
        "model_run_id": selected_run.id if selected_run else None,
    }


def train_all_supported_models(
    db: Session,
    artifacts_dir: Path,
    monthly_horizon: int = 36,
    annual_horizon: int = 5,
    max_series_per_group: int | None = None,
) -> dict[str, Any]:
    """Train & evaluate models across occupation, industry, and skill series with sufficient data."""
    summary: dict[str, Any] = {
        "occupations_trained": 0,
        "industries_trained": 0,
        "skills_trained": 0,
        "insufficient_data": 0,
        "turning_points_detected": 0,
        "models_selected": defaultdict(int),
    }

    # 1. Occupation series (aggregate by occupation + location + measurement_type)
    occ_obs = db.scalars(
        select(EmploymentObservation).where(EmploymentObservation.occupation_id.is_not(None))
    ).all()
    occ_groups: dict[tuple[int, int, str, str, str], list[EmploymentObservation]] = defaultdict(list)
    for obs in occ_obs:
        key = (obs.occupation_id, obs.location_id, obs.measurement_type, obs.measurement_unit, obs.granularity)  # type: ignore[arg-type]
        occ_groups[key].append(obs)

    items = list(occ_groups.items())
    if max_series_per_group:
        items = items[:max_series_per_group]

    for (occ_id, loc_id, mtype, munit, gran), rows in items:
        rows_sorted = sorted(rows, key=lambda r: r.observation_period)
        res = _train_and_forecast_series(
            db=db,
            target_type="occupation",
            target_id=occ_id,
            location_id=loc_id,
            measurement_type=mtype,
            measurement_unit=munit,
            dates=[r.observation_period for r in rows_sorted],
            values=[r.measurement_value for r in rows_sorted],
            granularity=gran,
            horizon=monthly_horizon if gran == "monthly" else annual_horizon,
            dataset_version_id=rows_sorted[-1].dataset_version_id,
            is_synthetic=any(r.is_synthetic for r in rows_sorted),
            artifacts_dir=artifacts_dir,
        )
        if res["status"] == "selected":
            summary["occupations_trained"] += 1
            summary["models_selected"][res["model_name"]] += 1
        elif res["status"] == "insufficient_data":
            summary["insufficient_data"] += 1

    # 2. Industry series (aggregate across occupations within industry if direct industry rows absent)
    ind_obs = db.scalars(
        select(EmploymentObservation).where(EmploymentObservation.industry_id.is_not(None))
    ).all()
    ind_groups: dict[tuple[int, int, str, str, str], dict[Any, float]] = defaultdict(lambda: defaultdict(float))
    ind_meta: dict[tuple[int, int, str, str, str], tuple[int | None, bool]] = {}
    for obs in ind_obs:
        if obs.occupation_id is not None and obs.measurement_type not in ("job_posting_count", "employment_level", "vacancy_count"):
            continue
        key = (obs.industry_id, obs.location_id, obs.measurement_type, obs.measurement_unit, obs.granularity)  # type: ignore[arg-type]
        ind_groups[key][obs.observation_period] += obs.measurement_value
        ind_meta[key] = (obs.dataset_version_id, obs.is_synthetic)

    for (ind_id, loc_id, mtype, munit, gran), period_map in ind_groups.items():
        sorted_periods = sorted(period_map.keys())
        vals = [period_map[p] for p in sorted_periods]
        ds_ver, is_synth = ind_meta[(ind_id, loc_id, mtype, munit, gran)]
        res = _train_and_forecast_series(
            db=db,
            target_type="industry",
            target_id=ind_id,
            location_id=loc_id,
            measurement_type=mtype,
            measurement_unit=munit,
            dates=sorted_periods,
            values=vals,
            granularity=gran,
            horizon=monthly_horizon if gran == "monthly" else annual_horizon,
            dataset_version_id=ds_ver,
            is_synthetic=is_synth,
            artifacts_dir=artifacts_dir,
        )
        if res["status"] == "selected":
            summary["industries_trained"] += 1
            summary["models_selected"][res["model_name"]] += 1

        # Industry growth classification & turning points (historical + forecast window)
        growth = analyze_industry_growth(
            dates=sorted_periods,
            values=vals,
            forecast_values=res.get("forecast_values"),
            forecast_dates=res.get("forecast_dates"),
            granularity=gran,
        )
        old_analyses = db.scalars(
            select(IndustryAnalysis).where(
                IndustryAnalysis.industry_id == ind_id,
                IndustryAnalysis.location_id == loc_id,
                IndustryAnalysis.measurement_type == mtype,
            )
        ).all()
        for oa in old_analyses:
            db.delete(oa)
        db.add(
            IndustryAnalysis(
                industry_id=ind_id,
                location_id=loc_id,
                model_run_id=res.get("model_run_id"),
                measurement_type=mtype,
                analysis_start=sorted_periods[0],
                analysis_end=sorted_periods[-1],
                classification=growth["classification"],
                yoy_growth_pct=growth["yoy_growth_pct"],
                mom_growth_pct=growth["mom_growth_pct"],
                cagr_pct=growth["cagr_pct"],
                rolling_growth_pct=growth["rolling_growth_pct"],
                acceleration=growth["acceleration"],
                volatility=growth["volatility"],
                forecast_cagr_pct=growth["forecast_cagr_pct"],
                uncertainty_level=growth["uncertainty_level"],
                summary=growth["summary"],
                details=growth["details"],
                is_synthetic=is_synth,
            )
        )

        old_tps = db.scalars(
            select(IndustryTurningPoint).where(
                IndustryTurningPoint.industry_id == ind_id,
                IndustryTurningPoint.location_id == loc_id,
            )
        ).all()
        for otp in old_tps:
            db.delete(otp)
        hist_tps = detect_turning_points(sorted_periods, vals, "observed_historical", gran)
        fc_tps = []
        if res.get("forecast_dates") and res.get("forecast_values"):
            combined_d = list(sorted_periods) + list(res["forecast_dates"])
            combined_v = list(vals) + list(res["forecast_values"])
            all_fc_tps = detect_turning_points(combined_d, combined_v, "forecast_window", gran)
            last_hist = sorted_periods[-1]
            fc_tps = [tp for tp in all_fc_tps if tp["estimated_date"] > last_hist]
        for tp in [*hist_tps, *fc_tps]:
            db.add(IndustryTurningPoint(industry_id=ind_id, location_id=loc_id, is_synthetic=is_synth, **tp))
            summary["turning_points_detected"] += 1

    # 3. Skill share forecasting (normalized demand share only, global per skill)
    skill_obs = db.scalars(select(SkillObservation)).all()
    skill_groups: dict[int, dict[Any, list[float]]] = defaultdict(lambda: defaultdict(list))
    skill_synth: dict[int, bool] = {}
    skill_ds: dict[int, int | None] = {}
    for so in skill_obs:
        skill_groups[so.skill_id][so.observation_period].append(so.demand_share)
        skill_synth[so.skill_id] = so.is_synthetic
        skill_ds[so.skill_id] = so.dataset_version_id

    for skill_id, p_map in skill_groups.items():
        if len(p_map) < 12:
            continue
        sorted_p = sorted(p_map.keys())
        avg_shares = [float(np.mean(p_map[p])) * 100.0 for p in sorted_p]  # percentage share
        res = _train_and_forecast_series(
            db=db,
            target_type="skill",
            target_id=skill_id,
            location_id=None,
            measurement_type="skill_demand_share",
            measurement_unit="percent_of_postings",
            dates=sorted_p,
            values=avg_shares,
            granularity="monthly",
            horizon=min(24, monthly_horizon),
            dataset_version_id=skill_ds[skill_id],
            is_synthetic=skill_synth[skill_id],
            artifacts_dir=artifacts_dir,
        )
        if res["status"] == "selected":
            summary["skills_trained"] += 1
            summary["models_selected"][res["model_name"]] += 1

    db.commit()
    summary["models_selected"] = dict(summary["models_selected"])
    return summary
