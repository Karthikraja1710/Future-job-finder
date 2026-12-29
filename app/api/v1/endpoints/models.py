"""ML model registry, evaluation metrics, and backtesting endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.database.models import Industry, Location, ModelMetric, ModelRun, Occupation, Skill
from app.database.session import get_db

router = APIRouter(prefix="/models", tags=["Models & Evaluation"])


def _target_label(db: Session, target_type: str, target_id: int) -> str:
    if target_type == "occupation":
        obj = db.get(Occupation, target_id)
        return obj.title if obj else f"Occupation #{target_id}"
    if target_type == "industry":
        obj = db.get(Industry, target_id)
        return obj.name if obj else f"Industry #{target_id}"
    obj = db.get(Skill, target_id)
    return obj.name if obj else f"Skill #{target_id}"


@router.get("")
def list_models(
    selected_only: bool = Query(default=False),
    target_type: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=40, ge=1, le=100),
    db: Session = Depends(get_db),
):
    stmt = select(ModelRun)
    if selected_only:
        stmt = stmt.where(ModelRun.is_selected.is_(True))
    if target_type:
        stmt = stmt.where(ModelRun.target_type == target_type)
    runs = db.scalars(stmt.order_by(desc(ModelRun.is_selected), desc(ModelRun.trained_at))).all()

    total = len(runs)
    slice_runs = runs[(page - 1) * page_size : page * page_size]
    loc_map = {loc.id: loc.name for loc in db.scalars(select(Location)).all()}

    items = []
    for r in slice_runs:
        val_m = db.scalar(
            select(ModelMetric).where(ModelMetric.model_run_id == r.id, ModelMetric.split == "validation")
        )
        test_m = db.scalar(
            select(ModelMetric).where(ModelMetric.model_run_id == r.id, ModelMetric.split == "test")
        )
        items.append(
            {
                "id": r.id,
                "model_name": r.model_name,
                "model_family": r.model_family,
                "model_version": r.model_version,
                "target_type": r.target_type,
                "target_id": r.target_id,
                "target_label": _target_label(db, r.target_type, r.target_id),
                "location_name": loc_map.get(r.location_id) if r.location_id else "Global",
                "measurement_type": r.measurement_type,
                "status": r.status,
                "is_selected": r.is_selected,
                "train_period": f"{r.train_start} to {r.train_end}" if r.train_start else None,
                "val_period": f"{r.val_start} to {r.val_end}" if r.val_start else None,
                "test_period": f"{r.test_start} to {r.test_end}" if r.test_start else None,
                "n_observations": r.n_observations,
                "val_mae": val_m.mae if val_m else None,
                "val_rmse": val_m.rmse if val_m else None,
                "val_mape": val_m.mape if val_m else None,
                "val_smape": val_m.smape if val_m else None,
                "test_rmse": test_m.rmse if test_m else None,
                "test_interval_coverage": test_m.interval_coverage if test_m else None,
                "selection_reason": r.selection_reason,
                "is_synthetic": r.is_synthetic,
                "trained_at": r.trained_at.isoformat(),
            }
        )
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/{model_run_id}/metrics")
def get_model_metrics(model_run_id: int, db: Session = Depends(get_db)):
    mr = db.get(ModelRun, model_run_id)
    if not mr:
        raise HTTPException(status_code=404, detail="Model run not found.")
    metrics = db.scalars(select(ModelMetric).where(ModelMetric.model_run_id == model_run_id)).all()
    return {
        "model_run_id": mr.id,
        "model_name": mr.model_name,
        "model_family": mr.model_family,
        "target_label": _target_label(db, mr.target_type, mr.target_id),
        "hyperparameters": mr.hyperparameters,
        "feature_definitions": mr.feature_definitions,
        "software_versions": mr.software_versions,
        "selection_reason": mr.selection_reason,
        "limitations": mr.limitations,
        "metrics": [
            {
                "split": m.split,
                "mae": m.mae,
                "rmse": m.rmse,
                "mape": m.mape,
                "smape": m.smape,
                "interval_coverage": m.interval_coverage,
                "n_points": m.n_points,
                "notes": m.notes,
            }
            for m in metrics
        ],
    }


@router.get("/{model_run_id}/backtesting")
def get_model_backtesting(model_run_id: int, db: Session = Depends(get_db)):
    mr = db.get(ModelRun, model_run_id)
    if not mr:
        raise HTTPException(status_code=404, detail="Model run not found.")
    return {
        "model_run_id": mr.id,
        "model_name": mr.model_name,
        "target_label": _target_label(db, mr.target_type, mr.target_id),
        "backtesting": mr.backtesting_summary or {"folds": [], "residuals": [], "metrics": {}},
    }
