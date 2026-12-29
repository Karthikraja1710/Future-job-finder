"""Data sources, dataset registry, and data quality endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.database.models import DataQualityReport, DatasetVersion, DataSource
from app.database.session import get_db

router = APIRouter(tags=["Data Sources"])


@router.get("/sources")
def list_sources(db: Session = Depends(get_db)):
    sources = db.scalars(select(DataSource).order_by(DataSource.is_synthetic, DataSource.name)).all()
    return {
        "items": [
            {
                "id": s.id,
                "code": s.code,
                "name": s.name,
                "source_type": s.source_type,
                "source_url": s.source_url,
                "license": s.license,
                "auth_required": s.auth_required,
                "geographic_coverage": s.geographic_coverage,
                "granularity": s.granularity,
                "description": s.description,
                "limitations": s.limitations,
                "is_synthetic": s.is_synthetic,
            }
            for s in sources
        ],
        "total": len(sources),
    }


@router.get("/datasets")
def list_datasets(db: Session = Depends(get_db)):
    src_map = {s.id: s for s in db.scalars(select(DataSource)).all()}
    datasets = db.scalars(select(DatasetVersion).order_by(desc(DatasetVersion.retrieval_date))).all()
    items = []
    for ds in datasets:
        dq = db.scalar(
            select(DataQualityReport)
            .where(DataQualityReport.dataset_version_id == ds.id)
            .order_by(desc(DataQualityReport.created_at))
        )
        src = src_map.get(ds.source_id)
        items.append(
            {
                "id": ds.id,
                "source_name": src.name if src else "Unknown",
                "source_url": src.source_url if src else None,
                "dataset_name": ds.dataset_name,
                "version_tag": ds.version_tag,
                "publication_date": str(ds.publication_date) if ds.publication_date else None,
                "retrieval_date": ds.retrieval_date.isoformat(),
                "observation_start": str(ds.observation_start) if ds.observation_start else None,
                "observation_end": str(ds.observation_end) if ds.observation_end else None,
                "geographic_coverage": ds.geographic_coverage,
                "data_granularity": ds.data_granularity,
                "measurement_type": ds.measurement_type,
                "license": ds.license,
                "record_count": ds.record_count,
                "quality_score": dq.quality_score if dq else None,
                "limitations": ds.limitations,
                "is_synthetic": ds.is_synthetic,
            }
        )
    return {"items": items, "total": len(items)}


@router.get("/datasets/{dataset_id}/quality")
def get_dataset_quality(dataset_id: int, db: Session = Depends(get_db)):
    ds = db.get(DatasetVersion, dataset_id)
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    dq = db.scalar(
        select(DataQualityReport)
        .where(DataQualityReport.dataset_version_id == dataset_id)
        .order_by(desc(DataQualityReport.created_at))
    )
    if not dq:
        return {"dataset_id": dataset_id, "dataset_name": ds.dataset_name, "report": None}
    return {
        "dataset_id": dataset_id,
        "dataset_name": ds.dataset_name,
        "is_synthetic": ds.is_synthetic,
        "report": {
            "total_records": dq.total_records,
            "valid_records": dq.valid_records,
            "duplicate_records": dq.duplicate_records,
            "missing_values_count": dq.missing_values_count,
            "removed_records": dq.removed_records,
            "quality_score": dq.quality_score,
            "coverage_summary": dq.coverage_summary,
            "warnings": dq.warnings,
            "column_stats": dq.column_stats,
        },
    }
