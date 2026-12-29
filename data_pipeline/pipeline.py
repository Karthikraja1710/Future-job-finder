"""End-to-end data ingestion, preprocessing, quality scoring, and DB persistence pipeline."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import (
    DataQualityReport,
    DatasetVersion,
    DataSource,
    EmploymentObservation,
    Industry,
    IngestionRun,
    Location,
    Occupation,
    OccupationAlias,
)
from data_pipeline.ingestion.base import RawDatasetBundle
from data_pipeline.ingestion.source_registry import VERIFIED_SOURCES
from data_pipeline.preprocessing.cleaning import clean_observation_dataframe
from data_pipeline.preprocessing.normalization import normalize_observations_frame
from data_pipeline.preprocessing.taxonomies import (
    INDUSTRY_TAXONOMY,
    LOCATION_TAXONOMY,
    OCCUPATION_TAXONOMY,
)
from data_pipeline.preprocessing.validation import compute_quality_report

logger = logging.getLogger(__name__)


def seed_reference_catalogs(db: Session) -> dict[str, int]:
    """Ensure verified data sources, industries, occupations, aliases, and locations exist."""
    counts = {"sources": 0, "industries": 0, "occupations": 0, "locations": 0}

    for item in VERIFIED_SOURCES:
        existing = db.scalar(select(DataSource).where(DataSource.code == item["code"]))
        if not existing:
            db.add(DataSource(**item))
            counts["sources"] += 1
    db.flush()

    industry_by_code: dict[str, Industry] = {}
    for item in INDUSTRY_TAXONOMY:
        existing = db.scalar(select(Industry).where(Industry.code == item["code"]))
        if not existing:
            existing = Industry(**item)
            db.add(existing)
            counts["industries"] += 1
        industry_by_code[item["code"]] = existing
    db.flush()

    for item in OCCUPATION_TAXONOMY:
        existing = db.scalar(select(Occupation).where(Occupation.code == item["code"]))
        if not existing:
            ind = industry_by_code.get(item["industry_code"])
            existing = Occupation(
                code=item["code"],
                title=item["title"],
                industry_id=ind.id if ind else None,
                taxonomy_system=item["taxonomy_system"],
                experience_level=item["experience_level"],
                education_requirement=item["education_requirement"],
                description=item["description"],
                interest_tags=item["interest_tags"],
                core_skills=item["core_skills"],
                taxonomy_mappings=item["taxonomy_mappings"],
            )
            db.add(existing)
            db.flush()
            counts["occupations"] += 1
        for alias in item.get("aliases", []):
            has_alias = db.scalar(select(OccupationAlias).where(OccupationAlias.alias == alias))
            if not has_alias:
                db.add(OccupationAlias(occupation_id=existing.id, alias=alias, source="taxonomy"))

    loc_by_code: dict[str, Location] = {}
    for item in LOCATION_TAXONOMY:
        existing = db.scalar(select(Location).where(Location.code == item["code"]))
        if not existing:
            existing = Location(**item)
            db.add(existing)
            counts["locations"] += 1
        loc_by_code[item["code"]] = existing
    db.flush()

    # Link Indian states to India parent record
    ind_parent = loc_by_code.get("IND")
    if ind_parent:
        for code, loc in loc_by_code.items():
            if code.startswith("IND-") and loc.parent_id is None:
                loc.parent_id = ind_parent.id
    db.commit()
    return counts


def ingest_observation_bundle(
    db: Session,
    bundle: RawDatasetBundle,
    trigger_type: str = "manual",
    processed_dir: Path | None = None,
) -> IngestionRun:
    """Clean, validate, persist observations & quality report for a RawDatasetBundle."""
    seed_reference_catalogs(db)
    meta = bundle.metadata

    source = db.scalar(select(DataSource).where(DataSource.code == meta.source_code))
    if not source:
        source = DataSource(
            code=meta.source_code,
            name=meta.source_name,
            source_type="synthetic" if meta.is_synthetic else "csv",
            source_url=meta.source_url,
            license=meta.license,
            is_synthetic=meta.is_synthetic,
            limitations=meta.limitations,
        )
        db.add(source)
        db.flush()

    run = IngestionRun(
        source_code=source.code,
        trigger_type=trigger_type,
        status="running",
        started_at=datetime.now(UTC),
        logs=[f"Starting ingestion for {meta.dataset_name} ({len(bundle.dataframe)} raw rows)"],
    )
    db.add(run)
    db.flush()

    try:
        cleaned, clean_stats = clean_observation_dataframe(bundle.dataframe)
        cleaned = normalize_observations_frame(cleaned)
        q_report = compute_quality_report(cleaned, clean_stats)

        if processed_dir is not None and not cleaned.empty:
            processed_dir.mkdir(parents=True, exist_ok=True)
            proc_path = processed_dir / f"{source.code}_{meta.version_tag}_processed.csv"
            cleaned.to_csv(proc_path, index=False)

        ds_version = db.scalar(
            select(DatasetVersion).where(
                DatasetVersion.source_id == source.id,
                DatasetVersion.dataset_name == meta.dataset_name,
                DatasetVersion.version_tag == meta.version_tag,
            )
        )
        if not ds_version:
            ds_version = DatasetVersion(
                source_id=source.id,
                dataset_name=meta.dataset_name,
                version_tag=meta.version_tag,
            )
            db.add(ds_version)

        ds_version.publication_date = meta.publication_date
        ds_version.retrieval_date = meta.retrieval_date
        ds_version.observation_start = (
            cleaned["observation_period"].min() if "observation_period" in cleaned.columns and not cleaned.empty else meta.observation_start
        )
        ds_version.observation_end = (
            cleaned["observation_period"].max() if "observation_period" in cleaned.columns and not cleaned.empty else meta.observation_end
        )
        ds_version.geographic_coverage = meta.geographic_coverage
        ds_version.data_granularity = meta.granularity
        ds_version.measurement_type = meta.measurement_type
        ds_version.license = meta.license
        ds_version.record_count = len(cleaned)
        ds_version.file_path = str(bundle.raw_file_path) if bundle.raw_file_path else None
        ds_version.checksum_sha256 = bundle.checksum_sha256
        ds_version.limitations = meta.limitations
        ds_version.is_synthetic = meta.is_synthetic
        ds_version.extra_metadata = meta.extra
        db.flush()

        # Preload lookup caches for fast idempotent upsert
        occ_map = {o.code: o.id for o in db.scalars(select(Occupation)).all()}
        ind_map = {i.code: i.id for i in db.scalars(select(Industry)).all()}
        loc_map = {loc.code: loc.id for loc in db.scalars(select(Location)).all()}

        existing_obs = {
            (
                o.source_id,
                o.occupation_id,
                o.industry_id,
                o.location_id,
                o.observation_period,
                o.measurement_type,
                o.granularity,
            ): o
            for o in db.scalars(
                select(EmploymentObservation).where(EmploymentObservation.source_id == source.id)
            ).all()
        }

        inserted = 0
        updated = 0
        skipped = 0
        replaced_estimates = 0

        est_source = db.scalar(select(DataSource).where(DataSource.code == "macro_forecast_2026"))
        est_lookup: dict[tuple[int | None, int | None, int, object, str, str], EmploymentObservation] = {}
        if source.code == "world_bank_v2" and not meta.is_synthetic and est_source:
            for eobs in db.scalars(
                select(EmploymentObservation).where(EmploymentObservation.source_id == est_source.id)
            ).all():
                ekey = (
                    eobs.occupation_id,
                    eobs.industry_id,
                    eobs.location_id,
                    eobs.observation_period,
                    eobs.measurement_type,
                    eobs.granularity,
                )
                est_lookup[ekey] = eobs

        for row in cleaned.to_dict(orient="records"):
            loc_code = str(row.get("location_code", "IND")).upper()
            loc_id = loc_map.get(loc_code)
            if loc_id is None:
                loc_name = str(row.get("location_name") or row.get("country_name") or loc_code)
                country_code = str(row.get("country_code") or loc_code)[:8]
                country_name = str(row.get("country_name") or loc_name)
                new_loc = Location(
                    code=loc_code,
                    name=loc_name,
                    level="state" if "-" in loc_code else "country",
                    country_code=country_code,
                    country_name=country_name,
                )
                db.add(new_loc)
                db.flush()
                loc_map[loc_code] = new_loc.id
                loc_id = new_loc.id

            occ_code = row.get("occupation_code")
            occ_id = occ_map.get(str(occ_code)) if pd.notna(occ_code) and occ_code else None
            ind_code = row.get("industry_code")
            ind_id = ind_map.get(str(ind_code)) if pd.notna(ind_code) and ind_code else None

            period = row.get("observation_period")
            meas_type = str(row.get("measurement_type", "employment_count"))
            meas_val = float(row["measurement_value"])
            meas_unit = str(row.get("measurement_unit", "units"))
            granularity = str(row.get("granularity", "annual"))
            is_synth = bool(row.get("is_synthetic", meta.is_synthetic))

            key = (source.id, occ_id, ind_id, loc_id, period, meas_type, granularity)
            # If official World Bank data arrives for a period that previously held an estimate, retire the estimate
            if not is_synth and est_lookup:
                est_key = (occ_id, ind_id, loc_id, period, meas_type, granularity)
                superseded = est_lookup.pop(est_key, None)
                if superseded is not None:
                    db.delete(superseded)
                    replaced_estimates += 1

            if key in existing_obs:
                obs = existing_obs[key]
                if abs(obs.measurement_value - meas_val) > 1e-9 or obs.measurement_unit != meas_unit:
                    obs.measurement_value = meas_val
                    obs.measurement_unit = meas_unit
                    obs.dataset_version_id = ds_version.id
                    obs.is_synthetic = is_synth
                    updated += 1
                else:
                    skipped += 1
            else:
                obs = EmploymentObservation(
                    occupation_id=occ_id,
                    industry_id=ind_id,
                    location_id=loc_id,
                    observation_period=period,
                    granularity=granularity,
                    measurement_type=meas_type,
                    measurement_value=meas_val,
                    measurement_unit=meas_unit,
                    source_id=source.id,
                    dataset_version_id=ds_version.id,
                    is_synthetic=is_synth,
                )
                db.add(obs)
                existing_obs[key] = obs
                inserted += 1

        run.dataset_version_id = ds_version.id
        run.status = "completed"
        run.records_read = int(len(bundle.dataframe))
        run.records_inserted = inserted
        run.records_updated = updated
        run.records_skipped = skipped
        run.finished_at = datetime.now(UTC)
        logs = [
            *run.logs,
            f"Cleaned rows: {len(cleaned)} (quality score: {q_report['quality_score']}/100)",
            f"Persisted: {inserted} inserted, {updated} updated, {skipped} unchanged.",
        ]
        if replaced_estimates > 0:
            logs.append(
                f"Replaced {replaced_estimates} estimated/forecast rows with newly published official World Bank data."
            )
        run.logs = logs

        quality_entity = DataQualityReport(
            ingestion_run_id=run.id,
            dataset_version_id=ds_version.id,
            total_records=q_report["total_records"],
            valid_records=q_report["valid_records"],
            duplicate_records=q_report["duplicate_records"],
            missing_values_count=q_report["missing_values_count"],
            removed_records=q_report["removed_records"],
            quality_score=q_report["quality_score"],
            coverage_summary=q_report["coverage_summary"],
            warnings=q_report["warnings"],
            column_stats=q_report["column_stats"],
        )
        db.add(quality_entity)
        db.commit()
        db.refresh(run)
        return run

    except Exception as exc:
        logger.exception("Ingestion failed for %s", meta.source_code)
        run.status = "failed"
        run.error_message = str(exc)
        run.finished_at = datetime.now(UTC)
        run.logs = [*run.logs, f"ERROR: {exc}"]
        db.commit()
        raise
