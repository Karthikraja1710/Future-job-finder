"""Dashboard summary and system status endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.config.settings import get_settings
from app.database.session import get_db
from app.services.analytics_service import compute_dashboard_summary, compute_overall_trends
from app.services.scheduler import get_scheduler_status
from ml.forecasting.arima import STATSMODELS_AVAILABLE
from ml.forecasting.prophet_model import PROPHET_AVAILABLE
from ml.forecasting.xgboost_model import SKLEARN_AVAILABLE, XGBOOST_AVAILABLE

router = APIRouter(tags=["Dashboard & System"])


@router.get("/system/status")
def system_status(db: Session = Depends(get_db)):
    settings = get_settings()
    summary = compute_dashboard_summary(db)
    return {
        "app_name": settings.app_name,
        "version": settings.app_version,
        "environment": settings.app_env,
        "database_dialect": "sqlite" if settings.is_sqlite else "postgresql",
        "llm_provider": settings.llm_provider,
        "statsmodels_available": STATSMODELS_AVAILABLE,
        "sklearn_available": SKLEARN_AVAILABLE,
        "xgboost_available": XGBOOST_AVAILABLE,
        "prophet_available": PROPHET_AVAILABLE,
        "has_real_data": summary["has_real_data"],
        "has_synthetic_data": summary["has_synthetic_data"],
        "scheduler": get_scheduler_status(),
        "kpis": summary["kpis"],
    }


@router.get("/dashboard/summary")
def dashboard_summary(db: Session = Depends(get_db)):
    return compute_dashboard_summary(db)


@router.get("/dashboard/trends")
def dashboard_trends(
    measurement_type: str = Query(default="job_posting_count"),
    db: Session = Depends(get_db),
):
    return compute_overall_trends(db, measurement_type=measurement_type)
