"""Protected administrative endpoints for uploads, ingestion, training, and logs."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.dependencies import require_admin
from app.config.settings import get_settings
from app.database.models import AuditLog, IngestionRun, User
from app.database.session import get_db, session_scope
from app.schemas.api_schemas import IngestionRunRequest, TrainModelsRequest
from app.utils.common import create_task, get_task, list_tasks, save_validated_upload, update_task
from data_pipeline.ingestion.api_loader import WorldBankAPILoader
from data_pipeline.ingestion.base import DatasetMetadata
from data_pipeline.ingestion.csv_loader import FileLoader
from data_pipeline.pipeline import ingest_observation_bundle
from ml.training.trainer import train_all_supported_models

router = APIRouter(prefix="/admin", tags=["Admin (Protected)"])


def _bg_ingest_world_bank(task_id: str, countries: list[str] | None, start_year: int, end_year: int) -> None:
    update_task(task_id, "running")
    try:
        settings = get_settings()
        loader = WorldBankAPILoader(
            countries=countries,
            start_year=start_year,
            end_year=end_year,
            data_dir=settings.data_dir,
        )
        bundle = loader.load()
        with session_scope() as db:
            run = ingest_observation_bundle(
                db, bundle, trigger_type="admin_api", processed_dir=settings.data_dir / "processed"
            )
            update_task(
                task_id,
                "completed",
                result={
                    "ingestion_run_id": run.id,
                    "records_inserted": run.records_inserted,
                    "records_updated": run.records_updated,
                    "records_read": run.records_read,
                },
            )
    except Exception as exc:
        update_task(task_id, "failed", error=str(exc))


def _bg_train_models(task_id: str, monthly_horizon: int, annual_horizon: int) -> None:
    update_task(task_id, "running")
    try:
        settings = get_settings()
        with session_scope() as db:
            summary = train_all_supported_models(
                db=db,
                artifacts_dir=settings.artifacts_dir,
                monthly_horizon=monthly_horizon,
                annual_horizon=annual_horizon,
            )
            update_task(task_id, "completed", result=summary)
    except Exception as exc:
        update_task(task_id, "failed", error=str(exc))


@router.post("/datasets/upload")
async def upload_dataset(
    file: UploadFile = File(...),
    dataset_name: str = Form(...),
    source_code: str = Form(default="manual_upload"),
    license_name: str = Form(default="User-provided dataset"),
    measurement_type: str = Form(default="job_posting_count"),
    granularity: str = Form(default="monthly"),
    is_synthetic: bool = Form(default=False),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    saved_path: Path = await save_validated_upload(file, settings.data_dir / "raw", settings.max_upload_bytes)
    meta = DatasetMetadata(
        source_code=source_code,
        source_name=f"Manual Upload ({source_code})",
        dataset_name=dataset_name,
        license=license_name,
        retrieval_date=datetime.now(UTC),
        granularity=granularity,
        measurement_type=measurement_type,
        version_tag=f"u-{datetime.now(UTC).strftime('%Y%m%d%H%M%S')}",
        is_synthetic=is_synthetic,
    )
    bundle = FileLoader(saved_path, meta).load()
    run = ingest_observation_bundle(
        db, bundle, trigger_type="admin_upload", processed_dir=settings.data_dir / "processed"
    )
    db.add(
        AuditLog(
            user_id=admin.id,
            action="dataset_upload",
            resource_type="ingestion_run",
            resource_id=str(run.id),
            details={"dataset_name": dataset_name, "rows": run.records_read},
        )
    )
    db.commit()
    return {
        "ingestion_run_id": run.id,
        "status": run.status,
        "records_read": run.records_read,
        "records_inserted": run.records_inserted,
        "records_updated": run.records_updated,
        "logs": run.logs,
    }


@router.post("/ingestion/run")
def run_ingestion(
    payload: IngestionRunRequest,
    background_tasks: BackgroundTasks,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if payload.source_code != "world_bank_v2":
        raise HTTPException(
            status_code=400,
            detail=f"Automated API sync is currently enabled for 'world_bank_v2'. Use dataset upload for '{payload.source_code}'.",
        )
    requested_end = payload.end_year or datetime.now(UTC).year
    task_id = create_task("ingestion", f"World Bank API v2 sync ({payload.start_year}-{requested_end})")
    background_tasks.add_task(_bg_ingest_world_bank, task_id, payload.countries, payload.start_year, requested_end)
    db.add(AuditLog(user_id=admin.id, action="ingestion_run", resource_type="task", resource_id=task_id))
    db.commit()
    return {"task_id": task_id, "status": "pending"}


@router.post("/models/train")
def trigger_model_training(
    payload: TrainModelsRequest,
    background_tasks: BackgroundTasks,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    task_id = create_task("training", f"Train forecasting suite (monthly={payload.monthly_horizon}m, annual={payload.annual_horizon}y)")
    background_tasks.add_task(_bg_train_models, task_id, payload.monthly_horizon, payload.annual_horizon)
    db.add(AuditLog(user_id=admin.id, action="models_train", resource_type="task", resource_id=task_id))
    db.commit()
    return {"task_id": task_id, "status": "pending"}


@router.post("/forecasts/generate")
def trigger_forecast_regeneration(
    payload: TrainModelsRequest,
    background_tasks: BackgroundTasks,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    task_id = create_task("forecast_regeneration", "Regenerate forecasts and industry turning points")
    background_tasks.add_task(_bg_train_models, task_id, payload.monthly_horizon, payload.annual_horizon)
    db.add(AuditLog(user_id=admin.id, action="forecasts_generate", resource_type="task", resource_id=task_id))
    db.commit()
    return {"task_id": task_id, "status": "pending"}


@router.get("/tasks/{task_id}")
def get_admin_task(task_id: str, _admin: User = Depends(require_admin)):
    task = get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")
    return task


@router.get("/overview")
def admin_overview(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    runs = db.scalars(select(IngestionRun).order_by(desc(IngestionRun.started_at)).limit(15)).all()
    logs = db.scalars(select(AuditLog).order_by(desc(AuditLog.created_at)).limit(25)).all()
    return {
        "tasks": list_tasks(),
        "ingestion_runs": [
            {
                "id": r.id,
                "source_code": r.source_code,
                "status": r.status,
                "records_read": r.records_read,
                "records_inserted": r.records_inserted,
                "records_updated": r.records_updated,
                "started_at": r.started_at.isoformat(),
                "error_message": r.error_message,
            }
            for r in runs
        ],
        "audit_logs": [
            {
                "id": log.id,
                "action": log.action,
                "resource_type": log.resource_type,
                "resource_id": log.resource_id,
                "status": log.status,
                "created_at": log.created_at.isoformat(),
            }
            for log in logs
        ],
    }
