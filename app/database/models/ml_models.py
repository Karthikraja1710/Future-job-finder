"""ML model runs, metrics, forecasts, industry analyses, and turning points ORM models."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, utcnow


class ModelRun(Base, TimestampMixin):
    __tablename__ = "model_runs"
    __table_args__ = (
        CheckConstraint(
            "target_type IN ('occupation', 'industry', 'skill')",
            name="valid_model_target_type",
        ),
        CheckConstraint(
            "status IN ('trained', 'selected', 'insufficient_data', 'failed', 'archived')",
            name="valid_model_status",
        ),
        Index("ix_model_runs_target_selected", "target_type", "target_id", "is_selected"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    model_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    model_family: Mapped[str] = mapped_column(String(40), nullable=False)  # baseline, statistical, ml
    model_version: Mapped[str] = mapped_column(String(40), nullable=False, default="1.0.0")
    target_type: Mapped[str] = mapped_column(String(30), nullable=False)
    target_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    location_id: Mapped[int | None] = mapped_column(
        ForeignKey("locations.id", ondelete="SET NULL"), index=True
    )
    measurement_type: Mapped[str] = mapped_column(String(64), nullable=False)
    dataset_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("dataset_versions.id", ondelete="SET NULL"), index=True
    )
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="trained")
    is_selected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    train_start: Mapped[date | None] = mapped_column(Date)
    train_end: Mapped[date | None] = mapped_column(Date)
    val_start: Mapped[date | None] = mapped_column(Date)
    val_end: Mapped[date | None] = mapped_column(Date)
    test_start: Mapped[date | None] = mapped_column(Date)
    test_end: Mapped[date | None] = mapped_column(Date)
    n_observations: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    random_seed: Mapped[int] = mapped_column(Integer, default=42, nullable=False)
    artifact_path: Mapped[str | None] = mapped_column(String(500))
    hyperparameters: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    feature_definitions: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    software_versions: Mapped[dict[str, str]] = mapped_column(JSON, default=dict, nullable=False)
    backtesting_summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    selection_reason: Mapped[str | None] = mapped_column(Text)
    limitations: Mapped[str | None] = mapped_column(Text)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    trained_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    metrics: Mapped[list[ModelMetric]] = relationship(
        back_populates="model_run", cascade="all, delete-orphan"
    )
    forecasts: Mapped[list[Forecast]] = relationship(
        back_populates="model_run", cascade="all, delete-orphan"
    )


class ModelMetric(Base, TimestampMixin):
    __tablename__ = "model_metrics"
    __table_args__ = (
        CheckConstraint(
            "split IN ('validation', 'test', 'backtest')",
            name="valid_metric_split",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    model_run_id: Mapped[int] = mapped_column(
        ForeignKey("model_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    split: Mapped[str] = mapped_column(String(20), nullable=False)
    mae: Mapped[float | None] = mapped_column(Float)
    rmse: Mapped[float | None] = mapped_column(Float)
    mape: Mapped[float | None] = mapped_column(Float)
    smape: Mapped[float | None] = mapped_column(Float)
    interval_coverage: Mapped[float | None] = mapped_column(Float)
    n_points: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)

    model_run: Mapped[ModelRun] = relationship(back_populates="metrics")


class Forecast(Base, TimestampMixin):
    __tablename__ = "forecasts"
    __table_args__ = (
        CheckConstraint(
            "(CASE WHEN occupation_id IS NOT NULL THEN 1 ELSE 0 END + "
            "CASE WHEN industry_id IS NOT NULL THEN 1 ELSE 0 END + "
            "CASE WHEN skill_id IS NOT NULL THEN 1 ELSE 0 END) = 1",
            name="exactly_one_forecast_target",
        ),
        CheckConstraint(
            "lower_bound <= predicted_value AND predicted_value <= upper_bound",
            name="ordered_prediction_interval",
        ),
        Index(
            "ix_forecasts_occ_loc_date",
            "occupation_id",
            "location_id",
            "measurement_type",
            "forecast_date",
        ),
        Index(
            "ix_forecasts_ind_loc_date",
            "industry_id",
            "location_id",
            "measurement_type",
            "forecast_date",
        ),
        Index(
            "ix_forecasts_skill_date",
            "skill_id",
            "forecast_date",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    model_run_id: Mapped[int] = mapped_column(
        ForeignKey("model_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    occupation_id: Mapped[int | None] = mapped_column(
        ForeignKey("occupations.id", ondelete="CASCADE"), index=True
    )
    industry_id: Mapped[int | None] = mapped_column(
        ForeignKey("industries.id", ondelete="CASCADE"), index=True
    )
    skill_id: Mapped[int | None] = mapped_column(
        ForeignKey("skills.id", ondelete="CASCADE"), index=True
    )
    location_id: Mapped[int | None] = mapped_column(
        ForeignKey("locations.id", ondelete="SET NULL"), index=True
    )
    measurement_type: Mapped[str] = mapped_column(String(64), nullable=False)
    measurement_unit: Mapped[str] = mapped_column(String(40), nullable=False)
    forecast_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    predicted_value: Mapped[float] = mapped_column(Float, nullable=False)
    lower_bound: Mapped[float] = mapped_column(Float, nullable=False)
    upper_bound: Mapped[float] = mapped_column(Float, nullable=False)
    interval_coverage: Mapped[float] = mapped_column(Float, nullable=False, default=0.80)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    forecast_generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    model_run: Mapped[ModelRun] = relationship(back_populates="forecasts")


class IndustryAnalysis(Base, TimestampMixin):
    __tablename__ = "industry_analyses"
    __table_args__ = (
        CheckConstraint(
            "classification IN ('emerging', 'growing', 'stable', 'slowing', 'declining', 'insufficient_evidence')",
            name="valid_industry_classification",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    industry_id: Mapped[int] = mapped_column(
        ForeignKey("industries.id", ondelete="CASCADE"), nullable=False, index=True
    )
    location_id: Mapped[int | None] = mapped_column(
        ForeignKey("locations.id", ondelete="SET NULL"), index=True
    )
    model_run_id: Mapped[int | None] = mapped_column(
        ForeignKey("model_runs.id", ondelete="SET NULL")
    )
    measurement_type: Mapped[str] = mapped_column(String(64), nullable=False)
    analysis_start: Mapped[date | None] = mapped_column(Date)
    analysis_end: Mapped[date | None] = mapped_column(Date)
    classification: Mapped[str] = mapped_column(String(30), nullable=False)
    yoy_growth_pct: Mapped[float | None] = mapped_column(Float)
    mom_growth_pct: Mapped[float | None] = mapped_column(Float)
    cagr_pct: Mapped[float | None] = mapped_column(Float)
    rolling_growth_pct: Mapped[float | None] = mapped_column(Float)
    acceleration: Mapped[float | None] = mapped_column(Float)
    volatility: Mapped[float | None] = mapped_column(Float)
    forecast_cagr_pct: Mapped[float | None] = mapped_column(Float)
    uncertainty_level: Mapped[str] = mapped_column(String(20), nullable=False, default="moderate")
    summary: Mapped[str | None] = mapped_column(Text)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class IndustryTurningPoint(Base, TimestampMixin):
    __tablename__ = "industry_turning_points"
    __table_args__ = (
        CheckConstraint(
            "point_type IN ('observed_historical', 'forecast_window')",
            name="valid_turning_point_type",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    industry_id: Mapped[int] = mapped_column(
        ForeignKey("industries.id", ondelete="CASCADE"), nullable=False, index=True
    )
    location_id: Mapped[int | None] = mapped_column(
        ForeignKey("locations.id", ondelete="SET NULL"), index=True
    )
    point_type: Mapped[str] = mapped_column(String(30), nullable=False)
    direction: Mapped[str] = mapped_column(String(40), nullable=False)  # slowdown, peak_window, acceleration, trough
    estimated_date: Mapped[date] = mapped_column(Date, nullable=False)
    window_start: Mapped[date | None] = mapped_column(Date)
    window_end: Mapped[date | None] = mapped_column(Date)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    method: Mapped[str] = mapped_column(String(80), nullable=False)
    evidence_summary: Mapped[str] = mapped_column(Text, nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
