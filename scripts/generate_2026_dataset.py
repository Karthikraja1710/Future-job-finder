"""Generate a separate, clearly labeled 2026 macro labour indicator dataset via forecasting.

- Keeps ALL actual World Bank 2000-2025 rows untouched.
- Trains chronological forecasters on each country/indicator real series (2000-2025) and selects
  the best model by validation RMSE against baselines.
- Persists 2026 estimates under source_code='macro_forecast_2026' (is_synthetic=True) in the exact
  same employment_observations schema, AND exports a CSV report to data/sample/.
- Skips any (location, measurement_type) that already has official real 2026 World Bank data.
"""

from __future__ import annotations

import sys
from collections import defaultdict
from datetime import UTC, date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
import pandas as pd
from sqlalchemy import select

import app.database.models  # noqa: F401
from app.config.settings import get_settings
from app.database.base import Base
from app.database.models import DataSource, EmploymentObservation, Location
from app.database.session import engine, session_scope
from data_pipeline.ingestion.base import DatasetMetadata, RawDatasetBundle, persist_raw_snapshot
from data_pipeline.pipeline import ingest_observation_bundle, seed_reference_catalogs
from ml.evaluation.backtesting import split_time_series
from ml.evaluation.metrics import evaluate_forecast
from ml.evaluation.model_selection import select_best_model
from ml.forecasting.arima import (
    STATSMODELS_AVAILABLE,
    ARIMAForecaster,
    ExponentialSmoothingForecaster,
)
from ml.forecasting.baselines import DriftForecaster, MovingAverageForecaster, NaiveForecaster
from ml.forecasting.xgboost_model import LinearRegressionForecaster

TARGET_YEAR = 2026
TARGET_DATE = date(TARGET_YEAR, 1, 1)


def _forecast_one_series(dates: list[date], values: list[float]) -> dict:
    dt_idx = pd.DatetimeIndex(pd.to_datetime(dates))
    y = np.asarray(values, dtype=float)
    split = split_time_series(y, dt_idx, val_ratio=0.18, test_ratio=0.12, min_val=2, min_test=2)

    factories = [
        NaiveForecaster,
        MovingAverageForecaster,
        DriftForecaster,
        LinearRegressionForecaster,
    ]
    if STATSMODELS_AVAILABLE:
        factories.extend([ExponentialSmoothingForecaster, ARIMAForecaster])

    candidates = []
    for cls in factories:
        if len(split.train_y) < cls.min_observations:
            continue
        try:
            m = cls(random_seed=42, non_negative=True)
            m.fit(split.train_y, split.train_dates, freq="YS", seasonal_period=1)
            val_fc = m.predict(horizon=len(split.val_y), coverage=0.80)
            metrics = evaluate_forecast(split.val_y, val_fc.predicted, val_fc.lower, val_fc.upper)
            candidates.append(
                {
                    "cls": cls,
                    "model_name": cls.model_name,
                    "model_family": cls.model_family,
                    "val_metrics": metrics,
                }
            )
        except Exception:
            continue

    winner, reason = select_best_model(candidates)
    if winner is None:
        # Safe honest fallback to last observation
        last_val = float(y[-1])
        return {
            "predicted": round(max(0.0, min(100.0, last_val)), 3),
            "lower": round(max(0.0, last_val * 0.9), 3),
            "upper": round(min(100.0, last_val * 1.1), 3),
            "model_name": "naive_fallback",
            "val_rmse": None,
            "reason": "Fallback to last observed value.",
        }

    final_model = winner["cls"](random_seed=42, non_negative=True)
    final_model.fit(y, dt_idx, freq="YS", seasonal_period=1)
    fc = final_model.predict(horizon=1, coverage=0.80)
    pred = float(np.clip(fc.predicted[0], 0.0, 100.0))
    low = float(np.clip(fc.lower[0], 0.0, pred))
    high = float(np.clip(fc.upper[0], pred, 100.0))
    return {
        "predicted": round(pred, 3),
        "lower": round(low, 3),
        "upper": round(high, 3),
        "model_name": winner["model_name"],
        "val_rmse": winner["val_metrics"]["rmse"],
        "reason": reason,
    }


def main() -> None:
    settings = get_settings()
    settings.ensure_directories()
    Base.metadata.create_all(bind=engine)

    with session_scope() as db:
        seed_reference_catalogs(db)
        wb_source = db.scalar(select(DataSource).where(DataSource.code == "world_bank_v2"))
        if not wb_source:
            raise RuntimeError("world_bank_v2 source missing. Run scripts/ingest_data.py first.")

        loc_map = {loc.id: loc for loc in db.scalars(select(Location)).all()}
        real_obs = db.scalars(
            select(EmploymentObservation).where(
                EmploymentObservation.source_id == wb_source.id,
                EmploymentObservation.is_synthetic.is_(False),
            )
        ).all()

        if not real_obs:
            raise RuntimeError("No real World Bank 2000-2025 rows found. Run scripts/ingest_data.py first.")

        # Track series that already have REAL official 2026 data so we never estimate over official numbers
        has_real_2026 = {
            (o.location_id, o.measurement_type)
            for o in real_obs
            if o.observation_period == TARGET_DATE
        }

        groups: dict[tuple[int, str, str], list[EmploymentObservation]] = defaultdict(list)
        for o in real_obs:
            if o.observation_period < TARGET_DATE:
                groups[(o.location_id, o.measurement_type, o.measurement_unit)].append(o)

        db_rows: list[dict] = []
        export_rows: list[dict] = []
        model_counts: dict[str, int] = defaultdict(int)

        for (loc_id, mtype, munit), obs_list in sorted(groups.items(), key=lambda x: (x[0][0], x[0][1])):
            if (loc_id, mtype) in has_real_2026:
                continue
            obs_sorted = sorted(obs_list, key=lambda r: r.observation_period)
            if len(obs_sorted) < 8:
                continue
            loc = loc_map.get(loc_id)
            if not loc:
                continue

            dates = [r.observation_period for r in obs_sorted]
            vals = [r.measurement_value for r in obs_sorted]
            fc = _forecast_one_series(dates, vals)
            model_counts[fc["model_name"]] += 1

            # Standard employment_observations schema row (tagged is_synthetic=True)
            db_rows.append(
                {
                    "location_code": loc.code,
                    "location_name": loc.name,
                    "country_code": loc.country_code,
                    "country_name": loc.country_name,
                    "observation_period": TARGET_DATE.isoformat(),
                    "granularity": "annual",
                    "measurement_type": mtype,
                    "measurement_value": fc["predicted"],
                    "measurement_unit": munit,
                    "is_synthetic": True,
                }
            )
            export_rows.append(
                {
                    "country_code": loc.code,
                    "country_name": loc.name,
                    "observation_period": TARGET_DATE.isoformat(),
                    "measurement_type": mtype,
                    "measurement_unit": munit,
                    "estimated_value_2026": fc["predicted"],
                    "lower_80": fc["lower"],
                    "upper_80": fc["upper"],
                    "last_actual_year": dates[-1].year,
                    "last_actual_value": round(vals[-1], 3),
                    "model_used": fc["model_name"],
                    "validation_rmse": fc["val_rmse"],
                    "data_status": "Forecast/Estimated",
                    "is_synthetic": True,
                    "source_basis": f"World Bank API v2 ({dates[0].year}-{dates[-1].year})",
                }
            )

        if not db_rows:
            print("All countries/indicators already have official 2026 World Bank observations; nothing estimated.")
            return

        df_db = pd.DataFrame(db_rows)
        df_export = pd.DataFrame(export_rows)
        csv_path = settings.data_dir / "sample" / "labour_indicators_2026_estimated.csv"
        df_export.to_csv(csv_path, index=False)

        countries_covered = sorted(df_export["country_code"].unique().tolist())
        meta = DatasetMetadata(
            source_code="macro_forecast_2026",
            source_name="Estimated 2026 Labour Indicators (Model Forecast from World Bank 2000-2025)",
            dataset_name="Estimated 2026 Labour Indicators (Forecast from World Bank 2000-2025)",
            source_url="https://api.worldbank.org/v2",
            license="Derivative Forecast Estimate (MIT; based on CC BY 4.0 World Bank data)",
            publication_date=date.today(),
            retrieval_date=datetime.now(UTC),
            observation_start=TARGET_DATE,
            observation_end=TARGET_DATE,
            geographic_coverage=", ".join(countries_covered),
            granularity="annual",
            measurement_type="macro_labor_indicators",
            version_tag="est-2026-v1",
            is_synthetic=True,
            limitations=(
                "FORECAST / ESTIMATED — NOT OFFICIAL WORLD BANK 2026 DATA. Generated via chronological "
                "time-series model selection on actual World Bank 2000-2025 observations. "
                "Automatically replaced when official World Bank 2026 data is published."
            ),
            extra={
                "data_status": "Forecast/Estimated",
                "countries": countries_covered,
                "models_selected": dict(model_counts),
                "export_csv": str(csv_path),
            },
        )
        raw_path, checksum = persist_raw_snapshot(df_db, meta, settings.data_dir, "macro_forecast_2026")
        bundle = RawDatasetBundle(dataframe=df_db, metadata=meta, raw_file_path=raw_path, checksum_sha256=checksum)
        run = ingest_observation_bundle(
            db,
            bundle,
            trigger_type="forecast_2026",
            processed_dir=settings.data_dir / "processed",
        )
        print(
            f"[FORECAST 2026] IngestionRun #{run.id} [{run.status}]: "
            f"countries={len(countries_covered)} ({', '.join(countries_covered)}), "
            f"rows={len(df_db)}, inserted={run.records_inserted}, updated={run.records_updated}, "
            f"skipped={run.records_skipped}"
        )
        print(f"Models selected: {dict(model_counts)}")
        print(f"Standalone CSV exported: {csv_path}")


if __name__ == "__main__":
    main()
